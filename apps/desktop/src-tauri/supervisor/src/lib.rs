//! Supervises the pipeline sidecar: spawn it, read its port, poll `/health`,
//! notice when it exits, and kill it on request. No Tauri dependency, so it is
//! unit-testable (and lintable on Linux CI) without WebKit.

use std::io::{BufRead, BufReader, Read, Write};
use std::net::{Ipv4Addr, SocketAddr, TcpStream};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde::Serialize;

/// What the UI shows. Serialised as `{"state": "...", ...}`.
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "state", rename_all = "snake_case")]
pub enum Status {
    Starting,
    Healthy {
        version: String,
        port: u16,
    },
    /// The process exited (`exit_code` is None when killed by a signal) or never became healthy.
    Crashed {
        exit_code: Option<i32>,
        reason: String,
    },
}

#[derive(Debug, Clone, Copy)]
pub struct Timeouts {
    /// How long to wait for the sidecar to print its port and answer `/health`.
    pub startup: Duration,
    /// How often the monitor checks whether the process is still alive.
    pub poll: Duration,
}

impl Default for Timeouts {
    fn default() -> Self {
        // PyInstaller onedir cold start can take several seconds on first launch.
        Self {
            startup: Duration::from_secs(30),
            poll: Duration::from_millis(200),
        }
    }
}

/// Parses the sidecar's first stdout line, `PORT=<n>`.
pub fn parse_port(line: &str) -> Option<u16> {
    line.trim()
        .strip_prefix("PORT=")?
        .parse()
        .ok()
        .filter(|p| *p != 0)
}

/// Minimal blocking `GET /health` against 127.0.0.1; returns the reported version.
pub fn check_health(port: u16) -> Result<String, String> {
    let addr = SocketAddr::from((Ipv4Addr::LOCALHOST, port));
    let mut s =
        TcpStream::connect_timeout(&addr, Duration::from_millis(500)).map_err(|e| e.to_string())?;
    s.set_read_timeout(Some(Duration::from_secs(2))).ok();
    s.write_all(format!("GET /health HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n").as_bytes())
        .map_err(|e| e.to_string())?;
    let mut resp = String::new();
    s.read_to_string(&mut resp).map_err(|e| e.to_string())?;
    let (head, body) = resp.split_once("\r\n\r\n").ok_or("malformed response")?;
    if !head.contains(" 200") {
        return Err(format!(
            "unexpected status: {}",
            head.lines().next().unwrap_or("")
        ));
    }
    let v: serde_json::Value = serde_json::from_str(body).map_err(|e| e.to_string())?;
    if v["status"] != "ok" {
        return Err("status is not ok".into());
    }
    Ok(v["version"].as_str().unwrap_or("unknown").to_string())
}

struct Inner {
    status: Status,
    child: Option<Child>,
    /// Held open so the sidecar sees EOF on stdin when this process dies for any reason
    /// (SIGKILL, panic=abort, Force Quit); `pipeline serve` exits on that EOF.
    stdin: Option<ChildStdin>,
    /// Bumped on every start/stop so stale monitor threads stand down.
    generation: u64,
}

#[derive(Clone)]
pub struct Supervisor {
    inner: Arc<Mutex<Inner>>,
    timeouts: Timeouts,
}

impl Supervisor {
    pub fn new(timeouts: Timeouts) -> Self {
        let inner = Inner {
            status: Status::Crashed {
                exit_code: None,
                reason: "not started".into(),
            },
            child: None,
            stdin: None,
            generation: 0,
        };
        Self {
            inner: Arc::new(Mutex::new(inner)),
            timeouts,
        }
    }

    pub fn status(&self) -> Status {
        self.inner.lock().unwrap().status.clone()
    }

    /// Stops any running sidecar, then starts `cmd` and watches it in the background.
    /// One lock is held across stop, spawn and store, so concurrent starts cannot leak a child.
    pub fn start(&self, mut cmd: Command) {
        cmd.stdout(Stdio::piped()).stdin(Stdio::piped());
        let (generation, stdout) = {
            let mut g = self.inner.lock().unwrap();
            g.generation += 1;
            kill_locked(&mut g);
            let mut child = match cmd.spawn() {
                Ok(c) => c,
                Err(e) => {
                    g.status = Status::Crashed {
                        exit_code: None,
                        reason: format!("could not start: {e}"),
                    };
                    return;
                }
            };
            let stdout = child.stdout.take().expect("stdout piped");
            g.stdin = child.stdin.take();
            g.status = Status::Starting;
            g.child = Some(child);
            (g.generation, stdout)
        };
        // Read the port line on its own thread so a silent sidecar cannot block us.
        let (tx, rx) = mpsc::channel();
        thread::spawn(move || {
            let mut reader = BufReader::new(stdout);
            let mut line = String::new();
            let _ = reader.read_line(&mut line);
            let _ = tx.send(parse_port(&line));
            // Keep draining so the sidecar never blocks on a full stdout pipe.
            let _ = std::io::copy(&mut reader, &mut std::io::sink());
        });
        let me = self.clone();
        thread::spawn(move || me.monitor(generation, rx));
    }

