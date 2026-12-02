"""Aurora Flow: a clean, theme-faithful full-width bottom audio stage with album poster & band dock."""
import base64
import io
import math
import os
import random
import threading
import urllib.parse
import urllib.request
from typing import Optional

import cairo
from gi.repository import Pango

try:
    from PIL import Image, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

from ..mpris import MediaInfo, MprisClient
from ..theme import mix_rgba, with_alpha
from .base import BaseMode
from .studio import smooth_path


# Clean 2-layer wave tuning: deep sub-bass horizon swell behind the crisp full-spectrum contour.
# Driven directly by live smoothed audio bands with zero artificial criss-crossing ripples.
_WAVE_SPECS = (
    # 0: Deep Sub-Bass Horizon Swell (background)
    {
        "name": "sub_bass",
        "attack": 13.0,
        "release": 4.2,
        "lift": 255.0,
        "stroke_width": 1.5,
        "fill_alpha": (0.14, 0.14),
        "stroke_alpha": (0.28, 0.22),
        "glow_width": 0.0,
    },
    # 1: Primary Full-Spectrum Live Contour (hero foreground wave)
    {
        "name": "spectrum_hero",
        "attack": 28.0,
        "release": 9.0,
        "lift": 360.0,
        "stroke_width": 2.6,
        "fill_alpha": (0.18, 0.16),
        "stroke_alpha": (0.78, 0.20),
        "glow_width": 9.0,
    },
)


def _pil_to_cairo_square(pil_img, size: int = 256) -> cairo.ImageSurface:
    """Convert a PIL image to a center-cropped square Cairo ARGB32 surface."""
    fitted = ImageOps.fit(pil_img.convert("RGB"), (size, size), method=Image.Resampling.LANCZOS)
    rgba = fitted.convert("RGBA")
    bgra_bytes = rgba.tobytes("raw", "BGRA")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    buf = surf.get_data()
    buf[:] = bgra_bytes
    surf.mark_dirty()
    return surf


