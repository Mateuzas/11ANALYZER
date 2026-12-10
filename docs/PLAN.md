# Football tactics analyzer: validation and build plan

Dec 10, 2026 · @Matas

## Verdict

The idea is buildable and a real gap exists, but only if it stays narrow: camera-agnostic upload, one team at a time, coach-readable report with clips, built for semi-pro clubs whose footage is good enough to analyse, and validated on professional footage. Pieces of it already exist (Veo Analytics, Hudl Assist, SkillCorner), so the product wins on footage freedom, explanation quality and price, not on the tracking tech itself.

- **Feasible today:** player/ball detection, multi-object tracking, team split by shirt colour, pitch calibration from wide-angle footage, heatmaps, average positions, basic formation shape. Open-source baselines exist for all of these.
- **Hard but doable:** keeping player identities across a full 90 minutes, ball tracking in crowded moments, event detection (passes, shots, turnovers) at useful accuracy.
- **Hardest:** reliable per-player analysis without readable shirt numbers, and inconsistent camera work between clubs. The MVP asks the user to confirm the lineup and accepts usable semi-pro footage (wide tactical or auto-follow cameras) first, with professional footage as the accuracy benchmark.
- **Cost:** roughly 1 to 4 USD of rented GPU time per full match on an L4-class GPU, which is what the paid cloud plan costs us. Processing on the owner's own PC costs us nothing per match.

The recommendation is a local-first desktop app: analysis runs on the owner's PC by default, a hardware check estimates local versus cloud processing time, and a paid cloud plan is offered when the PC is slow. It is built in four phases, starting with a tracking-only MVP that produces a formation and heatmap report with clips, before any event detection or AI-written narrative.

## Market survey

Nobody sells exactly this to semi-pro clubs today: upload footage from any camera, pick a team, get a written tactical report with linked clips. The closest products either lock you into their own camera, use human taggers, or serve only professional clubs.

