use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    /// Hotkey code string, e.g. "ControlRight", "F9", or "Ctrl+Alt+KeyV".
    pub hotkey: String,
    pub auto_pause_fullscreen: bool,
    pub model: String,
    /// Hold shorter than this (ms) counts as a tap, not push-to-talk.
    pub tap_threshold_ms: u64,
    /// Second tap within this window (ms) enters/exits toggle mode.
    pub double_tap_ms: u64,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            hotkey: "ControlRight".into(),
            auto_pause_fullscreen: true,
            model: "large-v3".into(),
            tap_threshold_ms: 300,
            double_tap_ms: 400,
        }
    }
}

fn settings_path() -> PathBuf {
    let dir = dirs_config_dir().join("VaarthAI");
    let _ = fs::create_dir_all(&dir);
    dir.join("settings.json")
}

fn dirs_config_dir() -> PathBuf {
    std::env::var_os("APPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."))
}

pub fn load() -> Settings {
    fs::read_to_string(settings_path())
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

pub fn save(s: &Settings) {
    if let Ok(json) = serde_json::to_string_pretty(s) {
        let _ = fs::write(settings_path(), json);
    }
}
