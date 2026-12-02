"""Theme Engine for Omarchy Screensaver.

Extracts palette colors from the active Omarchy theme (~/.local/state/omarchy/current/theme/colors.toml),
supports custom theme TOML files, and provides live file watching for seamless runtime updates.
"""

import os
import time
import tomllib
import json
from typing import Callable, Dict, List, Optional, Tuple


def hex_to_rgba(hex_str: str, alpha: float = 1.0) -> Tuple[float, float, float, float]:
    """Convert hex string (#RGB, #RRGGBB, #RRGGBBAA) to RGBA tuple of floats (0.0 - 1.0)."""
    s = hex_str.strip().lstrip("#")
    if len(s) == 3:
        r = int(s[0] * 2, 16) / 255.0
        g = int(s[1] * 2, 16) / 255.0
        b = int(s[2] * 2, 16) / 255.0
        return (r, g, b, alpha)
    elif len(s) == 6:
        r = int(s[0:2], 16) / 255.0
        g = int(s[2:4], 16) / 255.0
        b = int(s[4:6], 16) / 255.0
        return (r, g, b, alpha)
    elif len(s) == 8:
        r = int(s[0:2], 16) / 255.0
        g = int(s[2:4], 16) / 255.0
        b = int(s[4:6], 16) / 255.0
        a = (int(s[6:8], 16) / 255.0) * alpha
        return (r, g, b, a)
    return (1.0, 1.0, 1.0, alpha)


def with_alpha(rgba: Tuple[float, float, float, float], alpha: float) -> Tuple[float, float, float, float]:
    """Return new RGBA tuple with altered alpha."""
    return (rgba[0], rgba[1], rgba[2], alpha)


def color_luminance(hex_str: str) -> float:
    """Calculate relative luminance of hex color (0.0 = dark, 1.0 = light)."""
    s = hex_str.strip().lstrip("#")
    if len(s) == 3:
        r = int(s[0] * 2, 16) / 255.0
        g = int(s[1] * 2, 16) / 255.0
        b = int(s[2] * 2, 16) / 255.0
    elif len(s) >= 6:
        r = int(s[0:2], 16) / 255.0
        g = int(s[2:4], 16) / 255.0
        b = int(s[4:6], 16) / 255.0
    else:
        return 0.5
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _srgb_channel_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(rgba: Tuple[float, float, float, float]) -> float:
    """Calculate WCAG 2.x relative luminance from an RGBA tuple."""
    r = _srgb_channel_to_linear(max(0.0, min(1.0, rgba[0])))
    g = _srgb_channel_to_linear(max(0.0, min(1.0, rgba[1])))
    b = _srgb_channel_to_linear(max(0.0, min(1.0, rgba[2])))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(c1: Tuple[float, float, float, float], c2: Tuple[float, float, float, float]) -> float:
    """Calculate WCAG contrast ratio (1.0 to 21.0) between two RGBA colors."""
    l1 = relative_luminance(c1)
    l2 = relative_luminance(c2)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def mix_rgba(
    a: Tuple[float, float, float, float],
    b: Tuple[float, float, float, float],
    t: float,
) -> Tuple[float, float, float, float]:
    """Linearly interpolate between two RGBA tuples."""
    t = max(0.0, min(1.0, t))
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
        a[3] + (b[3] - a[3]) * t,
    )


