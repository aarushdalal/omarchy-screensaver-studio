"""Base class and rendering helpers for screensaver visual modes.
"""

import math
import time
from typing import Optional, Tuple

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

from ..metrics import SystemMetrics
from ..mpris import MediaInfo
from ..theme import ThemePalette, with_alpha


class BaseMode:
    """Abstract base class for screensaver modes."""

    # Cached font names
    FONT_MONO = "JetBrainsMono Nerd Font, JetBrains Mono, monospace"
    FONT_SANS = "Liberation Sans, Adwaita Sans, Noto Sans, sans-serif"

    def __init__(self, theme: ThemePalette, config, monitor_index: int = 0):
        self.theme = theme
        self.config = config
        self.monitor_index = monitor_index
        self.time: float = 0.0
        self.burn_x: float = 0.0
        self.burn_y: float = 0.0
        self.luminance_factor: float = 1.0
        self.jitter_x: float = 0.0
        self.jitter_y: float = 0.0
        self._last_jitter_time: float = 0.0
        self._shared_layout: Optional[Pango.Layout] = None

    _FONT_DESC_CACHE: dict = {}

    @classmethod
    def _get_font_desc(cls, font_family: str, font_size_pt: float, weight: Pango.Weight) -> Pango.FontDescription:
        key = (font_family, font_size_pt, weight)
        desc = cls._FONT_DESC_CACHE.get(key)
        if desc is None:
            desc = Pango.FontDescription()
            desc.set_family(font_family)
            desc.set_size(int(font_size_pt * Pango.SCALE))
            desc.set_weight(weight)
            cls._FONT_DESC_CACHE[key] = desc
        return desc

    def update_theme(self, theme: ThemePalette):
        """Update active theme palette without recreating simulation."""
        self.theme = theme

    def update(self, dt: float, metrics: SystemMetrics, media_info: Optional[MediaInfo]):
        """Advance physics, state simulation, and OLED protection."""
        self.time += dt

        burn_in_active = getattr(self.config, "burn_in_protection", True)
        oled_active = getattr(self.config, "oled_mode", True)

        if burn_in_active or oled_active:
            # Multi-frequency Lissajous orbital trajectory (non-repeating, ~24-36 min cycle)
            # Produces a gentle, organic drift over 65x45 px radius
            freq_x = 0.0032
            freq_y = 0.0025
            phase = float(self.monitor_index) * 1.5708
            self.burn_x = (
                math.sin(self.time * freq_x + phase) * 65.0
                + math.sin(self.time * 0.008 + phase * 0.5) * 12.0
            )
            self.burn_y = (
                math.cos(self.time * freq_y + phase) * 45.0
                + math.cos(self.time * 0.006 + phase * 0.5) * 8.0
            )

            # Subpixel micro-jitter: discrete 0.75-1.5px shift every 60 seconds
            # Ensures static high-contrast font edges relax across neighboring subpixels
            if self.time - self._last_jitter_time > 60.0:
                self._last_jitter_time = self.time
                step = int(self.time / 60.0)
                self.jitter_x = ((step * 7) % 5 - 2) * 0.75
                self.jitter_y = ((step * 11) % 5 - 2) * 0.75

            # Dynamic luminance breathing: gentle 0.82 to 0.98 alpha oscillation
            # Relieves continuous thermal strain on OLED blue/white phosphors
            self.luminance_factor = 0.90 + 0.08 * math.sin(self.time * 0.04)
        else:
            self.burn_x = 0.0
            self.burn_y = 0.0
            self.jitter_x = 0.0
            self.jitter_y = 0.0
            self.luminance_factor = 1.0

    def render(self, cr: cairo.Context, width: int, height: int, scale: float):
        """Render frame to Cairo graphics context."""
        raise NotImplementedError

    def on_resize(self, width: int, height: int):
        """Handle window or resolution change."""
        pass

    # Helper rendering utilities
    def clear_background(self, cr: cairo.Context, width: int, height: int, custom_bg=None):
        """Fill background with blurred wallpaper or theme background.

        Visual architecture: wallpaper > layer of blur (12px blur matching lock screen) > screensaver.
        Open applications underneath are fully occluded with opaque base.
        Unit tests and custom background callers remain precisely supported.
        """
        if width > 64 and height > 64 and custom_bg is None:
            try:
                from ..wallpaper import wallpaper_manager
                surf = wallpaper_manager.get_cairo_surface(width, height)
                if surf is not None:
                    cr.save()
                    cr.set_operator(cairo.OPERATOR_SOURCE)
                    bg = self.theme.background
                    cr.set_source_rgba(bg[0], bg[1], bg[2], 1.0)
                    cr.paint()
                    cr.set_operator(cairo.OPERATOR_OVER)
                    cr.set_source_surface(surf, 0, 0)
                    cr.paint()
                    cr.restore()
                    return
            except Exception:
                pass

        cr.save()
        # Replace the previous frame; OVER would accumulate alpha toward opaque
        # black and retain old animation pixels on a reused backing surface.
        cr.set_operator(cairo.OPERATOR_SOURCE)
        opacity = getattr(self.config, "background_opacity", 1.0)
        is_dark = getattr(self.theme, "is_dark", True)
        if getattr(self.config, "oled_mode", True) and custom_bg is None and is_dark:
            cr.set_source_rgba(0.0, 0.0, 0.0, opacity)
        else:
            bg = custom_bg or self.theme.background
            cr.set_source_rgba(*bg[:3], bg[3] * opacity)
        cr.paint()
        cr.restore()

    def oled_color(self, rgba: Tuple[float, float, float, float], alpha_mult: float = 1.0) -> Tuple[float, float, float, float]:
        """Apply luminance breathing factor to RGBA color for OLED phosphor relief in dark mode."""
        r, g, b, a = rgba
        is_dark = getattr(self.theme, "is_dark", True)
        factor = self.luminance_factor if is_dark else 1.0
        return (r, g, b, max(0.0, min(1.0, a * alpha_mult * factor)))

    def create_pango_layout(
        self,
        cr: cairo.Context,
        text: str,
        font_family: str,
        font_size_pt: float,
        weight: Pango.Weight = Pango.Weight.NORMAL,
        alignment: Pango.Alignment = Pango.Alignment.CENTER,
    ) -> Pango.Layout:
        """Create and configure a Pango layout (using cached FontDescription)."""
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(self._get_font_desc(font_family, font_size_pt, weight))
        layout.set_text(text, -1)
        layout.set_alignment(alignment)
        return layout

    def _configure_layout(
        self,
        cr: cairo.Context,
        text: str,
        font_family: str,
        font_size_pt: float,
        weight: Pango.Weight = Pango.Weight.NORMAL,
        max_width: Optional[float] = None,
    ) -> Pango.Layout:
        """Configure shared Pango layout with deterministic alignment and truncation."""
        if self._shared_layout is None:
            self._shared_layout = PangoCairo.create_layout(cr)
        else:
            PangoCairo.update_layout(cr, self._shared_layout)
        layout = self._shared_layout
        layout.set_font_description(self._get_font_desc(font_family, font_size_pt, weight))
        layout.set_text(text, -1)
        layout.set_alignment(Pango.Alignment.LEFT)
        layout.set_width(int(max_width * Pango.SCALE) if max_width else -1)
        layout.set_ellipsize(Pango.EllipsizeMode.END if max_width else Pango.EllipsizeMode.NONE)
        layout.set_single_paragraph_mode(True)
        return layout

    def measure_text(
        self,
        cr: cairo.Context,
        text: str,
        font_family: str,
        font_size_pt: float,
        weight: Pango.Weight = Pango.Weight.NORMAL,
        max_width: Optional[float] = None,
    ) -> Tuple[float, float]:
        """Return rendered pixel width and height for text under Pango."""
        layout = self._configure_layout(cr, text, font_family, font_size_pt, weight, max_width)
        w, h = layout.get_pixel_size()
        return float(w), float(h)

    def fit_font_size(
        self,
        cr: cairo.Context,
        text: str,
        font_family: str,
        start_pt: float,
        min_pt: float,
        max_width: float,
        weight: Pango.Weight = Pango.Weight.NORMAL,
    ) -> float:
        """Shrink font size from start_pt down to min_pt until text fits within max_width."""
        size = float(start_pt)
        while size > min_pt:
            w, _ = self.measure_text(cr, text, font_family, size, weight)
            if w <= max_width:
                return size
            size = max(float(min_pt), size - 1.0)
        return float(min_pt)

    def draw_text(
        self,
        cr: cairo.Context,
        text: str,
        x: float,
        y: float,
        font_family: str,
        font_size_pt: float,
        color_rgba: Tuple[float, float, float, float],
        align: str = "center",
        weight: Pango.Weight = Pango.Weight.NORMAL,
        glow: bool = False,
        max_width: Optional[float] = None,
        shadow: bool = True,
        backdrop: bool = False,
        backdrop_alpha: float = 0.74,
    ) -> Tuple[float, float]:
        """Render text with Pango using high-performance layout reuse and cached font metrics."""
        layout = self._configure_layout(cr, text, font_family, font_size_pt, weight, max_width)

        w, h = layout.get_pixel_size()

        render_x = x
        if align == "center":
            render_x = x - w * 0.5
        elif align == "right":
            render_x = x - w

        render_y = y - h * 0.5

        alpha = color_rgba[3]
        if backdrop and w > 0 and h > 0 and alpha > 0.02:
            pad_x = max(8.0, font_size_pt * 0.65)
            pad_y = max(3.5, font_size_pt * 0.30)
            bx = render_x - pad_x
            by = render_y - pad_y
            bw = w + pad_x * 2.0
            bh = h + pad_y * 2.0
            br = min(bh * 0.48, 10.0)
            self.draw_glass_box(cr, bx, by, bw, bh, br, alpha=backdrop_alpha * min(1.0, alpha / 0.75))

        if shadow and alpha > 0.02:
            is_dark = getattr(self.theme, "is_dark", True)
            bg_c = getattr(self.theme, "background", (0.04, 0.05, 0.06, 1.0))
            if is_dark:
                scrim_rgb = (min(bg_c[0], 0.06), min(bg_c[1], 0.06), min(bg_c[2], 0.08))
                scrim_a = min(0.80, alpha * 0.68)
                offsets = ((0.0, 1.1), (-0.7, 0.7), (0.7, 0.7))
            else:
                # Subtle single-pass scrim in light themes avoids fuzzy white halos on cards
                scrim_rgb = (max(bg_c[0], 0.94), max(bg_c[1], 0.94), max(bg_c[2], 0.96))
                scrim_a = min(0.28, alpha * 0.22)
                offsets = ((0.0, 0.8),)
            cr.set_source_rgba(scrim_rgb[0], scrim_rgb[1], scrim_rgb[2], scrim_a)
            for dx, dy in offsets:
                cr.move_to(render_x + dx, render_y + dy)
                PangoCairo.show_layout(cr, layout)

        if glow and getattr(self.theme, "is_dark", True):
            glow_rgba = with_alpha(color_rgba, color_rgba[3] * 0.28)
            cr.set_source_rgba(*glow_rgba)
            cr.move_to(render_x - 1.0, render_y - 1.0)
            PangoCairo.show_layout(cr, layout)
            cr.move_to(render_x + 1.0, render_y + 1.0)
            PangoCairo.show_layout(cr, layout)

        cr.set_source_rgba(*color_rgba)
        cr.move_to(render_x, render_y)
        PangoCairo.show_layout(cr, layout)

        return float(w), float(h)

    def draw_glass_box(
        self,
        cr: cairo.Context,
        x: float,
        y: float,
        w: float,
        h: float,
        r: float,
        alpha: float = 0.76,
        border_alpha: float = 0.28,
    ):
        """Render a high-contrast frosted glass container over the blurred wallpaper."""
        bg = getattr(self.theme, "surface", self.theme.background)
        self.draw_rounded_rect(cr, x, y, w, h, r)
        cr.set_source_rgba(bg[0], bg[1], bg[2], max(0.0, min(1.0, alpha)))
        cr.fill_preserve()
        if hasattr(self.theme, "card_border_color"):
            border_c = self.theme.card_border_color(1.0)
        else:
            border_c = getattr(self.theme, "accent", (0.6, 0.6, 0.6, 1.0))
        cr.set_source_rgba(border_c[0], border_c[1], border_c[2], max(0.0, min(1.0, border_alpha * alpha / 0.76 if alpha > 0 else 0.0)))
        cr.set_line_width(1.0)
        cr.stroke()

    def draw_rounded_rect(self, cr: cairo.Context, x: float, y: float, w: float, h: float, r: float):
        """Draw path for rounded rectangle."""
        r = max(0.0, min(r, w * 0.5, h * 0.5))
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
