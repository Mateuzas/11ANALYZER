# Task board

The lead architect updates this board after every dispatch, report, review and merge. Statuses: todo · ready · in progress · in review · waiting on Matas · done · deferred.
A task is **ready** only when every task it depends on is merged. Plan amendments are in `docs/DECISIONS.md` (D1–D4).

_Last updated: 10 Dec 2026, P0-3 merged (PR #2); P0-2 waiting on Matas_

## Phase 0: Foundations
| Id | Agent | Status | Depends on | Branch | PR | Attempts | Notes |
|---|---|---|---|---|---|---|---|
| P0-1 | devops-engineer | done | none | `p0-1-repo-scaffold` | #1 | 1 | Runs alone |
| P0-2 | architect | waiting on Matas | P0-1 | `p0-2-contracts` | #3 | 1 | Contracts: tracking, events, facts. Report view model left to U-2. Human gate |
| P0-3 | devops-engineer | done | P0-1 | `p0-3-ci` | #2 | 1 | In parallel with P0-2. macOS runners are free (D3) |
| P0-4 | desktop-engineer | in progress | P0-3 | `p0-4-desktop-skeleton` | | 1 | Ad-hoc signed, not notarized (D2) |
| P0-5 | devops-engineer | todo | P0-4 | | | 0 | Proposed: 25% full-match criterion moves to P1-10/PF-7 (no pipeline exists yet) |
| P0-6 | ml-engineer | todo | P0-2 | | | 0 | SoccerNet GSR + SoccerTrack v2; no hand-labelling (D4) |
| U-1 | designer | todo | P0-2 | | | 0 | Human gate: prototype approval |
| U-2 | architect | todo | P0-2 | | | 0 | Contract change: runs alone after P0-2. Human gate |
| PF-1 | devops-engineer | todo | P0-5 | | | 0 | Plan: starts next to P0-5 |

## Research spikes
| Id | Agent | Status | Depends on | Branch | PR | Attempts | Notes |
|---|---|---|---|---|---|---|---|
| R1 | research-spike | ready | P0-1 | | | 0 | Decode on the M4 Air. Can run during Phase 0 |
| R2 | research-spike | todo | P0-6 | | | 0 | Needs golden sets |
| R3 | research-spike | todo | P0-6 | | | 0 | Needs golden sets |
| R4 | research-spike | todo | P0-6, P1-4 | | | 0 | Needs a tracker to measure cadence |
| R5 | research-spike | todo | P0-6, P1-4 | | | 0 | |
| R6 | research-spike | todo | S-3 | | | 0 | End-to-end measurement. M4 Air only (D1) |

## Phase 1: MVP tracking report
| Id | Agent | Status | Depends on | Branch | PR | Attempts | Notes |
|---|---|---|---|---|---|---|---|
| P1-1 | desktop-engineer | todo | P0-5 | | | 0 | Local estimate only (D1) |
| P1-2 | desktop-engineer | todo | P0-4 | | | 0 | |
| P1-3 | ml-engineer | todo | P0-2 | | | 0 | Use R1 if done |
| P1-4 | ml-engineer | todo | P1-3 | | | 0 | Core ML + ONNX Runtime backends (D1). Detector licence (AGPL Ultralytics vs RF-DETR Apache 2.0) to decide first |
| P1-5 | ml-engineer | todo | P1-4 | | | 0 | |
| P1-6 | ml-engineer | todo | P1-3 | | | 0 | |
| P1-7 | analytics-engineer | todo | P1-5, P1-6 | | | 0 | |
| P1-8 | analytics-engineer | todo | P1-7 | | | 0 | |
| P1-9 | report-ui-engineer | todo | P1-7, P1-8 | | | 0 | Delivered as U-3 + U-4 |
| P1-10 | devops-engineer | todo | P1-4 | | | 0 | Telemetry deferred (D1) |
| U-3 | report-ui-engineer | todo | U-1, U-2 | | | 0 | |
| U-4 | report-ui-engineer | todo | U-2, P1-8 | | | 0 | |
| S-1 | ml-engineer | todo | P1-3, R1, R2 | | | 0 | |
| S-2 | ml-engineer | todo | S-1, R3 | | | 0 | |
| S-3 | ml-engineer | todo | S-2, P1-4, R4, R5 | | | 0 | |
| S-4 | desktop-engineer | todo | S-3, P1-9 | | | 0 | |

## Phase 1.5: Performance sprint
| Id | Agent | Status | Depends on | Branch | PR | Attempts | Notes |
|---|---|---|---|---|---|---|---|
| PF-2 | devops-engineer | todo | PF-1, P1-10 | | | 0 | |
| PF-3 | ml-engineer | todo | PF-2 | | | 0 | |
| PF-4 | ml-engineer | todo | PF-2 | | | 0 | |
| PF-5 | ml-engineer | todo | PF-3 | | | 0 | |
| PF-6 | ml-engineer | todo | PF-2 | | | 0 | |
| PF-7 | devops-engineer | todo | PF-3, PF-4, PF-5, PF-6 | | | 0 | |

## Phase 2: Events, explanation, clips
| Id | Agent | Status | Depends on | Branch | PR | Attempts | Notes |
|---|---|---|---|---|---|---|---|
| P2-1 | ml-engineer | todo | P1-4 | | | 0 | |
| P2-2 | analytics-engineer | todo | P2-1 | | | 0 | |
| P2-3 | analytics-engineer | todo | P2-2 | | | 0 | |
| P2-4 | analytics-engineer | waiting on Matas | P2-3 | | | 0 | Needs a design without a cloud endpoint (D1) |
| P2-5 | report-ui-engineer | todo | P2-2 | | | 0 | |
| U-5 | report-ui-engineer | todo | U-3, U-4 | | | 0 | |
| U-6 | designer | todo | U-5 | | | 0 | Needs 3–5 coaches |

## Phase 3: Players and scouting (cloud parts deferred)
| Id | Agent | Status | Depends on | Branch | PR | Attempts | Notes |
|---|---|---|---|---|---|---|---|
| P3-1 | devops-engineer | deferred | P1-4 | | | 0 | Cloud (D1) |
| P3-2 | devops-engineer | deferred | P3-1 | | | 0 | Cloud (D1) |
| P3-3 | devops-engineer | deferred | P3-1 | | | 0 | Cloud (D1) |
| P3-4 | desktop-engineer | deferred | P3-2, P0-5 | | | 0 | Cloud (D1) |
| P3-5 | ml-engineer | todo | P1-5 | | | 0 | |
| P3-6 | analytics-engineer | todo | P3-5, P2-2 | | | 0 | |
| P3-7 | analytics-engineer | todo | P2-3 | | | 0 | |
| P3-8 | devops-engineer | deferred | P3-3 | | | 0 | Cloud (D1) |
