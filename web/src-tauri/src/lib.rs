use reqwest::blocking::Client;
use reqwest::Client as AsyncClient;
use serde::{Deserialize, Serialize};
use std::{
    collections::HashMap,
    ffi::OsString,
    net::{SocketAddr, TcpListener},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        Mutex,
    },
    thread,
    time::{Duration, Instant},
};
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Emitter, Manager, RunEvent, State, WebviewUrl, WebviewWindow, WebviewWindowBuilder,
    WindowEvent,
};

// Wry disables WebView2's out-of-process browser UI by default. On Windows,
// that UI owns the user-visible getDisplayMedia source picker. Keep the picker
// available in app-created WebViews while preserving Wry's other default
// feature restrictions and autoplay behavior.
#[cfg(target_os = "windows")]
const WINDOWS_SCREEN_CAPTURE_BROWSER_ARGS: &str = "--enable-features=msWebOOUI --disable-features=msPdfOOUI,msSmartScreenProtection --autoplay-policy=no-user-gesture-required";
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
#[cfg(not(target_os = "windows"))]
use tauri_plugin_notification::NotificationExt;

struct Runtime(Mutex<RuntimeProcess>);
struct MiniWindowCloseAuthorization(AtomicBool);
struct DetachedChatSessionLock(Mutex<()>);
struct DesktopShutdownRequested(AtomicBool);
struct KeepRemindersInTray(AtomicBool);
struct DetachedChatDrafts(Mutex<HashMap<String, (String, Instant)>>);
#[derive(Clone, Serialize)]
struct DockedChatEvent {
    chat_id: String,
    draft: String,
}
const DETACHED_CHAT_DRAFT_TTL: Duration = Duration::from_secs(60);

fn pending_detached_chat_draft(
    entries: &mut HashMap<String, (String, Instant)>,
    id: &str,
) -> Option<String> {
    entries.retain(|_, (_, created)| created.elapsed() < DETACHED_CHAT_DRAFT_TTL);
    entries.get(id).map(|(draft, _)| draft.clone())
}

fn acknowledge_detached_chat_draft(
    entries: &mut HashMap<String, (String, Instant)>,
    id: &str,
) -> bool {
    entries.retain(|_, (_, created)| created.elapsed() < DETACHED_CHAT_DRAFT_TTL);
    entries.remove(id).is_some()
}

fn resolve_qa_profile_root(raw: Option<OsString>) -> Result<Option<PathBuf>, String> {
    let Some(raw) = raw else {
        return Ok(None);
    };
    let path = PathBuf::from(raw);
    if !path.is_absolute()
        || path.components().any(|component| {
            matches!(
                component,
                std::path::Component::CurDir | std::path::Component::ParentDir
            )
        })
    {
        return Err("VAIKUNTH_QA_PROFILE_ROOT must be a clean absolute path.".into());
    }
    #[cfg(windows)]
    if !matches!(
        path.components().next(),
        Some(std::path::Component::Prefix(prefix))
            if matches!(prefix.kind(), std::path::Prefix::Disk(_))
    ) {
        return Err("VAIKUNTH_QA_PROFILE_ROOT must be on a local Windows drive.".into());
    }
    Ok(Some(path))
}

fn context_with_qa_profile(
    mut context: tauri::Context<tauri::Wry>,
    profile_root: Option<OsString>,
) -> Result<tauri::Context<tauri::Wry>, String> {
    let Some(root) = resolve_qa_profile_root(profile_root)? else {
        return Ok(context);
    };
    std::fs::create_dir_all(&root)
        .map_err(|error| format!("Could not create isolated QA profile root: {error}"))?;
    context.config_mut().app.app_directories_override =
        Some(tauri::utils::config::AppDirectoriesOverride::Root(root));
    Ok(context)
}
struct RuntimeProcess {
    child: Option<Child>,
    base_url: String,
    token: String,
}
#[derive(Serialize, Deserialize, Debug, PartialEq, Eq)]
struct SavedWindow {
    x: i32,
    y: i32,
    width: u32,
    height: u32,
}

#[derive(Serialize, Deserialize, Debug, PartialEq, Eq)]
struct MiniWindowState {
    geometry: SavedWindow,
    always_on_top: bool,
}

fn mini_window_state_from(path: &Path) -> Option<MiniWindowState> {
    let bytes = std::fs::read(path).ok()?;
    serde_json::from_slice(&bytes).ok()
}

fn mini_window_initial_always_on_top(saved: Option<&MiniWindowState>) -> bool {
    saved.is_some_and(|state| state.always_on_top)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct MonitorBounds {
    x: i32,
    y: i32,
    width: u32,
    height: u32,
}

fn monitor_work_area_bounds(monitor: &tauri::Monitor) -> MonitorBounds {
    let area = monitor.work_area();
    MonitorBounds {
        x: area.position.x,
        y: area.position.y,
        width: area.size.width,
        height: area.size.height,
    }
}

fn select_saved_monitor_index(
    saved: &SavedWindow,
    monitors: &[MonitorBounds],
    primary_index: Option<usize>,
) -> Option<usize> {
    let contains_origin = |monitor: &MonitorBounds| {
        let right = monitor
            .x
            .saturating_add(i32::try_from(monitor.width).unwrap_or(i32::MAX));
        let bottom = monitor
            .y
            .saturating_add(i32::try_from(monitor.height).unwrap_or(i32::MAX));
        saved.x >= monitor.x && saved.y >= monitor.y && saved.x < right && saved.y < bottom
    };
    monitors
        .iter()
        .position(contains_origin)
        .or_else(|| primary_index.filter(|index| *index < monitors.len()))
        .or_else(|| (!monitors.is_empty()).then_some(0))
}

fn fit_saved_window(
    saved: &SavedWindow,
    monitor_x: i32,
    monitor_y: i32,
    monitor_width: u32,
    monitor_height: u32,
) -> Option<SavedWindow> {
    fit_saved_window_with_minimum(
        saved,
        monitor_x,
        monitor_y,
        monitor_width,
        monitor_height,
        900,
        650,
    )
}

fn fit_saved_window_with_minimum(
    saved: &SavedWindow,
    monitor_x: i32,
    monitor_y: i32,
    monitor_width: u32,
    monitor_height: u32,
    minimum_width: u32,
    minimum_height: u32,
) -> Option<SavedWindow> {
    if monitor_width == 0 || monitor_height == 0 {
        return None;
    }

    let width = saved
        .width
        .clamp(minimum_width.min(monitor_width), monitor_width);
    let height = saved
        .height
        .clamp(minimum_height.min(monitor_height), monitor_height);
    let width_i32 = i32::try_from(width).unwrap_or(i32::MAX);
    let height_i32 = i32::try_from(height).unwrap_or(i32::MAX);
    let monitor_right = monitor_x.saturating_add(i32::try_from(monitor_width).unwrap_or(i32::MAX));
    let monitor_bottom =
        monitor_y.saturating_add(i32::try_from(monitor_height).unwrap_or(i32::MAX));

    Some(SavedWindow {
        x: saved
            .x
            .clamp(monitor_x, monitor_right.saturating_sub(width_i32)),
        y: saved
            .y
            .clamp(monitor_y, monitor_bottom.saturating_sub(height_i32)),
        width,
        height,
    })
}

fn inner_size_for_saved_outer_size(
    outer_width: u32,
    outer_height: u32,
    frame_width: u32,
    frame_height: u32,
) -> (u32, u32) {
    (
        outer_width.saturating_sub(frame_width).max(1),
        outer_height.saturating_sub(frame_height).max(1),
    )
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
    detached_chat_id: Option<String>,
    detached_chat_draft: Option<String>,
    keep_reminders_in_tray: bool,
}

#[tauri::command]
fn desktop_runtime_config(
    window: WebviewWindow,
    runtime: State<'_, Runtime>,
    keep_reminders: State<'_, KeepRemindersInTray>,
    drafts: State<'_, DetachedChatDrafts>,
) -> Result<RuntimeConfig, String> {
    let runtime = runtime.0.lock().map_err(|_| "Runtime state unavailable")?;
    let detached_chat_id = detached_chat_id_from_label(window.label());
    let detached_chat_draft = detached_chat_id.as_ref().and_then(|id| {
        drafts
            .0
            .lock()
            .ok()
            .and_then(|mut entries| pending_detached_chat_draft(&mut entries, id))
    });
    Ok(RuntimeConfig {
        api_base_url: runtime.base_url.clone(),
        token: runtime.token.clone(),
        detached_chat_id,
        detached_chat_draft,
        keep_reminders_in_tray: keep_reminders.0.load(Ordering::Acquire),
    })
}

#[tauri::command]
fn desktop_ack_detached_chat_draft(
    window: WebviewWindow,
    drafts: State<'_, DetachedChatDrafts>,
    chat_id: String,
) -> Result<(), String> {
    if !detached_chat_draft_ack_allowed(window.label(), &chat_id) {
        return Err(
            "A detached Chat can acknowledge only its own canonical conversation draft.".into(),
        );
    }
    let window_id = detached_chat_id_from_label(window.label())
        .ok_or_else(|| "Only a detached Chat can acknowledge its transferred draft.".to_string())?;
    let mut entries = drafts
        .0
        .lock()
        .map_err(|_| "Detached Chat draft transfer is unavailable.".to_string())?;
    acknowledge_detached_chat_draft(&mut entries, &window_id);
    Ok(())
}

fn keep_reminders_in_tray_file(
    app_config_dir: Option<std::path::PathBuf>,
    override_dir: Option<std::path::PathBuf>,
) -> Option<std::path::PathBuf> {
    override_dir
        .filter(|path| path.is_absolute())
        .or(app_config_dir)
        .map(|directory| directory.join("keep-reminders-in-tray.json"))
}

fn read_keep_reminders_in_tray(path: Option<&std::path::Path>) -> bool {
    path.and_then(|path| std::fs::read_to_string(path).ok())
        .and_then(|value| serde_json::from_str::<bool>(&value).ok())
        .unwrap_or(false)
}

fn write_keep_reminders_in_tray(path: &std::path::Path, enabled: bool) -> Result<(), String> {
    let parent = path.parent().ok_or("Desktop preference path is invalid")?;
    std::fs::create_dir_all(parent).map_err(|_| "Desktop preference directory is unavailable")?;
    let value =
        serde_json::to_vec(&enabled).map_err(|_| "Desktop preference could not be encoded")?;
    std::fs::write(path, value).map_err(|_| "Desktop preference could not be saved".to_string())
}

fn desktop_background_preference_file(app: &tauri::AppHandle) -> Option<std::path::PathBuf> {
    let config_dir = app.path().app_config_dir().ok();
    let override_dir = std::env::var_os("VAIKUNTH_WINDOW_STATE_DIR").map(std::path::PathBuf::from);
    keep_reminders_in_tray_file(config_dir, override_dir)
}

#[tauri::command]
fn desktop_set_keep_reminders_in_tray(
    app: tauri::AppHandle,
    state: State<'_, KeepRemindersInTray>,
    enabled: bool,
) -> Result<(), String> {
    let path = desktop_background_preference_file(&app)
        .ok_or("Desktop preference directory is unavailable")?;
    write_keep_reminders_in_tray(&path, enabled)?;
    state.0.store(enabled, Ordering::Release);
    Ok(())
}

fn detached_chat_id_from_label(label: &str) -> Option<String> {
    let id = label.strip_prefix("detached-chat-")?;
    uuid::Uuid::parse_str(id)
        .ok()
        .map(|parsed| parsed.to_string())
}

fn detached_chat_cleanup_id_on_destroy(
    label: &str,
    app_shutdown_requested: bool,
) -> Option<String> {
    if app_shutdown_requested {
        return None;
    }
    detached_chat_id_from_label(label)
}

fn run_on_main_thread<T, F>(app: &tauri::AppHandle, task: F) -> Result<T, String>
where
    T: Send + 'static,
    F: FnOnce() -> T + Send + 'static,
{
    let (sender, receiver) = std::sync::mpsc::sync_channel(1);
    app.run_on_main_thread(move || {
        let _ = sender.send(task());
    })
    .map_err(|error| format!("Could not schedule native window creation: {error}"))?;
    receiver
        .recv_timeout(Duration::from_secs(15))
        .map_err(|_| "Timed out waiting for native window creation.".to_string())
}

fn detached_chat_draft_ack_allowed(window_label: &str, requested_id: &str) -> bool {
    let Some(window_id) = detached_chat_id_from_label(window_label) else {
        return false;
    };
    let Ok(requested_id) = uuid::Uuid::parse_str(requested_id) else {
        return false;
    };
    window_id == requested_id.to_string()
}

#[tauri::command]
fn desktop_open_detached_chat_ids(app: tauri::AppHandle) -> Vec<String> {
    detached_chat_ids_from_labels(app.webview_windows().keys().map(String::as_str))
}

fn detached_chat_ids_from_labels<'a>(labels: impl IntoIterator<Item = &'a str>) -> Vec<String> {
    let mut ids: Vec<String> = labels
        .into_iter()
        .filter_map(detached_chat_id_from_label)
        .collect();
    ids.sort();
    ids
}

