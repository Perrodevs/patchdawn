# Continuum Code roadmap

Milestones through 3.0 have a local implementation. See [upgrade checks and platform limits](UPGRADING.md) and [local evaluation](EVALUATION.md). Later milestones are proposals. See [Changes](CHANGELOG.md) for shipped behavior. The console stays interactive, history stays local, external transfers require explicit permission and resumed chats start isolated.

| Milestone | Acceptance target |
|---|---|
| 2.0 · Coordination | Demonstrate planning, implementation, review, test design and limited resources on one or two files. Verify denied operations, interruption, undo and restart. Test installation, update and removal on clean macOS. Separate model, browser and simulated results. |
| 2.1 · Recovery | Resume interrupted work at its last safe step without replaying completed operations. 2.1.0 covers chat and team checkpoints, staged parallel and plugin proposals, cancellation and rollback. Further work includes recovery inside parallel workers and longer interruption trials. |
| 2.2 · Context | 2.2.0 maps summary sources, lists omitted and partial entries, pins user requests and expands summaries. 2.2.1 adds local project decisions, bounded retrieval and explicit conflict resolution across chats. Validate longer, varied projects and additional local models before moving to 2.3. |
| 2.2.2 · Singularity | Review native TON 618, terminal compatibility, response priority and settings persistence before resuming 2.3. |
| 2.2.3 · Persistent Universe | Keep the sky visible in chat. Verify keyboard and wheel navigation, terminal restoration and resource costs. Keep the approved visual design through 3.0. |
| 2.3 · Parallel work | Extend two-edit previews to isolated agent worktrees. Detect conflicts before explicit integration. |
| 2.4 · Evaluation | Compare models with the same small and large projects, regressions and induced failures. Report methods, resource use and real outcomes separately. |
| 2.5 · Resources | Choose a model by task, memory and latency budget. Prove external destinations require consent. |
| 2.6 · Diagnostics | Show roles, active work, permissions, resources, errors, diffs and undo. |
| 3.0 · Stable base | Validate clean installs, document compatibility and demonstrate reversible session migration. |
| 3.1–3.3 · Projects | Build an incremental symbol and reference index, add permission-aware language adapters for Python, TypeScript, Rust and Go, and test versioned extension contracts. |
| 3.4–3.6 · Distribution | Minimize logs and sensitive context. Measure resource usage on Apple Silicon, retain a lightweight mode, test reproducible upgrades on another Mac and evaluate platform support costs. |
| 4.0–4.2 · Workflows | Bound permissions by project, preview editable workflow templates and test opt-in sandboxed automation with cancellation. |
| 4.3–4.5 · Collaboration | Support explicit review exports, accessible offline help, extension guidance and long recovery tests on multiple machines. |
| 5.0 · Maturity | Demonstrate reliable local coordination, extensibility, isolation, denial, interruption and reversal on real repositories before release. |

Each milestone needs measured acceptance criteria, a restorable backup, an installation check, a recovery check and a record of outstanding work. Version numbers are not deadlines.
