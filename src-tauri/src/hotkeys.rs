//! Hotkey state machine: hold = push-to-talk, double-tap = toggle mode.
//!
//! Pressed  -> start recording immediately (low perceived latency).
//!             If this press is within double_tap_ms of the previous one, enter toggle mode.
//! Released -> in toggle mode: ignore (recording continues until next tap).
//!             held >= tap_threshold: push-to-talk end -> transcribe.
//!             held <  tap_threshold: lone tap -> cancel (unless it becomes a double-tap).

use std::sync::Mutex;
use std::time::Instant;
use tauri_plugin_global_shortcut::{Code, Modifiers, Shortcut};

pub struct HotkeyState {
    pub last_press: Mutex<Option<Instant>>,
    pub press_started: Mutex<Option<Instant>>,
    pub toggle_active: Mutex<bool>,
}

impl HotkeyState {
    pub fn new() -> Self {
        Self {
            last_press: Mutex::new(None),
            press_started: Mutex::new(None),
            toggle_active: Mutex::new(false),
        }
    }
}

/// Parse "ControlRight", "F9", or "Ctrl+Alt+KeyV" into a Shortcut.
pub fn parse_hotkey(s: &str) -> Option<Shortcut> {
    let parts: Vec<&str> = s.split('+').map(str::trim).collect();
    let mut mods = Modifiers::empty();
    let mut code: Option<Code> = None;
    for part in &parts {
        match part.to_ascii_lowercase().as_str() {
            "ctrl" | "control" => mods |= Modifiers::CONTROL,
            "alt" => mods |= Modifiers::ALT,
            "shift" => mods |= Modifiers::SHIFT,
            "win" | "super" | "meta" => mods |= Modifiers::SUPER,
            _ => code = parse_code(part),
        }
    }
    let code = code?;
    Some(Shortcut::new(
        if mods.is_empty() { None } else { Some(mods) },
        code,
    ))
}

fn parse_code(s: &str) -> Option<Code> {
    use Code::*;
    Some(match s {
        "ControlRight" => ControlRight,
        "ControlLeft" => ControlLeft,
        "AltRight" => AltRight,
        "ShiftRight" => ShiftRight,
        "Space" => Space,
        "CapsLock" => CapsLock,
        "ScrollLock" => ScrollLock,
        "Pause" => Pause,
        "Insert" => Insert,
        "Home" => Home,
        "End" => End,
        "PageUp" => PageUp,
        "PageDown" => PageDown,
        "NumpadAdd" => NumpadAdd,
        "NumpadSubtract" => NumpadSubtract,
        "NumpadMultiply" => NumpadMultiply,
        "NumpadDivide" => NumpadDivide,
        "Numpad0" => Numpad0,
        "F1" => F1, "F2" => F2, "F3" => F3, "F4" => F4,
        "F5" => F5, "F6" => F6, "F7" => F7, "F8" => F8,
        "F9" => F9, "F10" => F10, "F11" => F11, "F12" => F12,
        s if s.starts_with("Key") && s.len() == 4 => match s.chars().nth(3)? {
            'A' => KeyA, 'B' => KeyB, 'C' => KeyC, 'D' => KeyD, 'E' => KeyE,
            'F' => KeyF, 'G' => KeyG, 'H' => KeyH, 'I' => KeyI, 'J' => KeyJ,
            'K' => KeyK, 'L' => KeyL, 'M' => KeyM, 'N' => KeyN, 'O' => KeyO,
            'P' => KeyP, 'Q' => KeyQ, 'R' => KeyR, 'S' => KeyS, 'T' => KeyT,
            'U' => KeyU, 'V' => KeyV, 'W' => KeyW, 'X' => KeyX, 'Y' => KeyY,
            'Z' => KeyZ,
            _ => return None,
        },
        s if s.starts_with("Digit") && s.len() == 6 => match s.chars().nth(5)? {
            '0' => Digit0, '1' => Digit1, '2' => Digit2, '3' => Digit3, '4' => Digit4,
            '5' => Digit5, '6' => Digit6, '7' => Digit7, '8' => Digit8, '9' => Digit9,
            _ => return None,
        },
        _ => return None,
    })
}
