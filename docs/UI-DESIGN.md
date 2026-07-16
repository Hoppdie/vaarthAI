# UI Design — Glass Widget

A single floating pill, Apple-grade glassmorphism. It is a *status instrument*, not an app window: no chrome, no buttons in the idle path, never steals focus.

## Window (Tauri)

- Frameless, transparent, always-on-top, skip-taskbar, non-activating (never takes keyboard focus from the target app).
- Default position: bottom-center, ~24px above the taskbar. Draggable; position persisted.
- Size: idle pill ~56×56px (dot) → expands horizontally to ~280×64px while active.

## Glass recipe

True glassmorphism = layered translucency, not just opacity.

```css
background: rgba(255, 255, 255, 0.08);          /* dark-mode base */
backdrop-filter: blur(24px) saturate(180%);
border: 1px solid rgba(255, 255, 255, 0.18);    /* hairline */
border-radius: 32px;
box-shadow:
  0 8px 32px rgba(0, 0, 0, 0.35),               /* depth */
  inset 0 1px 0 rgba(255, 255, 255, 0.25);      /* top bevel highlight */
```

- Light mode variant: `rgba(255,255,255,0.55)` base, softer shadow.
- Subtle top-edge specular gradient overlay for the "wet glass" look.
- Respect Windows accent color for the active-state glow (optional setting).
- Note: `backdrop-filter` blurs the *desktop behind* only if the Tauri window uses acrylic/mica backdrop (`window-vibrancy` crate on Windows). Use acrylic; CSS blur alone can't sample the screen behind a transparent window.

## States

| State | Visual | Motion |
|---|---|---|
| **Idle** | small glass dot with faint mic glyph, 60% opacity | breathing opacity pulse, 4s cycle |
| **Recording** | pill expands; live waveform bars driven by `level` events (~10Hz) | spring expand (300ms, overshoot 1.05); bars animate with RMS |
| **Transcribing** | waveform morphs into shimmer/indeterminate sweep | continuous sweep, no spinner |
| **Done** | typed text preview flashes in pill (~1.2s), then collapse | fade+collapse to idle |
| **Error** | pill tints red-glass, short message | gentle shake, auto-dismiss 3s |
| **Reconnecting** | amber tint, "restarting engine…" | slow pulse |

All transitions spring-based (CSS `linear()` spring or WAAPI), 250–350ms. Nothing snaps.

## Micro-interactions

- Hover (idle): opacity → 100%, slight scale 1.06, reveals tiny pause + settings glyphs.
- "Flag as wrong" (Phase 3): small ⚑ glyph visible during the Done flash; click flags the last utterance.
- Toggle-mode active: thin animated ring around the pill so you can't forget it's recording.

## Typography & color

- Font: `Segoe UI Variable` (native Windows 11), text 13px, preview text max 1 line ellipsized.
- Text: white 90% on dark glass; near-black 85% on light glass.
- Accent (recording): iOS-ish red-orange `#FF453A` for the waveform; transcribing sweep in cool white.

## Non-goals

No dashboard window in v1 (settings live in the tray menu), no themes beyond light/dark auto, no click-through configuration.