class ThemePalette:
    """Holds parsed color strings and RGBA floats for Cairo/GTK rendering."""

    def __init__(self, name: str, data: Dict[str, str]):
        self.name = name
        self.raw_data = data

        # Determine whether the active theme is Dark or Light
        raw_mode = str(data.get("mode", "")).strip().lower()
        if raw_mode == "light":
            self.mode = "light"
            self.is_dark = False
        elif raw_mode == "dark":
            self.mode = "dark"
            self.is_dark = True
        else:
            # Fallback to background luminance
            bg_cand = (
                data.get("background")
                or data.get("bg")
                or data.get("dark_background")
                or data.get("dark_bg")
                or "#0a080c"
            )
            self.is_dark = color_luminance(bg_cand) < 0.5
            self.mode = "dark" if self.is_dark else "light"

        # Base background and foreground colors (supporting both long and Aether short keys)
        if self.is_dark:
            self.hex_background = (
                data.get("darker_background")
                or data.get("darker_bg")
                or data.get("dark_background")
                or data.get("dark_bg")
                or data.get("background")
                or data.get("bg")
                or "#0a080c"
            )
            self.hex_surface = (
                data.get("dark_background")
                or data.get("dark_bg")
                or data.get("lighter_background")
                or data.get("lighter_bg")
                or data.get("surface")
                or data.get("background")
                or data.get("bg")
                or "#110e14"
            )
            self.hex_foreground = data.get("foreground") or data.get("fg") or "#e7e1e4"
            self.hex_bright_foreground = (
                data.get("bright_foreground")
                or data.get("bright_fg")
                or self.hex_foreground
                or "#ffffff"
            )
            self.hex_light_foreground = (
                data.get("light_foreground")
                or data.get("light_fg")
                or self.hex_foreground
                or "#d6d5bc"
            )
            self.hex_dark_foreground = (
                data.get("dark_foreground")
                or data.get("dark_fg")
                or data.get("muted")
                or "#81b8a8"
            )
            self.hex_muted = data.get("muted") or self.hex_dark_foreground or "#534856"
        else:
            self.hex_background = (
                data.get("background")
                or data.get("bg")
                or data.get("lighter_background")
                or data.get("lighter_bg")
                or "#eff1f5"
            )
            self.hex_surface = (
                data.get("lighter_background")
                or data.get("lighter_bg")
                or data.get("dark_background")
                or data.get("dark_bg")
                or data.get("surface")
                or "#e3e4e8"
            )
            self.hex_foreground = data.get("foreground") or data.get("fg") or "#4c4f69"
            self.hex_bright_foreground = (
                data.get("bright_foreground")
                or data.get("bright_fg")
                or self.hex_foreground
                or "#100f0f"
            )
            self.hex_light_foreground = (
                data.get("light_foreground")
                or data.get("light_fg")
                or self.hex_foreground
                or "#5c5f77"
            )
            self.hex_dark_foreground = (
                data.get("dark_foreground")
                or data.get("dark_fg")
                or "#878580"
            )
            self.hex_muted = data.get("muted") or "#acb0be"

        # Selection
        self.hex_selection = data.get("selection") or self.hex_surface

        # Signature Accent (vibrant rich dark accent for moody screensavers)
        self.hex_accent = data.get("accent") or data.get("primary") or "#9434b5"
        self.hex_primary = self.hex_accent

        # Secondary color: strictly derived from the active theme palette
        cand_sec = data.get("secondary")
        if cand_sec:
            self.hex_secondary = cand_sec
        elif self.is_dark:
            self.hex_secondary = (
                data.get("magenta")
                or data.get("red")
                or data.get("dark_foreground")
                or data.get("light_foreground")
                or self.hex_accent
            )
        else:
            self.hex_secondary = (
                data.get("magenta")
                or data.get("red")
                or data.get("light_foreground")
                or data.get("dark_foreground")
                or self.hex_accent
            )

        # Deeper dark accent tone for moody shadows, base gradients, and acoustic ribbons
        cand_dark_acc = data.get("dark_accent") or data.get("on_primary")
        if cand_dark_acc:
            self.hex_dark_accent = cand_dark_acc
        else:
            acc_rgba = hex_to_rgba(self.hex_accent)
            dark_r = int(acc_rgba[0] * 0.40 * 255)
            dark_g = int(acc_rgba[1] * 0.40 * 255)
            dark_b = int(acc_rgba[2] * 0.40 * 255)
            self.hex_dark_accent = f"#{dark_r:02x}{dark_g:02x}{dark_b:02x}"

        # Chromatic accents directly from data
        self.hex_red = data.get("red", "#ff554a")
        self.hex_green = data.get("green", "#549e6a")
        self.hex_yellow = data.get("yellow", "#e0adfb")
        self.hex_blue = data.get("blue", "#9778ca")
        self.hex_magenta = data.get("magenta", "#a866c5")
        self.hex_cyan = data.get("cyan", "#9778ca")
        self.hex_orange = data.get("orange", "#f6bce7")

        # RGBA tuples (0.0 - 1.0)
        self.background = hex_to_rgba(self.hex_background)
        self.surface = hex_to_rgba(self.hex_surface)
        self.foreground = hex_to_rgba(self.hex_foreground)
        self.bright_foreground = hex_to_rgba(self.hex_bright_foreground)
        self.light_foreground = hex_to_rgba(self.hex_light_foreground)
        self.dark_foreground = hex_to_rgba(self.hex_dark_foreground)
        self.muted = hex_to_rgba(self.hex_muted)
        self.selection = hex_to_rgba(self.hex_selection)
        self.accent = hex_to_rgba(self.hex_accent)
        self.primary = hex_to_rgba(self.hex_primary)
        self.secondary = hex_to_rgba(self.hex_secondary)
        self.dark_accent = hex_to_rgba(self.hex_dark_accent)
        self.danger = hex_to_rgba(self.hex_red)
        self.warning = hex_to_rgba(self.hex_yellow)
        self.success = hex_to_rgba(self.hex_green)
        self.info = hex_to_rgba(self.hex_cyan)
        self.cyan = hex_to_rgba(self.hex_cyan)
        self.magenta = hex_to_rgba(self.hex_magenta)
        self.blue = hex_to_rgba(self.hex_blue)
        self.green = hex_to_rgba(self.hex_green)
        self.yellow = hex_to_rgba(self.hex_yellow)
        self.red = hex_to_rgba(self.hex_red)

        # Derived transparent variants for glowing and overlays
        self.bg_glow = with_alpha(self.accent, 0.08)
        self.card_bg = with_alpha(self.surface, 0.76)
        self.card_border = with_alpha(self.accent, 0.28)
        self.accent_glow = with_alpha(self.accent, 0.35)
        self.particle_color = with_alpha(self.accent, 0.85)

    def ensure_contrast(
        self,
        color: Tuple[float, float, float, float],
        against: Optional[Tuple[float, float, float, float]] = None,
        min_ratio: float = 4.5,
        target: Optional[Tuple[float, float, float, float]] = None,
    ) -> Tuple[float, float, float, float]:
        """Lift or darken color toward target until WCAG contrast ratio meets min_ratio."""
        bg = against if against is not None else self.surface
        if contrast_ratio(color, bg) >= min_ratio:
            return color
        fallback = target if target is not None else (self.bright_foreground if self.is_dark else self.foreground)
        if contrast_ratio(fallback, bg) < min_ratio:
            fallback = (1.0, 1.0, 1.0, 1.0) if self.is_dark else (0.05, 0.05, 0.07, 1.0)
        lo, hi = 0.0, 1.0
        best = fallback
        for _ in range(10):
            mid = (lo + hi) * 0.5
            cand = mix_rgba(color, fallback, mid)
            if contrast_ratio(cand, bg) >= min_ratio:
                best = cand
                hi = mid
            else:
                lo = mid
        return (best[0], best[1], best[2], color[3])

    def backdrop_color(self, alpha: float = 0.76) -> Tuple[float, float, float, float]:
        """Frosted glass card/pill background derived from the active theme."""
        return with_alpha(self.surface, alpha)

    def text_primary_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """High-contrast dominant text (clock digits, primary gauge readouts)."""
        color = self.ensure_contrast(self.bright_foreground, self.surface, 7.0)
        return with_alpha(color, fade)

    def text_secondary_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Readable secondary text (power HUD, gauge sub-readings)."""
        base = self.foreground if self.is_dark else self.light_foreground
        color = self.ensure_contrast(base, self.surface, 5.2)
        return with_alpha(color, fade * 0.96)

    def text_muted_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Comfortable muted text with guaranteed legible contrast in both dark and light modes."""
        base = self.dark_foreground
        color = self.ensure_contrast(base, self.surface, 4.6, target=self.foreground)
        alpha_mult = 0.88 if self.is_dark else 0.90
        return with_alpha(color, fade * alpha_mult)

    def text_accent_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Theme accent text guaranteed legible on cards and frosted backdrops."""
        color = self.ensure_contrast(self.accent, self.surface, 4.5, target=self.bright_foreground)
        return with_alpha(color, fade)

    def text_secondary_accent_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Secondary theme accent text guaranteed legible on cards and frosted backdrops."""
        color = self.ensure_contrast(self.secondary, self.surface, 4.5, target=self.foreground)
        return with_alpha(color, fade)

    def graphic_color(
        self,
        color: Tuple[float, float, float, float],
        fade: float = 1.0,
        min_ratio: float = 3.0,
    ) -> Tuple[float, float, float, float]:
        """Ensure graphical strokes/bars/arcs meet contrast against card surface."""
        adapted = self.ensure_contrast(color, self.surface, min_ratio, target=self.foreground)
        return with_alpha(adapted, fade * color[3])

    def graphic_accent_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Theme accent adapted for gauges, bars, and plot lines."""
        return self.graphic_color(self.accent, fade, min_ratio=3.0)

    def graphic_secondary_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Secondary theme accent adapted for gauges, bars, and plot lines."""
        return self.graphic_color(self.secondary, fade, min_ratio=3.0)

    def card_border_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Theme-adapted border color visible on both dark and light glass surfaces."""
        adapted = self.ensure_contrast(self.accent, self.surface, 2.2, target=self.foreground)
        return with_alpha(adapted, fade)

    def track_arc_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Subtle background gauge track arc."""
        if self.is_dark:
            return with_alpha(self.bright_foreground, 0.12 * fade)
        else:
            return with_alpha(self.foreground, 0.14 * fade)

    def track_tick_inactive_color(self, fade: float = 1.0) -> Tuple[float, float, float, float]:
        """Inactive speedometer tick mark."""
        if self.is_dark:
            return with_alpha(self.bright_foreground, 0.16 * fade)
        else:
            return with_alpha(self.foreground, 0.20 * fade)

    @property
    def accent_rgb(self) -> Tuple[float, float, float]:
        return self.accent[:3]

    @property
    def primary_rgb(self) -> Tuple[float, float, float]:
        return self.primary[:3]

    @property
    def secondary_rgb(self) -> Tuple[float, float, float]:
        return self.secondary[:3]

    @property
    def muted_rgb(self) -> Tuple[float, float, float]:
        return self.muted[:3]

    @property
    def foreground_rgb(self) -> Tuple[float, float, float]:
        return self.foreground[:3]

    @property
    def background_rgb(self) -> Tuple[float, float, float]:
        return self.background[:3]


