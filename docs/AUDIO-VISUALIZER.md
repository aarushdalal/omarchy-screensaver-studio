# Aurora Flow — Audio Visualizer

Aurora Flow follows the desktop palette and anchors its live wave and spectrum stage across the full width at the bottom of the screen. Above the waves, a frosted media card displays the active track's album poster (`mpris:artUrl`), title, artist, album, and player, paired with a dedicated `LOW / MID / HIGH` activity dock directly beneath it.

## What moves and what it means

- **Full-width spectrum bars & contour waves:** live output-monitor energy arranged from low to high frequencies across the entire bottom edge of the display. Attack is fast and release uses CAVA physics. The underlying capture spans approximately 40 Hz–11.5 kHz; any configured 8–64 display bars include both ends of that range.
- **Floating peak caps:** briefly hold recent transients, then fall toward the bars under CAVA gravity. They are separate from the current levels.
- **LOW / MID / HIGH activity dock:** averages of three equal regions of the logarithmic spectrum, presented in a dedicated frosted dock below the song poster card. These are relative, equalized activity readings, not calibrated loudness, dB, speaker volume or a hearing-safety measurement.
- **Song poster & fallback emblem:** asynchronously loads `mpris:artUrl` (`file://`, `http(s)://`, `data:image/...`) into a rounded cover frame, falling back to a minimal theme-accent vinyl disc when no track cover is available.
- **Reflections & ambience:** a subtle waterline reflection beneath the bottom contour and gentle sky stardust.

The spectrum responds to actual desktop audio even when the source has no media-player metadata. With player metadata, it shows title, artist, album and player. A paused player's old title is hidden if another source supplies live audio. On silence the bars and peaks decay to zero; background ribbons may continue moving.

## Status

**LIVE AUDIO** means the output monitor currently detects a signal. **SILENT PASSAGE** means the player reports playback but the monitor currently has no signal. **PAUSED** means retained track metadata with paused playback. **LISTENING** is the waiting state without an active track. Metadata availability and sound detection are separate.

Your existing automatic visualizer switching and ambient-study toggle are retained. Auto-switching follows media playback state. When already showing the visualizer, audio without player metadata is still visualized. A 1.2-second quiet grace period keeps brief track gaps from flashing another scene. The configured fallback resumes when both playback and the detected signal stay stopped; the application's existing selected-mode switching rules also remain in effect.

## Settings

Use `[visualizer]` in `~/.config/omarchy-screensaver/config.toml`: `bar_count` controls density; `particles`, `wave_ribbon` and `mirrored` control the corresponding decorations. Existing `style`, `auto_switch_on_play` and `fallback_mode` settings are retained.

### CAVA Smoothing & Physics
- `smoothing`: `"cava"` (default, buttery smooth wave dynamics) or `"legacy"` (exponential decay).
- `monstercat`: float (default `1.0`), controls the Monstercat-style spatial blending factor across neighboring bars so peaks create cohesive rolling waves rather than jagged isolated spikes.
- `gravity`: float (default `120.0`, matches `~/.config/cava/config`), controls downward gravitational acceleration. Bars hang briefly at transient crests before smoothly accelerating down.
- `noise_reduction`: float (default `85.0`, matches `~/.config/cava/config`), controls temporal attack stabilization.
- `waves`: boolean (default `false`), toggles CAVA's wave-propagation ripple across the spectrum.

Older effect keys such as `shockwaves`, `light_beams`, `bass_bounce` and `radial_core` are accepted for compatibility but do not enable effects in this composition.

## Audio continuity

The application and its windows share one native capture worker. Closing one listener or switching scenes does not stop capture for listeners that remain. The last listener releases the worker. This also prevents different bar counts from truncating the high-frequency end of the display.
