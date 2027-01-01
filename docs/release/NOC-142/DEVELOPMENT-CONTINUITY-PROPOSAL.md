# Proposal: shared development continuity for Claude Code and OpenAI Codex

**Status: proposal only.** None of the files below has been created. The owner decides whether to adopt it.

## Problem

`AGENTS.md` and `TASK-LOG.md` were expected by the handoff but have never existed in this repository. NOC-110 to NOC-113 also recorded that no `AGENTS.md` was present. Current state lives mainly in the body of PR #156, which is about 72 KB and mixes current results with history. An executor that loses its environment has to rebuild the state from there.

## Existing conventions to keep

- Per-milestone records in `docs/release/NOC-<n>/`, with `ACCEPTANCE.md`, `COMPLETION.json` and an `evidence/` folder.
- Failures are kept and never overwritten by later passes.
- Results are tied to an exact commit and tree.
- Pull requests stay draft and stacked.

## Proposed files

| File | Purpose | Updated |
|---|---|---|
| `AGENTS.md` (root) | Standing rules for every executor | Only with owner approval |
| `CLAUDE.md` (root) | One line, `@AGENTS.md`, so Claude Code loads the same rules | Never separately |
| `TASK-LOG.md` (root) | Current state and next assignment, about 100 lines at most | At the end of every work session |
| `docs/release/NOC-<n>/` | Detailed evidence, as today | As today |

`AGENTS.md` is the only place for rules. `TASK-LOG.md` is the only place for current state. The PR body would link to both and stop carrying history.

### `AGENTS.md` outline

1. **Restrictions:** no merge, rebase, force-push, deployment, production equipment access or LibreNMS retirement without written owner authorization.
2. **Fixed gates:** the 13 required jobs per workflow (26 per commit), 15-second limit, 210-second check, CPU and memory limits, database durability, read-only access, SNMPv3 only.
3. **Evidence rules:** exact commit and tree, failures kept, skipped is not passed, diagnostics are not acceptance.
4. **Environment setup:** Python 3.12, full history of all branches, locked dependencies, disposable PostgreSQL 16, required test variables.
5. **What only GitHub Actions can run:** performance gates and the independent VM job, unless the host passes `scripts/release/qualified_environment.py`.
6. **Handoff steps:** see below.

### `TASK-LOG.md` outline

```text
Updated: <UTC time> by <Claude Code | Codex>
Branch / commit / tree:
Workflow runs: push <id> n/13, PR <id> n/13
Active assignment and authorization:
Done this session:
Failures seen (kept):
Blocked on:
Next assignment:
```

New entries go at the top. Older entries move to the milestone folder when the file passes about 100 lines.

## Handoff steps

1. **Start:** read both files, fetch, confirm the commit and a clean tree, then compare the log with live workflow results. Live results win; record any difference.
2. **One writer at a time:** the active executor is named in `TASK-LOG.md`. The other works read-only until it is released.
3. **Finish:** commit the log with the work, push, and record the workflow run numbers. A commit cannot contain its own results, so final job results go in the PR and in the next log entry.

## Decision needed

Approve creating the three root files, with any changes to the restrictions above. This repository is public, so the files must hold no addresses, credentials, customer data or internal host names.