class VisualizerMode(BaseMode):
    """Full-width bottom-anchored theme-faithful audio wave & spectrum with track poster."""

    CANVAS = (1920, 1080)
    WAVE_SAMPLES = 55
    POSTER_TEX_SIZE = 256

    def __init__(self, theme, config, monitor_index=0):
        super().__init__(theme, config, monitor_index)
        self.width, self.height = self.CANVAS
        self.bar_count = max(8, min(64, int(getattr(config, 'visualizer_bar_count', 40))))
        self.mpris = MprisClient(bar_count=self.bar_count)
        self.media_info: Optional[MediaInfo] = None
        self.target_fps = 60
        self.fade_in = 0.0

        # CAVA smoothing parameters from config
        self.smoothing_mode = str(getattr(config, 'visualizer_smoothing', 'cava')).lower()
        self.monstercat = float(getattr(config, 'visualizer_monstercat', 1.0))
        self.gravity = float(getattr(config, 'visualizer_gravity', 120.0))
        self.noise_reduction = float(getattr(config, 'visualizer_noise_reduction', 85.0))
        self.waves = bool(getattr(config, 'visualizer_waves', False))

        # Envelopes and CAVA physics tracking
        self.smooth_bands = [0.0] * self.bar_count
        self.peak_bands = [0.0] * self.bar_count
        self._cava_peak = [0.0] * self.bar_count
        self._cava_fall = [0.0] * self.bar_count
        self._cava_peak_cap = [0.0] * self.bar_count
        self._peak_cap_fall = [0.0] * self.bar_count
        self._peak_holds = [0.15] * self.bar_count

        # Per-layer wave state (sub-bass swell + primary full-spectrum contour)
        num_layers = len(_WAVE_SPECS)
        self._layer_bands = [[0.0] * self.bar_count for _ in range(num_layers)]
        self._layer_energy = [0.0] * num_layers
        self._idle_phase = 0.0
        self._energy_baseline = 0.0
        self._transient_energy = 0.0
        self._beat_flash = 0.0

        self.bass_energy = self.mid_energy = self.treble_energy = 0.0
        self.signal_active = False
        self._idle_time = 0.0

        # Isolated PRNG instance so global random state is never disturbed
        self._rng = random.Random(1337 + monitor_index * 99)
        self.stardust = [
            (
                self._rng.random(),
                self._rng.random(),
                self._rng.uniform(0.7, 1.6),
                self._rng.uniform(0.0, math.tau),
            )
            for _ in range(22)
        ]

        # Async album poster cache
        self._art_lock = threading.Lock()
        self._art_requested_url: str = ""
        self._art_loaded_url: str = ""
        self._art_surface: Optional[cairo.ImageSurface] = None

        # Offscreen render & layout caches (invalidated on resize or theme update)
        self._render_cache_key = None
        self._bg_with_scrim_surf = None
        self._bloom_surf = None
        self._halo_surf = None
        self._pat_cache = None
        self._text_layout_cache = {}

        self._fallback_mode = None
        fallback = str(getattr(config, 'visualizer_fallback_mode', 'selected')).lower()
        if fallback not in ('selected', 'auto', 'idle', 'visualizer', ''):
            from . import create_mode
            self._fallback_mode = create_mode(fallback, theme, config, monitor_index)

    def _invalidate_caches(self):
        self._render_cache_key = None
        self._bg_with_scrim_surf = None
        self._bloom_surf = None
        self._halo_surf = None
        self._pat_cache = None
        self._text_layout_cache.clear()

    def close(self):
        self._invalidate_caches()
        with self._art_lock:
            self._art_surface = None
            self._art_loaded_url = ""
            self._art_requested_url = ""

    def update_theme(self, theme):
        super().update_theme(theme)
        self._invalidate_caches()
        if self._fallback_mode:
            self._fallback_mode.update_theme(theme)

    def on_resize(self, width, height):
        if width > 0 and height > 0 and (width, height) != (self.width, self.height):
            self.width, self.height = width, height
            self._invalidate_caches()
        if self._fallback_mode:
            self._fallback_mode.on_resize(width, height)

    def _resolve_secondary_color(self, bar_accent):
        """Use theme secondary, softly blending theme cyan only if nearly identical."""
        raw_sec = self.theme.graphic_secondary_color(1.0)
        dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(bar_accent[:3], raw_sec[:3])))
        if dist < 0.16:
            cyan_col = self.theme.graphic_color(self.theme.cyan, 1.0, min_ratio=2.8)
            return mix_rgba(raw_sec, cyan_col, 0.50)
        return raw_sec

    def _ensure_caches(self, width: int, height: int):
        """Pre-bake background scrim, bloom, halo, and theme colors on resize/theme change."""
        key = (
            width,
            height,
            self.theme.name,
            self.theme.is_dark,
            self.theme.hex_accent,
            self.theme.hex_secondary,
            self.theme.hex_background,
        )
        if self._render_cache_key == key:
            return

        bar_accent = self.theme.graphic_accent_color(1.0)
        bar_secondary = self._resolve_secondary_color(bar_accent)
        deep_accent = self.theme.graphic_color(self.theme.dark_accent, 1.0, min_ratio=2.2)
        crest_color = self.theme.text_primary_color(1.0)
        mid_mix = mix_rgba(bar_accent, bar_secondary, 0.5)
        bg = self.theme.background

        # 1. Pre-bake blurred wallpaper + subtle bottom contrast scrim into one surface
        self._bg_with_scrim_surf = None
        if width > 64 and height > 64:
            try:
                from ..wallpaper import wallpaper_manager
                wp = wallpaper_manager.get_cairo_surface(width, height)
                if wp is not None:
                    comb = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
                    ccr = cairo.Context(comb)
                    ccr.set_operator(cairo.OPERATOR_SOURCE)
                    ccr.set_source_rgba(bg[0], bg[1], bg[2], 1.0)
                    ccr.paint()
                    ccr.set_operator(cairo.OPERATOR_OVER)
                    ccr.set_source_surface(wp, 0.0, 0.0)
                    ccr.paint()
                    scrim_h = max(32.0, height * 0.52)
                    lg = cairo.LinearGradient(0.0, height - scrim_h, 0.0, float(height))
                    if self.theme.is_dark:
                        lg.add_color_stop_rgba(0.0, bg[0], bg[1], bg[2], 0.0)
                        lg.add_color_stop_rgba(0.45, bg[0], bg[1], bg[2], 0.34)
                        lg.add_color_stop_rgba(1.0, bg[0], bg[1], bg[2], 0.64)
                    else:
                        lg.add_color_stop_rgba(0.0, bg[0], bg[1], bg[2], 0.0)
                        lg.add_color_stop_rgba(1.0, bg[0], bg[1], bg[2], 0.22)
                    ccr.set_source(lg)
                    ccr.rectangle(0.0, height - scrim_h, float(width), scrim_h)
                    ccr.fill()
                    self._bg_with_scrim_surf = comb
            except Exception:
                self._bg_with_scrim_surf = None

        # 2. Pre-baked bottom-up theme-colored bass bloom strip
        bloom_h = max(32, int(height * 0.32))
        bloom_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, bloom_h)
        bcr = cairo.Context(bloom_surf)
        blg = cairo.LinearGradient(0.0, float(bloom_h), 0.0, 0.0)
        blg.add_color_stop_rgba(0.0, bar_accent[0], bar_accent[1], bar_accent[2], 1.0)
        blg.add_color_stop_rgba(0.48, mid_mix[0], mid_mix[1], mid_mix[2], 0.42)
        blg.add_color_stop_rgba(1.0, bar_secondary[0], bar_secondary[1], bar_secondary[2], 0.0)
        bcr.set_source(blg)
        bcr.paint()
        self._bloom_surf = bloom_surf

        # 3. Pre-baked subtle track-stage radial halo sprite
        halo_r = max(64, int(min(width * 0.25, 240.0)))
        halo_d = halo_r * 2
        halo_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, halo_d, halo_d)
        hcr = cairo.Context(halo_surf)
        hrg = cairo.RadialGradient(halo_r, halo_r, 0.0, halo_r, halo_r, float(halo_r))
        hrg.add_color_stop_rgba(0.0, bar_accent[0], bar_accent[1], bar_accent[2], 1.0)
        hrg.add_color_stop_rgba(1.0, bar_accent[0], bar_accent[1], bar_accent[2], 0.0)
        hcr.set_source(hrg)
        hcr.paint()
        self._halo_surf = halo_surf

        self._pat_cache = {
            "layer_colors": (mix_rgba(deep_accent, bar_accent, 0.42), bar_accent),
            "bar_accent": bar_accent,
            "bar_secondary": bar_secondary,
            "mid_mix": mid_mix,
            "crest_color": crest_color,
        }
        self._render_cache_key = key

    def _request_album_art(self, art_url: str):
        """Fetch and decode MPRIS album art asynchronously without ever blocking rendering."""
        if not HAS_PIL:
            return
        clean = (art_url or "").strip()
        with self._art_lock:
            if clean == self._art_requested_url:
                return
            self._art_requested_url = clean
            if not clean:
                self._art_loaded_url = ""
                self._art_surface = None
                return

        def _worker(target_url: str):
            surf = None
            try:
                if target_url.startswith("file://"):
                    parsed = urllib.parse.urlparse(target_url)
                    local_path = urllib.parse.unquote(parsed.path)
                    if local_path and os.path.isfile(local_path):
                        with Image.open(local_path) as im:
                            surf = _pil_to_cairo_square(im, self.POSTER_TEX_SIZE)
                elif target_url.startswith(("http://", "https://")):
                    req = urllib.request.Request(target_url, headers={"User-Agent": "OmarchyScreensaver/2.0"})
                    with urllib.request.urlopen(req, timeout=4.0) as resp:
                        data = resp.read(8 * 1024 * 1024)
                    if data:
                        with Image.open(io.BytesIO(data)) as im:
                            surf = _pil_to_cairo_square(im, self.POSTER_TEX_SIZE)
                elif target_url.startswith("data:image/") and ";base64," in target_url:
                    b64 = target_url.split(";base64,", 1)[1]
                    raw = base64.b64decode(b64)
                    with Image.open(io.BytesIO(raw)) as im:
                        surf = _pil_to_cairo_square(im, self.POSTER_TEX_SIZE)
                elif os.path.isfile(target_url):
                    with Image.open(target_url) as im:
                        surf = _pil_to_cairo_square(im, self.POSTER_TEX_SIZE)
            except Exception:
                surf = None

            with self._art_lock:
                if self._art_requested_url == target_url:
                    self._art_loaded_url = target_url
                    self._art_surface = surf

        threading.Thread(target=_worker, args=(clean,), daemon=True).start()

    @staticmethod
    def _level(value):
        """Discard bad capture samples before they can poison the animation."""
        try:
            value = float(value)
        except (TypeError, ValueError):
            return 0.0
        return min(1.0, max(0.0, value)) if math.isfinite(value) else 0.0

    @staticmethod
    def _spatial_blur(values, passes=1):
        """Smooth adjacent frequency bins so the contour glides organically."""
        n = len(values)
        if n <= 2 or passes <= 0:
            return list(values)
        cur = list(values)
        for _ in range(passes):
            nxt = [0.0] * n
            nxt[0] = 0.72 * cur[0] + 0.28 * cur[1]
            for i in range(1, n - 1):
                nxt[i] = 0.24 * cur[i - 1] + 0.52 * cur[i] + 0.24 * cur[i + 1]
            nxt[n - 1] = 0.28 * cur[n - 2] + 0.72 * cur[n - 1]
            cur = nxt
        return cur

    @staticmethod
    def _apply_monstercat(targets, factor=1.0, waves=False):
        """Applies high-performance O(N) CAVA Monstercat-style spatial filtering."""
        n = len(targets)
        if n <= 1 or factor <= 0.0:
            return list(targets)
        out = list(targets)
        if waves:
            for z in range(n):
                val = out[z] / 1.25
                out[z] = val
                for m in range(z - 1, -1, -1):
                    de = z - m
                    out[m] = max(out[m], val - 0.04 * (de * de))
                for m in range(z + 1, n):
                    de = m - z
                    out[m] = max(out[m], val - 0.04 * (de * de))
        else:
            base = max(1.1, factor * 1.5)
            decay = 1.0 / base
            for i in range(1, n):
                spread = out[i - 1] * decay
                if spread > out[i]:
                    out[i] = spread
            for i in range(n - 2, -1, -1):
                spread = out[i + 1] * decay
                if spread > out[i]:
                    out[i] = spread
        return out

    def _update_wave_layers(self, dt, raw_targets, smooth_targets):
        """Update the clean 2-layer bottom wave envelopes directly from audio energy."""
        n = self.bar_count
        if n <= 0:
            return

        blended = [
            0.35 * raw_targets[i] + 0.65 * smooth_targets[i]
            for i in range(n)
        ]
        blur1 = self._spatial_blur(blended, passes=1)
        blur4 = self._spatial_blur(blur1, passes=3)

        low_end = max(1, n // 4)
        high_lo = max(1, n // 2)
        sub_avg = sum(blended[:low_end]) / low_end
        total_avg = sum(blended) / n

        raw_total = sum(raw_targets) / n
        raw_high = sum(raw_targets[high_lo:]) / max(1, n - high_lo)

        base_rate = 1.0 - math.exp(-dt * (4.5 if raw_total > self._energy_baseline else 3.0))
        self._energy_baseline += (raw_total - self._energy_baseline) * base_rate
        onset = max(0.0, raw_total - self._energy_baseline) * 2.4 + max(0.0, raw_high - self._energy_baseline) * 0.9
        onset = min(1.0, onset)
        tr_rate = 1.0 - math.exp(-dt * (38.0 if onset > self._transient_energy else 10.0))
        self._transient_energy += (onset - self._transient_energy) * tr_rate

        self._idle_phase = (self._idle_phase + dt * 0.75) % (math.tau * 100.0)
        layer_scalars = (sub_avg, total_avg)

        for idx, spec in enumerate(_WAVE_SPECS):
            bands = self._layer_bands[idx]
            attack = spec["attack"]
            release = spec["release"]

            e_target = layer_scalars[idx]
            e_rate = 1.0 - math.exp(-dt * (attack if e_target > self._layer_energy[idx] else release))
            self._layer_energy[idx] += (e_target - self._layer_energy[idx]) * e_rate

            for i in range(n):
                u = i / max(1, n - 1)
                if idx == 0:
                    arch = math.exp(-((u - 0.22) / 0.38) ** 2)
                    target = 0.56 * blur4[i] * (0.50 + 0.70 * arch) + 0.44 * sub_avg * (0.60 + 0.40 * arch)
                else:
                    target = 0.90 * blur1[i] + 0.10 * total_avg

                target = min(1.0, max(0.0, target))
                cur = bands[i]
                rate = attack if target > cur else release
                step = 1.0 - math.exp(-dt * rate)
                bands[i] = cur + (target - cur) * step

        flash_target = min(1.0, self._transient_energy * 0.85 + max(0.0, self.bass_energy - 0.30) * 0.75)
        flash_rate = 26.0 if flash_target > self._beat_flash else 7.5
        self._beat_flash += (flash_target - self._beat_flash) * (1.0 - math.exp(-min(dt, 0.05) * flash_rate))

    def update(self, dt, metrics, media_info):
        dt = max(0.0, dt)
        super().update(dt, metrics, media_info)
        self.media_info = media_info if media_info is not None else self.mpris.poll()
        playing = bool(self.media_info and self.media_info.is_playing)
        self.mpris.update_spectrum(dt, playing)
        self.signal_active = bool(self.mpris.has_signal)
        self._idle_time = 0.0 if self.signal_active or playing else self._idle_time + dt
        self.target_fps = 60 if self.signal_active or playing else 30
        self.fade_in = min(1.0, self.fade_in + dt * 1.8)
        raw = self.mpris.bands

        has_media = bool(self.media_info and self.media_info.title and (playing or not self.signal_active))
        art_url = getattr(self.media_info, "art_url", "") if has_media else ""
        self._request_album_art(art_url)

        raw_targets = [0.0] * self.bar_count
        if self.signal_active and raw:
            for i in range(min(self.bar_count, len(raw))):
                sample = self._level(raw[i])
                raw_targets[i] = sample ** 0.90

        if self.smoothing_mode == "cava":
            if len(raw) >= self.bar_count and self.monstercat > 0.0:
                targets = self._apply_monstercat(raw_targets, self.monstercat, self.waves)
            else:
                targets = raw_targets
            g_mod = (self.gravity / 100.0) * 5.2
        else:
            targets = raw_targets
            g_mod = None

        # Time-based envelopes stay consistent across frame rates and suspend.
        for i in range(self.bar_count):
            target = targets[i]
            current = self.smooth_bands[i]

            if self.smoothing_mode == "cava":
                if target >= current:
                    self.smooth_bands[i] = target
                    self._cava_peak[i] = target
                    self._cava_fall[i] = 0.0
                else:
                    self._cava_fall[i] += dt
                    t_fall = self._cava_fall[i]
                    falloff = self._cava_peak[i] * max(0.0, 1.0 - g_mod * (t_fall ** 2))
                    self.smooth_bands[i] = max(target, falloff)

                value = self.smooth_bands[i]
                if value >= self.peak_bands[i]:
                    self.peak_bands[i] = value
                    self._cava_peak_cap[i] = value
                    self._peak_cap_fall[i] = 0.0
                    self._peak_holds[i] = 0.12
                else:
                    self._peak_cap_fall[i] += dt
                    hang = self._peak_holds[i]
                    if self._peak_cap_fall[i] > hang:
                        t_cap = self._peak_cap_fall[i] - hang
                        cap_falloff = self._cava_peak_cap[i] * max(0.0, 1.0 - (g_mod * 0.55) * (t_cap ** 2))
                        self.peak_bands[i] = max(value, cap_falloff)
            else:
                rate = 36 if target > current else 7
                self.smooth_bands[i] += (target - current) * (1.0 - math.exp(-dt * rate))
                value = self.smooth_bands[i]
                if value >= self.peak_bands[i]:
                    self.peak_bands[i] = value
                    self._peak_holds[i] = 0.22
                else:
                    falling = max(0.0, dt - self._peak_holds[i])
                    self._peak_holds[i] = max(0.0, self._peak_holds[i] - dt)
                    self.peak_bands[i] = max(value, self.peak_bands[i] - falling * 0.55)

        edges = (0, self.bar_count // 3, 2 * self.bar_count // 3, self.bar_count)
        energies = [sum(self.smooth_bands[a:b]) / (b - a) for a, b in zip(edges, edges[1:])]
        self.bass_energy, self.mid_energy, self.treble_energy = energies

        self._update_wave_layers(dt, raw_targets, self.smooth_bands)

        if self._idle_time >= 1.2 and not playing and not self.signal_active and self._fallback_mode:
            self._fallback_mode.update(dt, metrics, self.media_info)

    def _text(self, cr, text, x, y, size=12, color=None, alpha=1, align='left', width=None, bold=False, backdrop=False):
        return self.draw_text(
            cr, text, x, y,
            self.FONT_SANS if size >= 20 else self.FONT_MONO,
            size,
            with_alpha(color or self.theme.text_primary_color(1.0), alpha * self.fade_in),
            align=align,
            max_width=width,
            weight=Pango.Weight.BOLD if bold else Pango.Weight.NORMAL,
            shadow=True,
            backdrop=backdrop,
        )

    @staticmethod
    def _sample_bands(bands, u):
        """Smooth cosine-interpolated lookup into `bands` at normalized position `u` in [0, 1]."""
        n = len(bands)
        if n == 0:
            return 0.0
        if n == 1:
            return bands[0]
        pos = max(0.0, min(1.0, u)) * (n - 1)
        a = int(pos)
        b = min(a + 1, n - 1)
        t = pos - a
        mu = (1.0 - math.cos(t * math.pi)) * 0.5
        return bands[a] * (1.0 - mu) + bands[b] * mu

    def _build_wave_points(self, layer_idx, width, baseline, h_scale):
        """Compute clean full-width bottom-anchored audio contour points without synthetic ripples."""
        spec = _WAVE_SPECS[layer_idx]
        bands = self._layer_bands[layer_idx]
        energy = self._layer_energy[layer_idx]
        layer_base = baseline
        top_limit = baseline - 500.0 * h_scale
        max_y = layer_base + 4.0 * h_scale
        n_pts = self.WAVE_SAMPLES

        # Gentle slow breath only when idle/silent so quiet screens stay alive
        idle_weight = max(0.0, 1.0 - energy * 5.0)
        points = []
        for i in range(n_pts):
            u = i / (n_pts - 1)
            band = self._sample_bands(bands, u)
            edge_env = 0.28 + 0.72 * (math.sin(math.pi * u) ** 0.35)
            gentle_breath = idle_weight * (
                math.sin(u * 3.0 * math.pi + self._idle_phase + layer_idx * 1.1) * 5.5 * h_scale
            )
            lift = band * spec["lift"] * h_scale
            rest_lift = (14.0 + 8.0 * energy) * h_scale
            y = layer_base - edge_env * (rest_lift + lift) - gentle_breath
            y = max(top_limit, min(max_y, y))
            points.append((u * width, y))
        return points, layer_base + 4.0 * h_scale

    def _draw_bottom_glow(self, cr, width, height, opacity):
        """Fast 1:1 blitted theme-colored bottom floor bloom."""
        if self._bloom_surf is not None:
            bloom_h = self._bloom_surf.get_height()
            glow_alpha = min(0.45, (0.09 + self.bass_energy * 0.16 + self._beat_flash * 0.10) * opacity)
            if glow_alpha > 0.005:
                cr.set_source_surface(self._bloom_surf, 0.0, height - bloom_h)
                cr.paint_with_alpha(glow_alpha)

    def _draw_spectrum_pillars(self, cr, width, height, h_scale, bar_accent, bar_secondary, crest_color, opacity):
        """Clean full-width glass spectrum bars & gravity peak-cap beads at the bottom edge."""
        display_bars = max(self.bar_count, 64)
        slot_w = width / display_bars
        bar_w = max(2.0, slot_w * 0.44)
        max_bar_h = 340.0 * h_scale
        cap_h = max(2.5, 3.6 * h_scale)
        base_floor = 6.0 * h_scale
        active = self.signal_active

        for i in range(display_bars):
            u = (i + 0.5) / display_bars
            val = self._sample_bands(self.smooth_bands, u)
            peak = self._sample_bands(self.peak_bands, u)
            edge_env = 0.42 + 0.58 * (math.sin(math.pi * u) ** 0.30)

            bar_h = base_floor + val * max_bar_h * edge_env
            peak_h = base_floor + peak * max_bar_h * edge_env

            bx = i * slot_w + (slot_w - bar_w) * 0.5
            top_y = height - bar_h
            col = mix_rgba(bar_accent, bar_secondary, u)

            if val > 0.015 or active:
                body_a = (0.10 + 0.22 * val) * opacity
                cr.set_source_rgba(*with_alpha(col, body_a))
                cr.rectangle(bx, top_y, bar_w, bar_h + 1.0)
                cr.fill()

                if val > 0.06:
                    tip_col = mix_rgba(col, crest_color, 0.36)
                    tip_a = min(0.84, (0.22 + 0.52 * val) * opacity)
                    tip_h = min(bar_h, max(3.0, 5.5 * h_scale))
                    cr.set_source_rgba(*with_alpha(tip_col, tip_a))
                    cr.rectangle(bx, top_y, bar_w, tip_h)
                    cr.fill()

            if peak > 0.03:
                py = min(height - cap_h - 1.0, height - peak_h - cap_h * 1.5)
                cap_alpha = min(0.92, (0.30 + 0.62 * peak)) * opacity
                cap_col = mix_rgba(col, crest_color, 0.58)
                cr.set_source_rgba(*with_alpha(cap_col, cap_alpha))
                cr.rectangle(bx, py, bar_w, cap_h)
                cr.fill()

    def _wave_view(self, cr, width, height, h_scale, opacity):
        """Render clean, theme-faithful bottom waves & spectrum across 100% screen width."""
        baseline = float(height)
        pats = self._pat_cache

        bar_accent = pats["bar_accent"]
        bar_secondary = pats["bar_secondary"]
        mid_mix = pats["mid_mix"]
        crest_color = pats["crest_color"]
        layer_colors = pats["layer_colors"]

        self._draw_spectrum_pillars(
            cr, width, height, h_scale, bar_accent, bar_secondary, crest_color, opacity
        )

        mirrored = getattr(self.config, 'visualizer_mirrored', True)
        hero_points = None

        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)

        for idx, spec in enumerate(_WAVE_SPECS):
            points, layer_base = self._build_wave_points(idx, width, baseline, h_scale)
            if idx == 1:
                hero_points = points
            energy = self._layer_energy[idx]
            color = layer_colors[idx]

            fill_top = (spec["fill_alpha"][0] + spec["fill_alpha"][1] * energy) * opacity
            stroke_alpha = (spec["stroke_alpha"][0] + spec["stroke_alpha"][1] * energy) * opacity

            smooth_path(cr, points)
            top_curve = cr.copy_path()

            cr.line_to(width, layer_base)
            cr.line_to(0.0, layer_base)
            cr.close_path()
            cr.set_source_rgba(*with_alpha(mid_mix if idx == 1 else color, fill_top))
            cr.fill()

            cr.new_path()
            cr.append_path(top_curve)
            if spec["glow_width"] > 0.0:
                glow_mult = 0.72 + 0.60 * energy + 0.30 * self._beat_flash
                cr.set_source_rgba(*with_alpha(bar_accent, min(0.36, 0.18 * opacity * glow_mult)))
                cr.set_line_width(spec["glow_width"] * max(0.75, h_scale))
                cr.stroke_preserve()

            if idx == 1:
                cr.set_source_rgba(*with_alpha(mid_mix, stroke_alpha))
                cr.set_line_width(spec["stroke_width"] * max(0.75, h_scale))
                cr.stroke_preserve()

                cr.set_source_rgba(*with_alpha(crest_color, (0.38 + 0.38 * energy) * opacity))
                cr.set_line_width(max(0.9, 1.2 * h_scale))
                cr.stroke()
            else:
                cr.set_source_rgba(*with_alpha(color, stroke_alpha))
                cr.set_line_width(spec["stroke_width"] * max(0.75, h_scale))
                cr.stroke()

        # Subtle bottom waterline sheen & floor hairline
        if mirrored and hero_points:
            shelf_h = max(16.0, 28.0 * h_scale)
            shelf_top = baseline - shelf_h
            refl_points = [
                (x, min(baseline, shelf_top + max(0.0, (baseline - y) * 0.12)))
                for x, y in hero_points
            ]
            smooth_path(cr, refl_points)
            cr.line_to(width, baseline + 2.0)
            cr.line_to(0.0, baseline + 2.0)
            cr.close_path()
            cr.set_source_rgba(*with_alpha(bar_secondary, (0.11 + 0.13 * self.bass_energy) * opacity))
            cr.fill()

            edge_a = (0.32 + 0.32 * self.bass_energy + 0.16 * self._beat_flash) * opacity
            cr.set_source_rgba(*with_alpha(mix_rgba(bar_accent, crest_color, 0.35), min(0.85, edge_a)))
            cr.set_line_width(max(1.4, 2.0 * h_scale))
            cr.move_to(0.0, baseline - 1.0)
            cr.line_to(width, baseline - 1.0)
            cr.stroke()

    def _draw_sparks(self, cr, width, height, h_scale, bar_secondary, opacity):
        """Render gentle ambient sky stardust."""
        if not getattr(self.config, 'visualizer_particles', True):
            return
        r_scale = max(0.75, h_scale)
        cr.set_source_rgba(*with_alpha(bar_secondary, (0.12 + self.treble_energy * 0.08) * opacity))
        for x, y, radius, phase in self.stardust:
            px = (x * width + math.sin(self.time * 0.12 + phase) * 20.0) % max(1.0, width)
            py = (y * height * 0.68 - self.time * (2.2 + radius * 1.4)) % max(1.0, height * 0.68)
            cr.new_sub_path()
            cr.arc(px, py, radius * r_scale, 0.0, math.tau)
        cr.fill()

    def _draw_poster(self, cr, px, py, size, ui, bar_accent, bar_secondary, muted, opacity):
        """Render rounded album poster or minimal theme-matched acoustic disc placeholder."""
        radius = min(14.0 * ui, size * 0.18)
        with self._art_lock:
            art_surf = self._art_surface

        cr.save()
        self.draw_rounded_rect(cr, px, py, size, size, radius)
        cr.clip()

        if art_surf is not None:
            sw = art_surf.get_width()
            sh = art_surf.get_height()
            if sw > 0 and sh > 0:
                cr.save()
                cr.translate(px, py)
                cr.scale(size / sw, size / sh)
                cr.set_source_surface(art_surf, 0.0, 0.0)
                cr.get_source().set_filter(cairo.FILTER_BILINEAR)
                cr.paint_with_alpha(opacity)
                cr.restore()
        else:
            # Sleek minimal vinyl / acoustic disc emblem when no track poster exists
            bg = self.theme.surface
            cr.set_source_rgba(bg[0], bg[1], bg[2], 0.85 * opacity)
            cr.paint()
            cx = px + size * 0.5
            cy = py + size * 0.5
            # Soft radial accent glow inside poster box
            g = cairo.RadialGradient(cx, cy, 0.0, cx, cy, size * 0.58)
            g.add_color_stop_rgba(0.0, *with_alpha(bar_accent, (0.20 + 0.18 * self.bass_energy) * opacity))
            g.add_color_stop_rgba(1.0, *with_alpha(bar_secondary, 0.0))
            cr.set_source(g)
            cr.paint()
            # Minimal concentric vinyl grooves & center node
            for ring_frac, ring_a in ((0.38, 0.24), (0.26, 0.34), (0.14, 0.45)):
                cr.new_path()
                cr.arc(cx, cy, size * ring_frac, 0.0, math.tau)
                cr.set_source_rgba(*with_alpha(bar_accent, (ring_a + 0.15 * self.bass_energy) * opacity))
                cr.set_line_width(max(1.0, 1.4 * ui))
                cr.stroke()
            cr.new_path()
            cr.arc(cx, cy, max(3.0, size * 0.055), 0.0, math.tau)
            cr.set_source_rgba(*with_alpha(bar_secondary, 0.85 * opacity))
            cr.fill()

        cr.restore()

        # Subtle frosted glass rim around the poster
        self.draw_rounded_rect(cr, px, py, size, size, radius)
        cr.set_source_rgba(*with_alpha(self.theme.card_border_color(1.0), (0.30 + 0.16 * self._beat_flash) * opacity))
        cr.set_line_width(1.0)
        cr.stroke()

    def _draw_header_and_stage(self, cr, width, height, ui, fade, opacity):
        """Render top studio badge, live status pill, song poster card, and LOW/MID/HIGH dock."""
        accent = self.theme.text_accent_color(1.0)
        secondary = self.theme.text_secondary_accent_color(1.0)
        muted = self.theme.text_muted_color(1.0)
        bar_accent = self._pat_cache["bar_accent"]
        mid_mix = self._pat_cache["mid_mix"]
        bar_secondary = self._pat_cache["bar_secondary"]

        drift_x = (self.burn_x + self.jitter_x) * 0.14 * ui
        drift_y = (self.burn_y + self.jitter_y) * 0.14 * ui

        margin_x = max(28.0, 64.0 * ui)
        top_y = max(26.0, 52.0 * ui) + drift_y * 0.5

        self._text(cr, 'AURORA FLOW', margin_x + drift_x * 0.5, top_y, max(10.0, 14.0 * ui), accent, fade, bold=True, backdrop=True)

        status = (
            'LIVE AUDIO'
            if self.signal_active
            else 'SILENT PASSAGE'
            if (self.media_info and self.media_info.is_playing)
            else 'PAUSED'
            if (self.media_info and self.media_info.title)
            else 'LISTENING'
        )
        font_sz = max(9.0, 11.0 * ui)
        status_key = ('status', status, round(font_sz, 2))
        cached_status = self._text_layout_cache.get(status_key)
        if cached_status is None:
            cached_status = self.measure_text(cr, status, self.FONT_MONO, font_sz)
            if len(self._text_layout_cache) > 32:
                self._text_layout_cache.clear()
            self._text_layout_cache[status_key] = cached_status
        status_w, status_h = cached_status

        pad_x, pad_y = 11.0 * ui, 4.5 * ui
        dot_gap = 12.0 * ui
        pill_w = pad_x * 2.0 + dot_gap + status_w
        pill_h = max(20.0 * ui, status_h + pad_y * 2.0)
        right_edge = width - margin_x + drift_x * 0.5
        pill_x = right_edge + pad_x - pill_w
        self.draw_glass_box(
            cr, pill_x, top_y - pill_h * 0.5, pill_w, pill_h,
            min(pill_h * 0.48, 10.0), alpha=0.72 * opacity, border_alpha=0.22
        )
        dot_r = max(2.2, 3.2 * ui + self.bass_energy * 1.1 * ui)
        cr.new_path()
        cr.arc(pill_x + pad_x + 3.0 * ui, top_y, dot_r, 0.0, math.tau)
        dot_alpha = (0.72 + 0.24 * math.sin(self.time * 2.2) + self.bass_energy * 0.14) * opacity
        cr.set_source_rgba(*with_alpha(bar_accent, min(1.0, dot_alpha)))
        cr.fill()
        self._text(cr, status, right_edge, top_y, font_sz, muted, fade, 'right')

        playing = bool(self.media_info and self.media_info.is_playing)
        has_media = bool(self.media_info and self.media_info.title and (playing or not self.signal_active))
        player = (self.media_info.player or 'Media player') if has_media else 'DESKTOP AUDIO'
        title = self.media_info.title if has_media else 'Your sound, in motion' if self.signal_active else 'Ready when you are'
        if has_media:
            subtitle = '  ·  '.join(part for part in (self.media_info.artist, self.media_info.album) if part)
        else:
            subtitle = 'Listening to your desktop audio' if self.signal_active else 'Play something to bring the waves to life'

        bounce = (self.bass_energy * 6.0 + self._beat_flash * 3.0) * ui if getattr(self.config, 'visualizer_bass_bounce', True) else 0.0
        cx = width * 0.5 + drift_x
        card_top = max(top_y + 30.0 * ui, height * 0.12) - bounce * 0.4

        max_card_w = max(300.0, min(width * 0.86, 880.0 * ui))
        card_h = 196.0 * ui
        poster_pad = 16.0 * ui
        poster_size = card_h - poster_pad * 2.0
        text_gap = 26.0 * ui
        text_left_offset = poster_pad + poster_size + text_gap
        text_max_w = max(120.0, max_card_w - text_left_offset - 28.0 * ui)

        sub_pt = max(9.5, 14.5 * ui)
        player_pt = max(8.5, 10.5 * ui)

        card_key = ('poster_card', title, subtitle, round(text_max_w, 1), round(ui, 3))
        cached_card = self._text_layout_cache.get(card_key)
        if cached_card is None:
            t_pt = self.fit_font_size(cr, title, self.FONT_SANS, max(15.0, 28.0 * ui), max(12.0, 16.0 * ui), text_max_w, Pango.Weight.BOLD)
            t_w, _ = self.measure_text(cr, title, self.FONT_SANS, t_pt, Pango.Weight.BOLD, text_max_w)
            s_w, _ = self.measure_text(cr, subtitle, self.FONT_MONO, sub_pt, Pango.Weight.NORMAL, text_max_w) if subtitle else (0.0, 0.0)
            cached_card = (t_pt, t_w, s_w)
            if len(self._text_layout_cache) > 32:
                self._text_layout_cache.clear()
            self._text_layout_cache[card_key] = cached_card
        title_pt, title_w, sub_w = cached_card

        desired_w = text_left_offset + max(title_w, sub_w) + 34.0 * ui
        card_w = min(max_card_w, max(min(max_card_w, 540.0 * ui), desired_w))
        card_x = cx - card_w * 0.5
        text_x = card_x + text_left_offset
        actual_text_w = max(100.0, card_x + card_w - text_x - 24.0 * ui)

        # Subtle radial theme halo behind the poster & track card
        if self._halo_surf is not None and getattr(self.config, 'visualizer_radial_core', True):
            stage_cy = card_top + card_h * 0.5
            hw = self._halo_surf.get_width()
            hh = self._halo_surf.get_height()
            halo_a = (0.05 + 0.09 * self.bass_energy) * opacity
            cr.set_source_surface(self._halo_surf, cx - hw * 0.5, stage_cy - hh * 0.5)
            cr.paint_with_alpha(halo_a)

        # 1. Song Poster + Metadata Hero Card
        self.draw_glass_box(
            cr, card_x, card_top, card_w, card_h, min(18.0 * ui, card_h * 0.22),
            alpha=0.74 * opacity, border_alpha=0.22 + 0.14 * self._beat_flash
        )

        self._draw_poster(
            cr, card_x + poster_pad, card_top + poster_pad, poster_size,
            ui, bar_accent, bar_secondary, muted, opacity
        )

        if subtitle:
            self._text(cr, player.upper(), text_x, card_top + 52.0 * ui, player_pt, secondary, fade, 'left', width=actual_text_w)
            self._text(cr, title, text_x, card_top + 98.0 * ui, title_pt, None, fade, 'left', width=actual_text_w, bold=True)
            self._text(cr, subtitle, text_x, card_top + 142.0 * ui, sub_pt, muted, fade, 'left', width=actual_text_w)
        else:
            self._text(cr, player.upper(), text_x, card_top + 68.0 * ui, player_pt, secondary, fade, 'left', width=actual_text_w)
            self._text(cr, title, text_x, card_top + 114.0 * ui, title_pt, None, fade, 'left', width=actual_text_w, bold=True)

        # 2. Dedicated LOW / MID / HIGH Activity Bar Dock cleanly positioned below the Poster Card
        dock_y = card_top + card_h + 12.0 * ui
        dock_h = 44.0 * ui
        self.draw_glass_box(
            cr, card_x, dock_y, card_w, dock_h, min(13.0 * ui, dock_h * 0.34),
            alpha=0.70 * opacity, border_alpha=0.20
        )

        pad_in = 22.0 * ui
        col_gap = 22.0 * ui
        col_w = (card_w - pad_in * 2.0 - col_gap * 2.0) / 3.0
        label_pt = max(8.0, 9.5 * ui)
        label_area = max(32.0, 42.0 * ui)
        track_y = dock_y + dock_h * 0.5
        energies = (self.bass_energy, self.mid_energy, self.treble_energy)
        colors = (bar_accent, mid_mix, bar_secondary)

        for i, (name, en, col) in enumerate(zip(('LOW', 'MID', 'HIGH'), energies, colors)):
            sx = card_x + pad_in + i * (col_w + col_gap)
            self._text(cr, name, sx, track_y, label_pt, muted, fade * 0.95, 'left')
            bar_x = sx + label_area
            bar_len = max(16.0, col_w - label_area)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.set_line_width(max(2.5, 3.6 * ui))
            cr.move_to(bar_x, track_y)
            cr.line_to(bar_x + bar_len, track_y)
            cr.set_source_rgba(*self.theme.track_arc_color(opacity))
            cr.stroke()
            if en > 0.008:
                cr.move_to(bar_x, track_y)
                cr.line_to(bar_x + bar_len * min(1.0, en), track_y)
                cr.set_source_rgba(*with_alpha(col, 0.90 * opacity))
                cr.stroke()

    def render(self, cr, width, height, scale):
        playing = bool(self.media_info and self.media_info.is_playing)
        if self._idle_time >= 1.2 and not playing and not self.signal_active and self._fallback_mode:
            self._fallback_mode.render(cr, width, height, scale)
            return

        if width <= 0 or height <= 0:
            return

        self._ensure_caches(int(width), int(height))

        if self._bg_with_scrim_surf is not None:
            cr.save()
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.set_source_surface(self._bg_with_scrim_surf, 0.0, 0.0)
            cr.paint()
            cr.restore()
        else:
            self.clear_background(cr, width, height)

        ui = max(0.5, min(1.5, min(width / 1600.0, height / 1000.0)))
        h_scale = max(0.32, height / 1000.0)
        fade = self.luminance_factor if self.theme.is_dark else 1.0
        opacity = self.fade_in * fade

        bar_secondary = self._pat_cache["bar_secondary"]

        cr.save()
        cr.set_antialias(cairo.ANTIALIAS_FAST)
        self._draw_bottom_glow(cr, float(width), float(height), opacity)
        self._draw_sparks(cr, float(width), float(height), h_scale, bar_secondary, opacity)
        self._wave_view(cr, float(width), float(height), h_scale, opacity)
        cr.restore()
        self._draw_header_and_stage(cr, float(width), float(height), ui, fade, opacity)