class ThemeManager:
    """Manages active theme, detection, custom theme loading, and live updates."""

    OMARCHY_THEME_DIR = os.path.expanduser("~/.local/state/omarchy/current/theme")
    OMARCHY_THEME_NAME_FILE = os.path.expanduser("~/.local/state/omarchy/current/theme.name")
    OMARCHY_COLORS_FILE = os.path.expanduser("~/.local/state/omarchy/current/theme/colors.toml")
    CAELESTIA_SCHEME_FILE = os.path.expanduser("~/.local/state/caelestia/scheme.json")

    def __init__(self, theme_setting: str = "auto", custom_themes_dir: str = ""):
        self.theme_setting = theme_setting
        self.custom_themes_dir = custom_themes_dir or os.path.expanduser("~/.config/omarchy-screensaver/themes")
        self._palette: Optional[ThemePalette] = None
        self._last_mtime: float = 0.0
        self._watch_path: str = ""
        self._last_theme_name: str = ""
        self._last_colors_target: str = ""
        self._listeners: List[Callable[[ThemePalette], None]] = []

        self.reload()

    @property
    def palette(self) -> ThemePalette:
        if self._palette is None:
            self.reload()
        return self._palette

    def add_listener(self, callback: Callable[[ThemePalette], None]):
        """Register a callback when theme changes."""
        self._listeners.append(callback)

    def reload(self) -> ThemePalette:
        """Load or reload theme palette."""
        theme_name = "omarchy"
        raw_colors = {}

        if self.theme_setting == "auto":
            # Check if Caelestia shell is actively running in the session
            is_caelestia_running = False
            try:
                import subprocess
                res = subprocess.run(["pgrep", "-f", "qs -c caelestia"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if res.returncode == 0:
                    is_caelestia_running = True
            except Exception:
                pass

            # If Caelestia is actively running, load Caelestia's generated scheme
            if is_caelestia_running and os.path.exists(self.CAELESTIA_SCHEME_FILE):
                try:
                    with open(self.CAELESTIA_SCHEME_FILE, "r", encoding="utf-8") as f:
                        scheme = json.load(f)
                    colours = scheme.get('colours', scheme.get('colors', {}))
                    if not isinstance(colours, dict) or not colours:
                        raise ValueError('Desktop scheme contains no colours')
                    colours = {key: str(value).lstrip('#') for key, value in colours.items()}
                    scheme_mode = str(scheme.get("mode", "dark")).strip().lower()
                    is_caelestia_dark = scheme_mode != "light"

                    if is_caelestia_dark:
                        accent_dark = (
                            colours.get("accent")
                            or colours.get("primary")
                            or "9434b5"
                        )
                        secondary_dark = (
                            colours.get("secondary")
                            or colours.get("tertiary")
                            or "6430ba"
                        )
                        if secondary_dark.lower() == accent_dark.lower() and colours.get("tertiary"):
                            secondary_dark = colours["tertiary"]
                        dark_accent = (
                            colours.get("dark_accent")
                            or colours.get("primaryContainer")
                            or "431652"
                        )
                        raw_colors = {
                            "mode": "dark",
                            "background": f"#{colours.get('surfaceContainerLowest', colours.get('background', '100d10'))}",
                            "darker_background": f"#{colours.get('surfaceContainerLowest', '0e0c0e')}",
                            "dark_background": f"#{colours.get('surfaceContainer', '1d1b1d')}",
                            "foreground": f"#{colours.get('onSurfaceVariant', colours.get('onBackground', 'cec3cc'))}",
                            "bright_foreground": f"#{colours.get('onSurface', 'e7e1e4')}",
                            "dark_foreground": f"#{colours.get('outline', '978e96')}",
                            "light_foreground": f"#{colours.get('onSurfaceVariant', 'cec3cc')}",
                            "muted": f"#{colours.get('secondaryContainer', '534856')}",
                            "selection": f"#{colours.get('surfaceContainerHigh', '2c292c')}",
                            "accent": f"#{accent_dark}",
                            "primary": f"#{accent_dark}",
                            "secondary": f"#{secondary_dark}",
                            "dark_accent": f"#{dark_accent}",
                            "blue": f"#{secondary_dark}",
                            "cyan": f"#{colours.get('tertiary', secondary_dark)}",
                            "magenta": f"#{accent_dark}",
                            "red": f"#{colours.get('errorContainer', '93000a')}",
                            "green": f"#{colours.get('tertiaryContainer', 'be8792')}",
                            "yellow": f"#{colours.get('primaryContainer', 'a88cb1')}",
                            "orange": f"#{colours.get('secondaryContainer', '534856')}",
                        }
                    else:
                        accent_light = colours.get("accent") or colours.get("primary") or "1e66f5"
                        secondary_light = colours.get("secondary") or colours.get("tertiary") or "6430ba"
                        raw_colors = {
                            "mode": "light",
                            "background": f"#{colours.get('background', colours.get('surfaceContainerLowest', 'eff1f5'))}",
                            "lighter_background": f"#{colours.get('surface', 'f5f5f9')}",
                            "dark_background": f"#{colours.get('surfaceContainer', 'e3e4e8')}",
                            "foreground": f"#{colours.get('onSurface', '4c4f69')}",
                            "bright_foreground": f"#{colours.get('onSurface', '1d1b20')}",
                            "dark_foreground": f"#{colours.get('outline', '79747e')}",
                            "light_foreground": f"#{colours.get('onSurfaceVariant', '49454f')}",
                            "muted": f"#{colours.get('outlineVariant', 'acb0be')}",
                            "selection": f"#{colours.get('surfaceContainerHigh', 'ccd0da')}",
                            "accent": f"#{accent_light}",
                            "primary": f"#{accent_light}",
                            "secondary": f"#{secondary_light}",
                            "dark_accent": f"#{colours.get('primaryContainer', 'dce0e8')}",
                            "blue": f"#{secondary_light}",
                            "cyan": f"#{colours.get('tertiary', '179299')}",
                            "magenta": f"#{colours.get('tertiary', 'ea76cb')}",
                            "red": f"#{colours.get('error', 'd20f39')}",
                            "green": f"#{colours.get('tertiary', '40a02b')}",
                            "yellow": f"#{colours.get('secondary', 'df8e1d')}",
                            "orange": f"#{colours.get('secondary', 'd84e2b')}",
                        }
                    theme_name = f"caelestia-{scheme.get('name', 'dynamic')}"
                    self._watch_path = self.CAELESTIA_SCHEME_FILE
                    self._last_mtime = os.path.getmtime(self.CAELESTIA_SCHEME_FILE)
                    self._last_colors_target = os.path.realpath(self.CAELESTIA_SCHEME_FILE)
                except Exception:
                    raw_colors = {}

            # Primary: Use Omarchy's authoritative active theme colors.toml
            if not raw_colors and os.path.exists(self.OMARCHY_COLORS_FILE):
                self._watch_path = self.OMARCHY_COLORS_FILE
                try:
                    self._last_mtime = os.path.getmtime(self.OMARCHY_COLORS_FILE)
                    self._last_colors_target = os.path.realpath(self.OMARCHY_COLORS_FILE)
                    with open(self.OMARCHY_COLORS_FILE, "rb") as f:
                        raw_colors = tomllib.load(f)
                    if os.path.exists(self.OMARCHY_THEME_NAME_FILE):
                        with open(self.OMARCHY_THEME_NAME_FILE, "r", encoding="utf-8") as f:
                            theme_name = f.read().strip()
                    else:
                        theme_target = os.path.realpath(self.OMARCHY_THEME_DIR)
                        theme_name = os.path.basename(theme_target)
                except Exception:
                    pass

            self._last_theme_name = theme_name
        else:
            # Support custom theme file, installed Omarchy system theme, or direct path
            theme_file = os.path.join(self.custom_themes_dir, f"{self.theme_setting}.toml")
            omarchy_theme_file = os.path.expanduser(f"~/.local/share/omarchy/themes/{self.theme_setting}/colors.toml")

            target_file = None
            if os.path.isfile(self.theme_setting):
                target_file = self.theme_setting
            elif os.path.isfile(theme_file):
                target_file = theme_file
            elif os.path.isfile(omarchy_theme_file):
                target_file = omarchy_theme_file

            if target_file:
                self._watch_path = target_file
                try:
                    self._last_mtime = os.path.getmtime(target_file)
                    with open(target_file, "rb") as f:
                        data = tomllib.load(f)
                        raw_colors = data.get("colors", data)
                        theme_name = data.get("name", self.theme_setting)
                except Exception:
                    pass

        self._palette = ThemePalette(theme_name, raw_colors)
        return self._palette

    def check_for_updates(self) -> bool:
        """Check if theme file has changed on disk. If so, reload and trigger listeners."""
        if not self._watch_path or not os.path.exists(self._watch_path):
            return False

        try:
            mtime = os.path.getmtime(self._watch_path)
            current_name = self._last_theme_name
            if self.theme_setting == "auto":
                if self._watch_path == self.OMARCHY_COLORS_FILE:
                    if os.path.exists(self.OMARCHY_THEME_NAME_FILE):
                        with open(self.OMARCHY_THEME_NAME_FILE, "r", encoding="utf-8") as f:
                            current_name = f.read().strip()
                    else:
                        current_name = os.path.basename(os.path.realpath(self.OMARCHY_THEME_DIR))
                elif self._watch_path == self.CAELESTIA_SCHEME_FILE:
                    with open(self.CAELESTIA_SCHEME_FILE, "r", encoding="utf-8") as f:
                        current_name = f"caelestia-{json.load(f).get('name', 'dynamic')}"
            colors_target = os.path.realpath(self._watch_path)
            if (
                mtime != self._last_mtime
                or current_name != self._last_theme_name
                or colors_target != self._last_colors_target
            ):
                self._last_mtime = mtime
                self.reload()
                for cb in self._listeners:
                    try:
                        cb(self._palette)
                    except Exception:
                        pass
                return True
        except Exception:
            pass
        return False

