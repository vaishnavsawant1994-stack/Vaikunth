use reqwest::blocking::Client;
use serde::{Deserialize, Serialize};
use std::{
    net::{SocketAddr, TcpListener},
    process::{Child, Command, Stdio},
    sync::Mutex,
    thread,
    time::{Duration, Instant},
};
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Emitter, Manager, RunEvent, State, WindowEvent,
};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
use tauri_plugin_notification::NotificationExt;

struct Runtime(Mutex<RuntimeProcess>);
struct RuntimeProcess {
    child: Option<Child>,
    base_url: String,
    token: String,
}
#[derive(Serialize, Deserialize)]
struct SavedWindow {
    x: i32,
    y: i32,
    width: u32,
    height: u32,
}
impl Default for RuntimeProcess {
    fn default() -> Self {
        Self {
            child: None,
            base_url: String::new(),
            token: String::new(),
        }
    }
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct RuntimeConfig {
    api_base_url: String,
    token: String,
}

#[tauri::command]
fn desktop_runtime_config(runtime: State<'_, Runtime>) -> Result<RuntimeConfig, String> {
    let runtime = runtime.0.lock().map_err(|_| "Runtime state unavailable")?;
    Ok(RuntimeConfig {
        api_base_url: runtime.base_url.clone(),
        token: runtime.token.clone(),
    })
}

#[tauri::command]
fn desktop_status(runtime: State<'_, Runtime>) -> Result<bool, String> {
    let runtime = runtime.0.lock().map_err(|_| "Runtime state unavailable")?;
    let client = Client::builder()
        .timeout(Duration::from_secs(2))
        .no_proxy()
        .build()
        .map_err(|_| "HTTP client unavailable")?;
    let response = client
        .get(format!("{}/api/health", runtime.base_url))
        .header("X-Vaikunth-Token", &runtime.token)
        .send();
    Ok(response.map(|r| r.status().is_success()).unwrap_or(false))
}

#[tauri::command]
fn desktop_notify(app: tauri::AppHandle, title: String, body: String) -> Result<(), String> {
    if !notification_text_valid(&title, &body) {
        return Err("Notification text is empty or exceeds its size limit.".into());
    }
    app.notification()
        .builder()
        .title(title)
        .body(body)
        .show()
        .map_err(|_| "Windows notification could not be shown.".to_string())
}

fn notification_text_valid(title: &str, body: &str) -> bool {
    !title.trim().is_empty() && title.len() <= 120 && body.len() <= 500
}

fn fresh_token() -> String {
    uuid::Uuid::new_v4().to_string() + &uuid::Uuid::new_v4().to_string()
}

fn start_backend(app: &tauri::AppHandle) -> Result<RuntimeProcess, String> {
    #[cfg(debug_assertions)]
    let _ = app;
    let listener = TcpListener::bind("127.0.0.1:0")
        .map_err(|e| format!("Cannot reserve local runtime port: {e}"))?;
    let address: SocketAddr = listener.local_addr().map_err(|e| e.to_string())?;
    drop(listener);
    let token = fresh_token();
    let mut command;
    #[cfg(debug_assertions)]
    {
        let root = std::env::var("VAIKUNTH_PROJECT_ROOT").map_err(|_| {
            "Desktop development must start through scripts/start-desktop-dev.ps1".to_string()
        })?;
        let python = std::env::var("VAIKUNTH_PYTHON")
            .unwrap_or_else(|_| format!("{root}\\.venv\\Scripts\\python.exe"));
        command = Command::new(python);
        command
            .args([
                "-m",
                "backend.desktop_runtime",
                "--port",
                &address.port().to_string(),
            ])
            .current_dir(root);
    }
    #[cfg(not(debug_assertions))]
    {
        let resource_dir = app.path().resource_dir().map_err(|e| e.to_string())?;
        // Tauri's NSIS bundle flattens directory resources, while development
        // builds retain the source directory structure. Check both layouts.
        let executable_dir = std::env::current_exe()
            .ok()
            .and_then(|path| path.parent().map(std::path::Path::to_path_buf));
        let mut candidates = vec![
            resource_dir.join("backend").join("VaikunthBackend.exe"),
            resource_dir.join("VaikunthBackend.exe"),
        ];
        if let Some(executable_dir) = executable_dir {
            candidates.push(
                executable_dir
                    .join("resources")
                    .join("backend")
                    .join("VaikunthBackend.exe"),
            );
            candidates.push(executable_dir.join("resources").join("VaikunthBackend.exe"));
        }
        let backend = candidates
            .iter()
            .find(|candidate| candidate.is_file())
            .cloned()
            .ok_or_else(|| {
                format!(
                    "Packaged Vaikunth backend was not found. Checked: {}",
                    candidates
                        .iter()
                        .map(|path| path.display().to_string())
                        .collect::<Vec<_>>()
                        .join("; ")
                )
            })?;
        command = Command::new(backend);
        command.args(["--port", &address.port().to_string()]);
    }
    let log_dir = std::env::var("VAIKUNTH_RUNTIME_LOG_DIR")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|_| {
            std::path::PathBuf::from(std::env::var("APPDATA").unwrap_or_default())
                .join("Vaikunth")
                .join("logs")
        });
    std::fs::create_dir_all(&log_dir)
        .map_err(|e| format!("Cannot create local runtime log directory: {e}"))?;
    let log = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(log_dir.join("backend.log"))
        .map_err(|e| format!("Cannot open backend log: {e}"))?;
    let error_log = log
        .try_clone()
        .map_err(|e| format!("Cannot open backend error log: {e}"))?;
    let child = command
        .env("VAIKUNTH_RUNTIME_TOKEN", &token)
        .env(
            "VAIKUNTH_ALLOWED_ORIGIN",
            if cfg!(debug_assertions) {
                "http://127.0.0.1:5173"
            } else {
                "http://tauri.localhost"
            },
        )
        .env("VAIKUNTH_RUNTIME_MODE", "desktop")
        .env(
            "VAIKUNTH_MODEL",
            std::env::var("VAIKUNTH_MODEL").unwrap_or_else(|_| "llama3.2:latest".into()),
        )
        .stdin(Stdio::null())
        .stdout(Stdio::from(log))
        .stderr(Stdio::from(error_log))
        .spawn()
        .map_err(|e| format!("Could not start local Vaikunth backend: {e}"))?;
    let base_url = format!("http://127.0.0.1:{}", address.port());
    let client = Client::builder()
        .timeout(Duration::from_secs(2))
        .no_proxy()
        .build()
        .map_err(|e| e.to_string())?;
    let deadline = Instant::now() + Duration::from_secs(45);
    while Instant::now() < deadline {
        if let Ok(response) = client
            .get(format!("{base_url}/api/desktop/ready"))
            .header("X-Vaikunth-Token", &token)
            .send()
        {
            if response.status().is_success() {
                return Ok(RuntimeProcess {
                    child: Some(child),
                    base_url,
                    token,
                });
            }
        }
        thread::sleep(Duration::from_millis(250));
    }
    let mut child = child;
    let _ = child.kill();
    let _ = child.wait();
    Err(
        "Vaikunth backend did not become ready within 45 seconds. Check the local runtime logs."
            .into(),
    )
}

