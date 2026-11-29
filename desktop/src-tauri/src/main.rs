// The desktop shell: starts agent.exe --serve (the sidecar) on a free port, tells the page the
// port (api_port), and stops the sidecar when the app exits. The sidecar also exits on its own
// when this process is gone (LOMDA_PARENT_PID).
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::TcpListener;
use std::path::Path;
use std::sync::Mutex;

use tauri::{Manager, RunEvent};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

const FALLBACK_PORT: u16 = 8765;

struct Sidecar {
    port: u16,
    child: Mutex<Option<CommandChild>>,
}

#[tauri::command]
fn api_port(state: tauri::State<'_, Sidecar>) -> u16 {
    state.port
}

fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|listener| listener.local_addr())
        .map(|addr| addr.port())
        .unwrap_or(FALLBACK_PORT)
}

/// The OpenRouter key saved by the settings screen (settings.json in the app config folder).
fn saved_key(settings: &Path) -> Option<String> {
    let text = std::fs::read_to_string(settings).ok()?;
    let value: serde_json::Value = serde_json::from_str(&text).ok()?;
    let key = value.get("openrouter_api_key")?.as_str()?.trim().to_string();
    if key.is_empty() {
        None
    } else {
        Some(key)
    }
}

fn stop_sidecar(handle: &tauri::AppHandle) {
    if let Some(state) = handle.try_state::<Sidecar>() {
        if let Ok(mut guard) = state.child.lock() {
            if let Some(child) = guard.take() {
                let _ = child.kill();
            }
        }
    }
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            let port = free_port();
            let config_dir = app.path().app_config_dir()?;
            std::fs::create_dir_all(&config_dir)?;
            let settings = config_dir.join("settings.json");
            let port_text = port.to_string();
            let mut command = app
                .shell()
                .sidecar("agent")?
                .args(["--serve", "--port", port_text.as_str()])
                .env("LOMDA_SETTINGS_FILE", settings.to_string_lossy().to_string())
                .env("LOMDA_PARENT_PID", std::process::id().to_string());
            if let Some(key) = saved_key(&settings) {
                command = command.env("OPENROUTER_API_KEY", key);
            }
            let (mut events, child) = command.spawn()?;
            // Read the sidecar's output so its pipe never fills up and blocks it.
            tauri::async_runtime::spawn(async move {
                while let Some(event) = events.recv().await {
                    if let CommandEvent::Terminated(_) = event {
                        break;
                    }
                }
            });
            app.manage(Sidecar {
                port,
                child: Mutex::new(Some(child)),
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![api_port])
        .build(tauri::generate_context!())
        .expect("error while building the desktop app");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            stop_sidecar(handle);
        }
    });
}
