use std::path::PathBuf;
use std::process::Command;

use supervisor::{Status, Supervisor, Timeouts};
use tauri::{Manager, RunEvent, State};

/// Debug builds (`pnpm tauri dev`) run the pipeline from the uv workspace. Release builds run the
/// frozen sidecar that `make app` bundles (`externalBin`, next to the app executable), so a
/// fresh Mac needs neither uv nor Python.
fn sidecar_command() -> Command {
    if cfg!(debug_assertions) {
        let repo_root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../..");
        let mut cmd = Command::new("uv");
        cmd.args(["run", "pipeline", "serve"])
            .current_dir(repo_root);
        cmd
    } else {
        let exe = std::env::current_exe().expect("current exe");
        let mut cmd = Command::new(exe.parent().expect("exe dir").join("pipeline"));
        cmd.arg("serve");
        cmd
    }
}

#[tauri::command]
fn sidecar_status(sup: State<Supervisor>) -> Status {
    sup.status()
}

#[tauri::command]
fn restart_sidecar(sup: State<Supervisor>) {
    sup.start(sidecar_command());
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let sup = Supervisor::new(Timeouts::default());
    sup.start(sidecar_command());
    tauri::Builder::default()
        .manage(sup)
        .invoke_handler(tauri::generate_handler![sidecar_status, restart_sidecar])
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                app.state::<Supervisor>().stop();
            }
        });
}
