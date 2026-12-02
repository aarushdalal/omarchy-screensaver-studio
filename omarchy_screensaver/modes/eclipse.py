"""Eclipse: a dark lunar disc inside a slowly breathing solar corona."""
import math
import cairo
from .studio import AmbientMode, TAU, halo, smooth_path


class EclipseMode(AmbientMode):
    def render(self, cr, width, height, scale):
        self.clear_background(cr, width, height)
        self.starfield(cr, width, height, 0.8)
        cx, cy = self.anchor(width, height)
        radius = min(width, height) * 0.205
        color, second = self.theme.accent_rgb, self.theme.secondary_rgb
        bright = self.theme.bright_foreground[:3]
        t, fade = self.time * 0.14, self.fade
        # Multi-layered volumetric solar corona
        halo(cr, cx, cy, radius * 3.1, color, 0.24 * fade)
        halo(cr, cx, cy, radius * 1.9, second, 0.34 * fade)
        halo(cr, cx, cy, radius * 1.32, bright, 0.28 * fade)
        for ring in range(13, -1, -1):
            points = []
            for i in range(96):
                a = TAU * i / 96
                flare = (0.5 + 0.5 * math.sin(a * 7 + t)) ** 2.6
                prominence = (0.5 + 0.5 * math.cos(a * 11 - t * 1.3)) ** 4
                ripple = math.sin(a * 3 - t) * 0.045 + math.sin(a * 13 + t * 1.4) * 0.012
                rr = radius * (1.03 + ring * 0.032 + ripple * ring / 13 + flare * 0.14 * ring / 13 + prominence * 0.09 * ring / 13)
                points.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
            smooth_path(cr, points, closed=True)
            c = second if ring % 3 == 0 else (bright if ring < 3 else color)
            cr.set_source_rgba(*c, (0.08 + 0.52 * (1 - ring / 14) ** 2.4) * fade)
            cr.set_line_width((1.2 + ring * 0.12) * scale)
            cr.stroke()
        cr.new_path()
        cr.arc(cx, cy, radius, 0, TAU)
        cr.set_source_rgba(*((0, 0, 0) if self.config.oled_mode and self.theme.is_dark else self.theme.background[:3]), 1)
        cr.fill()
        rim = cairo.LinearGradient(cx - radius, cy - radius, cx + radius, cy + radius)
        rim.add_color_stop_rgba(0, *bright, 0.92 * fade)
        rim.add_color_stop_rgba(0.35, *second, 0.72 * fade)
        rim.add_color_stop_rgba(0.70, *color, 0.45 * fade)
        rim.add_color_stop_rgba(1, *bright, 0.80 * fade)
        cr.arc(cx, cy, radius * 1.004, 0, TAU)
        cr.set_line_width(2.6 * scale)
        cr.set_source(rim)
        cr.stroke()
        # Diamond ring solar prominence beacon
        a = -0.7 + math.sin(t * 0.6) * 0.5
        dx, dy = cx + math.cos(a) * radius, cy + math.sin(a) * radius
        halo(cr, dx, dy, radius * 0.24, second, 0.72 * fade)
        halo(cr, dx, dy, radius * 0.09, bright, 0.92 * fade)