fn dockable_chat_id_for_label(label: &str, requested_id: &str) -> Option<String> {
    let id = uuid::Uuid::parse_str(requested_id).ok()?.to_string();
    (detached_chat_id_from_label(label).as_deref() == Some(id.as_str())).then_some(id)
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

fn detached_chat_record_allowed(record: &serde_json::Value) -> bool {
    let Some(meta) = record.get("meta") else {
        return false;
    };
    !meta
        .get("archived")
        .and_then(serde_json::Value::as_bool)
        .unwrap_or(false)
        && !meta
            .get("deleted")
            .and_then(serde_json::Value::as_bool)
            .unwrap_or(false)
        && meta.get("temporary").and_then(serde_json::Value::as_bool) != Some(true)
        && meta
            .get("folder")
            .and_then(serde_json::Value::as_str)
            .unwrap_or("")
            .is_empty()
        && meta
            .get("project")
            .and_then(serde_json::Value::as_str)
            .unwrap_or("")
            .is_empty()
        && meta
            .get("task")
            .and_then(serde_json::Value::as_str)
            .unwrap_or("")
            .is_empty()
        && record
            .get("id")
            .and_then(serde_json::Value::as_str)
            .and_then(|id| uuid::Uuid::parse_str(id).ok())
            .is_some()
}

#[tauri::command]
async fn desktop_open_chat_window(
    app: tauri::AppHandle,
    runtime: State<'_, Runtime>,
    drafts: State<'_, DetachedChatDrafts>,
    chat_id: String,
    draft: Option<String>,
) -> Result<(), String> {
    let id = uuid::Uuid::parse_str(&chat_id)
        .map_err(|_| "A saved conversation ID is required.".to_string())?
        .to_string();
    let draft = draft.unwrap_or_default();
    if draft.encode_utf16().count() > 12_000 {
        return Err("The detached Chat draft is too large to transfer safely.".into());
    }
    let (base_url, token) = {
        let state = runtime.0.lock().map_err(|_| "Runtime state unavailable")?;
        (state.base_url.clone(), state.token.clone())
    };
    let client = AsyncClient::builder()
        .timeout(Duration::from_secs(3))
        .no_proxy()
        .build()
        .map_err(|_| "HTTP client unavailable")?;
    let response = client
        .get(format!(
            "{base_url}/api/chat-workspace/chats/{id}?include_messages=false"
        ))
        .header("X-Vaikunth-Token", &token)
        .send()
        .await
        .map_err(|_| "Saved conversation could not be checked.".to_string())?;
    if !response.status().is_success() {
        if response.status().as_u16() == 403 || response.status().as_u16() == 404 {
            let _ = update_detached_chat_session(&app, &id, false);
        }
        return Err("Only an existing saved conversation can open in a detached window.".into());
    }
    let record: serde_json::Value = response
        .json()
        .await
        .map_err(|_| "Saved conversation metadata is invalid.".to_string())?;
    if !detached_chat_record_allowed(&record) {
        let _ = update_detached_chat_session(&app, &id, false);
        return Err("Temporary, archived, deleted, or folder-scoped conversations cannot open in a detached window.".into());
    }
    let label = format!("detached-chat-{id}");
    if let Some(window) = app.get_webview_window(&label) {
        if !draft.is_empty() {
            return Err("That conversation already has a detached window. Keep this draft in the current pane or move it after closing the other window.".into());
        }
        update_detached_chat_session(&app, &id, true)?;
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
        return Ok(());
    }
    if app
        .webview_windows()
        .keys()
        .filter(|existing| existing.starts_with("detached-chat-"))
        .count()
        >= 8
    {
        return Err(
            "Close a detached Chat window before opening another; at most eight are supported."
                .into(),
        );
    }
    let title = record
        .get("title")
        .and_then(serde_json::Value::as_str)
        .unwrap_or("Chat")
        .chars()
        .filter(|character| !character.is_control())
        .take(80)
        .collect::<String>();
    if !draft.is_empty() {
        drafts
            .0
            .lock()
            .map_err(|_| "Detached Chat draft transfer is unavailable.".to_string())?
            .insert(id.clone(), (draft, Instant::now()));
    }
    if let Err(error) = update_detached_chat_session(&app, &id, true) {
        if let Ok(mut entries) = drafts.0.lock() {
            entries.remove(&id);
        }
        return Err(error);
    }
    let build_app = app.clone();
    let build_label = label.clone();
    let build_result = run_on_main_thread(&app, move || {
        let builder = WebviewWindowBuilder::new(
            &build_app,
            &build_label,
            WebviewUrl::App("index.html".into()),
        );
        #[cfg(target_os = "windows")]
        let builder = builder.additional_browser_args(WINDOWS_SCREEN_CAPTURE_BROWSER_ARGS);
        builder
            .title(format!("Vaikunth — {title}"))
            .inner_size(900.0, 720.0)
            .min_inner_size(640.0, 520.0)
            .center()
            .resizable(true)
            .build()
            .map_err(|error| error.to_string())
    });
    let window = match build_result {
        Ok(Ok(window)) => window,
        Ok(Err(error)) | Err(error) => {
            eprintln!("[Vaikunth] detached Chat window creation failed: {error}");
            if let Ok(mut entries) = drafts.0.lock() {
                entries.remove(&id);
            }
            let _ = update_detached_chat_session(&app, &id, false);
            return Err(format!(
                "Windows could not create the detached Chat window: {error}"
            ));
        }
    };
    restore_detached_window(&app, &window);
    Ok(())
}

#[tauri::command]
fn desktop_dock_chat_window(
    app: tauri::AppHandle,
    window: WebviewWindow,
    chat_id: String,
    draft: Option<String>,
) -> Result<(), String> {
    let id = dockable_chat_id_for_label(window.label(), &chat_id)
        .ok_or_else(|| "This detached window cannot dock a different conversation.".to_string())?;
    let main = app
        .get_webview_window("main")
        .ok_or_else(|| "Main Vaikunth window is unavailable.".to_string())?;
    main.show()
        .map_err(|_| "Main Vaikunth window could not be shown.".to_string())?;
    let _ = main.unminimize();
    main.set_focus()
        .map_err(|_| "Main Vaikunth window could not be focused.".to_string())?;
    let draft = draft.unwrap_or_default();
    if draft.len() > 48_000 {
        return Err("The composer draft is too large to transfer safely.".to_string());
    }
    main.emit(
        "desktop-dock-chat",
        DockedChatEvent {
            chat_id: id.clone(),
            draft,
        },
    )
    .map_err(|_| "The conversation could not be sent to the main workspace.".to_string())?;
    window
        .close()
        .map_err(|_| "The detached window could not be closed after docking.".to_string())?;
    update_detached_chat_session(&app, &id, false)
}

#[tauri::command]
fn desktop_restorable_chat_ids(
    app: tauri::AppHandle,
    window: WebviewWindow,
) -> Result<Vec<String>, String> {
    if window.label() != "main" {
        return Err("Only the main Vaikunth window can restore detached Chats.".into());
    }
    let lock = app.state::<DetachedChatSessionLock>();
    let _guard = lock
        .0
        .lock()
        .map_err(|_| "Detached Chat session state is unavailable.".to_string())?;
    let path = detached_chat_sessions_file(&app)
        .ok_or_else(|| "Detached Chat session storage is unavailable.".to_string())?;
    Ok(read_detached_chat_ids(&path))
}

#[tauri::command]
fn desktop_notify(app: tauri::AppHandle, title: String, body: String) -> Result<(), String> {
    if !notification_text_valid(&title, &body) {
        return Err("Notification text is empty or exceeds its size limit.".into());
    }
    #[cfg(target_os = "windows")]
    {
        let mut notification = notify_rust::Notification::new();
        notification
            .summary(&title)
            .body(&body)
            .app_id(&app.config().identifier);
        notification
            .show()
            .map(|_| ())
            .map_err(|error| format!("Windows notification could not be shown: {error}"))
    }
    #[cfg(not(target_os = "windows"))]
    {
        app.notification()
            .builder()
            .title(title)
            .body(body)
            .show()
            .map_err(|_| "Desktop notification could not be shown.".to_string())
    }
}

#[cfg(target_os = "windows")]
struct NativeVisionFrameCapture(std::sync::mpsc::SyncSender<Vec<u8>>);

#[cfg(target_os = "windows")]
impl windows_capture::capture::GraphicsCaptureApiHandler for NativeVisionFrameCapture {
    type Flags = std::sync::mpsc::SyncSender<Vec<u8>>;
    type Error = Box<dyn std::error::Error + Send + Sync>;

    fn new(context: windows_capture::capture::Context<Self::Flags>) -> Result<Self, Self::Error> {
        Ok(Self(context.flags))
    }

    fn on_frame_arrived(
        &mut self,
        frame: &mut windows_capture::frame::Frame,
        control: windows_capture::graphics_capture_api::InternalCaptureControl,
    ) -> Result<(), Self::Error> {
        let width = frame.width();
        let height = frame.height();
        let mut padding = Vec::new();
        let frame_buffer = frame.buffer()?;
        let rgba = frame_buffer.as_nopadding_buffer(&mut padding);
        let jpeg =
            encode_native_vision_frame(width, height, rgba).map_err(std::io::Error::other)?;
        self.0
            .send(jpeg)
            .map_err(|_| "Vision frame receiver closed")?;
        control.stop();
        Ok(())
    }
}

#[cfg(target_os = "windows")]
fn encode_native_vision_frame(width: u32, height: u32, rgba: &[u8]) -> Result<Vec<u8>, String> {
    let pixels = u64::from(width) * u64::from(height);
    if width == 0 || height == 0 || pixels > 20_000_000 || rgba.len() != pixels as usize * 4 {
        return Err("The selected window returned an invalid or oversized frame.".into());
    }
    let scale = (1920.0_f32 / width as f32)
        .min(1080.0_f32 / height as f32)
        .min(1.0);
    let output_width = ((width as f32 * scale).round() as u32).max(1);
    let output_height = ((height as f32 * scale).round() as u32).max(1);
    let mut rgb = Vec::with_capacity(output_width as usize * output_height as usize * 3);
    for y in 0..output_height {
        let source_y = y * height / output_height;
        for x in 0..output_width {
            let source_x = x * width / output_width;
            let offset = ((source_y * width + source_x) * 4) as usize;
            rgb.extend_from_slice(&rgba[offset..offset + 3]);
        }
    }
    let mut jpeg = Vec::new();
    image::codecs::jpeg::JpegEncoder::new_with_quality(&mut jpeg, 88)
        .encode(
            &rgb,
            output_width,
            output_height,
            image::ExtendedColorType::Rgb8,
        )
        .map_err(|error| format!("Could not encode the selected frame: {error}"))?;
    Ok(jpeg)
}

#[cfg(target_os = "windows")]
fn capture_native_vision_frame() -> Result<Option<Vec<u8>>, String> {
    use windows_capture::{
        capture::GraphicsCaptureApiHandler,
        graphics_capture_picker::GraphicsCapturePicker,
        settings::{
            ColorFormat, CursorCaptureSettings, DirtyRegionSettings, DrawBorderSettings,
            MinimumUpdateIntervalSettings, SecondaryWindowSettings, Settings,
        },
    };

    let Some(item) = GraphicsCapturePicker::pick_item()
        .map_err(|error| format!("Windows capture picker failed: {error}"))?
    else {
        return Ok(None);
    };
    let (width, height) = item
        .size()
        .map_err(|error| format!("Could not read the selected window size: {error}"))?;
    if width <= 0 || height <= 0 || i64::from(width) * i64::from(height) > 20_000_000 {
        return Err("The selected window or display is outside the supported capture size.".into());
    }
    let (sender, receiver) = std::sync::mpsc::sync_channel(1);
    let settings = Settings::new(
        item,
        CursorCaptureSettings::WithoutCursor,
        DrawBorderSettings::Default,
        SecondaryWindowSettings::Default,
        MinimumUpdateIntervalSettings::Default,
        DirtyRegionSettings::Default,
        ColorFormat::Rgba8,
        sender,
    );
    NativeVisionFrameCapture::start(settings)
        .map_err(|error| format!("Could not capture the selected window: {error}"))?;
    receiver
        .recv_timeout(Duration::from_secs(5))
        .map(Some)
        .map_err(|_| "The selected window did not provide a frame.".into())
}

#[tauri::command]
async fn desktop_capture_screen_frame(
    window: WebviewWindow,
) -> Result<tauri::ipc::Response, String> {
    if window.label() != "main" {
        return Err("Only the main Vaikunth window can start screen capture.".into());
    }
    window
        .set_focus()
        .map_err(|_| "Could not focus the Vaikunth window before capture.".to_string())?;
    #[cfg(target_os = "windows")]
    {
        let frame = tauri::async_runtime::spawn_blocking(capture_native_vision_frame)
            .await
            .map_err(|_| "The Windows capture task could not be joined.".to_string())??;
        // Return the JPEG as a raw ArrayBuffer IPC response instead of
        // serializing every byte into the JSON number-array representation.
        Ok(tauri::ipc::Response::new(frame.unwrap_or_default()))
    }
    #[cfg(not(target_os = "windows"))]
    {
        Err("Native screen capture is supported only on Windows.".into())
    }
}

fn notification_text_valid(title: &str, body: &str) -> bool {
    !title.trim().is_empty() && title.len() <= 120 && body.len() <= 500
}

fn fresh_token() -> String {
    uuid::Uuid::new_v4().to_string() + &uuid::Uuid::new_v4().to_string()
}

fn valid_loopback_dev_origin(origin: &str) -> bool {
    let Some((scheme, authority)) = origin.split_once("://") else {
        return false;
    };
    if scheme != "http"
        || authority.contains('/')
        || authority.contains('@')
        || authority.contains('?')
        || authority.contains('#')
    {
        return false;
    }
    let Some((host, port)) = authority.rsplit_once(':') else {
        return false;
    };
    (host == "127.0.0.1" || host == "localhost") && port.parse::<u16>().is_ok_and(|value| value > 0)
}

fn desktop_allowed_origin_for(debug_build: bool, override_origin: Option<&str>) -> String {
    if debug_build {
        if let Some(origin) = override_origin.filter(|value| valid_loopback_dev_origin(value)) {
            return origin.to_string();
        }
    }
    // Packaged Tauri serves from this secure origin. A custom Vite origin is
    // accepted only for an explicitly configured loopback debug session.
    "http://tauri.localhost".to_string()
}

fn desktop_allowed_origin() -> String {
    #[cfg(debug_assertions)]
    {
        return desktop_allowed_origin_for(
            true,
            std::env::var("VAIKUNTH_ALLOWED_ORIGIN").ok().as_deref(),
        );
    }
    #[cfg(not(debug_assertions))]
    {
        desktop_allowed_origin_for(false, None)
    }
}

fn start_backend(app: &tauri::AppHandle) -> Result<RuntimeProcess, String> {
    #[cfg(debug_assertions)]
    let _ = app;
    let qa_profile_root = resolve_qa_profile_root(std::env::var_os("VAIKUNTH_QA_PROFILE_ROOT"))?;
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
    let log_dir = qa_profile_root
        .as_ref()
        .map(|root| root.join("logs"))
        .or_else(|| {
            std::env::var("VAIKUNTH_RUNTIME_LOG_DIR")
                .ok()
                .map(std::path::PathBuf::from)
        })
        .unwrap_or_else(|| {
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
    let mut child_command = command
        .env("VAIKUNTH_RUNTIME_TOKEN", &token)
        .env("VAIKUNTH_ALLOWED_ORIGIN", desktop_allowed_origin())
        .env("VAIKUNTH_RUNTIME_MODE", "desktop")
        .env(
            "VAIKUNTH_MODEL",
            std::env::var("VAIKUNTH_MODEL").unwrap_or_else(|_| "llama3.2:latest".into()),
        );
    if let Some(root) = qa_profile_root {
        child_command = child_command
            .env("APPDATA", &root)
            .env("LOCALAPPDATA", &root)
            .env("VAIKUNTH_SETUP_DIR", root.join("setup"))
            .env("VAIKUNTH_AI_DIR", root.join("ai"))
            .env("VAIKUNTH_VOICE_DIR", root.join("voice"))
            .env("VAIKUNTH_VISION_DIR", root.join("vision"))
            .env("VAIKUNTH_RUNTIME_LOG_DIR", root.join("logs"));
    }
    let child = child_command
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
    let app_config_dir = app.path().app_config_dir().ok();
    let override_dir = std::env::var_os("VAIKUNTH_WINDOW_STATE_DIR").map(std::path::PathBuf::from);
    resolve_window_state_path(app_config_dir, override_dir)
}

fn mini_window_state_file(app: &tauri::AppHandle) -> Option<std::path::PathBuf> {
    let app_config_dir = app.path().app_config_dir().ok();
    let override_dir = std::env::var_os("VAIKUNTH_WINDOW_STATE_DIR").map(std::path::PathBuf::from);
    let directory = override_dir
        .filter(|path| path.is_absolute())
        .or(app_config_dir)?;
    Some(directory.join("mini-window-state.json"))
}

fn detached_window_state_path(
    directory: &std::path::Path,
    label: &str,
) -> Option<std::path::PathBuf> {
    let id = detached_chat_id_from_label(label)?;
    Some(directory.join(format!("detached-chat-{id}-window-state.json")))
}

fn detached_window_state_file(app: &tauri::AppHandle, label: &str) -> Option<std::path::PathBuf> {
    let app_config_dir = app.path().app_config_dir().ok();
    let override_dir = std::env::var_os("VAIKUNTH_WINDOW_STATE_DIR").map(std::path::PathBuf::from);
    let directory = override_dir
        .filter(|path| path.is_absolute())
        .or(app_config_dir)?;
    detached_window_state_path(&directory, label)
}

fn detached_chat_sessions_file(app: &tauri::AppHandle) -> Option<std::path::PathBuf> {
    let app_config_dir = app.path().app_config_dir().ok();
    let override_dir = std::env::var_os("VAIKUNTH_WINDOW_STATE_DIR").map(std::path::PathBuf::from);
    let directory = override_dir
        .filter(|path| path.is_absolute())
        .or(app_config_dir)?;
    Some(directory.join("detached-chat-sessions.json"))
}

fn normalized_detached_chat_ids(ids: impl IntoIterator<Item = String>) -> Vec<String> {
    let mut normalized = Vec::new();
    for id in ids {
        let Ok(parsed) = uuid::Uuid::parse_str(&id) else {
            continue;
        };
        let id = parsed.to_string();
        if !normalized.contains(&id) {
            normalized.push(id);
            if normalized.len() == 8 {
                break;
            }
        }
    }
    normalized
}

fn read_detached_chat_ids(path: &std::path::Path) -> Vec<String> {
    let Ok(bytes) = std::fs::read(path) else {
        return Vec::new();
    };
    let Ok(ids) = serde_json::from_slice::<Vec<String>>(&bytes) else {
        return Vec::new();
    };
    normalized_detached_chat_ids(ids)
}

fn write_detached_chat_ids(path: &std::path::Path, ids: &[String]) -> Result<(), String> {
    let parent = path
        .parent()
        .ok_or_else(|| "Detached Chat session path is invalid.".to_string())?;
    std::fs::create_dir_all(parent)
        .map_err(|_| "Detached Chat session storage could not be created.".to_string())?;
    let normalized = normalized_detached_chat_ids(ids.iter().cloned());
    let bytes = serde_json::to_vec(&normalized)
        .map_err(|_| "Detached Chat session state could not be encoded.".to_string())?;
    let temp = path.with_extension("tmp");
    std::fs::write(&temp, bytes)
        .map_err(|_| "Detached Chat session state could not be written.".to_string())?;
    std::fs::rename(&temp, path)
        .map_err(|_| "Detached Chat session state could not be committed.".to_string())
}

fn update_detached_chat_ids(ids: &[String], id: &str, open: bool) -> Result<Vec<String>, String> {
    let id = uuid::Uuid::parse_str(id)
        .map_err(|_| "A canonical conversation ID is required.".to_string())?
        .to_string();
    let mut next = normalized_detached_chat_ids(ids.iter().cloned());
    if open {
        if !next.contains(&id) {
            if next.len() >= 8 {
                return Err("At most eight detached Chats can be restored.".into());
            }
            next.push(id);
        }
    } else {
        next.retain(|existing| existing != &id);
    }
    Ok(next)
}

fn update_detached_chat_session(
    app: &tauri::AppHandle,
    id: &str,
    open: bool,
) -> Result<(), String> {
    let lock = app.state::<DetachedChatSessionLock>();
    let _guard = lock
        .0
        .lock()
        .map_err(|_| "Detached Chat session state is unavailable.".to_string())?;
    let path = detached_chat_sessions_file(app)
        .ok_or_else(|| "Detached Chat session storage is unavailable.".to_string())?;
    let current = read_detached_chat_ids(&path);
    let next = update_detached_chat_ids(&current, id, open)?;
    write_detached_chat_ids(&path, &next)
}

fn resolve_window_state_path(
    app_config_dir: Option<std::path::PathBuf>,
    override_dir: Option<std::path::PathBuf>,
) -> Option<std::path::PathBuf> {
    let directory = override_dir
        .filter(|path| path.is_absolute())
        .or(app_config_dir)?;
    Some(directory.join("window-state.json"))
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
    let monitors = window.available_monitors().unwrap_or_default();
    let primary = window.primary_monitor().ok().flatten();
    let monitor_bounds: Vec<_> = monitors.iter().map(monitor_work_area_bounds).collect();
    let primary_index = primary.as_ref().and_then(|primary| {
        let position = primary.position();
        let size = primary.size();
        monitors
            .iter()
            .position(|monitor| monitor.position() == position && monitor.size() == size)
    });
    let selected_index = select_saved_monitor_index(&saved, &monitor_bounds, primary_index);
    let monitor = selected_index
        .and_then(|index| monitors.get(index).cloned())
        .or(primary);

    if let Some(monitor) = monitor {
        let area = monitor.work_area();
        let position = &area.position;
        let size = &area.size;
        if let Some(bounds) =
            fit_saved_window(&saved, position.x, position.y, size.width, size.height)
        {
            // Persisted geometry uses outer bounds, while Tauri's set_size
            // takes the client/inner size. Account for the current native
            // frame so the restored outer window remains inside the monitor.
            let frame = window
                .outer_size()
                .ok()
                .zip(window.inner_size().ok())
                .map(|(outer, inner)| {
                    (
                        outer.width.saturating_sub(inner.width),
                        outer.height.saturating_sub(inner.height),
                    )
                })
                .unwrap_or_default();
            let inner =
                inner_size_for_saved_outer_size(bounds.width, bounds.height, frame.0, frame.1);
            let _ = window.set_size(tauri::PhysicalSize::new(inner.0, inner.1));
            let _ = window.set_position(tauri::PhysicalPosition::new(bounds.x, bounds.y));
            return;
        }
    }

    let _ = window.center();
}

fn restore_detached_window(app: &tauri::AppHandle, window: &WebviewWindow) {
    let Some(path) = detached_window_state_file(app, window.label()) else {
        return;
    };
    let Ok(saved) = std::fs::read(&path).and_then(|bytes| {
        serde_json::from_slice::<SavedWindow>(&bytes).map_err(std::io::Error::other)
    }) else {
        return;
    };
    let monitors = window.available_monitors().unwrap_or_default();
    let primary = window.primary_monitor().ok().flatten();
    let monitor_bounds: Vec<_> = monitors.iter().map(monitor_work_area_bounds).collect();
    let primary_index = primary.as_ref().and_then(|primary| {
        monitors.iter().position(|monitor| {
            monitor.position() == primary.position() && monitor.size() == primary.size()
        })
    });
    let monitor = select_saved_monitor_index(&saved, &monitor_bounds, primary_index)
        .and_then(|index| monitors.get(index).cloned())
        .or(primary);

    if let Some(monitor) = monitor {
        let area = monitor.work_area();
        let position = &area.position;
        let size = &area.size;
        if let Some(bounds) = fit_saved_window_with_minimum(
            &saved,
            position.x,
            position.y,
            size.width,
            size.height,
            640,
            520,
        ) {
            let frame = window
                .outer_size()
                .ok()
                .zip(window.inner_size().ok())
                .map(|(outer, inner)| {
                    (
                        outer.width.saturating_sub(inner.width),
                        outer.height.saturating_sub(inner.height),
                    )
                })
                .unwrap_or_default();
            let inner =
                inner_size_for_saved_outer_size(bounds.width, bounds.height, frame.0, frame.1);
            let _ = window.set_size(tauri::PhysicalSize::new(inner.0, inner.1));
            let _ = window.set_position(tauri::PhysicalPosition::new(bounds.x, bounds.y));
        }
    }
}

fn restore_mini_window(window: &WebviewWindow, saved: Option<MiniWindowState>) {
    let Some(saved) = saved else {
        return;
    };
    let monitors = window.available_monitors().unwrap_or_default();
    let primary = window.primary_monitor().ok().flatten();
    let monitor_bounds: Vec<_> = monitors.iter().map(monitor_work_area_bounds).collect();
    let primary_index = primary.as_ref().and_then(|primary| {
        monitors.iter().position(|monitor| {
            monitor.position() == primary.position() && monitor.size() == primary.size()
        })
    });
    let monitor = select_saved_monitor_index(&saved.geometry, &monitor_bounds, primary_index)
        .and_then(|index| monitors.get(index).cloned())
        .or(primary);
    if let Some(monitor) = monitor {
        let area = monitor.work_area();
        let position = &area.position;
        let size = &area.size;
        if let Some(bounds) = fit_saved_window_with_minimum(
            &saved.geometry,
            position.x,
            position.y,
            size.width,
            size.height,
            360,
            420,
        ) {
            let frame = window
                .outer_size()
                .ok()
                .zip(window.inner_size().ok())
                .map(|(outer, inner)| {
                    (
                        outer.width.saturating_sub(inner.width),
                        outer.height.saturating_sub(inner.height),
                    )
                })
                .unwrap_or_default();
            let inner =
                inner_size_for_saved_outer_size(bounds.width, bounds.height, frame.0, frame.1);
            let _ = window.set_size(tauri::PhysicalSize::new(inner.0, inner.1));
            let _ = window.set_position(tauri::PhysicalPosition::new(bounds.x, bounds.y));
        }
    }
    let _ = window.set_always_on_top(saved.always_on_top);
}

fn persist_window(app: &tauri::AppHandle, label: &str) {
    let detached = label.starts_with("detached-chat-");
    if label != "main" && label != "mini-vaikunth" && !detached {
        return;
    }
    let path = if label == "mini-vaikunth" {
        mini_window_state_file(app)
    } else if detached {
        detached_window_state_file(app, label)
    } else {
        window_state_file(app)
    };
    let (Some(path), Some(window)) = (path, app.get_webview_window(label)) else {
        return;
    };
    let (Ok(position), Ok(size)) = (window.outer_position(), window.outer_size()) else {
        return;
    };
    if let Some(parent) = path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    let geometry = SavedWindow {
        x: position.x,
        y: position.y,
        width: size.width,
        height: size.height,
    };
    let serialized = if label == "mini-vaikunth" {
        let always_on_top = window.is_always_on_top().unwrap_or(false);
        serde_json::to_vec(&MiniWindowState {
            geometry,
            always_on_top,
        })
    } else {
        serde_json::to_vec(&geometry)
    };
    if let Ok(bytes) = serialized {
        let temp = path.with_extension("tmp");
        if std::fs::write(&temp, bytes).is_ok() {
            let _ = std::fs::rename(temp, path);
        }
    }
}

fn show_mini_window(app: &tauri::AppHandle, toggle: bool) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("mini-vaikunth") {
        if toggle && window.is_visible().unwrap_or(false) {
            return window
                .hide()
                .map_err(|_| "Mini Vaikunth could not be hidden.".to_string());
        }
        window
            .show()
            .map_err(|_| "Mini Vaikunth could not be shown.".to_string())?;
        let _ = window.unminimize();
        let _ = window.set_focus();
        return Ok(());
    }
    let saved_state = mini_window_state_file(app).and_then(|path| mini_window_state_from(&path));
    let builder = WebviewWindowBuilder::new(app, "mini-vaikunth", mini_window_url());
    #[cfg(target_os = "windows")]
    let builder = builder.additional_browser_args(WINDOWS_SCREEN_CAPTURE_BROWSER_ARGS);
    let window = builder
        .title("Mini Vaikunth")
        .inner_size(460.0, 640.0)
        .min_inner_size(360.0, 420.0)
        .resizable(true)
        // Apply the saved preference before creating the native window. Its initial
        // move/resize events can fire during creation and persist the current window
        // state, so starting at false would overwrite a saved true preference.
        .always_on_top(mini_window_initial_always_on_top(saved_state.as_ref()))
        .build()
        .map_err(|_| "Mini Vaikunth window could not be created.".to_string())?;
    let _ = window.center();
    restore_mini_window(&window, saved_state);
    let _ = window.set_focus();
    Ok(())
}

fn mini_window_url() -> WebviewUrl {
    // Use Tauri's app URL so development and packaged WebViews follow the same
    // trusted navigation path. The frontend selects the compact UI by window label.
    WebviewUrl::App("index.html".into())
}

#[tauri::command]
async fn desktop_open_mini_window(app: tauri::AppHandle) -> Result<(), String> {
    show_mini_window(&app, false)
}

#[tauri::command]
fn desktop_open_main_window(app: tauri::AppHandle) -> Result<(), String> {
    let window = app
        .get_webview_window("main")
        .ok_or("Main Vaikunth window is unavailable.")?;
    window
        .show()
        .map_err(|_| "Main Vaikunth window could not be shown.".to_string())?;
    let _ = window.unminimize();
    window
        .set_focus()
        .map_err(|_| "Main Vaikunth window could not be focused.".to_string())
}

fn builtin_app_spec(app_id: &str) -> Option<(&'static str, &'static str)> {
    match app_id {
        // Deliberately a fixed executable name with no user-controlled arguments/path.
        "notepad" => Some(("Notepad", "notepad.exe")),
        "calculator" => Some(("Calculator", "calc.exe")),
        _ => None,
    }
}

fn resolve_builtin_app_path_in(
    system_directory: &Path,
    app_id: &str,
) -> Result<(&'static str, PathBuf), String> {
    if !system_directory.is_absolute()
        || system_directory
            .components()
            .any(|part| matches!(part, std::path::Component::ParentDir))
    {
        return Err("The operating system system directory is invalid.".to_string());
    }
    let (title, executable) = builtin_app_spec(app_id)
        .ok_or_else(|| "This built-in application is not allowlisted.".to_string())?;
    Ok((title, system_directory.join(executable)))
}

#[cfg(windows)]
fn windows_system_directory() -> Result<PathBuf, String> {
    use std::os::windows::ffi::OsStringExt;
    let mut buffer = vec![0u16; 32768];
    let length = unsafe {
        windows_sys::Win32::System::SystemInformation::GetSystemDirectoryW(
            buffer.as_mut_ptr(),
            buffer.len() as u32,
        )
    } as usize;
    if length == 0 || length >= buffer.len() {
        return Err("The Windows system directory could not be resolved.".to_string());
    }
    buffer.truncate(length);
    Ok(PathBuf::from(std::ffi::OsString::from_wide(&buffer)))
}

fn validate_builtin_app_approval(app_id: &str, approved: bool) -> Result<(), &'static str> {
    if builtin_app_spec(app_id).is_none() {
        return Err("application is not allowlisted");
    }
    if !approved {
        return Err("explicit approval is required");
    }
    Ok(())
}

fn spawn_builtin_app_with<F>(
    system_directory: &Path,
    app_id: &str,
    approved: bool,
    launch: F,
) -> Result<(&'static str, u32), String>
where
    F: FnOnce(&Path) -> std::io::Result<u32>,
{
    validate_builtin_app_approval(app_id, approved).map_err(str::to_string)?;
    let (title, executable) = resolve_builtin_app_path_in(system_directory, app_id)?;
    let process_id =
        launch(&executable).map_err(|error| format!("{title} could not be opened: {error}"))?;
    if process_id == 0 {
        return Err("The operating system did not return a valid process ID.".to_string());
    }
    Ok((title, process_id))
}

#[derive(Deserialize)]
struct NativeLaunchClaim {
    should_launch: bool,
    app_id: String,
    status: String,
    #[serde(default)]
    process_id: u32,
}

#[derive(Serialize)]
struct NativeAppExecutionResult {
    receipt_id: String,
    app_id: String,
    status: String,
    process_id: u32,
}

fn desktop_action_request(
    client: &Client,
    base_url: &str,
    token: &str,
    receipt_id: &str,
    operation: &str,
    body: Option<serde_json::Value>,
) -> Result<reqwest::blocking::Response, String> {
    let url = format!("{base_url}/api/actions/receipts/{receipt_id}/native-launch/{operation}");
    let mut request = client.post(url).header("X-Vaikunth-Token", token);
    if let Some(body) = body {
        request = request.json(&body);
    }
    request.send().map_err(|_| {
        "The approved native action could not reach Vaikunth's authenticated local API.".to_string()
    })
}

#[tauri::command]
fn desktop_execute_approved_builtin_app(
    receipt_id: String,
    runtime: State<'_, Runtime>,
) -> Result<NativeAppExecutionResult, String> {
    let receipt_id = uuid::Uuid::parse_str(&receipt_id)
        .map_err(|_| "A valid approved action receipt is required.".to_string())?
        .to_string();
    #[cfg(not(windows))]
    return Err(
        "Allowlisted built-in application actions are available only on Windows.".to_string(),
    );
    #[cfg(windows)]
    {
        let system_directory = windows_system_directory()?;
        let (base_url, token) = {
            let state = runtime
                .0
                .lock()
                .map_err(|_| "Runtime state unavailable".to_string())?;
            if state.base_url.is_empty() || state.token.is_empty() {
                return Err("The authenticated Vaikunth runtime is unavailable.".to_string());
            }
            (state.base_url.clone(), state.token.clone())
        };
        let client = Client::builder()
            .timeout(Duration::from_secs(3))
            .no_proxy()
            .build()
            .map_err(|_| "HTTP client unavailable".to_string())?;
        let response = desktop_action_request(
            &client,
            &base_url,
            &token,
            &receipt_id,
            "claim",
            Some(serde_json::json!({})),
        )?;
        if !response.status().is_success() {
            return Err(
                "The native app launch was not authorized by the approved Action Desk receipt."
                    .to_string(),
            );
        }
        let claim: NativeLaunchClaim = response
            .json()
            .map_err(|_| "The approved launch claim was invalid.".to_string())?;
        if !claim.should_launch {
            return Ok(NativeAppExecutionResult {
                receipt_id,
                app_id: claim.app_id,
                status: claim.status,
                process_id: claim.process_id,
            });
        }
        if builtin_app_spec(&claim.app_id).is_none() {
            return Err("The approved application is not in the native allowlist.".to_string());
        }
        let spawned =
            spawn_builtin_app_with(&system_directory, &claim.app_id, true, |executable| {
                Command::new(executable).spawn().map(|child| child.id())
            });
        let (status, process_id) = match spawned {
            Ok((_title, process_id)) => ("launched", process_id),
            Err(_) => ("failed", 0),
        };
        let completed = desktop_action_request(
            &client,
            &base_url,
            &token,
            &receipt_id,
            "complete",
            Some(serde_json::json!({"status":status,"process_id":process_id})),
        )?;
        if !completed.status().is_success() {
            return Err("The app launch result could not be saved. The receipt remains claimed and will not launch a duplicate.".to_string());
        }
        Ok(NativeAppExecutionResult {
            receipt_id,
            app_id: claim.app_id,
            status: status.to_string(),
            process_id,
        })
    }
}

#[tauri::command]
fn desktop_close_mini_window(
    app: tauri::AppHandle,
    close_authorization: State<'_, MiniWindowCloseAuthorization>,
) -> Result<(), String> {
    let window = app
        .get_webview_window("mini-vaikunth")
        .ok_or("Mini Vaikunth window is unavailable.")?;
    let _ = persist_window(&app, "mini-vaikunth");
    close_authorization.0.store(true, Ordering::Release);
    if let Err(error) = window.close() {
        close_authorization.0.store(false, Ordering::Release);
        return Err(format!("Mini Vaikunth window could not be closed: {error}"));
    }
    Ok(())
}

#[tauri::command]
fn desktop_set_mini_always_on_top(app: tauri::AppHandle, enabled: bool) -> Result<(), String> {
    let window = app
        .get_webview_window("mini-vaikunth")
        .ok_or("Mini Vaikunth window is unavailable.")?;
    window
        .set_always_on_top(enabled)
        .map_err(|_| "Mini Vaikunth window setting could not be changed.".to_string())?;
    persist_window(&app, "mini-vaikunth");
    Ok(())
}

#[tauri::command]
fn desktop_mini_always_on_top(app: tauri::AppHandle) -> Result<bool, String> {
    app.get_webview_window("mini-vaikunth")
        .ok_or("Mini Vaikunth window is unavailable.")?
        .is_always_on_top()
        .map_err(|_| "Mini Vaikunth window setting could not be read.".to_string())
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
    let qa_profile_root =
        match resolve_qa_profile_root(std::env::var_os("VAIKUNTH_QA_PROFILE_ROOT")) {
            Ok(root) => root,
            Err(error) => {
                eprintln!("[Vaikunth] {error}");
                return;
            }
        };
    let context = match context_with_qa_profile(
        tauri::generate_context!(),
        qa_profile_root.clone().map(|root| root.into_os_string()),
    ) {
        Ok(context) => context,
        Err(error) => {
            eprintln!("[Vaikunth] {error}");
            return;
        }
    };
    if let Some(root) = qa_profile_root {
        std::env::set_var("VAIKUNTH_WINDOW_STATE_DIR", root.join("window-state"));
    }
    let shortcut = Shortcut::new(
        Some(Modifiers::CONTROL | Modifiers::ALT | Modifiers::SHIFT),
        Code::KeyV,
    );
    let mini_shortcut = Shortcut::new(
        Some(Modifiers::CONTROL | Modifiers::ALT | Modifiers::SHIFT),
        Code::KeyM,
    );
    let app = tauri::Builder::default()
        .manage(Runtime(Mutex::new(RuntimeProcess::default())))
        .manage(MiniWindowCloseAuthorization(AtomicBool::new(false)))
        .manage(DetachedChatSessionLock(Mutex::new(())))
        .manage(DesktopShutdownRequested(AtomicBool::new(false)))
        .manage(KeepRemindersInTray(AtomicBool::new(false)))
        .manage(DetachedChatDrafts(Mutex::new(HashMap::new())))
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
                    } else if shortcut.matches(
                        Modifiers::CONTROL | Modifiers::ALT | Modifiers::SHIFT,
                        Code::KeyM,
                    ) && event.state() == ShortcutState::Pressed
                    {
                        let _ = show_mini_window(app, true);
                    }
                })
                .build(),
        )
        .invoke_handler(tauri::generate_handler![
            desktop_runtime_config,
            desktop_ack_detached_chat_draft,
            desktop_status,
            desktop_notify,
            desktop_capture_screen_frame,
            desktop_execute_approved_builtin_app,
            desktop_open_chat_window,
            desktop_open_detached_chat_ids,
            desktop_dock_chat_window,
            desktop_restorable_chat_ids,
            desktop_open_mini_window,
            desktop_open_main_window,
            desktop_close_mini_window,
            desktop_set_mini_always_on_top,
            desktop_mini_always_on_top,
            desktop_set_keep_reminders_in_tray
        ])
        .setup(move |app| {
            let background_enabled = read_keep_reminders_in_tray(
                desktop_background_preference_file(app.handle()).as_deref(),
            );
            if let Some(state) = app.try_state::<KeepRemindersInTray>() {
                state.0.store(background_enabled, Ordering::Release);
            }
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
                    "exit" => {
                        if let Some(state) = app.try_state::<DesktopShutdownRequested>() {
                            state.0.store(true, Ordering::Release);
                        }
                        app.exit(0)
                    }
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
            if app.global_shortcut().register(mini_shortcut).is_err() {
                let _ = app.emit(
                    "desktop-shortcut-status",
                    "Ctrl+Alt+Shift+M is busy; the Mini Vaikunth shortcut was not registered.",
                );
            }
            Ok(())
        })
        .build(context)
        .expect("error while building Vaikunth Desktop");
    app.run(|app, event| match event {
        RunEvent::ExitRequested { .. } => {
            if let Some(state) = app.try_state::<DesktopShutdownRequested>() {
                state.0.store(true, Ordering::Release);
            }
        }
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
        RunEvent::WindowEvent {
            label,
            event: WindowEvent::CloseRequested { api, .. },
            ..
        } if label == "mini-vaikunth" => {
            let allowed = app
                .try_state::<MiniWindowCloseAuthorization>()
                .is_some_and(|state| state.0.swap(false, Ordering::AcqRel));
            if !allowed {
                api.prevent_close();
                let _ = app.emit_to("mini-vaikunth", "mini-close-requested", ());
            }
        }
        RunEvent::WindowEvent {
            label,
            event: WindowEvent::CloseRequested { api, .. },
            ..
        } => {
            if label == "main" {
                let shutting_down = app
                    .try_state::<DesktopShutdownRequested>()
                    .is_some_and(|state| state.0.load(Ordering::Acquire));
                let keep_running = app
                    .try_state::<KeepRemindersInTray>()
                    .is_some_and(|state| state.0.load(Ordering::Acquire));
                if keep_running && !shutting_down {
                    api.prevent_close();
                    if let Some(window) = app.get_webview_window("main") {
                        let _ = window.hide();
                    }
                } else if let Some(state) = app.try_state::<DesktopShutdownRequested>() {
                    state.0.store(true, Ordering::Release);
                }
            } else if let Some(id) = detached_chat_id_from_label(&label) {
                let shutting_down = app
                    .try_state::<DesktopShutdownRequested>()
                    .is_some_and(|state| state.0.load(Ordering::Acquire));
                if !shutting_down {
                    let _ = update_detached_chat_session(app, &id, false);
                }
            }
        }
        RunEvent::WindowEvent {
            label,
            event: WindowEvent::Destroyed,
            ..
        } => {
            let shutting_down = app
                .try_state::<DesktopShutdownRequested>()
                .is_some_and(|state| state.0.load(Ordering::Acquire));
            if let Some(id) = detached_chat_cleanup_id_on_destroy(&label, shutting_down) {
                let _ = update_detached_chat_session(app, &id, false);
            }
        }
        _ => {}
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn builtin_application_actions_require_allowlist_and_explicit_approval() {
        assert_eq!(
            builtin_app_spec("notepad"),
            Some(("Notepad", "notepad.exe"))
        );
        assert_eq!(
            builtin_app_spec("calculator"),
            Some(("Calculator", "calc.exe"))
        );
        assert_eq!(builtin_app_spec("../../notepad.exe"), None);
        assert_eq!(builtin_app_spec("notepad.exe --help"), None);
        assert_eq!(builtin_app_spec("C:\\Windows\\System32\\calc.exe"), None);
        assert!(validate_builtin_app_approval("notepad", false).is_err());
        assert!(validate_builtin_app_approval("notepad", true).is_ok());
        assert!(validate_builtin_app_approval("calculator", true).is_ok());
    }

    #[test]
    fn builtin_application_launch_uses_only_the_fixed_executable_and_can_be_mocked() {
        let system_directory = PathBuf::from(r"C:\Windows\System32");
        let resolved = resolve_builtin_app_path_in(&system_directory, "notepad").unwrap();
        assert_eq!(resolved, ("Notepad", system_directory.join("notepad.exe")));
        assert_eq!(
            resolve_builtin_app_path_in(&system_directory, "calculator").unwrap(),
            ("Calculator", system_directory.join("calc.exe"))
        );
        assert!(resolve_builtin_app_path_in(Path::new("relative"), "notepad").is_err());
        assert!(resolve_builtin_app_path_in(&system_directory, "../../evil.exe").is_err());
        let mut seen = PathBuf::new();
        let result = spawn_builtin_app_with(&system_directory, "notepad", true, |executable| {
            seen = executable.to_path_buf();
            Ok(77)
        })
        .unwrap();
        assert_eq!(seen, system_directory.join("notepad.exe"));
        assert_eq!(result, ("Notepad", 77));
        let calculator =
            spawn_builtin_app_with(&system_directory, "calculator", true, |executable| {
                assert_eq!(executable, system_directory.join("calc.exe"));
                Ok(78)
            })
            .unwrap();
        assert_eq!(calculator, ("Calculator", 78));
        let mut called = false;
        assert!(
            spawn_builtin_app_with(&system_directory, "../../notepad.exe", true, |_| {
                called = true;
                Ok(88)
            })
            .is_err()
        );
        assert!(!called);
        assert!(spawn_builtin_app_with(&system_directory, "notepad", false, |_| Ok(88)).is_err());
        assert!(spawn_builtin_app_with(&system_directory, "notepad", true, |_| Ok(0)).is_err());
    }

    #[test]
    fn tray_preference_defaults_off_and_uses_only_absolute_override_paths() {
        let root =
            std::env::temp_dir().join(format!("vaikunth-tray-pref-{}", uuid::Uuid::new_v4()));
        let relative = std::path::PathBuf::from("relative-qa-dir");
        assert_eq!(keep_reminders_in_tray_file(None, Some(relative)), None);
        let file = keep_reminders_in_tray_file(None, Some(root.clone())).unwrap();
        assert!(!read_keep_reminders_in_tray(Some(&file)));
        write_keep_reminders_in_tray(&file, true).unwrap();
        assert!(read_keep_reminders_in_tray(Some(&file)));
        write_keep_reminders_in_tray(&file, false).unwrap();
        assert!(!read_keep_reminders_in_tray(Some(&file)));
        let _ = std::fs::remove_dir_all(root);
    }

    #[test]
    fn detached_windows_allow_only_existing_eligible_unscoped_saved_chats() {
        let id = uuid::Uuid::new_v4().to_string();
        let ordinary = serde_json::json!({"id":id,"title":"QA chat","meta":{"archived":false,"deleted":false,"folder":""}});
        assert!(detached_chat_record_allowed(&ordinary));
        for meta in [
            serde_json::json!({"archived":true,"folder":""}),
            serde_json::json!({"deleted":true,"folder":""}),
            serde_json::json!({"temporary":true,"folder":""}),
            serde_json::json!({"folder":"private-folder"}),
            serde_json::json!({"folder":"","project":"project-id"}),
            serde_json::json!({"folder":"","task":"task-id"}),
        ] {
            assert!(!detached_chat_record_allowed(
                &serde_json::json!({"id":id,"meta":meta})
            ));
        }
        assert!(!detached_chat_record_allowed(
            &serde_json::json!({"id":"not-a-uuid","meta":{}})
        ));
    }

    #[test]
    fn detached_chat_identity_is_read_from_native_window_label() {
        let id = "d176eb95-c992-4d03-8189-c51c150c91c1";
        assert_eq!(
            detached_chat_id_from_label(&format!("detached-chat-{id}")),
            Some(id.into())
        );
        assert_eq!(detached_chat_id_from_label("main"), None);
        assert_eq!(
            detached_chat_id_from_label("detached-chat-not-a-uuid"),
            None
        );
    }

    #[test]
    fn detached_chat_draft_acknowledgement_is_scoped_to_its_own_window() {
        let id = uuid::Uuid::new_v4().to_string();
        let other = uuid::Uuid::new_v4().to_string();
        let label = format!("detached-chat-{id}");
        assert!(detached_chat_draft_ack_allowed(&label, &id));
        assert!(!detached_chat_draft_ack_allowed(&label, &other));
        assert!(!detached_chat_draft_ack_allowed("main", &id));
        assert!(!detached_chat_draft_ack_allowed(&label, "invalid"));
    }

    #[test]
    fn detached_window_destruction_clears_only_valid_live_session_references() {
        let id = uuid::Uuid::new_v4().to_string();
        let label = format!("detached-chat-{id}");
        assert_eq!(detached_chat_cleanup_id_on_destroy(&label, false), Some(id));
        assert_eq!(detached_chat_cleanup_id_on_destroy("main", false), None);
        assert_eq!(
            detached_chat_cleanup_id_on_destroy("detached-chat-not-a-uuid", false),
            None
        );
        assert_eq!(detached_chat_cleanup_id_on_destroy(&label, true), None);
    }

    #[test]
    fn detached_chat_inventory_excludes_non_chat_and_malformed_windows() {
        let first = "d176eb95-c992-4d03-8189-c51c150c91c1";
        let second = "6e8bb734-e56a-420b-a78c-2615a7bc0000";
        let labels = vec![
            "main".to_string(),
            "mini".to_string(),
            "detached-chat-not-a-uuid".to_string(),
            format!("detached-chat-{second}"),
            format!("detached-chat-{first}"),
        ];
        assert_eq!(
            detached_chat_ids_from_labels(labels.iter().map(String::as_str)),
            vec![second.to_string(), first.to_string()]
        );
    }

    #[test]
    fn detached_chat_can_only_dock_its_own_canonical_conversation_id() {
        let id = "d176eb95-c992-4d03-8189-c51c150c91c1";
        let label = format!("detached-chat-{id}");
        assert_eq!(dockable_chat_id_for_label(&label, id), Some(id.into()));
        assert_eq!(dockable_chat_id_for_label(&label, "main"), None);
        assert_eq!(
            dockable_chat_id_for_label(&label, "6e8bb734-e56a-420b-a78c-2615a7bc0000"),
            None
        );
    }

    #[test]
    fn detached_window_state_path_accepts_only_canonical_chat_labels() {
        let directory = std::path::PathBuf::from(r"C:\Vaikunth\state");
        assert_eq!(
            detached_window_state_path(
                &directory,
                "detached-chat-d176eb95-c992-4d03-8189-c51c150c91c1"
            ),
            Some(
                directory
                    .join("detached-chat-d176eb95-c992-4d03-8189-c51c150c91c1-window-state.json")
            )
        );
        assert_eq!(
            detached_window_state_path(&directory, "detached-chat-../../escape"),
            None
        );
        assert_eq!(detached_window_state_path(&directory, "main"), None);
    }

    #[test]
    fn detached_chat_restore_ids_are_canonical_unique_and_bounded() {
        let first = uuid::Uuid::new_v4().to_string();
        let second = uuid::Uuid::new_v4().to_string();
        let mixed_case = first.to_uppercase();
        let ids = normalized_detached_chat_ids([
            mixed_case,
            "not-a-uuid".into(),
            first.clone(),
            second.clone(),
        ]);
        assert_eq!(ids, vec![first, second]);

        let full = (0..10).map(|_| uuid::Uuid::new_v4().to_string());
        assert_eq!(normalized_detached_chat_ids(full).len(), 8);
    }

    #[test]
    fn detached_chat_restore_session_updates_are_idempotent_and_capped() {
        let first = uuid::Uuid::new_v4().to_string();
        let opened = update_detached_chat_ids(&[], &first, true).unwrap();
        assert_eq!(
            update_detached_chat_ids(&opened, &first, true).unwrap(),
            opened
        );

        let full: Vec<_> = (0..8).map(|_| uuid::Uuid::new_v4().to_string()).collect();
        assert!(update_detached_chat_ids(&full, &uuid::Uuid::new_v4().to_string(), true).is_err());
        let closed = update_detached_chat_ids(&full, &full[3], false).unwrap();
        assert_eq!(closed.len(), 7);
        assert!(!closed.contains(&full[3]));
    }

    #[test]
    fn detached_draft_remains_available_until_acknowledged_and_expires() {
        let active = uuid::Uuid::new_v4().to_string();
        let expired = uuid::Uuid::new_v4().to_string();
        let mut entries = HashMap::from([
            (
                active.clone(),
                ("keep this draft".to_string(), Instant::now()),
            ),
            (
                expired.clone(),
                (
                    "expired draft".to_string(),
                    Instant::now() - DETACHED_CHAT_DRAFT_TTL,
                ),
            ),
        ]);
        assert_eq!(
            pending_detached_chat_draft(&mut entries, &active),
            Some("keep this draft".into())
        );
        assert_eq!(
            pending_detached_chat_draft(&mut entries, &active),
            Some("keep this draft".into())
        );
        assert!(acknowledge_detached_chat_draft(&mut entries, &active));
        assert!(!acknowledge_detached_chat_draft(&mut entries, &active));
        assert_eq!(pending_detached_chat_draft(&mut entries, &active), None);
        assert_eq!(pending_detached_chat_draft(&mut entries, &expired), None);
        assert!(entries.is_empty());
    }

    #[test]
    fn detached_chat_restore_file_round_trips_only_valid_ids() {
        let directory =
            std::env::temp_dir().join(format!("vaikunth-detached-qa-{}", uuid::Uuid::new_v4()));
        let path = directory.join("detached-chat-sessions.json");
        let id = uuid::Uuid::new_v4().to_string();
        assert!(write_detached_chat_ids(&path, &[id.clone(), "invalid".into()]).is_ok());
        assert_eq!(read_detached_chat_ids(&path), vec![id]);
        let replacement = uuid::Uuid::new_v4().to_string();
        assert!(write_detached_chat_ids(&path, std::slice::from_ref(&replacement)).is_ok());
        assert_eq!(read_detached_chat_ids(&path), vec![replacement]);
        std::fs::remove_dir_all(directory).unwrap();
    }

    #[test]
    fn tokens_are_randomized_per_runtime() {
        let first = fresh_token();
        let second = fresh_token();
        assert_eq!(first.len(), 72);
        assert_ne!(first, second);
    }

    #[test]
    fn desktop_runtime_allows_the_tauri_webview_origin_in_dev_and_release() {
        assert_eq!(
            desktop_allowed_origin_for(false, Some("http://127.0.0.1:5175")),
            "http://tauri.localhost"
        );
        assert_eq!(
            desktop_allowed_origin_for(true, Some("http://127.0.0.1:5175")),
            "http://127.0.0.1:5175"
        );
        assert_eq!(
            desktop_allowed_origin_for(true, Some("http://localhost:8124")),
            "http://localhost:8124"
        );
        for rejected in [
            "https://127.0.0.1:5175",
            "http://evil.example:5175",
            "http://127.0.0.1.evil:5175",
            "http://user@127.0.0.1:5175",
            "http://127.0.0.1:5175/path",
            "http://127.0.0.1:0",
            "http://127.0.0.1",
        ] {
            assert!(!valid_loopback_dev_origin(rejected), "{rejected}");
            assert_eq!(
                desktop_allowed_origin_for(true, Some(rejected)),
                "http://tauri.localhost"
            );
        }
        assert_eq!(
            desktop_allowed_origin_for(true, None),
            "http://tauri.localhost"
        );
    }

    #[test]
    fn notifications_reject_empty_and_oversized_content() {
        assert!(notification_text_valid("Vaikunth", "A reminder is due."));
        assert!(!notification_text_valid("  ", "body"));
        assert!(!notification_text_valid("x".repeat(121).as_str(), "body"));
        assert!(!notification_text_valid("title", "x".repeat(501).as_str()));
    }

    #[test]
    fn saved_window_is_resized_and_repositioned_inside_selected_monitor() {
        let saved = SavedWindow {
            x: 1600,
            y: 300,
            width: 1655,
            height: 1822,
        };

        let restored = fit_saved_window(&saved, 0, 0, 1920, 1080).unwrap();

        assert_eq!(restored.x, 265);
        assert_eq!(restored.y, 0);
        assert_eq!(restored.width, 1655);
        assert_eq!(restored.height, 1080);
    }

    #[test]
    fn saved_window_is_clamped_to_monitor_work_area_without_covering_taskbar() {
        let saved = SavedWindow {
            x: 5000,
            y: 5000,
            width: 2400,
            height: 1400,
        };

        // The monitor's full bounds are 1920x1080; its 60-pixel taskbar
        // leaves a 1920x1020 work area for normal windows.
        let restored = fit_saved_window(&saved, 0, 0, 1920, 1020).unwrap();

        assert_eq!(restored.x, 0);
        assert_eq!(restored.y, 0);
        assert_eq!(restored.width, 1920);
        assert_eq!(restored.height, 1020);
    }

    #[test]
    fn saved_window_preserves_valid_bounds_on_negative_coordinate_monitor() {
        let saved = SavedWindow {
            x: -1700,
            y: 80,
            width: 1400,
            height: 900,
        };

        let restored = fit_saved_window(&saved, -1920, 0, 1920, 1080).unwrap();

        assert_eq!(restored.x, -1700);
        assert_eq!(restored.y, 80);
        assert_eq!(restored.width, 1400);
        assert_eq!(restored.height, 900);
    }

    #[test]
    fn saved_window_handles_monitor_smaller_than_minimum_size() {
        let saved = SavedWindow {
            x: 500,
            y: 300,
            width: 1280,
            height: 850,
        };

        let restored = fit_saved_window(&saved, 0, 0, 800, 600).unwrap();

        assert_eq!(restored.x, 0);
        assert_eq!(restored.y, 0);
        assert_eq!(restored.width, 800);
        assert_eq!(restored.height, 600);
    }

    #[test]
    fn mini_window_geometry_keeps_its_compact_minimum_and_restores_on_primary_display() {
        let saved = SavedWindow {
            x: 2400,
            y: 250,
            width: 460,
            height: 640,
        };
        let monitor = MonitorBounds {
            x: 0,
            y: 0,
            width: 1280,
            height: 720,
        };
        let selected = select_saved_monitor_index(&saved, &[monitor], Some(0));
        assert_eq!(selected, Some(0));
        let restored = fit_saved_window_with_minimum(
            &saved,
            monitor.x,
            monitor.y,
            monitor.width,
            monitor.height,
            360,
            420,
        )
        .unwrap();
        assert_eq!(restored.x, 820);
        assert_eq!(restored.y, 80);
        assert_eq!(restored.width, 460);
        assert_eq!(restored.height, 640);
    }

    #[test]
    fn mini_window_state_round_trips_geometry_and_always_on_top_preference() {
        let state = MiniWindowState {
            geometry: SavedWindow {
                x: -420,
                y: 32,
                width: 500,
                height: 680,
            },
            always_on_top: true,
        };
        let encoded = serde_json::to_vec(&state).unwrap();
        let decoded: MiniWindowState = serde_json::from_slice(&encoded).unwrap();
        assert_eq!(decoded, state);
    }

    #[test]
    fn mini_window_applies_saved_topmost_preference_before_creation_events() {
        let saved = MiniWindowState {
            geometry: SavedWindow {
                x: 60,
                y: 75,
                width: 520,
                height: 700,
            },
            always_on_top: true,
        };
        assert!(mini_window_initial_always_on_top(Some(&saved)));
        assert!(!mini_window_initial_always_on_top(None));
    }

    #[test]
    fn mini_window_uses_the_trusted_application_url() {
        assert_eq!(mini_window_url(), WebviewUrl::App("index.html".into()));
    }

    #[test]
    fn saved_window_rejects_empty_monitor_geometry() {
        let saved = SavedWindow {
            x: 0,
            y: 0,
            width: 1280,
            height: 850,
        };

        assert!(fit_saved_window(&saved, 0, 0, 0, 1080).is_none());
        assert!(fit_saved_window(&saved, 0, 0, 1920, 0).is_none());
    }

    #[test]
    fn offscreen_saved_origin_selects_primary_monitor_for_clamping() {
        let saved = SavedWindow {
            x: 1600,
            y: 300,
            width: 1655,
            height: 1822,
        };
        let monitors = [
            MonitorBounds {
                x: -1920,
                y: 0,
                width: 1920,
                height: 1080,
            },
            MonitorBounds {
                x: 0,
                y: 0,
                width: 1536,
                height: 864,
            },
        ];

        assert_eq!(
            select_saved_monitor_index(&saved, &monitors, Some(1)),
            Some(1)
        );
        assert_eq!(select_saved_monitor_index(&saved, &monitors, None), Some(0));
        assert_eq!(select_saved_monitor_index(&saved, &[], None), None);
        let restored = fit_saved_window(&saved, 0, 0, monitors[1].width, monitors[1].height)
            .expect("primary monitor must clamp the off-screen size");
        assert_eq!(
            restored,
            SavedWindow {
                x: 0,
                y: 0,
                width: 1536,
                height: 864
            }
        );
    }

    #[test]
    fn restored_outer_window_size_subtracts_native_frame() {
        assert_eq!(
            inner_size_for_saved_outer_size(1536, 864, 18, 47),
            (1518, 817)
        );
        assert_eq!(inner_size_for_saved_outer_size(8, 8, 20, 20), (1, 1));
    }

    #[test]
    fn window_state_uses_an_absolute_isolated_override_when_supplied() {
        let default_dir =
            std::path::PathBuf::from(r"C:\Users\qa\AppData\Roaming\com.vaikunth.desktop");
        let isolated_dir = std::path::PathBuf::from(r"F:\Vaikunth\.local\qa-window-state");

        let path = resolve_window_state_path(Some(default_dir), Some(isolated_dir.clone()));

        assert_eq!(path, Some(isolated_dir.join("window-state.json")));
    }

    #[test]
    fn window_state_ignores_a_relative_override() {
        let default_dir =
            std::path::PathBuf::from(r"C:\Users\qa\AppData\Roaming\com.vaikunth.desktop");

        let path = resolve_window_state_path(
            Some(default_dir.clone()),
            Some(std::path::PathBuf::from("relative-qa-path")),
        );

        assert_eq!(path, Some(default_dir.join("window-state.json")));
    }

    #[test]
    fn qa_profile_root_is_opt_in_and_requires_a_clean_absolute_path() {
        assert_eq!(resolve_qa_profile_root(None).unwrap(), None);
        let root = PathBuf::from(r"F:\Vaikunth\.local\qa-webview-profile");
        assert_eq!(
            resolve_qa_profile_root(Some(root.clone().into())).unwrap(),
            Some(root)
        );
        assert!(resolve_qa_profile_root(Some(OsString::from("relative-profile"))).is_err());
        assert!(
            resolve_qa_profile_root(Some(OsString::from(r"F:\Vaikunth\.local\..\owner-data")))
                .is_err()
        );
    }

    #[test]
    fn qa_profile_root_is_applied_before_tauri_build() {
        let root = std::env::temp_dir().join(format!(
            "vaikunth-qa-profile-test-{}-{}",
            std::process::id(),
            uuid::Uuid::new_v4()
        ));
        let context = context_with_qa_profile(
            tauri::generate_context!(),
            Some(root.clone().into_os_string()),
        )
        .expect("clean absolute QA profile root must configure the Tauri context");

        assert_eq!(
            context.config().app.app_directories_override,
            Some(tauri::utils::config::AppDirectoriesOverride::Root(
                root.clone()
            ))
        );
        assert!(root.is_dir());
        std::fs::remove_dir_all(root).expect("temporary QA profile directory must be removable");
    }

    #[cfg(windows)]
    #[test]
    fn native_vision_frame_encoder_returns_bounded_jpeg_and_rejects_invalid_frames() {
        let mut rgba = Vec::new();
        for pixel in [
            [255, 0, 0, 255],
            [0, 255, 0, 255],
            [0, 0, 255, 255],
            [255, 255, 255, 255],
        ] {
            rgba.extend_from_slice(&pixel);
        }
        let jpeg = encode_native_vision_frame(2, 2, &rgba).expect("synthetic RGBA frame encodes");
        assert!(jpeg.starts_with(&[0xff, 0xd8]));
        let decoded = image::load_from_memory(&jpeg).expect("encoded JPEG decodes");
        assert_eq!((decoded.width(), decoded.height()), (2, 2));
        assert!(encode_native_vision_frame(0, 2, &[]).is_err());
        assert!(encode_native_vision_frame(2, 2, &[0; 15]).is_err());
        assert!(encode_native_vision_frame(5000, 5000, &[]).is_err());
    }
}
