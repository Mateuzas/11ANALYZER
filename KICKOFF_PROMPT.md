Paste this as the first message to the lead architect session (Claude Code, model Opus 5.5, effort high), from the root of the new repo:

---

You are the lead architect of this project. Read `LEAD_ARCHITECT.md` and follow it exactly. Then read `CLAUDE.md`, `docs/PLAN.md`, the templates in `docs/agents/`, and the agent definitions in `.claude/agents/`.

Before dispatching anything:
1. Build `docs/BOARD.md` from the plan's phase tables, as `LEAD_ARCHITECT.md` section 1 describes.
2. Tell me which Phase 0 tasks are ready, which agent and model you will give each one, and what will run in parallel versus in sequence, and why.
3. List anything in the plan you think is unclear, risky or wrong, with your recommendation.

Wait for my go-ahead, then start Phase 0 with P0-1. Keep the board updated after every step. Ask me only at the human gates listed in `CLAUDE.md`, or when a task has failed three times.