fn stop_backend(runtime: &Runtime) {
    if let Ok(mut runtime) = runtime.0.lock() {
        if let Some(mut child) = runtime.child.take() {
            let _ = Client::builder()
                .timeout(Duration::from_secs(2))
                .no_proxy()
                .build()
                .and_then(|client| {
                    client
                        .post(format!("{}/api/desktop/shutdown", runtime.base_url))
                        .header("X-Vaikunth-Token", &runtime.token)
                        .send()
                });
            let deadline = Instant::now() + Duration::from_secs(5);
            while Instant::now() < deadline {
                if child.try_wait().ok().flatten().is_some() {
                    return;
                }
                thread::sleep(Duration::from_millis(100));
            }
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

fn window_state_file(app: &tauri::AppHandle) -> Option<std::path::PathBuf> {
    app.path()
        .app_config_dir()
        .ok()
        .map(|p| p.join("window-state.json"))
}

fn restore_window(app: &tauri::AppHandle) {
    let Some(path) = window_state_file(app) else {
        return;
    };
    let Ok(saved) = std::fs::read(&path).and_then(|bytes| {
        serde_json::from_slice::<SavedWindow>(&bytes).map_err(std::io::Error::other)
    }) else {
        return;
    };
    let Some(window) = app.get_webview_window("main") else {
        return;
    };
    let on_screen = window
        .available_monitors()
        .map(|monitors| {
            monitors.iter().any(|m| {
                let p = m.position();
                let s = m.size();
                saved.x >= p.x
                    && saved.y >= p.y
                    && saved.x < p.x + s.width as i32
                    && saved.y < p.y + s.height as i32
            })
        })
        .unwrap_or(false);
    if on_screen {
        let _ = window.set_size(tauri::PhysicalSize::new(
            saved.width.max(900),
            saved.height.max(650),
        ));
        let _ = window.set_position(tauri::PhysicalPosition::new(saved.x, saved.y));
    } else {
        let _ = window.center();
    }
}

fn persist_window(app: &tauri::AppHandle, label: &str) {
    let (Some(path), Some(window)) = (window_state_file(app), app.get_webview_window(label)) else {
        return;
    };
    let (Ok(position), Ok(size)) = (window.outer_position(), window.outer_size()) else {
        return;
    };
    if let Some(parent) = path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    if let Ok(bytes) = serde_json::to_vec(&SavedWindow {
        x: position.x,
        y: position.y,
        width: size.width,
        height: size.height,
    }) {
        let temp = path.with_extension("tmp");
        if std::fs::write(&temp, bytes).is_ok() {
            let _ = std::fs::rename(temp, path);
        }
    }
}

fn emit_action(app: &tauri::AppHandle, action: &str) {
    if let Some(window) = app.get_webview_window("main") {
        if action == "toggle" && window.is_visible().unwrap_or(false) {
            let _ = window.hide();
            return;
        }
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
        let _ = window.emit("desktop-action", action);
    }
}

pub fn run() {
    let shortcut = Shortcut::new(
        Some(Modifiers::CONTROL | Modifiers::ALT | Modifiers::SHIFT),
        Code::KeyV,
    );
    let app = tauri::Builder::default()
        .manage(Runtime(Mutex::new(RuntimeProcess::default())))
        .plugin(tauri_plugin_notification::init())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, shortcut, event| {
                    if shortcut.matches(
                        Modifiers::CONTROL | Modifiers::ALT | Modifiers::SHIFT,
                        Code::KeyV,
                    ) && event.state() == ShortcutState::Pressed
                    {
                        emit_action(app, "toggle");
                    }
                })
                .build(),
        )
        .invoke_handler(tauri::generate_handler![
            desktop_runtime_config,
            desktop_status,
            desktop_notify
        ])
        .setup(move |app| {
            let runtime = start_backend(app.handle()).map_err(std::io::Error::other)?;
            if let Ok(mut state) = app.state::<Runtime>().0.lock() {
                *state = runtime;
            }
            restore_window(app.handle());
            let open = MenuItem::with_id(app, "open", "Open Vaikunth", true, None::<&str>)?;
            let new_chat = MenuItem::with_id(app, "new-chat", "New Chat", true, None::<&str>)?;
            let search = MenuItem::with_id(app, "search", "Search", true, None::<&str>)?;
            let today = MenuItem::with_id(app, "today", "Open Today", true, None::<&str>)?;
            let settings = MenuItem::with_id(app, "settings", "Settings", true, None::<&str>)?;
            let runtime_status = MenuItem::with_id(
                app,
                "runtime-status",
                "Backend: Connected",
                false,
                None::<&str>,
            )?;
            let stop = MenuItem::with_id(
                app,
                "stop-capture",
                "Stop Audio and Visual Capture",
                true,
                None::<&str>,
            )?;
            let exit = MenuItem::with_id(app, "exit", "Exit Vaikunth", true, None::<&str>)?;
            let menu = Menu::with_items(
                app,
                &[
                    &open,
                    &new_chat,
                    &search,
                    &today,
                    &settings,
                    &runtime_status,
                    &stop,
                    &exit,
                ],
            )?;
            let icon = app
                .default_window_icon()
                .cloned()
                .ok_or_else(|| std::io::Error::other("Application tray icon is missing"))?;
            TrayIconBuilder::new()
                .icon(icon)
                .menu(&menu)
                .tooltip("Vaikunth Desktop")
                .on_menu_event(|app, event| match event.id().as_ref() {
                    "exit" => app.exit(0),
                    "new-chat" => emit_action(app, "new-chat"),
                    "search" => emit_action(app, "search"),
                    "today" => emit_action(app, "today"),
                    "settings" => emit_action(app, "settings"),
                    "stop-capture" => emit_action(app, "stop-capture"),
                    _ => emit_action(app, "open"),
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        emit_action(tray.app_handle(), "toggle");
                    }
                })
                .build(app)?;
            if app.global_shortcut().register(shortcut).is_err() {
                let _ = app.emit(
                    "desktop-shortcut-status",
                    "Ctrl+Alt+Shift+V is busy; the shortcut was not registered.",
                );
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building Vaikunth Desktop");
    app.run(|app, event| match event {
        RunEvent::Exit => {
            if let Some(runtime) = app.try_state::<Runtime>() {
                stop_backend(&runtime);
            }
        }
        RunEvent::WindowEvent {
            label,
            event: WindowEvent::Moved(_) | WindowEvent::Resized(_),
            ..
        } => persist_window(app, &label),
        _ => {}
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_are_randomized_per_runtime() {
        let first = fresh_token();
        let second = fresh_token();
        assert_eq!(first.len(), 72);
        assert_ne!(first, second);
    }

    #[test]
    fn notifications_reject_empty_and_oversized_content() {
        assert!(notification_text_valid("Vaikunth", "A reminder is due."));
        assert!(!notification_text_valid("  ", "body"));
        assert!(!notification_text_valid("x".repeat(121).as_str(), "body"));
        assert!(!notification_text_valid("title", "x".repeat(501).as_str()));
    }
}
