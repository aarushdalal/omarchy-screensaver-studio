## 2.0.0-beta.10 (Preview / Beta) — 2026-12-14

- **DAEMON Satisfying Visual & Shader Calibration (`daemon_satisfying/`)**:
  - Raised default `brightness` parameter from `0.65` to `0.90` in `settings.py` and `engine.py` for immediate visibility on translucent wallpaper backdrops.
  - Tuned cycle pacing and instant opening arcs across `harmonograph` (64s cycle + seeded opening arc), `zen_geometry`, `fractal_bloom`, `particle_architect`, `silk_continuum`, `machine_gpu`, `rain`, and `scenes.py` so intricate geometry is visible immediately without slow dead-time ramp-up.
  - Enhanced GLES3 shader lighting, rim shading, and specular contrast across `shaders.py` (`infinite_ripples` water normals/half-vector specular) and `world.py` (`ink_singularity`, `orbital_synchronization`).

## 2.0.0-beta.9 (Preview / Beta) — 2026-12-07

- **Native Rust Screensaver Engine (`omarchy-screensaver`)**:
  - Replaced Python runtime overhead across all 42 screensaver modes (18 Cairo scenes via `gtk4-rs` + `cairo-rs` + `pangocairo`, and 24 DAEMON Satisfying GLES3 shader modes via `GLArea` + `glow`) with identical UI design, config, and shader parity.
  - Measured 5s ambient savings: `-13.9%` to `-20.9%` CPU load in Cairo modes (`system`: `105.6% -> 90.9%`, `matrix`: `90.4% -> 71.5%`) and `-18.6%` to `-27.4%` lower peak RSS memory (`227.6 MB -> 165.3 MB` in `harmonograph` GPU mode).
  - Updated `bin/omarchy-screensaver`, `bin/omarchy-menu-screensaver`, `bin/omarchy-satisfying-settings`, `bin/omarchy-launch-screensaver`, and `install.sh` to use the native Rust binary when installed (from prebuilt `x86_64` release asset or Cargo source) while preserving seamless Python fallback.
- **RefCell Re-entrancy Crash Fix**: Fixed `RefCell already borrowed` panic when triggering `toggle_visualizer` or `dismiss` callbacks from GTK input controllers (`window.rs` / `app.rs`), verified across `--ambient` + `SIGUSR1` visualizer toggles.

## 2.0.0-beta.8 (Preview / Beta) — 2026-12-02

- Full-width bottom-anchored Audio Visualizer (`Aurora Flow`):
  - Expanded the live wave and spectrum stage across 100% of the monitor width anchored at the bottom edge (`y = height`) for an unobstructed, immersive layout.
  - Added asynchronous `mpris:artUrl` album poster loading and rendering inside a rounded frosted hero track card (with a minimal vinyl disc fallback when no cover art is active).
  - Placed a dedicated `LOW / MID / HIGH` band activity dock directly beneath the song poster card.
  - Added 1:1 cached offscreen background scrim, bass bloom, and layout surfaces for smooth 60 FPS rendering (<10 ms/frame at 1080p) and removed the 40 FPS ambient cap for the visualizer.
- Upgraded WCAG contrast-aware palette helpers and frosted glass backdrop styling across classic screensaver modes (`theme.py`, `modes/base.py`, `window.py`, `wallpaper.py`).

## 2.0.0-beta.7 (Preview / Beta) — 2026-11-20

- Align screensaver wallpaper backdrop with lock screen method:
  - Match the lock screen's fast half-resolution draft downsampling, 12px Gaussian blur, and bilinear upscale rendering pipeline.
  - Directly reuse the lock screen's pre-rendered background blur (`~/.cache/omarchy/lockscreen/background-blur.png`) when available, eliminating redundant generation.
  - Remove artificial 33% black blend (`Image.blend(black, ...)`), eliminating the murky black backdrop in favor of the lock screen's vibrant, clean blur.
