# Decisions that amend the plan

`docs/PLAN.md` is the original plan. The decisions below were made by Matas after it was written. **Where this file and the plan disagree, this file wins.** Briefs must quote the relevant decision.

## D1: Local only; cloud deferred (10 Dec 2026)
- No cloud work until the local pipeline has been measured end to end. Deferred: P3-1, P3-2, P3-3, P3-4, P3-8, and every "cloud GPU" comparison (R6, PF-7, the cloud estimate in P0-5 and P1-1).
- The second inference backend is **ONNX Runtime (CPU)** instead of CUDA, so Linux CI can run the pipeline. The backend layer stays pluggable so CUDA can be added later. P1-4's "Core ML and CUDA outputs match" becomes "Core ML and ONNX Runtime outputs match within tolerance".
- Opt-in telemetry in P1-10 is deferred (it needs a server). Crash reporting goes to a local log, unless a free service is approved later.
- P2-4 (Claude-written report text) needs a new design without a cloud endpoint. To be decided before Phase 2.

## D2: No paid Apple Developer account for now (10 Dec 2026)
- Builds are **ad-hoc signed** (`codesign -s -`, which Tauri does by default on Apple Silicon). They run on Matas's own Mac without notarization.
- P0-4's criterion "Signed and notarized app installs and opens on a fresh macOS user account" becomes "Ad-hoc signed app builds in CI and opens on the M4 MacBook Air from a fresh user account; sidecar crash is reported in the UI".
- Signing and notarization come back as a separate task once the app is shared with other people.

## D3: Public repo (10 Dec 2026)
- GitHub Actions is free for public repos, macOS runners included, so the macOS build may run on every PR (still inside the 15-minute budget).
- **Never commit footage, dataset files or model weights.** They live under `data/` and `models/`, which are git-ignored, and are fetched by scripts. Dataset licences forbid redistribution, and the repo is public.
- No API keys, certificates or personal data in the repo, issues or PR text.

## D4: Golden sets come from public datasets first (10 Dec 2026)
- **Pro set:** SoccerNet Game State Reconstruction (broadcast clips, with positions, teams and jersey numbers on the pitch). Free to download via the `SoccerNet` pip package or Hugging Face `SoccerNet/SN-GSR-2025`. Use it for research and evaluation only.
- **Wide-angle set (stand-in for semi-pro):** SoccerTrack v2. It has 10 full university-level matches from fixed panoramic 4K cameras, with per-frame pitch positions, IDs and teams, licensed CC BY 4.0. This is the closest public match to the camera a semi-pro club uses.
- **Real semi-pro footage:** Matas will source it later. It becomes a third set when available. Until then, criteria that say "semi-pro golden set" are measured on SoccerTrack v2.
- P0-6 therefore needs no hand-labelling. It becomes download scripts, conversion into the contract format, and the eval script. It goes to `ml-engineer`.