    fn monitor(&self, generation: u64, port_rx: mpsc::Receiver<Option<u16>>) {
        let deadline = Instant::now() + self.timeouts.startup;
        let mut port: Option<u16> = None;
        let mut healthy = false;
        loop {
            {
                let mut g = self.inner.lock().unwrap();
                if g.generation != generation {
                    return; // stopped or replaced
                }
                if let Some(child) = g.child.as_mut()
                    && let Ok(Some(st)) = child.try_wait()
                {
                    g.status = Status::Crashed {
                        exit_code: st.code(),
                        reason: "process exited".into(),
                    };
                    g.child = None;
                    g.stdin = None;
                    return;
                }
            }
            if !healthy {
                if port.is_none() {
                    match port_rx.try_recv() {
                        Ok(Some(p)) => port = Some(p),
                        // First line was not `PORT=<n>` (or stdout closed): fail fast.
                        Ok(None) | Err(mpsc::TryRecvError::Disconnected) => {
                            self.fail_startup(generation, "no PORT line");
                            return;
                        }
                        Err(mpsc::TryRecvError::Empty) => {}
                    }
                }
                if let Some(p) = port
                    && let Ok(version) = check_health(p)
                {
                    let mut g = self.inner.lock().unwrap();
                    if g.generation != generation {
                        return;
                    }
                    g.status = Status::Healthy { version, port: p };
                    healthy = true;
                }
                if !healthy && Instant::now() > deadline {
                    self.fail_startup(generation, "health check timed out");
                    return;
                }
            }
            thread::sleep(self.timeouts.poll);
        }
    }

    // TODO(P1-2 job runner): re-poll /health after the first success so a hung but still-running
    // sidecar stops showing as healthy.

    /// Kills a sidecar that never became healthy (unless it was superseded meanwhile).
    fn fail_startup(&self, generation: u64, reason: &str) {
        let mut g = self.inner.lock().unwrap();
        if g.generation != generation {
            return;
        }
        g.stdin = None;
        let mut exited = None;
        if let Some(mut c) = g.child.take() {
            // A process that closed stdout is usually exiting: give it a moment to report why.
            for _ in 0..10 {
                exited = c.try_wait().ok().flatten();
                if exited.is_some() {
                    break;
                }
                thread::sleep(Duration::from_millis(20));
            }
            if exited.is_none() {
                let _ = c.kill();
                let _ = c.wait();
            }
        }
        g.status = match exited {
            Some(st) => Status::Crashed {
                exit_code: st.code(),
                reason: "process exited".into(),
            },
            None => Status::Crashed {
                exit_code: None,
                reason: reason.into(),
            },
        };
    }

    /// Kills the sidecar (if any). Safe to call repeatedly; used on app quit.
    pub fn stop(&self) {
        let mut g = self.inner.lock().unwrap();
        g.generation += 1;
        kill_locked(&mut g);
    }
}