- High-fidelity CAVA audio spectrum smoothing:
  - Sub-10ms instantaneous beat attack and natural exponential falloff with Hann windowing.
  - Monstercat audio wave propagation and customizable gravity/smoothing profiles via config.
- List all 42 screensavers by collection in the README, with browser previews, WebM downloads and IDs for the timed preview command.
- Attach one silent Full HD WebM per mode to the GitHub prerelease. Refresh the Fractal Bloom recording from the procedural renderer and mask workstation labels in the System Cockpit and Diagnostic Stream recordings.
- Update both showcase pages, the setup and configuration guides, and the version reported by the plugin and Python package. This release packages the same 42 live modes as beta.6.

## 2.0.0-beta.2 (Preview / Beta) — 2026-11-10

- Complete System Theme & Blood Effects Palette Integration:
  - Dynamically propagates active desktop palette (`accent`, `secondary`, `dark_accent`, `foreground`) from `ThemeManager` into all 24 `daemon_satisfying` GPU procedural shaders and simulation engines.
  - Upgraded shaders (`wave_view`, `sand_view`, `ink`, `material`, `cosmic`, `composite`, `world`, `machine_gpu`) to illuminate with dynamic theme accent specular reflections, rich secondary rims, and dark shadow tints.
  - Fixed `fractal_bloom` growth curve polynomial bug where branches remained invisible (< 1px) for the first 20 seconds.
  - Enhanced `midnight_rain` droplet condensation rims and trail persistence.
  - Generated full-fidelity blood effects theme (`momo-psychic-halo`) preview screenshots (`.jpg`) for all 42 screensavers in `assets/showcase/previews/`.
  - Rebuilt `docs/index.html` and `index.html` with valid HTML5 cards, `poster` previews, and responsive video players for all 42 screensavers.
  - Updated `tools/approved-preview-media.json` with verified SHA256 checksums across all 120 showcase media files; verified 0 release privacy findings.

## 2.0.0-beta.1 (Preview / Beta) — 2026-11-10

- Added DAEMON Satisfying collection: 24 procedural GPU screensaver prototypes (`daemon_satisfying`) built on OpenGL ES 3.0 and native GTK4 `GLArea`.
- Integrated 42 total visual modes across four collections (18 classic scenes + 24 procedural prototypes) with seamless desktop palette synchronization.
- Decoupled preview lifecycle and surface allocation: `GLArea` owns viewport reallocation on render; `surface.make_current()` precedes engine GL teardown.
- Added `omarchy-satisfying-settings` CLI tool for quality profile adjustments (`eco`, `balanced`, `quality`), custom playlists, and parameter configuration backed by `~/.config/omarchy-screensaver/satisfying.json`.
- Extended `omarchy-screensaver-select` and `omarchy-screensaver-preview` to validate and launch all 42 modes.
- Fixed preview PID and ambient stay-awake sentinel ownership so previews never overwrite active idle process markers.
- Added comprehensive technical documentation, verification report, and known limitations in `docs/DAEMON-SATISFYING.md`.

## 1.9.0 — 2026-11-05

- Add native background opacity independent of text, gauges and effects; keep the stock opaque default and document a 68% glass setting.
- Remove opaque GTK window/drawing backings and replace background frames without alpha buildup.
- Add pixel regressions; all 37 tests pass. Preserve palette, audio, startup and telemetry behavior.

## 1.8.1 — 2026-10-31

- Stagger CPU, graphics and memory startup, followed by temperature, storage, load and battery. Each keeps its own full/zero/live sweep; charts and detail panels fade in as later components.
- Add explicit waiting/check/live instrument states and startup-stage descriptions.
- Refine Aurora Flow with a readable track stage, full-range spectrum, falling peak caps, low/mid/high activity meters and theme-derived ribbons/reflections.
- React to desktop audio without media-player metadata; let measured bars decay to zero on silence.
- Share native audio capture across listeners and safely resample the full spectrum for 8–64 bars. Cache empty metadata polls.
- Refresh cockpit/visualizer recordings in MP4 and WebM, README animations and guide documentation. 33 regression checks pass.

