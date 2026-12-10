# Lead architect package: Football Tactics Analyzer

Everything your lead agent needs to run the build with a team of subagents.

## What's inside
| File | What it is |
|---|---|
| `CLAUDE.md` | Project rules every agent reads automatically (Claude Code loads it from the repo root) |
| `LEAD_ARCHITECT.md` | The lead's role and operating procedure: board, dispatch, retries, review gates |
| `KICKOFF_PROMPT.md` | The first message to paste into the lead's session |
| `.claude/agents/*.md` | 10 subagent definitions, each with a FIXED model (opus / sonnet / haiku) |
| `docs/PLAN.md` | The full build plan, exported from the plan doc on 10 Dec 2026 (diagrams are left out; see the live doc) |
| `docs/agents/BRIEF_TEMPLATE.md` | What the lead gives a subagent |
| `docs/agents/REPORT_TEMPLATE.md` | What a subagent gives back |

## How to use it
1. Create an empty private GitHub repo and clone it onto your Mac.
2. Copy everything in this folder into the repo root (including the hidden `.claude/` folder), then commit and push.
3. Install the plugins the skills research recommended, at least superpowers and ponytail (from their original repos only).
4. Open Claude Code in the repo root, run `/model opus`, and set effort to high.
5. Paste the contents of `KICKOFF_PROMPT.md` as your first message.
6. Review its board and plan, then give the go-ahead.

## Why the models are fixed per agent
Each agent type has its model in its own file, so model choice is never improvised mid-project. A failed task is retried by a fresh agent of the same type, and nothing is lost: the work is on the branch, and the new brief carries every earlier failure report. After three failures the lead diagnoses the problem itself, then rewrites the brief, splits the task, or asks you. Only you can approve Claude Fable 5.2 for a stuck task.

Model aliases (`opus`, `sonnet`, `haiku`) resolve to the newest model in each family: Opus 5.5, Sonnet 5.5 and Haiku 5.5 as of December 2026.