| Product | Who it serves | Footage source | What it produces | Overlap with this idea |
| --- | --- | --- | --- | --- |
| [Veo Analytics 2](https://support.veo.com/hc/en-us/articles/11873714080657-Veo-Analytics-2-Overview-and-features) | Grassroots to semi-pro clubs | Veo camera recordings, subscription required | Heatmaps, shot and pass maps, possession zones, 2D radar, AI-detected events, player stats, an AI "Coach Assist" | High. The strongest competitor, but tied to Veo hardware and plans |
| [Hudl Assist](https://www.hudl.com/products/assist/faq) | School and club teams | Uploaded film from any camera | Team and player stats tagged by human analysts, auto playlists per player | Medium. Same output style, but human-tagged and slower |
| [SkillCorner](https://www.sportstartups.org/top/video-analysis/) | Pro clubs, federations | Broadcast, tactical or wide-angle video | Tracking and physical data at scale | Medium on tech, low on audience: enterprise pricing, data not narrative |
| [Spiideo](https://www.folio3.com/ai/blog/veo-alternatives) | Clubs with fixed installs | Own fixed or portable cameras | Auto-recording and camera follow | Low. Capture product, not analysis |
| [PlayVista](https://www.folio3.com/ai/blog/veo-alternatives) | Amateur teams | Any camera, uploaded | Match reports within about 24 hours | Medium. Closest on "any camera", lighter on tactics |
| [AIS Intelligence](https://apps.apple.com/app/id6747912088) | Individuals, many sports | Phone uploads, 90 to 180 second clips only | Tactical patterns, claimed formation detection, scorecards | Low. Short clips, not full matches, 10 to 30 USD per month |
| [roboflow/sports](https://github.com/roboflow/sports) and similar GitHub projects | Developers | Any | Detection, tracking, team split, radar view demos | Building blocks, not a product |

**Where the gap is.** Three things are missing together in one product: freedom to use any wide-angle footage, analysis of one chosen team (including the opponent, for scouting), and an explanation a coach can act on ("your left side is exposed when the 8 pushes up", with the clips that prove it).

**Honest caution.** Veo is closest and moving fast; it already ships AI events and a coach assistant. Your edge has to be camera freedom, opponent scouting from any footage, and clearer tactical writing. If you later want to sell this, check those three points with five to ten real coaches before Phase 3.

## ML pipeline: what has to be built

The core is a chain of ten stages that turns raw video into "who was where, when, and what happened". Everything in the report (formation, strengths, clips) is computed from that table of positions and events, not from the video directly. That split is the most important design decision: the expensive video stages run once, and every analysis afterwards is cheap data work that can be re-run and tested.

| # | Stage | What it does | Starting point | Difficulty |
| --- | --- | --- | --- | --- |
| 1 | Ingest and normalise | Transcode to a fixed fps (e.g. 25) and resolution, split into chunks, detect scene cuts and replays | FFmpeg, PySceneDetect | Low |
| 2 | Player, referee and ball detection | Boxes per frame | YOLO-family or RF-DETR fine-tuned on football datasets (Roboflow Universe, SoccerNet) | Medium |
| 3 | Multi-object tracking | Link boxes into tracks over time | ByteTrack or BoT-SORT, plus a ReID embedding model | Medium |
| 4 | Team assignment | Split tracks into team A, team B, referees, goalkeepers | Shirt-colour embeddings clustered per match (the [roboflow/sports](https://github.com/roboflow/sports) approach) | Low to medium |
| 5 | Pitch calibration | Map pixels to metres on a 105 x 68 m pitch, per frame | Pitch keypoint or line model plus homography, smoothed over time | High on panning cameras |
| 6 | Identity stitching | Merge broken tracks into 11 players per side for the whole match | Track merging by team, position and ReID, plus user-confirmed lineup | High |
| 7 | Ball tracking and possession | Ball position, interpolation through gaps, nearest-player possession | Detector + Kalman-style interpolation | High |
| 8 | Event detection | Passes, shots, turnovers, set pieces, pressing actions | Rules on tracking data first; learned action spotting later (SoccerNet ball-action models) | High |
| 9 | Tactical analytics | Formation per phase, team shape and width, line height, pressing, heatmaps, player stats | Pure Python on the tracking table (pandas, Polars) | Medium |
| 10 | Report and clips | Pick moments that prove each finding, cut clips, write the explanation | FFmpeg cutting, an LLM (Claude) writing text only from computed numbers | Medium |

**What the research says about maturity.** The best published broadcast pipeline reached a GS-HOTA of 63.8 on the SoccerNet game state benchmark in 2024, where second place scored 43.2 ([paper](https://arxiv.org/html/2504.06357v1)). That team still lists identity swaps in crowded scenes, unreadable shirt numbers on distant players, and unstable calibration when few pitch lines are visible. In the 2025 team ball action spotting challenge, the winner scored 60.0 Team-mAP@1 ([results](https://arxiv.org/html/2508.19182v1)). In plain terms: positions and shapes are reliable enough to build on; automatic events are right more often than not, but must be shown as "detected, please check".

**Why the LLM only writes, never measures.** If Claude is asked to watch video and judge tactics, it will produce confident text you cannot test. If it is given a JSON of computed facts ("left back average x = 38 m, 14 turnovers in zone 4") and asked to explain them, every sentence traces back to a number and a clip. That keeps the report accurate and makes it testable in CI.

## Speed and accuracy: a two-pass segmented pipeline

The pipeline should not run full-detail analysis on every frame. A cheap scout pass first labels the whole match: who has the ball, when play is stopped, and which shots are not the main camera view. Then a detail pass spends GPU time only where the analysis needs it. In the Premier League the ball was in play for about 55 minutes per game early in 2025-26, 54.7% of match time ([Opta Analyst](https://theanalyst.com/articles/premier-league-ball-in-play-are-we-seeing-less-football-2025-26)); a regional-level study found a similar 59.5% ([study](https://pmc.ncbi.nlm.nih.gov/articles/PMC10442814)). Semi-pro recordings also hold warm-ups, half-time and, on streamed footage, replays, so the savings are large.

&#91;embedded content: two-pass segmented pipeline\]

Every segment still reaches the output table; what changes is how much GPU time each one gets.

**Two rules that keep accuracy**

- **Label, don't delete, the opponent's possession.** Half of a team's tactics is what it does without the ball: pressing, defensive shape, recovery runs. Possession splitting decides how much detail each segment gets, not whether it exists. A "quick report" mode can still analyse only the chosen team's possession and transitions when the owner wants speed.
- **Possession needs tracking, so the scout pass must be cheap tracking.** You cannot know who has the ball without finding players and ball first. The scout pass therefore runs a small detector at about 5 fps and low resolution, good enough for coarse possession and dead-ball detection, not for final numbers.

**Pass 1: scout (whole match, cheap)**

1. Decode the video once, sequentially, on the GPU decoder. Decoding is not the bottleneck: NVIDIA reports about 880 fps for 1080p H.264 on one NVIDIA decoder session, but far slower when seeking to scattered frames; Apple Silicon's media engine plays the same role through VideoToolbox ([PyNvVideoCodec performance](https://docs.nvidia.com/video-technologies/pynvvideocodec/pynvc-api-prog-guide/application-note.html)). So we always decode in order and drop the frames we don't need, never seek.
2. Shot-boundary and view check: TransNet V2 works on tiny 48 x 27 frames ([paper](https://arxiv.org/pdf/2008.04838)) to find cuts. A simple classifier marks each shot as main tactical view or not (replay, close-up, crowd).
3. Small detector at about 5 fps, 640 px wide: players, ball, team colours.
4. Segment labelling from those signals: team A possession, team B possession, transition (possession change plus or minus 3 s), set piece, dead ball, not game view. Dead ball is detected from low player speeds, a missing or out-of-bounds ball, and optionally the referee's whistle in the audio track, which is very cheap to analyse.

**Pass 2: detail (only where needed, adaptive)**

| Segment type | Detail pass treatment | Why |
| --- | --- | --- |
| Transitions | Full fps, full resolution, ball tiling | Where most tactical insight and most errors happen |
| Chosen team in possession | Full or half fps with interpolation | Build-up patterns, shape, passing lanes |
| Opponent in possession | Half fps with interpolation | Pressing and defensive shape change slower than the ball |
| Set pieces | Full fps from 2 s before the restart | Set-piece routines are short and position-precise |
| Dead ball | About 1 fps keep-alive tracking | Keeps player identities alive without paying for full tracking |
| Not game view | Skipped | Nothing tactical to measure |

**Speed techniques inside the detail pass**

- **Confidence-triggered detection:** run the detector every few frames and the tracker in between, detecting immediately when the tracker becomes unsure. One study measured 2.6 times the speed for a 12% relative drop in MOTA, versus a bigger drop for fixed skipping ([paper](https://arxiv.org/html/1902.00615v6)). The right cadence for football must be measured on our golden set.
- **Smart chunk boundaries:** split for parallel processing at dead-ball moments found by the scout pass, so no chunk cuts through a live attack. Cut with FFmpeg stream copy at keyframes (no re-encoding), with 2 s overlap for stitching tracks.
- **Keep frames on the GPU:** decoded frames go straight into the model without copying through system memory; batched FP16 inference; decode, inference and post-processing run as a pipeline in parallel threads.
- **Ball tiling only where it matters:** high-resolution crops around the ball's last known position, not across the whole frame.
- **Progressive results:** process transitions and the chosen team's possession first, so a preliminary report appears early, then fill in the rest.
- **Cache by content:** results keyed by video hash, model version and stage version, so re-running analytics never re-runs vision.
- **Cheap clips:** cut clips by stream copy at keyframes when possible; re-encode with the GPU encoder only for frame-exact clips or overlays.

**Expected gain.** If the detail pass covers about 60% of the footage and half of that at reduced fps, detail-pass GPU time should fall by roughly half compared with full processing. This is an estimate; spike R6 below measures it.

**Accuracy guards**

- Pad every segment boundary by 2 s, because labelling is never exact.
- If the scout pass is unsure (unusual footage, low confidence), fall back to full detail for that stretch.
- Every skip rule is tested on the golden set: a CI job compares tracking and event metrics with and without segmentation, and fails if accuracy drops by more than an agreed threshold.

**Research spikes (time-boxed, each ends in a written result and a recommendation)**

| Id | Question | Done when |
| --- | --- | --- |
| R1 | Fastest decode path on the M4 MacBook Air: FFmpeg with VideoToolbox, AVFoundation from a Swift helper, or PyAV; and how frames reach Core ML without extra copies | Throughput table on the M4 Air; one decode abstraction chosen that can later add NVDEC for cloud and Windows |
| R2 | Smallest scout detector and lowest fps that still label possession correctly, on semi-pro and professional footage | Segment labelling precision and recall at least 0.90 on both golden sets at the chosen setting |
| R3 | Best dead-ball signal: player speed, ball state, whistle audio, or a combination | Dead-ball recall at least 0.90 with under 5% of live play wrongly skipped |
| R4 | Detection cadence for confidence-triggered detection in football | Speed versus tracking accuracy curve; cadence picked with written tradeoff |
| R5 | Chunking at dead balls versus fixed-length chunks, including how a fanless laptop throttles over a long run | Track-stitching error, wall time and sustained throughput over 90 minutes compared on 3 matches |
| R6 | End-to-end gain of the two-pass design | Total time and accuracy versus single-pass on both golden sets, on the M4 Air and the cloud GPU |

The build tasks that follow from these spikes are S-1 to S-4 in Phase 1.

## Report experience: where the app shines

The report is the product; everything else exists to feed it. It gets its own workstream, its own designer-minded agent, and its own quality bar, starting in Phase 1 rather than being polished at the end. The visual direction is a premium product-page feel: large confident type, generous white space, one idea per screen, and motion that explains rather than decorates. It is inspired by that style, not a copy of any company's pages or assets.

**Experience principles**

- **Story first, data on demand.** The report opens with a summary: formation, the three biggest strengths, the three biggest weaknesses. Each finding is a scroll chapter: a headline sentence, the animated pitch that proves it, then the clip. Tables and raw numbers sit one click deeper.
- **Pitch and video move together.** A 2D animated pitch replays the tracking data in sync with the clip; scrubbing one moves the other. Hovering a player highlights them in both.
- **Scroll-driven motion.** Formation shapes morph as you scroll from in-possession to out-of-possession; heatmaps fade in by phase; passing networks draw themselves. All of it respects the system's reduced-motion setting.
- **Every claim is clickable.** Any number or sentence opens the clips and frames behind it, which is the same traceability rule the report text follows.
- **Fast on a normal laptop.** 60 fps animations, report opens in under 2 seconds, clips start in under 1 second from local files.

**Suggested stack** (final picks come from the skills thread)

- React with TypeScript inside the Tauri shell; Motion (formerly Framer Motion) for transitions and layout animation; GSAP ScrollTrigger for scroll-driven chapters.
- PixiJS (WebGL canvas) for the animated pitch, because 22 players and a ball at 25 fps is too much for SVG; D3 or visx for static charts.
- A design-token system (colour, type scale, spacing, motion durations) defined once and shared by every component.
- Storybook for every report component, with visual regression snapshots in CI.

**Report workstream tasks**

| Id | Component | Task | Acceptance criteria | Depends on |
| --- | --- | --- | --- | --- |
| U-1 | Design | Design system: tokens, type scale, colour for two teams, motion guidelines, report layout grid; clickable prototype of the full report | Prototype reviewed and approved by Matas before U-3 starts | P0-2 |
| U-2 | Data | Report view model: one JSON per report that the UI reads, built from facts, events and tracking samples, versioned in `contracts/` | UI renders entirely from fixture files; no pipeline needed to develop the UI | P0-2 |
| U-3 | Web UI | Summary hero and finding chapters with scroll-driven transitions | Lighthouse performance and accessibility at least 90; reduced-motion mode works | U-1, U-2 |
| U-4 | Web UI | Animated 2D pitch (PixiJS) synced to the clip player, with scrubber and player highlight | 60 fps on the reference laptop with 22 players and ball; pitch and video stay within 1 frame of each other | U-2, P1-8 |
| U-5 | Web UI | Interactive layers: formation morph, heatmaps by phase, passing network, player cards | Each layer has Storybook stories and visual regression snapshots | U-3, U-4 |
| U-6 | Quality | Usability test with 3 to 5 coaches on real reports; fix list fed back into U-3 to U-5 | Every coach finds the top weakness and its clip within 60 seconds without help | U-5 |

P1-9 (report screen) becomes U-3 and U-4 in Phase 1; U-5 and U-6 run in Phase 2 alongside events and the written report.

## Architecture, infrastructure and cost

The product is a desktop app that runs the whole pipeline on the owner's computer by default, built first for macOS on Apple Silicon (the target machine is Matas's M4 MacBook Air). A cloud service with rented GPUs is an optional paid plan for faster processing. The key engineering rule: the pipeline is ONE Python package with one entry point and pluggable inference backends (Core ML on Mac, TensorRT or CUDA in the cloud), so there is never a second implementation to keep in sync.

&#91;embedded content: system architecture · 7 components\]

The hardware check runs once on install and again before each match: it reads the chip, memory and power state, then processes a 30-second benchmark clip and extrapolates to the full match, including the slowdown a fanless MacBook Air shows under long sustained load. The app shows both numbers (for example, "about 2 h here, about 25 min with the cloud plan") and the owner chooses.

**Components**

- **Desktop shell:** Tauri (small app bundle, Rust shell) with a React and TypeScript UI, built as a signed and notarized macOS app first. The same React components can later power a web viewer for cloud reports.
- **Local pipeline runner:** the Python pipeline packaged as a sidecar process the shell starts and talks to over a local HTTP or stdio API. On the Mac, models are converted to Core ML so they can run on the Neural Engine and GPU; on an M4 Mac mini, Core ML ran YOLO26n detection in about 7.6 ms per frame on CPU plus Neural Engine ([Ultralytics](https://docs.ultralytics.com/integrations/coreai)). If the Python Core ML path proves slow, inference moves into a small Swift helper process.
- **Video decode:** the Apple media engine through VideoToolbox (FFmpeg `-hwaccel videotoolbox` or AVFoundation), never software decode.
- **Hardware check and estimator:** detects chip, GPU cores, memory and power source, runs the benchmark clip, stores a speed profile, and predicts local time per match.
- **Local library:** SQLite for matches and reports; video, Parquet tracking tables and clips as files in a user-chosen folder. Video never leaves the Mac unless the owner picks the cloud plan.
- **Model updates:** models downloaded on first run and updated separately from the app, with checksums, so a model fix does not need a new app release.
- **Report text:** the Claude API call needs internet and an API key we control, so it goes through a small cloud endpoint. Offline, the app still shows all numbers, charts and clips, just without the written narrative.
- **Cloud plan (Phase 3):** FastAPI for accounts, billing and uploads; PostgreSQL; S3-compatible storage; a Redis queue; GPU workers running the same pipeline package in Docker on serverless NVIDIA GPUs (RunPod, Modal). Results are synced back into the local library.
- **Observability:** opt-in anonymous telemetry from the app (stage durations, failures, hardware profile) so estimates improve; Sentry for crashes; Prometheus metrics in the cloud.

**Processing time and cost per 90-minute match (approximate, December 2026)**

| Where it runs | Expected time | Our cost | Basis |
| --- | --- | --- | --- |
| M4 MacBook Air (10-core CPU, 8 or 10-core GPU, 16-core Neural Engine, 16 to 32 GB memory, [specs](https://everymac.com/systems/apple/macbook-air/specs/macbook-air-m4-10-core-cpu-8-core-gpu-13-2025-specs.html)) | about 1 to 3 hours with the two-pass design, on mains power | 0 USD | Small detectors run in single-digit milliseconds per frame on M4 with Core ML; larger tracking, ReID and calibration models and fanless throttling slow a long run. Estimate only |
| Other Apple Silicon Macs (Pro and Max chips) | faster than the Air; to be measured | 0 USD | More GPU cores and active cooling |
| Cloud plan, NVIDIA L4 GPU | about 1 to 4 GPU-hours, under 1 hour wall time when chunks run in parallel | 1 to 4 USD of GPU, plus storage and transfer | 135,000 frames at 25 fps; L4 at 0.69 to 0.75 USD per hour on [RunPod](https://www.runpod.io/gpu-cloud/pricing) |
| Report text (any mode) | seconds | a few cents | One Claude API call over a compact facts JSON |

All local timings are estimates until the Phase 0 benchmark measures them on the M4 MacBook Air.

Local-first changes the money story. Fixed cloud costs stay near zero until the cloud plan launches, and each cloud match costs us 1 to 4 USD, so plan pricing must sit well above that. The engineering cost moves to packaging instead: a signed, notarized Mac app that ships Python, Core ML models and FFmpeg, and keeps working across macOS updates.

## Hard technical risks

Footage quality, not model choice, decides whether this product works. Each risk below has a mitigation built into the plan.

| Risk | Why it is hard | Mitigation in the plan |
| --- | --- | --- |
| Footage variety | Semi-pro clubs film with different systems (wide tactical cameras, auto-follow cameras, streamed footage with replays); professional broadcast cuts to close-ups | MVP accepts usable semi-pro footage; an import check scores pitch visibility and warns before a long run. Professional footage is the accuracy benchmark, with broadcast handling added in Phase 4 |
| Running on a fanless MacBook Air | Long sustained loads make a fanless laptop slow down; memory is shared between CPU, GPU and models | Core ML models sized for the Neural Engine; chunked processing that saves progress; benchmark measures sustained, not peak, speed; cloud plan for long or urgent jobs |
| Mac packaging and updates | Shipping Python, Core ML models and FFmpeg in a signed, notarized app; macOS updates can break things | Tauri shell plus a frozen Python sidecar; models downloaded separately; notarization in CI; auto-update with staged rollout |
| Later Windows and NVIDIA support | The cloud runs NVIDIA, Macs run Core ML; two inference backends can drift | One pipeline package, backend chosen by config; CI runs the golden set on both backends and compares outputs |
| Player identity over 90 minutes | Tracks break on every occlusion; shirt numbers are often unreadable on wide shots | User confirms the lineup and can fix identities in a review screen; per-player stats ship only after team-level analysis is solid |
| Pitch calibration | Few visible lines, non-standard pitch sizes, camera motion | Ask for pitch dimensions at import; smooth homographies over time; drop frames with low calibration confidence instead of guessing |
| Ball tracking | Small, fast, often hidden or in the air | Interpolate short gaps; possession inferred from player proximity; treat ball-dependent metrics as lower confidence |
| Event accuracy | Even benchmark winners miss many events | Rules on tracking data first; label every event as detected; let the coach correct them, and keep corrections as training data |
| Ground truth for testing | Without labelled matches, no one can say if a change made it better | Two golden sets early: semi-pro matches hand-checked by us, and professional footage from public datasets such as SoccerNet |
| Rights and privacy | Matches show players and third parties; broadcast footage is copyrighted | Local-first helps: video stays on the Mac by default. Cloud plan needs terms on footage rights, private storage, deletion on request and retention limits |
| LLM making things up | Fluent text can claim things the data does not support | LLM sees only computed facts and must cite a fact id for each claim; a CI check rejects reports with uncited claims |

## Phased build plan

The build runs in four phases plus a dedicated performance sprint (Phase 1.5), each ending in something a coach can use. Phase 0 defines the shared data contracts first, so several coding agents can then work in parallel without stepping on each other.

**Rules for the agent team**

- One monorepo: `apps/desktop`, `pipeline/` (one package per stage, one CLI entry point), `services/cloud`, `analytics/`, `infra/`, `contracts/`.
- Every stage reads and writes the versioned schemas in `contracts/` (tracking Parquet schema, events schema, facts JSON, report JSON). A schema change is its own reviewed PR.
- Every task ships with tests and must pass CI before merge. Pipeline tasks are measured against the golden set, with the metric threshold written in the task.
- Each task below is sized for one agent and one PR. Task ids are referenced in branch names and PR titles.
- Agents use the [ponytail](https://github.com/DietrichGebert/ponytail) plugin, so they reuse existing code, libraries and built-ins (FFmpeg, ONNX Runtime, the contracts package) before writing new code. The full skills stack is in the [skills doc](https://claude.ai/artifact/3p2RdgYQvHARSXVeziDZ1a).

### Phase 0: Foundations (about 1 to 2 weeks)

| Id | Component | Task | Acceptance criteria | Depends on |
| --- | --- | --- | --- | --- |
| P0-1 | Repo | Monorepo scaffold, linting, formatting, pre-commit, Dev Container | `make test` and `make lint` pass on a clean clone; README explains local setup in under 10 steps | none |
| P0-2 | Contracts | Define tracking, events, facts and report schemas with Pydantic and JSON Schema | Schemas versioned; sample files validate; contract tests run in CI | P0-1 |
| P0-3 | CI/CD | GitHub Actions: lint, unit tests, type checks on Linux; macOS runners build the pipeline package and the app bundle | Pipeline under 15 minutes on PRs; main branch produces an installable Apple Silicon build | P0-1 |
| P0-4 | Desktop skeleton | Tauri app that starts the Python sidecar, checks it is healthy, and shows a hello screen | Signed and notarized app installs and opens on a fresh macOS user account; sidecar crash is reported in the UI | P0-3 |
| P0-5 | Benchmark | Hardware detection plus a 30-second benchmark clip that times each pipeline stage and extrapolates to 90 minutes, including sustained-load slowdown | Prediction within 25% of a real full-match run on the M4 MacBook Air, on mains and battery power | P0-4 |
| P0-6 | Golden sets | Semi-pro set: 3 to 5 matches with rights to use, 5 minutes of each hand-labelled (positions every 1 s, team, key events). Pro set: matching clips from public datasets such as SoccerNet | Labels stored in the contract format; an evaluation script prints metrics per set for any pipeline output | P0-2 |

### Phase 1: MVP, tracking report (about 4 to 6 weeks)

Goal: import a match on the owner's PC, pick a team, get formation, team shape, heatmaps and average positions, with clips of example moments. No events and no AI text yet.

| Id | Component | Task | Acceptance criteria | Depends on |
| --- | --- | --- | --- | --- |
| P1-1 | Desktop | Import flow: pick a video file, enter pitch size, pick the team from thumbnails, see the time estimate | E2E test (Playwright against the Tauri app) covers import to job started | P0-5 |
| P1-2 | Desktop | Local job runner: queue, progress, pause and resume from the last finished chunk, cancel; keeps the Mac awake while running | Killing the app mid-run and reopening resumes without redoing finished chunks | P0-4 |
| P1-3 | Pipeline | Ingest: hardware decode, chunk, scene-cut detection, footage quality score | Rejects footage with under 50% pitch visibility with a clear message; 90 minutes ingests in under 10 minutes on the M4 Air | P0-2 |
| P1-4 | Pipeline | Detection and tracking for players, referees and ball, with Core ML (Mac) and CUDA (cloud) backends | Player detection recall at least 0.90 on both golden sets; Core ML and CUDA outputs match within tolerance | P1-3 |
| P1-5 | Pipeline | Team assignment by shirt colour clustering | At least 95% of player-frames assigned to the correct team on both golden sets | P1-4 |
| P1-6 | Pipeline | Pitch calibration and pixel-to-metre projection | Median position error under 2 m on the golden sets; low-confidence frames flagged | P1-3 |
| P1-7 | Analytics | Formation per phase (in and out of possession estimated by team centroid movement), width, depth, line height, heatmaps | Deterministic output for the same input; unit tests on synthetic tracking data with known formations | P1-5, P1-6 |
| P1-8 | Clips | Cut example clips for each finding with FFmpeg, with an optional 2D overlay | Every finding has at least one clip; clips play inside the app | P1-7 |
| P1-9 | Desktop | Report screen (delivered as U-3 and U-4) | See report workstream | P1-7, P1-8 |
| P1-10 | Ops | Model download and update service, crash reporting, opt-in telemetry of stage timings | Models verified by checksum; a full match on the M4 MacBook Air finishes in under 3 hours on mains power | P1-4 |

Segmented two-pass pipeline tasks (start after research spikes R1 to R5; see the speed and accuracy section):

| Id | Component | Task | Acceptance criteria | Depends on |
| --- | --- | --- | --- | --- |
| S-1 | Pipeline | Scout pass: one sequential hardware decode, shot-boundary and view check, small detector at about 5 fps, coarse team and ball positions | Full 90-minute scout pass under 10 minutes on the M4 MacBook Air | P1-3, R1, R2 |
| S-2 | Pipeline | Segment labeller: possession A or B, transition, set piece, dead ball, not game view; 2 s padding; low-confidence fallback to full detail | Segment precision and recall at least 0.90; under 5% of live play wrongly skipped, on semi-pro and pro golden sets | S-1, R3 |
| S-3 | Pipeline | Adaptive detail runner: per-segment fps and resolution policy from a config file, confidence-triggered detection, chunk boundaries at dead balls | Tracking metrics within the agreed threshold of single-pass; detail-pass compute at least 40% lower on the golden sets | S-2, P1-4, R4, R5 |
| S-4 | Desktop | Progressive results and content cache: transitions and chosen-team possession first; cache keyed by video hash, model and stage version | A preliminary report shows before the full run ends; re-running analytics with unchanged inputs skips all vision stages | S-3, P1-9 |

### Phase 1.5: Performance sprint (about 3 to 5 weeks)

Goal: cut full-match processing time on the M4 MacBook Air as far as it will go without losing accuracy. It comes right after Phase 1 for a reason: you can only optimise a pipeline that works end to end and has a measured baseline. Optimising earlier means guessing which part is slow, and the guess is usually wrong.

**Targets** (set against the Phase 1 baseline from P1-10)

- At least 3 times faster than the Phase 1 baseline for a 90-minute match on the M4 Air, on mains power.
- Stretch goal: under 30 minutes per match on the M4 Air.
- Accuracy on both golden sets stays within the agreed threshold of the baseline (for example, no metric drops by more than 2 points).
- Sustained speed, measured over a full match, not a 1-minute burst, because the fanless Air slows down when hot.

**Method: one change at a time**

1. Profile first: per-stage timings, plus Instruments and the Xcode Core ML performance report, which shows which model layers fall back from the Neural Engine to CPU.
2. Pick the biggest bottleneck only.
3. Make one change, re-run the golden sets, and record time and accuracy in a performance log.
4. Keep the change only if it is faster and accuracy holds; otherwise revert it and log why.

This log becomes the evidence for every later decision, and it stops "optimisations" that quietly hurt accuracy.

**Techniques to try, roughly in order of expected gain**

- **Do less work:** tune the two-pass segment policy (S-3), detection cadence and input resolution per stage.
- **Make models Neural-Engine friendly:** replace layers that fall back to CPU; convert with fixed input shapes; use FP16 everywhere.
- **Quantise weights and activations to int8 (W8A8):** Apple says M4 has extra int8 throughput on the Neural Engine, and its benchmarks show about 1.6 to 2.5 times lower latency for W8A8 models, while weight-only compression barely changes speed ([coremltools](https://apple.github.io/coremltools/docs-guides/source/opt-quantization-perf.html)).
- **Distil smaller models:** train a small student detector on labels made by the big model; keep the big model only for hard segments.
- **Run the chip's units at the same time:** detector on the Neural Engine, ReID on the GPU, calibration and tracking on the CPU, connected as a pipeline so no unit waits.
- **Zero-copy frames:** pass decoded frames from VideoToolbox to Core ML without copying them through Python arrays.
- **Cheaper calibration and ReID:** compute the camera model on keyframes and interpolate between them; run ReID only when two tracks are ambiguous.
- **Move hot loops out of Python:** tracking and post-processing in Rust or Swift, or vectorised NumPy, wherever profiling shows Python overhead.
- **Thermal-aware scheduling:** batch sizes and parallelism tuned for sustained, not peak, speed.

**Keeping it fast afterwards**

Performance budgets join CI and fail a pull request that makes a stage slower than its budget. GitHub's hosted Apple Silicon runners catch big regressions; a nightly full-match run on a dedicated Apple Silicon machine (Matas's Air at first, a Mac mini later) tracks the real number.

| Id | Component | Task | Acceptance criteria | Depends on |
| --- | --- | --- | --- | --- |
| PF-1 | Ops | Performance harness: per-stage timers, sustained full-match benchmark, performance log, CI budget check | One command produces a time and accuracy report per stage on both golden sets; starts in Phase 0 next to P0-5 | P0-5 |
| PF-2 | Pipeline | Profiling pass and bottleneck report for the Phase 1 pipeline on the M4 Air | Written ranking of stages by time share, with Neural Engine fallback layers listed | PF-1, P1-10 |
| PF-3 | Models | Neural-Engine-friendly conversion and W8A8 quantisation of detector and ReID | Each model at least 1.5 times faster with accuracy within threshold, or a written reason why not | PF-2 |
| PF-4 | Models | Distil a small scout and detail detector from the large model | Detail-pass detection at least 2 times faster at equal recall on both golden sets | PF-2 |
| PF-5 | Pipeline | Concurrent pipeline across Neural Engine, GPU and CPU with zero-copy frames | No unit idle more than 20% of the run in Instruments traces; end-to-end time improved and logged | PF-3 |
| PF-6 | Pipeline | Keyframe calibration with interpolation; ReID on demand; hot loops moved out of Python | Each change logged with time and accuracy; kept only where both targets hold | PF-2 |
| PF-7 | Ops | Final sustained benchmark and updated estimator model | Phase target met (at least 3 times faster) or the gap explained; the in-app estimate stays within 25% | PF-3 to PF-6 |

### Phase 2: Events, explanation and better clips (about 4 to 6 weeks)

| Id | Component | Task | Acceptance criteria | Depends on |
| --- | --- | --- | --- | --- |
| P2-1 | Pipeline | Ball tracking with gap interpolation and possession assignment | Possession owner correct in at least 80% of golden-set seconds | P1-4 |
| P2-2 | Analytics | Rule-based events: passes, turnovers, shots, set pieces, pressing actions | Precision and recall per event type reported in CI; no merge if any drops more than 3 points | P2-1 |
| P2-3 | Analytics | Tactical findings: build-up patterns, pressing height, transitions, exposed zones, strengths and weaknesses scored from facts | Each finding links to fact ids and at least two clip timestamps | P2-2 |
| P2-4 | LLM | Claude writes report sections from the facts JSON with structured output, through a small authenticated cloud endpoint so the API key never ships in the app; every claim cites fact ids | CI check fails on any uncited claim; prompt and model version pinned and logged | P2-3 |
| P2-5 | Web | Event timeline, filter clips by finding, coach can mark an event as wrong | Corrections saved and exported as labelled data | P2-2 |

### Phase 3: Cloud plan, players and scouting (about 6 to 10 weeks)

| Id | Component | Task | Acceptance criteria | Depends on |
| --- | --- | --- | --- | --- |
| P3-1 | Cloud infra | Terraform for API host, PostgreSQL, S3-compatible storage, Redis, serverless GPU endpoint; staging and production | `terraform plan` clean; secrets in a secret manager, none in the repo; budget alerts on GPU spend | P1-4 |
| P3-2 | Cloud API | Accounts, plans and billing (Stripe), resumable uploads to signed URLs, job status, result download | Integration tests for every job state; failed payment blocks new cloud jobs only | P3-1 |
| P3-3 | Cloud workers | Run the same pipeline package in Docker on rented GPUs, chunks in parallel, results synced to the local library | Identical outputs to a local run on the golden set; full match under 1 hour wall time | P3-1 |
| P3-4 | Desktop | "Process in the cloud" choice beside the local estimate, upgrade prompt when local time is over a threshold | Both estimates shown before every run; E2E test covers the upgrade path in staging | P3-2, P0-5 |
| P3-5 | Pipeline | Identity stitching across the match, lineup confirmation and a manual fix screen | After user confirmation, at least 90% of player-time attributed to the right player | P1-5 |
| P3-6 | Analytics | Individual player reports: positions, involvement, duels, distance and sprints | Numbers reconcile with team totals; per-player clip reel generated | P3-5, P2-2 |
| P3-7 | Product | Opponent scouting mode and multi-match trends | Same report produced for either team; trends across at least 3 matches | P2-3 |
| P3-8 | Ops | Load tests for the cloud plan, backups, retention and deletion jobs, security review | 10 concurrent cloud matches processed; data deletion verified end to end | P3-3 |

### Phase 4: Optional extensions

- Windows build with NVIDIA (TensorRT) and other GPUs (DirectML) as local backends.
- Professional broadcast footage support (camera cuts, replays, close-ups).
- Learned action-spotting model trained on coach corrections plus SoccerNet data.
- Single panning-camera support.
- Web viewer to share a finished report with players by link.

## Agent orchestration: how the work is split and who does it

The main agent is a tech lead, not a coder. It owns the task board, hands each task to a subagent with a precise brief, checks the result against the acceptance criteria, and merges. It writes no feature code itself, because the moment it does, nobody is reviewing the big picture.

&#91;embedded content: one task's path to merge\]

A reviewer that requests changes sends the task back to the same worker; tasks outside the human-gate list go straight from review to merge.

### How the main agent splits the work

1. **The plan is the task board.** Every row in the phase tables (P0-1, S-2, U-4 and so on) is one task, one subagent, one branch, one pull request. The "Depends on" column turns the tables into a dependency graph.
2. **A task is ready when all its dependencies are merged.** The main agent repeatedly picks ready tasks and dispatches them; nothing starts on unmerged work.
3. **Run in parallel only when tasks don't overlap.** Two tasks can run at the same time if they touch different folders and neither changes a contract in `contracts/`. Each subagent works in its own git worktree, so parallel work never shares files. Cap it at 3 to 4 subagents at once: more than that and review becomes the bottleneck, and merge conflicts grow.
4. **Run in sequence when it changes a shared foundation.** Contracts (P0-2, U-2), CI (P0-3) and anything in a research spike's "Done when" that later tasks depend on go one at a time, and everything waiting on them pauses until they merge.
5. **Research spikes before build tasks.** R1 to R6 run early and in parallel; their written results are attached to the briefs of the build tasks that depend on them.

**What runs in parallel, phase by phase**

| Phase | Sequential first | Then in parallel |
| --- | --- | --- |
| Phase 0 | P0-1 scaffold, then P0-2 contracts and P0-3 CI | P0-4 desktop skeleton, P0-6 golden sets, U-1 design system; then P0-5 benchmark |
| Phase 1 | Spikes R1 to R5 (in parallel with each other) | Pipeline track (P1-3 to P1-6, S-1 to S-3), analytics track (P1-7, P1-8), report track (U-2 to U-4), desktop track (P1-1, P1-2) |
| Phase 2 | P2-1 ball and possession | P2-2 events, U-5 interactive layers; then P2-3, P2-4 |
| Phase 3 | P3-1 cloud infra | Cloud API, cloud workers and desktop upgrade path; player and scouting work in a separate track |

### The handoff: brief in, report out

Every dispatch uses the same brief, so a subagent never has to guess:

- Task id and one-sentence goal.
- Files and folders it may change, and the ones it must not.
- The contracts it reads or writes, with schema versions.
- Acceptance criteria copied from the plan, plus the exact test and evaluation commands.
- Linked research-spike results and earlier decisions.
- Out of scope: what not to do, even if it looks useful.

Every subagent returns the same report: the pull request link, test and evaluation output, each acceptance criterion marked met or not with evidence, what it decided and why, and open questions. A report without evidence counts as not done.

### Review gates

1. **CI gate (automatic):** lint, types, unit tests, contract tests, golden-set metrics, performance budgets. Red means the task goes back to the same subagent with the failure output.
2. **Independent review (agent):** a fresh reviewer subagent that did not write the code checks correctness, the acceptance criteria and the ponytail rule (reuse before writing new code). The reviewer is never a cheaper model than the author.
3. **Human gate (Matas):** required for contract changes, the U-1 design prototype, the end of each phase, anything touching signing, secrets, billing or cloud spend, and any merge to the release branch. Everything else merges after gates 1 and 2.

### Choosing each subagent's model

Pick the model the way you would staff a team: by how ambiguous the task is and how expensive a mistake would be, not by how big it is. Current Claude models and their API prices per million input and output tokens:

| Model | Price (in / out) | Use it for in this project | Effort |
| --- | --- | --- | --- |
| Claude Fable 5.2 (`claude-fable-5-2`) | 8 / 40 USD | Only with Matas's approval, for a specific stuck task or a hard architecture call | high |
| Claude Opus 5.5 (`claude-opus-5-5`) | 4 / 20 USD | The main agent; contracts and architecture (P0-2, U-2); hard ML (tracking, identity stitching, calibration, segmentation, spikes R2 to R5); the reviewer for every task; the lead's own diagnosis when a task fails three times | high, xhigh for the main agent's planning |
| Claude Sonnet 5.5 (`claude-sonnet-5-5`) | 2 / 10 USD | Well-specified build tasks with clear acceptance criteria: desktop UI, report components, API endpoints, CI workflows, analytics functions, tests | medium to high |
| Claude Haiku 5.5 (`claude-haiku-5-5`) | 0.10 / 0.50 USD | Mechanical work: scaffolding, fixture files, renames, docs, reading and summarising large logs or test output for another agent | low to medium |

**The rule in one line:** each task keeps the model its agent type was given; a failed task is retried by the same model, with the branch, the brief and every earlier failure report attached. After three failed attempts the main agent stops retrying, diagnoses the problem itself, and either rewrites the brief, splits the task, or asks Matas. Fable 5.2 is used only when Matas approves it for a specific stuck task.

**Why it works.** Cost per completed task matters more than cost per request: a cheap model that needs four attempts and a long review costs more than a stronger one that passes first time. That's why the reviewer and the main agent sit on Opus (their mistakes multiply across every task), while well-briefed build work goes to Sonnet. Track tokens and cost per merged pull request from the first week, so the table is tuned by evidence, not guesses. Prices from the Claude API reference as of December 2026; check them again before budgeting.

## Open decisions

- [ ] Which semi-pro camera systems to support first (wide tactical, auto-follow, streamed); this decides which footage goes into the golden set.
- [ ] Minimum supported Mac: Apple Silicon only (assumed), and whether 16 GB of memory is enough for the full model set.
- [ ] Cloud plan pricing and the local-time threshold that triggers the upgrade suggestion.
- [ ] Personal tool or a product for other clubs. A product needs club interviews before Phase 3 and a privacy review before the cloud plan launches.

Decided on 10 December 2026: processing runs on the owner's computer by default, with a hardware check that compares local and cloud estimates and suggests the paid cloud plan for faster processing. The target is semi-pro footage, validated on professional footage. The first platform is macOS on Apple Silicon (M4 MacBook Air).

Claude skills for design, testing and CI/CD are researched in a separate thread and will slot into the agent rules above.

## Sources

- [Veo Analytics 2: overview and features](https://support.veo.com/hc/en-us/articles/11873714080657-Veo-Analytics-2-Overview-and-features)
- [Hudl Assist FAQ](https://www.hudl.com/products/assist/faq)
- [Top sports video analysis startups 2026](https://www.sportstartups.org/top/video-analysis/)
- [Folio3: Veo alternatives](https://www.folio3.com/ai/blog/veo-alternatives)
- [AIS Intelligence on the App Store](https://apps.apple.com/app/id6747912088)
- [roboflow/sports README](https://raw.githubusercontent.com/roboflow/sports/main/README.md)
- [From Broadcast to Minimap: state-of-the-art SoccerNet game state reconstruction](https://arxiv.org/html/2504.06357v1)
- [SoccerNet 2025 challenges results](https://arxiv.org/html/2508.19182v1)
- [RunPod GPU pricing](https://www.runpod.io/gpu-cloud/pricing)
- [Opta Analyst: Premier League ball-in-play time 2025-26](https://theanalyst.com/articles/premier-league-ball-in-play-are-we-seeing-less-football-2025-26)
- [Effective playing time study (Frontiers, 2023)](https://pmc.ncbi.nlm.nih.gov/articles/PMC10442814)
- [PyNvVideoCodec performance](https://docs.nvidia.com/video-technologies/pynvvideocodec/pynvc-api-prog-guide/application-note.html)
- [TransNet V2 paper](https://arxiv.org/pdf/2008.04838)
- [Confidence-Triggered Detection paper](https://arxiv.org/html/1902.00615v6)
- [MacBook Air M4 specs (EveryMac)](https://everymac.com/systems/apple/macbook-air/specs/macbook-air-m4-10-core-cpu-8-core-gpu-13-2025-specs.html)
- [Ultralytics: Apple Core AI and Core ML export](https://docs.ultralytics.com/integrations/coreai)