## 1.8.0 — 2026-10-30

- Added the car-style startup needle check, tracked daily disk read/write totals, NVMe SMART lifetime data/command totals and estimated endurance, plus a documented explicit SMART refresh command.

- Added the larger-text seven-gauge System Cockpit, smooth needles/recent peaks, per-core bars, separate CPU/GPU and network histories, and Linux pressure readings. Modeled electrical values are labelled as estimates.
- Refreshed all 18 recorded showcases, GIFs and poster images; updated root/docs galleries and README players, including the final cockpit recording.

- Fixed DaemonOS automatic palette lookup and replaced fixed-white effect highlights with desktop palette colours.
- Fixed selection: all 18 scenes appear in one searchable list and apply directly and close the browser; previews have a separate entry. Running windows now apply mode, palette and rotation changes without restarting. Invalid partial settings edits leave the current display intact.

- Added Eclipse, Ink Flow and Rain on Glass; direct searchable native browsing and separate previews.
- Rebuilt Cyber Nexus, Topography, Quantum Helix and Celestial Orbit; refined Synthwave terrain.
- Fixed initial allocation/resize propagation, logical-pixel effect sizing, cockpit overflow and media-title clipping.
- Preserved current user configuration and ambient/idle integration. Added rendering and integration regressions.

# Changelog

## [1.7.0] - 2026-10-11

- Portable recorder paths, audio helper installation at its loadable runtime location, sanitized sample previews.
- Clean current release files and retire workstation captures. Existing public history is preserved. Future commits use a GitHub noreply address; CI checks current release payloads.
- See docs/RELEASE-PRIVACY.md for scope and limitations. Sample artwork illustrates the design, rather than proving a live runtime result.

All notable changes to `omarchy-screensaver-studio` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.6.0] - 2026-10-08

### Added & Refined
- **Upshifted HUD Vertical Geometry & Balanced Screen Utilization**:
  - Elevated the digital clock, speedometer gauges, 60-second activity sparkline, and telemetry deck upward to utilize the ~40% empty space at the top of the screen.
  - Set top clock anchor dynamically at `min(115.0 * ui_scale, height * 0.11)` on 1080p+ displays, achieving a well-proportioned layout across all display scales.
- **NVMe / SSD Real-Time Speed, IOPS & Lifetime I/O Telemetry**:
  - Auto-detection of primary block device (e.g. `nvme0n1`) with delta parsing from `/proc/diskstats`.
  - Real-time read speed (`↓ MB/s`) and active read IOPS (`SSD READ`).
  - Real-time write speed (`↑ MB/s`) and active write IOPS (`SSD WRITE`).
  - Lifetime cumulative reads (`GB R`), writes (`GB W`), and total I/O operations (`M IO`).
- **RAM Physical Power Consumption & Live Data Transfer Rates**:
  - Calibrated physical DRAM power draw ($P_{\text{dram}}$ in W, $V_{\text{dram}}$ at 1.20V DDR4, $I_{\text{dram}}$ in A) derived from physical DIMMs and real-time page activities.
  - Real-time memory bus data transfer rates (`↔ GB/s`) and page transactions (`M PG/s`) parsed via `/proc/vmstat` with zero subprocessing overhead.
- **Expanded Symmetrical 6-Row Telemetry Deck**:
  - Re-engineered all 3 columns into 6 symmetrical rows with fixed 10-character key labels and pixel-perfect dot alignment:
    - **Column 1 (`● ELECTRICAL & POWER`)**: `CPU RAIL`, `GPU RAIL`, `TOTAL SoC`, `DRAM POWER`, `BATTERY`, `AC SUPPLY`.
    - **Column 2 (`● STORAGE & MEMORY I/O`)**: `SSD NVMe`, `SSD READ`, `SSD WRITE`, `SSD TOTAL`, `MEM BUS`, `MEM SPEED`.
    - **Column 3 (`● KERNEL & RUNTIME`)**: `KERNEL`, `LOAD AVG`, `LOAD QUEUE`, `NETWORK`, `GOVERNOR`, `HOST/USER`.
