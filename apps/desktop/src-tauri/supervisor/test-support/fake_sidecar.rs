//! Test double for `pipeline serve`: prints `PORT=<n>` and answers `GET /health` with 200 JSON.
//! A Rust binary (not Python) so supervisor tests start instantly and identically on every runner.

use std::io::{Read, Write};
use std::net::TcpListener;

fn main() {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    println!("PORT={}", listener.local_addr().unwrap().port());
    for stream in listener.incoming().flatten() {
        let mut stream = stream;
        let mut buf = [0u8; 1024];
        let _ = stream.read(&mut buf);
        let body = r#"{"status": "ok", "version": "9.9.9"}"#;
        let _ = write!(
            stream,
            "HTTP/1.0 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{body}",
            body.len()
        );
    }
}
