# Brief: <TASK-ID> <short title>

**Agent:** <agent type>  ·  **Attempt:** <1, 2 or 3>  ·  **Branch:** `<task-id>-<slug>` (from `main`, or continue the existing branch on a retry)

## Goal
<One sentence: what exists when this task is done.>

## Context
- Plan section: <link to the heading in docs/PLAN.md>
- Depends on (merged): <task ids + PR links>
- Spike results to use: <docs/spikes/Rn.md, or "none">
- Decisions already made: <ADR links, Matas's decisions>

## You may change
<paths>

## You must not change
<paths, e.g. contracts/, other agents' folders, CI config>

## Contracts
<schema names + versions read/written>

## Acceptance criteria (copied word for word from docs/PLAN.md)
1. <criterion>
2. <criterion>

## How to prove it
- Tests: `<command>`
- Golden sets: `make eval -- <args>` (report metrics for semi-pro AND pro)
- Performance: `make bench -- <stage>` (if the task touches a pipeline stage)
- UI: screenshots / Storybook snapshots (if the task touches UI)

## Out of scope
<things not to do, even if they look useful>

## What went wrong last time (retries only)
<one block per earlier attempt: what was tried, what failed (CI / review / criteria), what to do differently. Attach the earlier reports.>
