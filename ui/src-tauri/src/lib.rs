use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::Manager;

struct PythonServer(Mutex<Option<Child>>);

/// In dev mode, launch uvicorn from the Python venv.
/// In release mode, launch the bundled server.exe sidecar.
fn spawn_server(app_handle: &tauri::AppHandle) -> Option<Child> {
    if cfg!(debug_assertions) {
        // ── Dev mode: run from the venv ──────────────────────────────
        let server_dir = std::path::PathBuf::from("../telegram_mt5_desktop");
        let python = if cfg!(windows) {
            server_dir.join(".venv").join("Scripts").join("python.exe")
        } else {
            server_dir.join(".venv").join("bin").join("python")
        };

        Command::new(&python)
            .args(["-m", "uvicorn", "server.main:app", "--port", "8765", "--host", "127.0.0.1"])
            .current_dir(&server_dir)
            .spawn()
            .map_err(|e| eprintln!("[dev] Failed to spawn Python server: {e}"))
            .ok()
    } else {
        // ── Release mode: launch bundled server.exe ──────────────────
        // The sidecar exe is placed next to the main Tauri executable.
        let server_exe = std::env::current_exe()
            .ok()?
            .parent()?
            .join("server.exe");

        // Data directory: %APPDATA%\tg-mt5-copier
        // server.exe will create it and migrate .env/db on first run.
        let app_data_dir = app_handle
            .path()
            .app_data_dir()
            .unwrap_or_else(|_| std::path::PathBuf::from("."));

        std::fs::create_dir_all(&app_data_dir).ok();

        println!(
            "[release] Starting server.exe, data dir: {}",
            app_data_dir.display()
        );

        Command::new(&server_exe)
            .env("COPIER_BASE_DIR", &app_data_dir)
            .spawn()
            .map_err(|e| eprintln!("[release] Failed to spawn server.exe: {e}"))
            .ok()
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(PythonServer(Mutex::new(None)))
        .setup(|app| {
            let child = spawn_server(app.handle());
            if child.is_none() {
                eprintln!("Warning: backend server could not be started.");
            }
            *app.state::<PythonServer>().0.lock().unwrap() = child;
            // Give the server a moment to bind before the window loads
            std::thread::sleep(std::time::Duration::from_millis(1500));
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                if let Some(mut child) = window
                    .state::<PythonServer>()
                    .0
                    .lock()
                    .unwrap()
                    .take()
                {
                    let _ = child.kill();
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