- **Load Capacity Metrics**:
  - Integrated 1-minute load capacity percentage and active runnable queue thread count relative to hardware capacity (`16C`).

## [1.5.1] - 2026-10-08

### Added & Refined
- **Prominent Total SoC Telemetry Bay Restoration**:
  - Restored dedicated `TOTAL SoC` telemetry line showing total package power ($P_{\text{soc}}$ in W), Northbridge/SoC voltage ($V_{\text{soc}}$ in V), and total SoC amperage ($I_{\text{soc}}$ in A) alongside `BATTERY` / `AC POWER`.
  - Fixed logic where laptop battery detection previously overrode and hid the Total SoC package power reading.
- **Precision Telemetry UI & Grid Layout Refinement**:
  - Replaced ragged, center-aligned text lines with a flush left-aligned, tabular column design anchored beneath each instrument gauge.
  - Added subtle, theme-adaptive hairline dividers (`0.45` alpha track arc color) below each of the 3 column headers (`● ELECTRICAL & POWER`, `● STORAGE & I/O MESH`, `● KERNEL & RUNTIME`).
  - Strict monospace character padding ensures all metric labels (10-char fixed keys), numerical values, and middle dot separators (`·`) align into vertical columns with zero horizontal jitter.
  - Balanced 4-row layout across all three telemetry columns with 50px gutters between columns.

## [1.5.0] - 2026-10-07

### Added & Refined
- **CPU & GPU Electrical Voltage & Current Telemetry**:
  - Live CPU rail voltage ($V_{\text{core}}$ in V) and core amperage ($I_{\text{core}}$ in A) computed from real-time power draw and dynamic VF curve/hwmon.
  - Live GPU graphics voltage ($V_{\text{ddgfx}}$ in V) and current ($I_{\text{gfx}}$ in A) reading directly from `amdgpu` hwmon `in0_input` and VRM power.
  - Live battery voltage ($V_{\text{bat}}$ in V) and charging/discharging current ($I_{\text{bat}}$ in A) via sysfs power supply sensors.
  - Speedometer bottom dial badges now display live voltage and current (`CPU Model · 0.99V · 12.1A` and `VRAM · 1.04V · 4.8A`).
- **Advanced Technical System Metrics & Spacious 3-Column Bay**:
  - Re-engineered 3-Column Telemetry Bay with dedicated spacing and balanced line lengths to eliminate any text crowding or overlap:
    - **Column 1** (`● ELECTRICAL & POWER`): Live Wattage, Voltage, and Amperage across CPU rail, GPU rail, and Battery/SoC.
    - **Column 2** (`● STORAGE & I/O MESH`): NVMe SSD storage capacity, drive temperature, network download/upload rates, and memory bus active/free stats.
    - **Column 3** (`● KERNEL & RUNTIME`): Linux kernel release, session user, 1m/5m/15m system load averages with logical core count, CPU frequency governor, and system uptime.
- **High-Efficiency Engine & Performance Optimizations (Zero Refresh/Polling Compromise)**:
  - **7.1x Faster Metrics Polling**: System telemetry update loop dropped from 18.2 ms to 2.5 ms per poll cycle without changing the 1000ms polling interval.
  - **Non-Blocking NVMe Worker**: Moved PCIe NVMe SMART thermal sampling into an asynchronous background daemon worker, completely eliminating the 5.5 ms main-thread PCIe bus query stall.
  - **Direct Sysfs File Access (Zero Redundant Stat Calls)**: Cached validated sensor paths at initialization, eliminating over 25 redundant `os.path.exists()` / `stat()` syscalls per update cycle.
  - **Binary Early-Exit Memory Parsing**: Replaced 55-line UTF-8 text parser for `/proc/meminfo` with an early-exit binary parser, yielding a 3x speedup.
  - **Streaming Network I/O**: Streamed `/proc/net/dev` lines directly rather than allocating intermediate line lists.
  - **Pango Layout Reuse & Font Cache**: Reused single PangoLayout instances in `BaseMode.draw_text()` with cached `Pango.FontDescription` objects and 21x faster `layout.get_pixel_size()` measurement, reducing Cairo text rasterization overhead by ~42% across all visual modes.
  - **Batched Cairo Stroke Geometry**: Grouped radial dial ticks and sparkline division markers into unified paths, reducing stroke context switches by 57%.
  - **Cached Header Clock Strings**: Eliminated redundant 30 FPS `time.localtime()` and `strftime` allocations.

