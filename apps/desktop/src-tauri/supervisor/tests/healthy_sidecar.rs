//! Supervisor against a real HTTP child (the `fake-sidecar` test binary).

use std::process::Command;
use std::thread;
use std::time::{Duration, Instant};

use supervisor::{Status, Supervisor, Timeouts, check_health};

fn fake_sidecar() -> Command {
    Command::new(env!("CARGO_BIN_EXE_fake-sidecar"))
}

fn fast() -> Timeouts {
    Timeouts {
        startup: Duration::from_secs(20),
        poll: Duration::from_millis(20),
    }
}

fn wait_for(sup: &Supervisor, pred: impl Fn(&Status) -> bool) -> Status {
    let end = Instant::now() + Duration::from_secs(30);
    loop {
        let s = sup.status();
        if pred(&s) {
            return s;
        }
        assert!(Instant::now() < end, "timed out, last status: {s:?}");
        thread::sleep(Duration::from_millis(20));
    }
}

fn is_healthy(s: &Status) -> bool {
    matches!(s, Status::Healthy { .. })
}

#[test]
fn healthy_sidecar_reports_version_then_stop_kills_it() {
    let sup = Supervisor::new(fast());
    sup.start(fake_sidecar());
    let Status::Healthy { version, port } = wait_for(&sup, is_healthy) else {
        unreachable!()
    };
    assert_eq!(version, "9.9.9");
    assert!(check_health(port).is_ok());
    sup.stop();
    // Port must be closed once the process is killed (the app-quit guarantee).
    let end = Instant::now() + Duration::from_secs(5);
    while check_health(port).is_ok() {
        assert!(Instant::now() < end, "sidecar still answering after stop");
        thread::sleep(Duration::from_millis(20));
    }
}

#[test]
fn crash_after_healthy_is_noticed_and_restart_recovers() {
    let sup = Supervisor::new(fast());
    sup.start(fake_sidecar());
    let Status::Healthy { port, .. } = wait_for(&sup, is_healthy) else {
        unreachable!()
    };
    // Kill it behind the supervisor's back, as `pkill` would.
    let pid = sup.pid().expect("running child");
    Command::new("kill")
        .arg("-9")
        .arg(pid.to_string())
        .status()
        .unwrap();
    let s = wait_for(&sup, |s| matches!(s, Status::Crashed { .. }));
    // Killed by a signal: no exit code.
    assert!(
        matches!(
            s,
            Status::Crashed {
                exit_code: None,
                ..
            }
        ),
        "{s:?}"
    );
    assert!(check_health(port).is_err());

    sup.start(fake_sidecar());
    wait_for(&sup, is_healthy);
    sup.stop();
}
