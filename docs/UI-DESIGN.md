# UI Design — Liquid Glass pill

A single floating pill: a *status instrument*, not an app window. No chrome,
never steals focus (`WS_EX_NOACTIVATE`), lives ~18 px above the taskbar,
draggable. Design follows Liquid Glass principles (material hierarchy, glass
only on floating functional UI), not Apple's visual assets.

## Layer map

| Element | Glass? | Tier | Why |
|---|---|---|---|
| Pill | yes | regular | the one persistent control floating above every app |
| Settings panel | yes | thick | contextual, text-dense; grows out of the pill |
| Teach dialog | yes | thick | temporary text-entry overlay |
| Buttons, switch, keycap, badge | no | fills | never glass inside glass |
| Tray menu | no | native | system UI |

## Material (`vaarthai_app/glass.py`)

The system acrylic (`SetWindowCompositionAttribute`) blurs a window's whole
bounding **rectangle**, which shows as a square frosted slab around a rounded
pill, and neither `setMask` nor `SetWindowRgn` clips it on layered windows.
So glass is self-rendered:

1. Each glass window is excluded from capture (`WDA_EXCLUDEFROMCAPTURE`), so a
   screen grab of its own rectangle returns the desktop *behind* it.
2. That snapshot is blurred (1/12 downscale + 3×3 box + smooth upscale) and
   saturated ×1.35, resampled at 10 Hz, repaint skipped when unchanged.
3. Each surface paints: backdrop → ink tint at the tier's fill alpha → top
   sheen → gradient rim (bright top, faint Fresnel bottom). The host window
   paints a soft ink-coloured shadow underneath.

Fallback to a solid fill when Windows *Transparency effects* is off or capture
exclusion is unavailable. Trade-off: the pill doesn't appear in screenshots or
screen shares.

### Tokens (one knob per property)

| Token | Value | Note |
|---|---|---|
| `INK` | rgb(14,14,18) | tint + shadow colour, never pure black |
| `TIER_FILL.regular` | 0.66 | keeps 0.80-alpha text ≥ 4.5:1 over a white backdrop |
| `TIER_FILL.thick` | 0.80 | keeps 0.55-alpha captions ≥ 4.5:1 |
| `SATURATION` | 1.35 | 1.1–1.5 range; above 1.8 reads as candy |
| `RADIUS_SURFACE` | 22 px | panel/dialog; inner controls 22 − 16 padding = 6 px |
| Shadow | 22 px blur, +8 px y, 0.42 alpha | soft, atmospheric |
| Text | 0.95 primary, 0.80 muted, 0.55 captions | contrast floors, see `controls.py` |

## States

| State | Pill |
|---|---|
| Loading | pulsing mic badge, "Starting engine…" |
| Idle | "Hold Right Ctrl to talk"; ⋯ menu; pen if there's a result to teach against |
| Recording | red badge, live 9-bar waveform, red glow ring; latch adds a pulsing ring |
| Transcribing | "Transcribing…" + a quarter-arc orbiting the badge |
| Done | result text (bright) + flag + pen; lingers 1.6 s. Below 0.6 confidence: lingers 4 s and the pen turns amber (nudge) until taught or the next recording |
| Error | message; clears after 2.8 s unless the engine itself failed |
| Paused | window at 55 % opacity, "Paused" |
| Hotkey failed | "Hotkey unavailable — restart VaarthAI" replaces the idle hint (sticky) |

## Motion

- Settings panel opens **upward** out of the pill (downward only if the pill
  was dragged near the top of the screen); the pill never moves. 180 ms
  opacity fade — opacity-only, so it suits reduced-motion users too.
- No bounce, no decorative motion.
- The pill remembers where you dragged it (falls back to bottom centre if that
  spot is no longer on any screen).

## Typography

Segoe UI Variable Text (native Windows 11). 10 pt body, 7–8 pt captions, demibold
for small labels on glass.
