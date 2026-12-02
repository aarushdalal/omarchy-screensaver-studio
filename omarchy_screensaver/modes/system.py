"""System Cockpit: animated instruments, headroom, activity and measured pressure."""
import math
import os
import time
from contextlib import contextmanager
from gi.repository import Pango
import cairo
from .base import BaseMode
from .studio import smooth_path
from ..theme import with_alpha


class SystemDashboardMode(BaseMode):
    """Seven instruments with a stable hierarchy and theme-derived colours."""
    target_fps = 30
    CANVAS = (1600, 1000)
    # Each subsystem gets its own sweep; secondary instruments follow the core.
    STARTUP_OFFSETS = {'cpu': 0.0, 'gpu': .28, 'mem': .56,
                       'temp': 1.35, 'disk': 1.65, 'load': 1.95, 'battery': 2.25}
    SWEEP_DURATION = 3.15

    def __init__(self, theme, config, monitor_index=0):
        super().__init__(theme, config, monitor_index)
        try:
            self.startup_delay = max(0, min(5, float(os.environ.get('OMARCHY_SCREENSAVER_STARTUP_DELAY', '0'))))
        except ValueError:
            self.startup_delay = 0
        self.metrics = None
        self.fade_in = 0.0
        self.values = {key: 0.0 for key in ('cpu', 'gpu', 'mem', 'temp', 'disk', 'load', 'battery')}
        self.peaks = {key: [0.0, 0.0] for key in ('cpu', 'gpu', 'mem')}
        self.cores = []
        self._cached_sec = -1
        self._clock = self._date = ''

    def update(self, dt, metrics, media_info):
        super().update(dt, metrics, media_info)
        self.metrics = metrics
        self.fade_in = min(1.0, self.fade_in + max(0, dt) * 1.2)
        if metrics is None:
            return
        targets = {'cpu': metrics.cpu_percent, 'gpu': metrics.gpu_percent,
                   'mem': metrics.mem_percent, 'temp': metrics.cpu_temp_c,
                   'disk': metrics.disk_percent, 'load': metrics.load_1m_percent,
                   'battery': metrics.battery_percent}
        blend = 1 - math.exp(-max(0, dt) * 5.0)
        for key, value in targets.items():
            value = float(value)
            value = max(0, value) if math.isfinite(value) else 0
            self.values[key] += (value - self.values[key]) * blend
        for key, peak in self.peaks.items():
            value = min(100, self.values[key])
            if value >= peak[0]:
                peak[:] = value, 3.0
            else:
                peak[1] = max(0, peak[1] - dt)
                if not peak[1]:
                    peak[0] = max(value, peak[0] - max(0, dt) * 8)
        core_values = getattr(metrics, 'cpu_per_core', [])
        if len(self.cores) != len(core_values):
            self.cores = list(core_values)
        else:
            for i, value in enumerate(core_values):
                self.cores[i] += (value - self.cores[i]) * blend

    @property
    def startup_complete(self):
        return self.time >= self.startup_delay + max(self.STARTUP_OFFSETS.values()) + self.SWEEP_DURATION

    def instrument_phase(self, key):
        elapsed = self.time - self.startup_delay - self.STARTUP_OFFSETS[key]
        return 'WAITING' if elapsed < 0 else 'CHECK' if elapsed < self.SWEEP_DURATION else 'LIVE'

    def startup_caption(self):
        elapsed = self.time - self.startup_delay
        if self.startup_complete:
            return 'LIVE TELEMETRY  /  MEASURED UTILIZATION'
        if elapsed < .28:
            return 'SYSTEM STARTUP  /  PROCESSOR INITIALIZING'
        if elapsed < .56:
            return 'SYSTEM STARTUP  /  GRAPHICS INITIALIZING'
        if elapsed < 1.35:
            return 'SYSTEM STARTUP  /  MEMORY INITIALIZING'
        if elapsed < 2.55:
            return 'SYSTEM STARTUP  /  CAPACITY & THERMAL CHECK'
        if elapsed < 3.35:
            return 'SYSTEM STARTUP  /  ACTIVITY STREAMS ONLINE'
        return 'SYSTEM STARTUP  /  TELEMETRY SYNCHRONIZING'

    @contextmanager
    def _component(self, cr, delay):
        """Quietly lift each subsystem into view, then render without a group."""
        elapsed = max(0, self.time - self.startup_delay - delay)
        amount = min(1, elapsed / .45)
        amount = amount * amount * (3 - 2 * amount)
        cr.save()
        cr.translate(0, (1 - amount) * 8)
        grouped = amount < 1
        if grouped:
            cr.push_group()
        try:
            yield
        finally:
            if grouped:
                cr.pop_group_to_source()
                cr.paint_with_alpha(.20 + .80 * amount)
            cr.restore()

    def instrument_value(self, actual, key='cpu'):
        """A clearly labelled startup sweep, then a smooth handover to real data."""
        t = max(0, self.time - self.startup_delay - self.STARTUP_OFFSETS[key])
        ease = lambda x: x * x * (3 - 2 * x)
        if t < .9:
            return 100 * ease(t / .9)
        if t < 1.15:
            return 100.0
        if t < 2.05:
            return 100 * (1 - ease((t - 1.15) / .9))
        if t < 2.35:
            return 0.0
        if t < 3.15:
            return actual * ease((t - 2.35) / .8)
        return actual

    @staticmethod
    def _bytes(value):
        if value is None:
            return 'Unavailable'
        for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB'):
            if value < 1024 or unit == 'PiB':
                return f'{value:.2f} {unit}'
            value /= 1024

    def _text(self, cr, text, x, y, size=12, role='body', align='left', width=None, backdrop=False):
        alpha = self.fade_in * self.luminance_factor
        if role == 'body':
            color = self.theme.text_primary_color(alpha)
        elif role == 'muted':
            color = self.theme.text_muted_color(alpha)
        elif role == 'accent':
            color = self.theme.text_accent_color(alpha)
        elif role == 'secondary':
            color = self.theme.text_secondary_accent_color(alpha)
        else:
            color = self.theme.text_secondary_color(alpha)
        return self.draw_text(cr, text, x, y, self.FONT_MONO, size,
                              color, align=align,
                              weight=Pango.Weight.BOLD if role == 'accent' else Pango.Weight.NORMAL,
                              max_width=width, shadow=True, backdrop=backdrop)

    def _card(self, cr, x, y, w, h):
        self.draw_glass_box(cr, x, y, w, h, 16, alpha=0.76 * self.fade_in, border_alpha=0.28)

    def _section(self, cr, number, title, y, hint=''):
        # Size the section pill symmetrically around both the bold number and title text
        nw, nh = self.measure_text(cr, number, self.FONT_MONO, 11.5, Pango.Weight.BOLD)
        tw, th = self.measure_text(cr, title, self.FONT_MONO, 11.5, Pango.Weight.NORMAL)
        pad_x, pad_y, gap = 12.0, 4.5, 12.0
        pill_x = 56.0
        num_x = pill_x + pad_x
        title_x = num_x + nw + gap
        pill_w = pad_x * 2.0 + nw + gap + tw
        pill_h = max(24.0, max(nh, th) + pad_y * 2.0)
        self.draw_glass_box(cr, pill_x, y - pill_h * 0.5, pill_w, pill_h, 9, alpha=0.74 * self.fade_in, border_alpha=0.22)
        self._text(cr, number, num_x, y, 11.5, 'accent')
        self._text(cr, title, title_x, y, 11.5, 'muted')
        if hint:
            hint_max_w = max(140.0, 1536.0 - (pill_x + pill_w + 36.0))
            self._text(cr, hint, 1536, y, 10, 'muted', 'right', width=hint_max_w, backdrop=True)

    def _ring(self, cr, cx, cy, radius, value, color, peak=None, lively=True):
        start, span = math.pi * 0.75, math.pi * 1.5
        end = start + span * min(100, max(0, value)) / 100
        fade = self.fade_in * self.luminance_factor
        ring_color = self.theme.graphic_color(color, 1.0)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.new_path(); cr.arc(cx, cy, radius, start, start + span)
        cr.set_source_rgba(*self.theme.track_arc_color(fade))
        cr.set_line_width(5); cr.stroke()
        for tick in range(21):
            angle = start + span * tick / 20
            inner = radius - (9 if tick % 5 == 0 else 5)
            cr.move_to(cx + math.cos(angle) * inner, cy + math.sin(angle) * inner)
            cr.line_to(cx + math.cos(angle) * (radius - 2), cy + math.sin(angle) * (radius - 2))
        cr.set_source_rgba(*self.theme.track_tick_inactive_color(fade))
        cr.set_line_width(1); cr.stroke()
        if value > 0.1:
            cr.new_path(); cr.arc(cx, cy, radius, start, end)
            cr.set_source_rgba(*with_alpha(ring_color, 0.14 * fade)); cr.set_line_width(12); cr.stroke()
            cr.new_path(); cr.arc(cx, cy, radius, start, end)
            cr.set_source_rgba(*with_alpha(ring_color, 0.90 * fade)); cr.set_line_width(4.3); cr.stroke()
            # A short needle rides the true value; it never sweeps over the numerals.
            cr.move_to(cx + math.cos(end) * (radius - 13), cy + math.sin(end) * (radius - 13))
            cr.line_to(cx + math.cos(end) * (radius + 5), cy + math.sin(end) * (radius + 5))
            cr.set_source_rgba(*self.theme.text_primary_color(fade))
            cr.set_line_width(2); cr.stroke()
        if peak is not None:
            angle = start + span * min(100, peak) / 100
            cr.move_to(cx + math.cos(angle) * (radius + 10), cy + math.sin(angle) * (radius + 10))
            cr.line_to(cx + math.cos(angle) * (radius + 17), cy + math.sin(angle) * (radius + 17))
            cr.set_source_rgba(*with_alpha(ring_color, 0.55 * fade)); cr.set_line_width(2); cr.stroke()
        if lively:
            # Quiet rotating rim glint, visually distinct from the measurement needle.
            angle = self.time * 0.22 + self.monitor_index
            cr.new_path(); cr.arc(cx, cy, radius * 0.78, angle, angle + 0.3)
            cr.set_source_rgba(*with_alpha(ring_color, 0.20 * fade)); cr.set_line_width(1); cr.stroke()

    def _bar(self, cr, x, y, w, value, color):
        bar_color = self.theme.graphic_color(color, 1.0)
        cr.set_line_width(4); cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(x, y); cr.line_to(x + w, y)
        cr.set_source_rgba(*self.theme.track_arc_color(self.fade_in)); cr.stroke()
        amount = min(1, max(0, value / 100))
        if amount:
            cr.move_to(x, y); cr.line_to(x + w * amount, y)
            cr.set_source_rgba(*with_alpha(bar_color, 0.78 * self.fade_in)); cr.stroke()

    @staticmethod
    def _rate(value):
        value = max(0, value)
        for unit in ('B/s', 'KB/s', 'MB/s', 'GB/s'):
            if value < 1024 or unit == 'GB/s':
                return f'{value:.1f} {unit}'
            value /= 1024

    def _plot(self, cr, x, y, w, h, series, maximum):
        cr.save(); cr.rectangle(x - 2, y - 6, w + 4, h + 12); cr.clip()
        for fraction in (0, .5, 1):
            cr.move_to(x, y + fraction * h); cr.line_to(x + w, y + fraction * h)
        cr.set_source_rgba(*self.theme.track_arc_color(self.fade_in))
        cr.set_line_width(.8); cr.stroke()
        for index, (data, color) in enumerate(series):
            series_color = self.theme.graphic_color(color, 1.0)
            data = list(data)[-120:] or [0, 0]
            if len(data) == 1:
                data = data * 2
            points = [(x + i * w / (len(data) - 1), y + h * (1 - min(1, max(0, v / max(1, maximum)))))
                      for i, v in enumerate(data)]
            smooth_path(cr, points)
            cr.set_source_rgba(*with_alpha(series_color, .82 * self.fade_in))
            cr.set_line_width(1.8 if index == 0 else 1.3)
            cr.set_dash([] if index == 0 else [5, 4]); cr.stroke(); cr.set_dash([])
            px, py = points[-1]
            cr.new_path(); cr.arc(px, py, 3.5 + math.sin(self.time * 1.5) * .5, 0, math.tau)
            cr.set_source_rgba(*with_alpha(series_color, .55 * self.fade_in)); cr.fill()
        scan = x + (self.time * .045 % 1) * w
        cr.move_to(scan, y); cr.line_to(scan, y + h)
        cr.set_source_rgba(*self.theme.track_arc_color(self.fade_in * 0.8))
        cr.set_line_width(1); cr.stroke()
        cr.restore()

    def _detail_card(self, cr, x, title, rows):
        card_w, card_h = 464.0, 218.0
        pad_x = 18.0
        self._card(cr, x, 746, card_w, card_h)
        self._text(cr, title, x + pad_x, 768, 11.5, 'accent', width=card_w - pad_x * 2.0)
        if not rows:
            return
        max_label_w = max(self.measure_text(cr, label, self.FONT_MONO, 10)[0] for label, _ in rows)
        label_w = min(144.0, max(78.0, max_label_w + 4.0))
        val_x = x + pad_x + label_w + 14.0
        val_w = max(140.0, (x + card_w - pad_x) - val_x)
        row_step = min(17.0, (746.0 + card_h - 14.0 - 792.0) / max(1, len(rows) - 1)) if len(rows) > 10 else 17.0
        for i, (label, value) in enumerate(rows):
            ry = 792.0 + i * row_step
            self._text(cr, label, x + pad_x, ry, 10, 'muted', width=label_w)
            self._text(cr, value, val_x, ry, 10, width=val_w)

    def render(self, cr, width, height, scale):
        self.clear_background(cr, width, height)
        s = min(width / 1600, height / 1000)
        if s <= 0:
            return
        cr.save()
        cr.translate((width - 1600 * s) / 2 + (self.burn_x + self.jitter_x) * .12 * s,
                     (height - 1000 * s) / 2 + (self.burn_y + self.jitter_y) * .12 * s)
        cr.scale(s, s)
        sec = int(time.time())
        if sec != self._cached_sec:
            self._cached_sec = sec
            self._clock = time.strftime('%H:%M:%S' if self.config.clock_format_24h else '%I:%M:%S %p')
            self._date = time.strftime('%A · %d %B %Y').upper()
        self._card(cr, 64, 24, 1472, 86)
        clock_w, _ = self.measure_text(cr, self._clock, self.FONT_MONO, 26)
        date_w, _ = self.measure_text(cr, self._date, self.FONT_MONO, 10)
        header_left_w = max(240.0, 1516.0 - max(clock_w, date_w) - 84.0 - 28.0)
        self._text(cr, 'SYSTEM COCKPIT', 84, 53, 24, 'accent', width=header_left_w)
        self._text(cr, self.startup_caption(), 84, 90, 10, 'muted', width=header_left_w)
        self._text(cr, self._clock, 1516, 49, 26, align='right', width=560)
        self._text(cr, self._date, 1516, 87, 10, 'muted', 'right', width=560)
        m = self.metrics
        if m is None:
            self._text(cr, 'Waiting for the first system sample…', 800, 480, 14, 'muted', 'center')
            cr.restore(); return
        accent = self.theme.graphic_accent_color(1.0)
        secondary = self.theme.graphic_secondary_color(1.0)
        self._section(cr, '01', 'CORE LOAD', 137, 'NEEDLE = CURRENT  ·  OUTER MARK = RECENT PEAK')
        for i, (key, label, sub) in enumerate([
            ('cpu', 'CPU', f'{m.cpu_freq_avg_ghz:.2f} GHz · {m.cpu_temp_c:.0f}°C' if getattr(m, 'cpu_temp_valid', False) else f'{m.cpu_freq_avg_ghz:.2f} GHz'),
            ('gpu', 'GPU', f'{m.gpu_clock_mhz:.0f} MHz · {m.gpu_temp_c:.0f}°C' if m.has_gpu else 'No supported GPU sensor'),
            ('mem', 'MEMORY', f'{m.mem_used_gib:.1f} / {m.mem_total_gib:.1f} GB'),
        ]):
            x = 64 + i * 504
            with self._component(cr, self.STARTUP_OFFSETS[key]):
                self._card(cr, x, 158, 464, 245)
                if not self.startup_complete:
                    self._text(cr, self.instrument_phase(key), x + 442, 179, 8, 'muted', 'right', width=100)
                color = secondary if key == 'gpu' else accent
                value = self.instrument_value(self.values[key], key)
                available = key != 'gpu' or m.has_gpu
                self._ring(cr, x + 232, 252, 74, value if available or self.instrument_phase(key) != 'LIVE' else 0, color, self.instrument_value(self.peaks[key][0], key))
                self._text(cr, label, x + 232, 222, 12, 'muted', 'center', width=92)
                val_str = ('—' if self.instrument_phase(key) == 'WAITING' else f'{value:.1f}%') if available else 'N/A'
                val_pt = self.fit_font_size(cr, val_str, self.FONT_MONO, 28.0, 18.0, 96.0)
                self._text(cr, val_str, x + 232, 257, val_pt, align='center', width=104)
                self._text(cr, sub, x + 232, 325, 11, 'secondary', 'center', width=416)
                if key == 'cpu':
                    self._text(cr, f'CORE ACTIVITY  ·  {m.cpu_cores} THREADS', x + 22, 353, 10, 'muted', width=420)
                    # Group very large workstations so bars stay inside the instrument.
                    stride = max(1, math.ceil(len(self.cores) / 32))
                    bars = [sum(self.cores[j:j + stride]) / len(self.cores[j:j + stride])
                            for j in range(0, len(self.cores), stride)]
                    count = len(bars)
                    if count:
                        gap, total = 3, 420
                        bar_w = max(.5, (total - gap * (count - 1)) / count)
                        for c, load in enumerate(bars):
                            bx = x + 22 + c * (bar_w + gap)
                            h = max(2, min(100, self.instrument_value(load, 'cpu')) * .22)
                            cr.rectangle(bx, 383 - h, bar_w, h)
                            cr.set_source_rgba(*with_alpha(accent, (.28 + min(100, load) * .006) * self.fade_in)); cr.fill()
                elif key == 'gpu':
                    self._text(cr, f'VRAM  {m.gpu_vram_used_mib:.0f} / {m.gpu_vram_total_mib:.0f} MB', x + 22, 353, 10, 'muted', width=420)
                    self._bar(cr, x + 22, 380, 420, self.instrument_value(m.gpu_vram_percent, 'gpu'), secondary)
                else:
                    self._text(cr, f'FREE {m.mem_avail_gib:.1f} GB  ·  SWAP {m.swap_used_gib:.1f} / {m.swap_total_gib:.1f} GB', x + 22, 353, 10, 'muted', width=420)
                    self._bar(cr, x + 22, 380, 420, self.instrument_value(m.swap_percent, 'mem'), accent)
        self._section(cr, '02', 'CAPACITY & THERMALS', 430)
        temperature_ok = getattr(m, 'cpu_temp_valid', False)
        support = [
            ('CPU TEMPERATURE', f'{self.instrument_value(self.values["temp"], "temp"):.0f}°C' if temperature_ok else 'N/A', '0–100°C display scale' if temperature_ok else 'Sensor unavailable', self.values['temp'] if temperature_ok else 0),
            ('ROOT STORAGE', f'{self.instrument_value(self.values["disk"], "disk"):.0f}%', f'{m.disk_free_gib:.1f} GB available', self.values['disk']),
            ('LOAD / CAPACITY', f'{self.instrument_value(self.values["load"], "load"):.0f}%', f'1m load / {m.cpu_cores} threads', self.values['load']),
            ('BATTERY' if m.has_battery else 'POWER SOURCE', f'{self.instrument_value(self.values["battery"], "battery"):.0f}%' if m.has_battery else 'AC', m.battery_status if m.has_battery else 'No battery installed', self.values['battery'] if m.has_battery else 0),
        ]
        for i, (label, value, detail, percent) in enumerate(support):
            key = ('temp', 'disk', 'load', 'battery')[i]
            if self.instrument_phase(key) == 'WAITING':
                value = '—'
            x = 64 + i * 378
            with self._component(cr, self.STARTUP_OFFSETS[key]):
                self._card(cr, x, 451, 338, 108)
                self._ring(cr, x + 61, 505, 30, self.instrument_value(percent, key), accent, lively=False)
                avail_w = 211.0
                label_w = avail_w
                if not self.startup_complete:
                    phase_str = self.instrument_phase(key)
                    phase_w, _ = self.measure_text(cr, phase_str, self.FONT_MONO, 7)
                    label_w = max(80.0, avail_w - phase_w - 12.0)
                    self._text(cr, phase_str, x + 320, 459, 7, 'muted', 'right', width=80)
                self._text(cr, label, x + 113, 474, 10, 'muted', width=label_w)
                val_pt = self.fit_font_size(cr, value, self.FONT_MONO, 24.0, 14.0, avail_w)
                self._text(cr, value, x + 113, 504, val_pt, width=avail_w)
                self._text(cr, detail, x + 113, 541, 9.5, 'muted', width=avail_w)
        with self._component(cr, 2.55):
            self._section(cr, '03', 'ACTIVITY', 588, 'SOLID = CPU / RECEIVE  ·  DASHED = GPU / SEND')
            cpu_stats = f'CPU {self.values["cpu"]:.0f}%   GPU {self.values["gpu"]:.0f}%'
            net_stats = f'↓ {self._rate(m.net_rx_rate)}   ↑ {self._rate(m.net_tx_rate)}'
            cpu_sw, _ = self.measure_text(cr, cpu_stats, self.FONT_MONO, 10)
            net_sw, _ = self.measure_text(cr, net_stats, self.FONT_MONO, 10)
            for x, w, title, stat_w in [(64, 716, 'PROCESSOR HISTORY', cpu_sw), (820, 716, 'NETWORK THROUGHPUT', net_sw)]:
                self._card(cr, x, 609, w, 110)
                title_w = max(140.0, (w - 38.0) - min(360.0, stat_w) - 16.0)
                self._text(cr, title, x + 18, 630, 10, 'accent', width=title_w)
            self._text(cr, cpu_stats, 760, 630, 10, 'muted', 'right', width=360)
            self._plot(cr, 84, 652, 676, 47, [(m.cpu_history, accent), (m.gpu_history, secondary)], 100)
            self._text(cr, net_stats, 1516, 630, 10, 'muted', 'right', width=360)
            net_max = max([1024, *m.net_rx_history, *m.net_tx_history]) * 1.15
            self._plot(cr, 840, 652, 676, 47, [(m.net_rx_history, accent), (m.net_tx_history, secondary)], net_max)
            self._text(cr, 'LAST MINUTE', 84, 708, 8.5, 'muted', width=260)
            self._text(cr, f'AUTO SCALE  {self._rate(net_max)}', 1516, 708, 8.5, 'muted', 'right', width=360)
        pressure = []
        for key in ('cpu', 'memory', 'io'):
            p = getattr(m, 'pressure_' + key, None)
            pressure.append('—' if p is None else f'{p:.1f}%')
        measured = getattr(m, 'power_sensor_valid', False)
        with self._component(cr, 3.35):
            self._detail_card(cr, 64, 'POWER & ELECTRICAL', [
                ('CPU est.', f'{m.cpu_power_w:.1f} W  · {m.cpu_volt_v:.2f} V · {m.cpu_current_a:.1f} A'),
                ('GPU est.', f'{m.gpu_power_w:.1f} W  · {m.gpu_volt_v:.2f} V · {m.gpu_current_a:.1f} A'),
                ('POWER SENSOR' if measured else 'TOTAL est.', f'{m.soc_power_w:.1f} W (sensor)' if measured else f'{m.soc_power_w:.1f} W · {m.soc_volt_v:.2f} V · {m.soc_current_a:.1f} A'),
                ('DRAM est.', f'{m.ram_power_w:.1f} W  · {m.ram_volt_v:.2f} V · {m.ram_current_a:.1f} A'),
                ('BATTERY', f'{m.bat_volt_v:.1f} V · {m.bat_current_a:.2f} A · {m.bat_power_w:.1f} W' if m.has_battery else 'Not installed'),
                ('AC INPUT', 'Connected' if m.ac_online else 'Disconnected'),
            ])
            smart = getattr(m, 'ssd_smart', {})
            today_flag = ' *' if getattr(m, 'disk_today_partial', True) else ''
            commands = smart.get('read_commands')
            write_commands = smart.get('write_commands')
            io_count = f'{commands + write_commands:,} (R+W)' + (' · snapshot' if smart.get('updated_at') else '') if commands is not None and write_commands is not None else 'Not exposed · refresh SMART'
            health = smart.get('health_percent')
            health_text = f'{health}% endurance · wear {smart.get("wear_used_percent", 0)}%' if health is not None else 'SMART unavailable'
            self._detail_card(cr, 568, 'STORAGE & MEMORY I/O', [
                ('ROOT / TEMP', f'{m.disk_used_gib:.0f}/{m.disk_total_gib:.0f} GB · {m.nvme_temp_c:.0f}°C' if getattr(m, 'nvme_temp_valid', False) else f'{m.disk_used_gib:.0f}/{m.disk_total_gib:.0f} GB'),
                ('TODAY READ', self._bytes(getattr(m, 'disk_today_read_bytes', None)) + today_flag),
                ('TODAY WRITE', self._bytes(getattr(m, 'disk_today_write_bytes', None)) + today_flag),
                ('READ NOW', f'{m.disk_read_mb_s:.1f} MB/s · {m.disk_read_iops:.0f} IOPS'),
                ('WRITE NOW', f'{m.disk_write_mb_s:.1f} MB/s · {m.disk_write_iops:.0f} IOPS'),
                ('SSD LIFE R', self._bytes(smart.get('read_bytes'))),
                ('SSD LIFE W', self._bytes(smart.get('write_bytes'))),
                ('SSD LIFE IOs', io_count),
                ('SSD HEALTH', health_text),
                ('MEM / VM', f'{m.mem_avail_gib:.1f}G free · {m.ram_speed_gbs:.2f}G/s pages'),
            ])
            self._detail_card(cr, 1072, 'RUNTIME & RESOURCE PRESSURE', [
                ('KERNEL', m.kernel),
                ('LOAD 1/5/15m', m.load_avg),
                ('TASKS', m.procs_str),
                ('PRESSURE 10s', 'CPU ' + pressure[0] + ' · MEM ' + pressure[1] + ' · IO ' + pressure[2]),
                ('GOVERNOR', m.cpu_governor),
                ('UPTIME', m.uptime_str),
            ])
        footer_center = 'DAILY * = TRACKED TODAY'
        cw, _ = self._text(cr, footer_center, 800, 981, 9, 'muted', 'center', width=360, backdrop=True)
        pill_pad = max(8.0, 9.0 * 0.65)
        center_half = cw * 0.5 + pill_pad
        left_w = max(120.0, (800.0 - center_half) - 64.0 - 20.0)
        right_w = max(120.0, 1536.0 - (800.0 + center_half) - 20.0)
        self._text(cr, m.cpu_model.replace(' with Radeon Graphics', ''), 64, 981, 9.5, 'muted', width=left_w, backdrop=True)
        self._text(cr, f'{m.user}@{m.hostname}  ·  {m.primary_net_iface}', 1536, 981, 9.5, 'muted', 'right', width=right_w, backdrop=True)
        cr.restore()


SystemMode = SystemDashboardMode
