"""Quantum Helix: continuous strands, depth-sorted bonds and floating dust."""
import math
from .studio import AmbientMode, TAU, halo


class QuantumHelixMode(AmbientMode):
    def render(self, cr, width, height, scale):
        self.clear_background(cr, width, height)
        self.starfield(cr, width, height, 0.6)
        cx, cy = self.anchor(width, height)
        radius = min(width, height) * 0.17
        length = height * 0.76
        t = self.time * 0.32
        colors = [self.theme.accent_rgb, self.theme.secondary_rgb]
        segments = []
        def point(u, strand):
            a = u * TAU * 1.65 + t + strand * math.pi
            z = math.sin(a)
            return (cx + math.cos(a) * radius, cy + (u - 0.5) * length, z)
        for strand in range(2):
            for i in range(140):
                u, v = i / 140, (i + 1) / 140
                p, q = point(u, strand), point(v, strand)
                segments.append(((p[2] + q[2]) * 0.5, 'strand', (p, q, strand, u)))
        for i in range(31):
            u = i / 30
            p, q = point(u, 0), point(u, 1)
            segments.append((0, 'bond', (p, q, i % 2, u)))
            for strand, p in enumerate((p, q)):
                segments.append((p[2], 'node', (p, p, strand, u)))
        for depth, kind, (p, q, strand, u) in sorted(segments, key=lambda item: item[0]):
            taper = min(1, min(u, 1 - u) * 12 + 0.25)
            alpha = (0.34 + 0.60 * (depth + 1) * 0.5) * self.fade * taper
            color = colors[strand]
            if kind == 'node':
                r = (2.4 + (depth + 1) * 1.3) * scale
                halo(cr, p[0], p[1], r * 4.2, color, alpha * 0.45)
                cr.new_path(); cr.arc(p[0], p[1], r, 0, TAU)
                cr.set_source_rgba(*color, alpha); cr.fill()
            else:
                if kind == 'strand':
                    cr.set_source_rgba(*color, alpha * 0.28)
                    cr.set_line_width(5.2 * scale)
                    cr.move_to(p[0], p[1]); cr.line_to(q[0], q[1]); cr.stroke()
                cr.set_source_rgba(*color, alpha * (0.75 if kind == 'bond' else 0.95))
                cr.set_line_width((1.35 if kind == 'bond' else 2.6) * scale)
                cr.move_to(p[0], p[1]); cr.line_to(q[0], q[1]); cr.stroke()
