use std::process::{Child, Command};
use std::sync::{Arc, Mutex, atomic::{AtomicBool, Ordering}};
use tauri::Manager;
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::menu::{Menu, MenuItem};

#[cfg(windows)]
use std::os::windows::process::CommandExt;
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

struct ServerState {
    child: Mutex<Option<Child>>,
    running: Arc<AtomicBool>,
}

/// Kill any stale process squatting on port 8765 (e.g. a zombie server.exe
/// from a previous install). Makes the app self-healing on startup.
#[cfg(windows)]
fn free_port_8765() {
    // Find the PID(s) listening on 8765 and kill them
    if let Ok(out) = Command::new("cmd")
        .args(["/C", "netstat -ano | findstr :8765"])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
    {
        let text = String::from_utf8_lossy(&out.stdout);
        let mut killed: Vec<&str> = Vec::new();
        for line in text.lines() {
            if line.to_uppercase().contains("LISTENING") {
                if let Some(pid) = line.split_whitespace().last() {
                    if pid != "0" && !killed.contains(&pid) {
                        let _ = Command::new("taskkill")
                            .args(["/F", "/PID", pid])
                            .creation_flags(CREATE_NO_WINDOW)
                            .output();
                        killed.push(pid);
                    }
                }
            }
        }
    }
    // Also kill any orphaned PyInstaller server.exe from old builds
    let _ = Command::new("taskkill")
        .args(["/F", "/IM", "server.exe"])
        .creation_flags(CREATE_NO_WINDOW)
        .output();
}

#[cfg(not(windows))]
fn free_port_8765() {}

/// Find the telegram_mt5_desktop directory by scanning common locations.
/// Returns the path if a valid .venv/Scripts/python.exe is found inside it.
fn find_server_dir() -> Option<std::path::PathBuf> {
    let profile = std::env::var("USERPROFILE").unwrap_or_default();
    let appdata = std::env::var("APPDATA").unwrap_or_default();

    let candidates: Vec<std::path::PathBuf> = vec![
        // Sibling to the installed .exe
        std::env::current_exe().ok()
            .and_then(|p| p.parent().map(|p| p.join("telegram_mt5_desktop"))),
        // AppData location (if user placed it there)
        Some(std::path::PathBuf::from(&appdata)
            .join("tg-mt5-copier")
            .join("telegram_mt5_desktop")),
        // Documents\telgram copier (the user's actual location — note the typo)
        Some(std::path::PathBuf::from(&profile)
            .join("Documents")
            .join("telgram copier")
            .join("telegram_mt5_desktop")),
        // Documents\telegram copier (without typo)
        Some(std::path::PathBuf::from(&profile)
            .join("Documents")
            .join("telegram copier")
            .join("telegram_mt5_desktop")),
        // Documents directly
        Some(std::path::PathBuf::from(&profile)
            .join("Documents")
            .join("telegram_mt5_desktop")),
        // Desktop
        Some(std::path::PathBuf::from(&profile)
            .join("Desktop")
            .join("telegram_mt5_desktop")),
    ]
    .into_iter()
    .flatten()
    .collect();

    for candidate in candidates {
        let python = candidate.join(".venv").join("Scripts").join("python.exe");
        if python.exists() {
            eprintln!("[server] Found server dir: {}", candidate.display());
            return Some(candidate);
        }
    }

    eprintln!("[server] Could not find telegram_mt5_desktop with a .venv — server will not start");
    None
}

fn build_server_command() -> Option<Command> {
    let server_dir = if cfg!(debug_assertions) {
        std::path::PathBuf::from("../telegram_mt5_desktop")
    } else {
        find_server_dir()?
    };

    let python = server_dir.join(".venv").join("Scripts").join("python.exe");
    let mut cmd = Command::new(&python);
    cmd.args([
        "-m", "uvicorn",
        "server.main:app",
        "--port", "8765",
        "--host", "127.0.0.1",
    ])
    .current_dir(&server_dir);

    // Hide the console window on Windows
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);

    Some(cmd)
}

fn start_watchdog(state: Arc<ServerState>) {
    std::thread::spawn(move || {
        loop {
            std::thread::sleep(std::time::Duration::from_secs(5));
            if !state.running.load(Ordering::SeqCst) {
                break;
            }
            let exited = {
                let mut lock = state.child.lock().unwrap();
                match lock.as_mut() {
                    None => true,
                    Some(child) => matches!(child.try_wait(), Ok(Some(_))),
                }
            };
            if exited && state.running.load(Ordering::SeqCst) {
                eprintln!("[watchdog] Python server exited — restarting…");
                if let Some(mut cmd) = build_server_command() {
                    match cmd.spawn() {
                        Ok(child) => {
                            *state.child.lock().unwrap() = Some(child);
                            eprintln!("[watchdog] Python server restarted OK");
                        }
                        Err(e) => eprintln!("[watchdog] restart failed: {e}"),
                    }
                }
            }
        }
    });
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_process::init())
        .setup(|app| {
            let state = Arc::new(ServerState {
                child: Mutex::new(None),
                running: Arc::new(AtomicBool::new(true)),
            });

            // Self-heal: kill any stale server squatting on port 8765
            free_port_8765();
            std::thread::sleep(std::time::Duration::from_millis(500));

            // Launch Python server from venv
            if let Some(mut cmd) = build_server_command() {
                match cmd.spawn() {
                    Ok(child) => { *state.child.lock().unwrap() = Some(child); }
                    Err(e) => eprintln!("[setup] Failed to spawn Python server: {e}"),
                }
            }

            // Give the server time to fully load all Python imports and bind
            std::thread::sleep(std::time::Duration::from_millis(4000));

            // Start watchdog
            start_watchdog(Arc::clone(&state));

            app.manage(state);

            // ── System tray ──────────────────────────────────────────────
            let show_item = MenuItem::with_id(app, "show", "Show Window", true, None::<&str>)?;
            let quit_item = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show_item, &quit_item])?;

            let _tray = TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .menu(&menu)
                .tooltip("TG → MT5 Copier")
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => {
                        if let Some(win) = app.get_webview_window("main") {
                            let _ = win.show();
                            let _ = win.set_focus();
                        }
                    }
                    "quit" => {
                        if let Some(state) = app.try_state::<Arc<ServerState>>() {
                            state.running.store(false, Ordering::SeqCst);
                            if let Some(mut child) = state.child.lock().unwrap().take() {
                                let _ = child.kill();
                            }
                        }
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event {
                        let app = tray.app_handle();
                        if let Some(win) = app.get_webview_window("main") {
                            let _ = win.show();
                            let _ = win.set_focus();
                        }
                    }
                })
                .build(app)?;

            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
