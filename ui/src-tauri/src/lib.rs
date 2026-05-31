use std::process::{Child, Command};
use std::sync::{Arc, Mutex, atomic::{AtomicBool, Ordering}};
use tauri::Manager;

struct ServerState {
    child: Mutex<Option<Child>>,
    running: Arc<AtomicBool>,
}

fn build_server_command(app_data_dir: &std::path::Path) -> Option<Command> {
    if cfg!(debug_assertions) {
        let server_dir = std::path::PathBuf::from("../telegram_mt5_desktop");
        let python = server_dir.join(".venv").join("Scripts").join("python.exe");
        let mut cmd = Command::new(&python);
        cmd.args(["-m", "uvicorn", "server.main:app", "--port", "8765", "--host", "127.0.0.1"])
           .current_dir(&server_dir);
        Some(cmd)
    } else {
        let server_exe = std::env::current_exe().ok()?.parent()?.join("server.exe");
        let mut cmd = Command::new(&server_exe);
        cmd.env("COPIER_BASE_DIR", app_data_dir);
        Some(cmd)
    }
}

fn start_watchdog(
    app_data_dir: std::path::PathBuf,
    state: Arc<ServerState>,
) {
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
                eprintln!("[watchdog] server.exe exited — restarting…");
                if let Some(mut cmd) = build_server_command(&app_data_dir) {
                    match cmd.spawn() {
                        Ok(child) => {
                            *state.child.lock().unwrap() = Some(child);
                            eprintln!("[watchdog] server.exe restarted OK");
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
        .setup(|app| {
            let app_data_dir = app
                .handle()
                .path()
                .app_data_dir()
                .unwrap_or_else(|_| std::path::PathBuf::from("."));
            std::fs::create_dir_all(&app_data_dir).ok();

            let state = Arc::new(ServerState {
                child: Mutex::new(None),
                running: Arc::new(AtomicBool::new(true)),
            });

            // Initial spawn
            if let Some(mut cmd) = build_server_command(&app_data_dir) {
                match cmd.spawn() {
                    Ok(child) => { *state.child.lock().unwrap() = Some(child); }
                    Err(e) => eprintln!("[setup] Failed to spawn server: {e}"),
                }
            }

            // Wait for server to bind
            std::thread::sleep(std::time::Duration::from_millis(1500));

            // Start watchdog
            start_watchdog(app_data_dir, Arc::clone(&state));

            app.manage(state);
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                if let Some(state) = window.try_state::<Arc<ServerState>>() {
                    state.running.store(false, Ordering::SeqCst);
                    if let Some(mut child) = state.child.lock().unwrap().take() {
                        let _ = child.kill();
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