## [1.4.0] - 2026-10-02

### Added & Refined
- **Spacious 3-Column System Telemetry HUD**:
  - Re-architected system telemetry below the sparkline into 3 dedicated, well-spaced functional columns vertically aligned directly beneath the 3 speedometer gauges:
    - **Left Column** (`● POWER & BATTERY`): CPU & GPU wattage, total SoC package power, battery charge/discharge percentage & live rate.
    - **Center Column** (`● STORAGE & NETWORK`): NVMe SSD usage, drive temperature, active network interface, download & upload throughput.
    - **Right Column** (`● SYSTEM PLATFORM`): Linux kernel release, system uptime, and session user/hostname.
  - Eliminated cluttered horizontal paragraphs of concatenated abbreviations and dots.
  - Generous spacing between all HUD elements: clock-to-dial padding (195px), dial horizontal separation (380px), dial-to-sparkline margin (85px), and sparkline-to-telemetry margin (56px).
  - Streamlined speedometer tachometer dials with 10 clean automotive divisions, removing noisy micro-ticks for a tranquil, luxury instrument panel feel.
- **Audio Visualizer 48kHz Engine & Full 36-Band Dynamic Range**:
  - Upgraded native audio capture pipeline in `audio_spectrum.c` to native 48,000 Hz sample rate (matching PipeWire 1.6.8).
  - Switched to generalized continuous angular frequency calculations ($\omega = 2\pi f / f_s$), preventing low-frequency duplicate bins.
  - Extended musical frequency span to 40 Hz – 11,500 Hz, with progressive acoustic tilt equalization boost (`pow(rel, 1.15) * 8.5`) to overcome high-frequency acoustic roll-off.
  - Fixed dead/flat response in the top 4 visualizer bars (bands 32-35), providing full dynamic dance across the entire audible spectrum.
- **Ambient Study Mode Audio Visualizer Toggle**:
  - Added dedicated toggle mechanism (`omarchy-screensaver-visualizer-toggle`, bound to `SUPER + T` or keypress `'t'` in study mode) to switch between study desk display and live music visualizer without exiting study mode.
- **Strict Theme Palette Adherence**:
  - Eliminated ANSI terminal magenta/cyan bleeding into visualizer, aurora, particles, and widget ribbons by deriving `secondary` and `dark_accent` strictly from active desktop theme tokens (`dark_foreground`, `light_foreground`, `dark_accent`, `selection`).

## [1.3.0] - 2026-10-01

### Added
- **Digital Cockpit Speedometer Telemetry Cluster**: Complete visual overhaul of `system` mode into an automotive sports car instrument panel featuring:
  - **GPU Speedometer Hero Dial**: High-resolution 270° radial speedometer with dynamic neon speed arc, precision sweeping needle, illuminated needle boss, and glowing redline danger zone (80% - 100%).
  - **Live GPU Telemetry Stream**: Accurate GPU utilization percentage, VRAM allocation (used/total MB), GTT shared memory, GPU clock frequency (MHz), and GPU core temperature (°C) via cached direct sysfs queries.
  - **CPU Tachometer Dial**: Synchronized RPM/Load instrument tracking CPU load, multi-core average & max clock frequencies (GHz), core temperature (k10temp/Tctl), and CPU power draw.
  - **Multi-Channel Power Draw Console**: Real-time multi-channel power metrics displaying live CPU power (W), GPU power (W), SoC package total (PPT Watts), and Battery charge/discharge power (W).
  - **Automotive Motion Physics**: Eased spring-damped needle acceleration, high-RPM mechanical micro-vibrations (>75% load), and 3-second peak-hold indicators.
  - **Dedicated Hardware Badges**: Clean pill containers beneath each dial displaying CPU model, VRAM/GTT memory, and Swap memory without gauge dial clutter.
  - **Dual Live Bezier Telemetry Sparklines**: Simultaneous rolling history oscilloscopes for both CPU load and GPU load.
  - **Expanded Hardware Telemetry**: Added NVMe SSD temperature monitoring, network throughput, Linux kernel release, and system uptime.
