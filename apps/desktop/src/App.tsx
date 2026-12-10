import { invoke } from "@tauri-apps/api/core";
import { useEffect, useState } from "react";

export type SidecarStatus =
	| { state: "starting" }
	| { state: "healthy"; version: string; port: number }
	| { state: "crashed"; exit_code: number | null; reason: string };

const POLL_MS = 500;

export default function App() {
	const [status, setStatus] = useState<SidecarStatus>({ state: "starting" });

	useEffect(() => {
		let alive = true;
		const poll = async () => {
			try {
				const s = await invoke<SidecarStatus>("sidecar_status");
				if (alive) setStatus(s);
			} catch (e) {
				if (alive)
					setStatus({ state: "crashed", exit_code: null, reason: String(e) });
			}
		};
		poll();
		const id = setInterval(poll, POLL_MS);
		return () => {
			alive = false;
			clearInterval(id);
		};
	}, []);

	const restart = async () => {
		setStatus({ state: "starting" });
		await invoke("restart_sidecar");
	};

	return (
		<main style={{ fontFamily: "system-ui", padding: 32 }}>
			<h1>Football Tactics Analyzer</h1>
			{status.state === "starting" && (
				<p role="status">Pipeline: starting...</p>
			)}
			{status.state === "healthy" && (
				<p role="status">Pipeline: healthy (version {status.version})</p>
			)}
			{status.state === "crashed" && (
				<div
					role="alert"
					style={{ background: "#fde8e8", padding: 16, borderRadius: 8 }}
				>
					<p>
						The pipeline stopped (
						{status.exit_code === null
							? "no exit code"
							: `exit code ${status.exit_code}`}
						): {status.reason}.
					</p>
					<button type="button" onClick={restart}>
						Restart
					</button>
				</div>
			)}
		</main>
	);
}
