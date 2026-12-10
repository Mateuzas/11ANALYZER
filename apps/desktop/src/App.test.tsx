import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const invoke = vi.fn();
vi.mock("@tauri-apps/api/core", () => ({
	invoke: (...a: unknown[]) => invoke(...a),
}));

beforeEach(() => {
	invoke.mockReset();
});
afterEach(() => vi.useRealTimers());

describe("App sidecar states", () => {
	it("shows starting before the sidecar answers", async () => {
		invoke.mockReturnValue(new Promise(() => {}));
		render(<App />);
		expect(screen.getByText("Football Tactics Analyzer")).toBeInTheDocument();
		expect(screen.getByRole("status")).toHaveTextContent("starting");
	});

	it("shows healthy with the pipeline version", async () => {
		invoke.mockResolvedValue({
			state: "healthy",
			version: "0.1.0",
			port: 5000,
		});
		render(<App />);
		await waitFor(() =>
			expect(screen.getByRole("status")).toHaveTextContent("healthy"),
		);
		expect(screen.getByRole("status")).toHaveTextContent("0.1.0");
		expect(invoke).toHaveBeenCalledWith("sidecar_status");
	});

	it("shows the crash banner with exit code and restarts on click", async () => {
		invoke.mockResolvedValue({
			state: "crashed",
			exit_code: 3,
			reason: "process exited",
		});
		render(<App />);
		const alert = await screen.findByRole("alert");
		expect(alert).toHaveTextContent("exit code 3");
		await userEvent.click(screen.getByRole("button", { name: "Restart" }));
		expect(invoke).toHaveBeenCalledWith("restart_sidecar");
		expect(screen.getByRole("status")).toHaveTextContent("starting");
	});

	it("reports a signal kill without an exit code", async () => {
		invoke.mockResolvedValue({
			state: "crashed",
			exit_code: null,
			reason: "process exited",
		});
		render(<App />);
		expect(await screen.findByRole("alert")).toHaveTextContent("no exit code");
	});

	it("treats an IPC failure as a crash", async () => {
		invoke.mockRejectedValue("ipc down");
		render(<App />);
		expect(await screen.findByRole("alert")).toHaveTextContent("ipc down");
	});
});