- **Cross-Mode Telemetry Upgrades**: Added live GPU utilization and power draw metrics to both `clock` and `terminal` screensaver modes.

## [1.2.0] - 2026-09-30

### Performance & Optimization
- Ultra-low launch latency: study/ambient mode startup reduced from ~3.2s to ~0.45s (surpassing the $\le 1.5$s target).
- Eliminated DBus application ID registration stalls during startup; app ID is now cleanly registered via `GLib.set_prgname("org.omarchy.screensaver")` without blocking on name ownership.
- Deferred MPRIS client connection and audio visualizer engine threads until after initial Wayland surface presentation.
- Optimized engine loops across all modes: reduced redundant Cairo/Pango glyph rendering, clamped particle counts (90 particles, 300 warp stars, 220 singularity particles), and lowered target idle framerates to minimize CPU, GPU, and battery consumption.
- Replaced Python subshell debouncing in `omarchy-screensaver-toggle` with native Bash epoch timing.

### Added
- 5 new dark, non-glaring ambient modes (expanding the suite to 15 visual modes):
  - `cyber_nexus`: Subtle glowing neural nodes connected by pulsing data lines in deep OLED black.
  - `synthwave`: 3D perspective retro wireframe horizon with gentle neon gradient sun.
  - `quantum_helix`: Dual rotating DNA/quantum strands with orbital stardust motes.
  - `topography`: Dynamic topographic contour elevation lines undulating smoothly in dark ambient space.
  - `celestial_orbit`: Gravitational multi-orbital planetary system with planetary trails.
- Synchronized menu and selector support across Omarchy and DaemonOS (`SUPER + CTRL + I` and `SUPER + I`).
- Updated `omarchy-screensaver-select`, `omarchy-screensaver-menu`, `omarchy-menu-screensaver`, and `omarchy-menu-extension.jsonc` to fully support all 15 modes.

## [1.1.0] - 2026-09-13

### Added
- 4 brand new visual modes (expanding total suite to 10 modes):
  - `matrix`: 3D parallax cybernetic rain with authentic Katakana glyphs, hex numbers, and phosphor decay.
  - `warp`: Relativistic starfield warp with perspective speed streaks.
  - `geometry`: 4D rotating hypercube (tesseract) with depth cueing and chromatic glow.
  - `singularity`: Kerr rotating black hole with Doppler-beamed accretion disk.
- OLED burn-in protection with pure `#000000` subpixel shutoff and continuous orbital drift.
- Ambient study desk display mode with input immunity and sleep/lock inhibition (`SUPER + I`).
- Bundled `omarchy-menu-extension.jsonc` for native Omarchy application launcher integration.
- Updated HUD (`omarchy-menu-screensaver`), Terminal TUI (`omarchy-screensaver-menu`), and selector CLI (`omarchy-screensaver-select`) for all 10 visual modes.

## [1.0.0] - 2026-09-08

### Added
- Initial clean public release for Omarchy 4.0.2 / Arch Linux.
- 6 signature screensaver modes: minimal clock, generative particles, terminal diagnostics, system telemetry, audio visualizer, and aurora stardust.
- Native GTK4 Wayland window under app ID `org.omarchy.screensaver`.
- Integrated floating HUD selector and CLI management utilities.
- Comprehensive safe user installer script (`install.sh`) supporting `--dry-run`.
- Full security exclusions, sanitized configurations, and complete documentation.
