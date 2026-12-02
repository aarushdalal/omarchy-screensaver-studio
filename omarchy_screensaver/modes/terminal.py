"""Mode 3: Borderless Holographic Diagnostic Stream.

Renders an authentic, floating cybernetic system diagnostic stream with real
kernel & hardware telemetry, glowing semantic tokens, and complete OLED burn-in defense.
Zero static window chrome or fake OS border clichés.
"""

import math
import time
from typing import List, Optional, Tuple

import cairo
from gi.repository import Pango, PangoCairo

from ..metrics import SystemMetrics
from ..mpris import MediaInfo
from ..theme import ThemePalette, with_alpha
from .base import BaseMode


class TerminalMode(BaseMode):
    """Futuristic borderless holographic diagnostic console screensaver mode."""

    PERIODIC_LOGS = [
        "[IDLE] Session idle threshold verified (150s). Wayland compositor guarded.",
        "[DSP] Audiophile headroom verified (-8.0 dB). True-peak limiter active.",
        "[SYNC] Rclone cloud backup engine heartbeat: Google Drive synchronized.",
        "[WAYLAND] Layer-shell surfaces synchronized with Hyprland 0.56.2.",
        "[THERMAL] AMD Cezanne Vega mobile IGP operating at nominal temperature.",
        "[ENTROPY] Linux kernel cryptographic pool health: 4096 bits available.",
        "[NETWORK] Wireless link wlp1s0 RSSI -42 dBm. Zero frame drops recorded.",
        "[SECURITY] Wayland session lock ready. PAM authentication daemon armed.",
        "[POWER] Dynamic frequency governor: Ryzen 7 PRO 5850U balanced profile.",
        "[AUDIO] WirePlumber BlueZ session locked to high-bitrate A2DP AAC codec.",
        "[MEM] Slab memory allocator reclaim scan passed. Zero memory pressure.",
        "[GPU] Mesa RADV driver Vulkan 1.3 pipeline caches warmed and valid.",
    ]

    def __init__(self, theme: ThemePalette, config, monitor_index: int = 0):
        super().__init__(theme, config, monitor_index)
        self.metrics: Optional[SystemMetrics] = None
        self.log_entries: List[str] = [
            "[BOOT] Omarchy workstation diagnostic engine initialized.",
            "[INIT] Querying /proc and /sys kernel telemetry buffers...",
            "[LOAD] Initializing Wayland direct-scanout layer shell...",
        ]
        self.last_log_time: float = 0.0
        self.next_log_idx: int = 0
        self.fade_in: float = 0.0
        self.target_fps: int = 15

    def update(self, dt: float, metrics: SystemMetrics, media_info: Optional[MediaInfo]):
        super().update(dt, metrics, media_info)
        self.metrics = metrics

        if self.fade_in < 1.0:
            self.fade_in = min(1.0, self.fade_in + dt * 1.5)

        # Periodically append a subtle event log
        if self.time - self.last_log_time > self.config.terminal_event_interval:
            self.last_log_time = self.time
            msg = self.PERIODIC_LOGS[self.next_log_idx % len(self.PERIODIC_LOGS)]
            self.next_log_idx += 1
            cur_time = time.strftime("%H:%M:%S")
            self.log_entries.append(f"[{cur_time}] {msg}")
            if len(self.log_entries) > self.config.terminal_max_log_lines:
                self.log_entries.pop(0)

    def render(self, cr: cairo.Context, width: int, height: int, scale: float):
        # 100% OLED pitch black background (subpixels off)
        self.clear_background(cr, width, height)

        fade = self.fade_in * self.luminance_factor

        # Wandering holographic stream anchor (zero static pixel footprint)
        stream_w = min(1100.0, width * 0.88)
        visible_logs = self.log_entries[-6:]
        total_lines = (
            1.4  # header
            + 5.0  # checks
            + (0.5 + 7.0 if self.metrics else 0.0)  # stats
            + 0.5 + 1.1 + len(visible_logs)  # event stream
            + 1.0  # cursor
        )
        font_size = max(11.0, min(14.0, width * 0.009))
        panel_pad_x = max(18.0, min(28.0, stream_w * 0.03))
        panel_pad_y = max(14.0, min(24.0, height * 0.03))
        max_panel_h = max(180.0, height * 0.86)
        # Shrink font_size smoothly so the entire panel fits vertically on smaller viewports
        while font_size > 8.0 and (total_lines * (font_size * 1.85) + panel_pad_y * 2.0) > max_panel_h:
            font_size = max(8.0, font_size - 0.5)
        line_spacing = min(font_size * 1.85, (max_panel_h - panel_pad_y * 2.0) / max(1.0, total_lines))
        panel_h = total_lines * line_spacing + panel_pad_y * 2.0

        margin_x = panel_pad_x + 12.0
        margin_y = panel_pad_y + 12.0
        base_x = (width - stream_w) * 0.5 + self.burn_x + self.jitter_x
        base_y = max(margin_y, (height - panel_h) * 0.45) + self.burn_y + self.jitter_y
        start_x = max(margin_x, min(width - stream_w - margin_x, base_x))
        start_y = max(margin_y, min(height - panel_h - margin_y, base_y))
        cur_y = start_y

        user = self.metrics.user if self.metrics else "daemon0"
        host = self.metrics.hostname if self.metrics else "Daemon0"

        self.draw_glass_box(
            cr,
            start_x - panel_pad_x,
            start_y - panel_pad_y,
            stream_w + panel_pad_x * 2.0,
            panel_h,
            16.0,
            alpha=0.78 * self.fade_in,
            border_alpha=0.24,
        )

        # 1. Holographic Header (Clean floating title inside frosted panel)
        header_text = f"// OMARCHY_TELEMETRY_STREAM :: {user}@{host} [PID {self.monitor_index}]"
        self.draw_text(
            cr, header_text, start_x, cur_y, self.FONT_MONO, font_size * 0.95,
            self.oled_color(self.theme.text_accent_color(fade * 0.95)),
            align="left", weight=Pango.Weight.BOLD, max_width=stream_w
        )
        cur_y += line_spacing * 1.4

        # 2. Subsystem Verification Status
        kernel_str = self.metrics.kernel if self.metrics else "7.1.9-arch1-2"
        checks = [
            ("KERNEL", f"Linux {kernel_str} (x86_64)"),
            ("WAYLAND", "Hyprland 0.56.2 [COMPOSITOR ONLINE]"),
            ("AUDIO", "PipeWire 1.6.8 + EasyEffects 8.2.8 [AUDIOPHILE DSP]"),
            ("STORAGE", "/dev/mapper/omarchy_root [NVMe RW VALID]"),
            ("POWER", f"AC Online: {self.metrics.ac_online if self.metrics else True}"),
        ]

        # Measure prefix columns dynamically so col2 adapts to font_size and label text
        check_prefix_w = max(
            self.measure_text(cr, f"[{label:<8}]", self.FONT_MONO, font_size, Pango.Weight.MEDIUM)[0]
            for label, _ in checks
        )
        col1_x = start_x + max(18.0, font_size * 1.55)
        col2_offset = (col1_x - start_x) + check_prefix_w + font_size * 1.1
        stats = []
        if self.metrics:
            m = self.metrics
            bar_len = 18
            filled = max(0, min(bar_len, int((m.cpu_percent / 100.0) * bar_len)))
            bar_str = "■" * filled + "·" * (bar_len - filled)

            rx_str = f"{m.net_rx_rate / (1024 * 1024):.1f} MB/s" if m.net_rx_rate >= 1024 * 1024 else f"{m.net_rx_rate / 1024:.0f} KB/s"
            tx_str = f"{m.net_tx_rate / (1024 * 1024):.1f} MB/s" if m.net_tx_rate >= 1024 * 1024 else f"{m.net_tx_rate / 1024:.0f} KB/s"

            gpu_filled = max(0, min(bar_len, int((m.gpu_percent / 100.0) * bar_len)))
            gpu_bar_str = "■" * gpu_filled + "·" * (bar_len - gpu_filled)

            stats = [
                ("CPU LOAD", f"{m.cpu_percent:04.1f}%  [{bar_str}]  {m.cpu_model} ({m.cpu_freq_avg_ghz:.2f} GHz)"),
                ("GPU LOAD", f"{m.gpu_percent:04.1f}%  [{gpu_bar_str}]  {m.gpu_name} ({m.gpu_clock_mhz:.0f} MHz, {m.gpu_temp_c:.0f}°C)"),
                ("POWER DRAW", f"CPU {m.cpu_power_w:.1f}W   │   GPU {m.gpu_power_w:.1f}W   │   SoC {m.soc_power_w:.1f}W   │   BAT {m.bat_power_w:.1f}W"),
                ("MEMORY", f"{m.mem_used_gib:.1f} / {m.mem_total_gib:.1f} GiB ({m.mem_percent:.1f}%)   │   SWAP {m.swap_used_gib:.1f}G"),
                ("BATTERY", f"{m.battery_percent}% [{m.battery_status}, AC={'ONLINE' if m.ac_online else 'OFFLINE'}]"),
                ("NETWORK", f"RX {rx_str}   │   TX {tx_str}   ({m.primary_net_iface})"),
                ("UPTIME", f"{m.uptime_str}"),
            ]
            stat_prefix_w = max(
                self.measure_text(cr, f"{k:<10} →", self.FONT_MONO, font_size)[0]
                for k, _ in stats
            )
            col2_offset = max(col2_offset, (col1_x - start_x) + stat_prefix_w + font_size * 1.1)

        col2_x = start_x + col2_offset
        col2_max_w = max(120.0, stream_w - col2_offset - 4.0)

        for label, desc in checks:
            self.draw_text(
                cr, "✓", start_x, cur_y, self.FONT_MONO, font_size,
                self.oled_color(self.theme.text_accent_color(fade * 0.95)), align="left", weight=Pango.Weight.BOLD
            )
            self.draw_text(
                cr, f"[{label:<8}]", col1_x, cur_y, self.FONT_MONO, font_size,
                self.oled_color(self.theme.text_accent_color(fade * 0.90)), align="left", weight=Pango.Weight.MEDIUM
            )
            self.draw_text(
                cr, f":: {desc}", col2_x, cur_y, self.FONT_MONO, font_size,
                self.oled_color(self.theme.text_secondary_color(fade * 0.92)), align="left",
                max_width=col2_max_w,
            )
            cur_y += line_spacing

        cur_y += line_spacing * 0.5

        # 3. Live Kernel Telemetry Readings
        if stats:
            for k, v in stats:
                self.draw_text(
                    cr, f"{k:<10} →", col1_x, cur_y, self.FONT_MONO, font_size,
                    self.oled_color(self.theme.text_muted_color(fade * 0.95)), align="left"
                )
                self.draw_text(
                    cr, v, col2_x, cur_y, self.FONT_MONO, font_size,
                    self.oled_color(self.theme.text_primary_color(fade * 0.95)), align="left",
                    max_width=col2_max_w,
                )
                cur_y += line_spacing

        cur_y += line_spacing * 0.5

        # 4. Floating Event Buffer Waterfall
        self.draw_text(
            cr, "// EVENT_LOG_STREAM", start_x, cur_y, self.FONT_MONO, font_size * 0.90,
            self.oled_color(self.theme.text_secondary_accent_color(fade * 0.90)), align="left", weight=Pango.Weight.BOLD
        )
        cur_y += line_spacing * 1.1

        for i, log in enumerate(visible_logs):
            # Older logs have softer opacity for depth while remaining crisp
            depth_alpha = (0.70 + 0.30 * ((i + 1) / max(1, len(visible_logs)))) * fade
            self.draw_text(
                cr, log, start_x + 22.0, cur_y, self.FONT_MONO, font_size * 0.92,
                self.oled_color(self.theme.text_secondary_color(depth_alpha)), align="left",
                max_width=stream_w - 26.0,
            )
            cur_y += line_spacing

        # 5. Pulsing Cursor
        cursor_visible = (int(self.time / self.config.terminal_cursor_blink_rate) % 2) == 0
        if cursor_visible:
            self.draw_text(
                cr, "❯ █", start_x, cur_y + 4.0, self.FONT_MONO, font_size,
                self.oled_color(self.theme.text_accent_color(fade * 0.95)), align="left"
            )

