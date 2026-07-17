#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod fullscreen;
mod hotkeys;
mod inject;
mod settings;
mod sidecar;

use hotkeys::{parse_hotkey, HotkeyState};
use serde_json::json;
use sidecar::Sidecar;
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, ShortcutState};

struct AppState {
    sidecar: Sidecar,
    hotkeys: HotkeyState,
    paused: Mutex<bool>,
    fullscreen_paused: Mutex<bool>,
    settings: Mutex<settings::Settings>,
}

fn effective_paused(state: &AppState) -> bool {
    *state.paused.lock().unwrap() || *state.fullscreen_paused.lock().unwrap()
}

fn on_hotkey(app: &AppHandle, pressed: bool) {
    let state: State<AppState> = app.state();
    if effective_paused(&state) {
        return;
    }
    let cfg = state.settings.lock().unwrap().clone();
    let now = Instant::now();

    if pressed {
        let mut last = state.hotkeys.last_press.lock().unwrap();
        let is_double = last
            .map(|t| now.duration_since(t) < Duration::from_millis(cfg.double_tap_ms))
            .unwrap_or(false);
        *last = Some(now);
        *state.hotkeys.press_started.lock().unwrap() = Some(now);

        let mut toggle = state.hotkeys.toggle_active.lock().unwrap();
        if *toggle {
            // Any press while toggle-recording stops it.
            *toggle = false;
            state.sidecar.send("stop_recording");
            let _ = app.emit("mode", json!({"toggle": false}));
        } else if is_double {
            // Second tap of a double-tap: recording is already running; latch it.
            *toggle = true;
            let _ = app.emit("mode", json!({"toggle": true}));
        } else {
            state.sidecar.send("start_recording");
        }
    } else {
        let toggle = *state.hotkeys.toggle_active.lock().unwrap();
        if toggle {
            return; // latched: keep recording
        }
        let held = state
            .hotkeys
            .press_started
            .lock()
            .unwrap()
            .map(|t| now.duration_since(t))
            .unwrap_or_default();
        if held >= Duration::from_millis(cfg.tap_threshold_ms) {
            state.sidecar.send("stop_recording"); // push-to-talk end
        } else {
            // Lone short tap: wait for a possible second tap before cancelling.
            let app = app.clone();
            let wait = Duration::from_millis(cfg.double_tap_ms);
            std::thread::spawn(move || {
                std::thread::sleep(wait);
                let state: State<AppState> = app.state();
                let toggled = *state.hotkeys.toggle_active.lock().unwrap();
                let pressed_again = state
                    .hotkeys
                    .press_started
                    .lock()
                    .unwrap()
                    .map(|t| t.elapsed() < wait)
                    .unwrap_or(false);
                if !toggled && !pressed_again {
                    state.sidecar.send("cancel");
                    let _ = app.emit("mode", json!({"cancelled": true}));
                }
            });
        }
    }
}

fn register_hotkey(app: &AppHandle, key: &str) -> Result<(), String> {
    let shortcut = parse_hotkey(key).ok_or_else(|| format!("unparseable hotkey: {key}"))?;
    let gs = app.global_shortcut();
    gs.unregister_all().map_err(|e| e.to_string())?;
    gs.on_shortcut(shortcut, move |app, _sc, event| {
        on_hotkey(app, event.state() == ShortcutState::Pressed);
    })
    .map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
fn get_settings(state: State<AppState>) -> settings::Settings {
    state.settings.lock().unwrap().clone()
}

#[tauri::command]
fn set_hotkey(app: AppHandle, state: State<AppState>, key: String) -> Result<(), String> {
    register_hotkey(&app, &key)?;
    let mut cfg = state.settings.lock().unwrap();
    cfg.hotkey = key;
    settings::save(&cfg);
    Ok(())
}

#[tauri::command]
fn set_auto_pause(state: State<AppState>, enabled: bool) {
    let mut cfg = state.settings.lock().unwrap();
    cfg.auto_pause_fullscreen = enabled;
    settings::save(&cfg);
}

#[tauri::command]
fn set_paused(app: AppHandle, state: State<AppState>, paused: bool) {
    *state.paused.lock().unwrap() = paused;
    if paused {
        state.sidecar.send("cancel");
        *state.hotkeys.toggle_active.lock().unwrap() = false;
    }
    let _ = app.emit("paused", json!({"paused": paused}));
}

#[tauri::command]
fn is_paused(state: State<AppState>) -> bool {
    *state.paused.lock().unwrap()
}

#[tauri::command]
fn flag_last(state: State<AppState>, corrected: Option<String>) {
    state
        .sidecar
        .send_json(json!({"cmd": "flag_last", "corrected_text": corrected}));
}

fn main() {
    let cfg = settings::load();

    tauri::Builder::default()
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .manage(AppState {
            sidecar: Sidecar::new(),
            hotkeys: HotkeyState::new(),
            paused: Mutex::new(false),
            fullscreen_paused: Mutex::new(false),
            settings: Mutex::new(cfg.clone()),
        })
        .invoke_handler(tauri::generate_handler![
            get_settings,
            set_hotkey,
            set_auto_pause,
            set_paused,
            is_paused,
            flag_last
        ])
        .setup(move |app| {
            let handle = app.handle().clone();

            // Glass: acrylic backdrop so backdrop-filter has something real to blur.
            if let Some(window) = app.get_webview_window("widget") {
                #[cfg(target_os = "windows")]
                let _ = window_vibrancy::apply_acrylic(&window, Some((10, 10, 14, 60)));
            }

            // Tray icon + menu.
            let pause_item = MenuItem::with_id(app, "pause", "Pause dictation", true, None::<&str>)?;
            let settings_item = MenuItem::with_id(app, "settings", "Settings", true, None::<&str>)?;
            let quit_item = MenuItem::with_id(app, "quit", "Quit VaarthAI", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&pause_item, &settings_item, &quit_item])?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .menu(&menu)
                .show_menu_on_left_click(true)
                .on_menu_event(move |app, event| {
                    let state: State<AppState> = app.state();
                    match event.id.as_ref() {
                        "pause" => {
                            let now = !*state.paused.lock().unwrap();
                            set_paused(app.clone(), app.state(), now);
                        }
                        "settings" => {
                            let _ = app.emit("open-settings", json!({}));
                        }
                        "quit" => {
                            state.sidecar.kill();
                            app.exit(0);
                        }
                        _ => {}
                    }
                })
                .build(app)?;

            // Spawn the whisper sidecar.
            {
                let state: State<AppState> = handle.state();
                if let Err(e) = state.sidecar.spawn(handle.clone(), &cfg.model) {
                    let _ = handle.emit("sidecar", json!({"event":"error","message":e}));
                }
            }

            // Hotkey.
            if let Err(e) = register_hotkey(&handle, &cfg.hotkey) {
                let _ = handle.emit("sidecar", json!({"event":"error","message":e}));
            }

            // Fullscreen auto-pause poller.
            let poll_handle = handle.clone();
            std::thread::spawn(move || loop {
                std::thread::sleep(Duration::from_secs(2));
                let state: State<AppState> = poll_handle.state();
                let enabled = state.settings.lock().unwrap().auto_pause_fullscreen;
                let fs = enabled && fullscreen::foreground_is_fullscreen();
                let mut flag = state.fullscreen_paused.lock().unwrap();
                if *flag != fs {
                    *flag = fs;
                    let _ = poll_handle.emit("fullscreen-pause", json!({"active": fs}));
                }
            });

            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                let state: State<AppState> = window.state();
                state.sidecar.kill();
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running VaarthAI");
}