fn kill_locked(g: &mut Inner) {
    g.stdin = None;
    if let Some(mut c) = g.child.take() {
        let _ = c.kill();
        let _ = c.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fast() -> Timeouts {
        Timeouts {
            startup: Duration::from_secs(20),
            poll: Duration::from_millis(20),
        }
    }

    fn sh(script: &str) -> Command {
        let mut c = Command::new("sh");
        c.arg("-c").arg(script);
        c
    }

    /// A real HTTP sidecar stand-in: prints PORT=<n>, answers /health like `pipeline serve`.
    fn fake_sidecar() -> Command {
        let py = r#"
import http.server, json, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b = json.dumps({"status": "ok", "version": "9.9.9"}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers()
        self.wfile.write(b)
    def log_message(self, *a): pass
s = http.server.HTTPServer(("127.0.0.1", 0), H)
print("PORT=%d" % s.server_address[1], flush=True)
s.serve_forever()
"#;
        let mut c = Command::new("python3");
        c.arg("-c").arg(py);
        c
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

    #[test]
    fn parse_port_accepts_port_line_only() {
        assert_eq!(parse_port("PORT=8123\n"), Some(8123));
        assert_eq!(parse_port("PORT=0"), None);
        assert_eq!(parse_port("PORT=abc"), None);
        assert_eq!(parse_port("hello"), None);
        assert_eq!(parse_port(""), None);
    }

    #[test]
    fn healthy_sidecar_reports_version_then_stop_kills_it() {
        let sup = Supervisor::new(fast());
        sup.start(fake_sidecar());
        let s = wait_for(&sup, |s| matches!(s, Status::Healthy { .. }));
        let Status::Healthy { version, port } = s else {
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
    fn crash_reports_exit_code() {
        let sup = Supervisor::new(fast());
        sup.start(sh("exit 3"));
        let s = wait_for(&sup, |s| matches!(s, Status::Crashed { .. }));
        assert_eq!(
            s,
            Status::Crashed {
                exit_code: Some(3),
                reason: "process exited".into()
            }
        );
    }

    #[test]
    fn crash_after_healthy_is_noticed_and_restart_recovers() {
        let sup = Supervisor::new(fast());
        sup.start(fake_sidecar());
        let Status::Healthy { port, .. } = wait_for(&sup, |s| matches!(s, Status::Healthy { .. }))
        else {
            unreachable!()
        };
        // Kill it behind the supervisor's back, as `pkill` would.
        let pid = {
            let g = sup.inner.lock().unwrap();
            g.child.as_ref().unwrap().id()
        };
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
        wait_for(&sup, |s| matches!(s, Status::Healthy { .. }));
        sup.stop();
    }

    #[test]
    fn never_healthy_times_out_and_kills_the_process() {
        let sup = Supervisor::new(Timeouts {
            startup: Duration::from_millis(300),
            poll: Duration::from_millis(20),
        });
        // Prints a port nobody listens on, then lingers.
        sup.start(sh("echo PORT=1; sleep 30"));
        let pid = child_pid(&sup);
        let s = wait_for(&sup, |s| matches!(s, Status::Crashed { .. }));
        assert_eq!(
            s,
            Status::Crashed {
                exit_code: None,
                reason: "health check timed out".into()
            }
        );
        assert!(!process_alive(pid), "timed-out sidecar must be killed");
    }

    fn child_pid(sup: &Supervisor) -> u32 {
        sup.inner.lock().unwrap().child.as_ref().unwrap().id()
    }

    fn process_alive(pid: u32) -> bool {
        Command::new("kill")
            .arg("-0")
            .arg(pid.to_string())
            .stderr(Stdio::null())
            .status()
            .unwrap()
            .success()
    }

    #[test]
    fn bad_first_line_fails_fast_and_kills_the_process() {
        let sup = Supervisor::new(Timeouts {
            startup: Duration::from_secs(20),
            poll: Duration::from_millis(20),
        });
        let t = Instant::now();
        sup.start(sh("echo hello; sleep 30"));
        let pid = child_pid(&sup);
        let s = wait_for(&sup, |s| matches!(s, Status::Crashed { .. }));
        assert!(t.elapsed() < Duration::from_secs(5), "did not fail fast");
        assert_eq!(
            s,
            Status::Crashed {
                exit_code: None,
                reason: "no PORT line".into()
            }
        );
        assert!(!process_alive(pid));
    }

    #[test]
    fn exit_before_handshake_reports_exit_code() {
        let sup = Supervisor::new(Timeouts {
            startup: Duration::from_secs(20),
            poll: Duration::from_millis(20),
        });
        sup.start(sh("exit 5"));
        let s = wait_for(&sup, |s| matches!(s, Status::Crashed { .. }));
        assert_eq!(
            s,
            Status::Crashed {
                exit_code: Some(5),
                reason: "process exited".into()
            }
        );
    }

    #[test]
    fn sidecar_gets_an_open_stdin_pipe_not_dev_null() {
        // `read` returns at once on EOF (what /dev/null gives) and exits 7; on an open pipe it blocks.
        let sup = Supervisor::new(fast());
        sup.start(sh("echo PORT=1; read x; exit 7"));
        thread::sleep(Duration::from_millis(500));
        assert_eq!(sup.status(), Status::Starting);
        sup.stop();
    }

    #[test]
    fn sidecar_sees_stdin_eof_when_supervisor_stops_holding_it() {
        // Models the parent dying: the kernel closes our end of the pipe.
        let sup = Supervisor::new(fast());
        let marker = std::env::temp_dir().join(format!("sup-eof-{}", std::process::id()));
        let _ = std::fs::remove_file(&marker);
        sup.start(sh(&format!(
            "echo PORT=1; cat >/dev/null; touch {}",
            marker.display()
        )));
        sup.inner.lock().unwrap().stdin = None; // drop our end, as process death would
        let end = Instant::now() + Duration::from_secs(5);
        while !marker.exists() {
            assert!(Instant::now() < end, "child never saw stdin EOF");
            thread::sleep(Duration::from_millis(20));
        }
        let _ = std::fs::remove_file(&marker);
        sup.stop();
    }

    #[test]
    fn missing_binary_is_reported_as_crash() {
        let sup = Supervisor::new(fast());
        sup.start(Command::new("/nonexistent/pipeline"));
        let s = sup.status();
        let Status::Crashed {
            exit_code: None,
            reason,
        } = s
        else {
            panic!("{s:?}")
        };
        assert!(reason.starts_with("could not start"));
    }

    #[test]
    fn status_serialises_for_the_ui() {
        let j = serde_json::to_value(Status::Healthy {
            version: "1".into(),
            port: 5,
        })
        .unwrap();
        assert_eq!(
            j,
            serde_json::json!({"state": "healthy", "version": "1", "port": 5})
        );
        let j = serde_json::to_value(Status::Starting).unwrap();
        assert_eq!(j, serde_json::json!({"state": "starting"}));
    }
}
