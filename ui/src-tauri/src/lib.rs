use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::Manager;

struct PythonServer(Mutex<Option<Child>>);

fn spawn_server() -> Option<Child> {
    // In dev, the Python project is one level up from the ui/ directory
    let server_dir = if cfg!(debug_assertions) {
        std::path::PathBuf::from("../telegram_mt5_desktop")
    } else {
        // In production builds, resources are bundled next to the executable
        std::env::current_exe()
            .ok()?
            .parent()?
            .join("telegram_mt5_desktop")
    };

    // Use the venv python on Windows
    let python = if cfg!(windows) {
        server_dir.join(".venv").join("Scripts").join("python.exe")
    } else {
        server_dir.join(".venv").join("bin").join("python")
    };

    Command::new(&python)
        .args(["-m", "uvicorn", "server.main:app", "--port", "8765", "--host", "127.0.0.1"])
        .current_dir(&server_dir)
        .spawn()
        .ok()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(PythonServer(Mutex::new(None)))
        .setup(|app| {
            let child = spawn_server();
            *app.state::<PythonServer>().0.lock().unwrap() = child;
            // Give uvicorn a moment to bind before the window loads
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
