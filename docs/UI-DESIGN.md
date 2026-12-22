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
| Full window, dialogs | no | solid | content to read and edit |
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
| Loading | pulsing badge, "Loading speech model…" |
| Idle | "Hold Right Ctrl to talk"; pencil if there's a result to correct |
| Recording | red badge, live waveform, red ring. Hands-free first says how to stop |
| Transcribing | "Writing in English…", an arc orbiting the badge |
| Done | the text, 1.6 s. When the engine had to rescue a loop (confidence 0.3 or less): 4 s, amber pencil |
| Not typed | why, and a Copy button |
| Error | plain words; the tooltip says what to do next |
| Paused | "Dictation paused"; the glass stays solid, only the badge dims |

Red means recording, or something that can't be undone. Nothing else.

## Motion (`motion.py`)

One critically damped spring for everything: quick to start, never overshoots, and
interruptible, so a reversed hover continues from where it is. Hover 160/260 ms
in/out, press 80/220, text 260/140, panel 320/240. The panel grows out of the
pill, and the pill never moves. One shared timer runs only while something moves;
at rest there is none. With Windows "Animation effects" off, changes are instant.

## Full window (`window/`)

Opens from the pill or the tray. An ordinary, resizable, solid window: glass is for
floating controls, not for reading. Fully usable by keyboard, with accessible names.
It appears in screenshots; the pill doesn't.

## Words

Sentence case. Say what happened and what to do next; never show an exception.
Consent is explained next to the switch, never in a tooltip.

## Typography

Segoe UI Variable Text (native Windows 11). 10 pt body, 7–8 pt captions, demibold
for small labels on glass.
