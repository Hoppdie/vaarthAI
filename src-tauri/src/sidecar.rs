//! Spawn and talk to the Python sidecar over line-delimited JSON stdio.

use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Mutex;
use tauri::{AppHandle, Emitter};

pub struct Sidecar {
    stdin: Mutex<Option<ChildStdin>>,
    child: Mutex<Option<Child>>,
}

/// Walk up from the exe looking for `sidecar/.venv/Scripts/python.exe` (repo layout).
fn find_sidecar_python() -> Option<PathBuf> {
    let mut dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    for _ in 0..6 {
        let candidate = dir.join("sidecar").join(".venv").join("Scripts").join("python.exe");
        if candidate.exists() {
            return Some(candidate);
        }
        dir = dir.parent()?.to_path_buf();
    }
    None
}

impl Sidecar {
    pub fn new() -> Self {
        Self {
            stdin: Mutex::new(None),
            child: Mutex::new(None),
        }
    }

    pub fn spawn(&self, app: AppHandle, model: &str) -> Result<(), String> {
        let python = find_sidecar_python().ok_or("sidecar python not found (expected sidecar/.venv)")?;
        let mut child = Command::new(&python)
            .args(["-m", "vaarthai_sidecar.server", "--model", model])
            .current_dir(python.parent().unwrap().parent().unwrap().parent().unwrap())
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .creation_flags_no_window()
            .spawn()
            .map_err(|e| format!("spawn sidecar: {e}"))?;

        let stdout = child.stdout.take().ok_or("no sidecar stdout")?;
        *self.stdin.lock().unwrap() = child.stdin.take();
        *self.child.lock().unwrap() = Some(child);

        std::thread::spawn(move || {
            let reader = BufReader::new(stdout);
            for line in reader.lines().map_while(Result::ok) {
                if let Ok(evt) = serde_json::from_str::<Value>(&line) {
                    let kind = evt.get("event").and_then(|e| e.as_str()).unwrap_or("");
                    if kind == "result" {
                        if let Some(text) = evt.get("text").and_then(|t| t.as_str()) {
                            if !text.is_empty() {
                                if let Err(e) = crate::inject::type_text(text) {
                                    let _ = app.emit("sidecar", json!({"event":"error","message":e}));
                                }
                            }
                        }
                    }
                    let _ = app.emit("sidecar", evt);
                }
            }
            let _ = app.emit("sidecar", json!({"event":"died"}));
        });
        Ok(())
    }

    pub fn send(&self, cmd: &str) {
        self.send_json(json!({"cmd": cmd}));
    }

    pub fn send_json(&self, msg: Value) {
        if let Some(stdin) = self.stdin.lock().unwrap().as_mut() {
            let _ = writeln!(stdin, "{msg}");
            let _ = stdin.flush();
        }
    }

    pub fn kill(&self) {
        self.send("shutdown");
        if let Some(mut child) = self.child.lock().unwrap().take() {
            std::thread::sleep(std::time::Duration::from_millis(300));
            let _ = child.kill();
        }
    }
}

trait NoWindow {
    fn creation_flags_no_window(&mut self) -> &mut Self;
}

impl NoWindow for Command {
    fn creation_flags_no_window(&mut self) -> &mut Self {
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            self.creation_flags(0x0800_0000) // CREATE_NO_WINDOW
        }
        #[cfg(not(windows))]
        self
    }
}
