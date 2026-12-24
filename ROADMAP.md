# PatchDawn roadmap

Milestones through 10.0 have local implementations. Several still need trials with other people or computers, listed in the [release notes](RELEASE_NOTES.md). A clean installation on an independent Mac remains pending. See [upgrade checks and platform limits](UPGRADING.md) and [local evaluation](EVALUATION.md). See [Changes](CHANGELOG.md) for shipped behavior. The console stays interactive, history stays local, external transfers require explicit permission and resumed chats start isolated.

## Distributed Intelligence

Keep Python as the main harness, with an optional Rust tokenizer. Preserve the interactive terminal and stage changes behind existing approval boundaries.

| Version | Scope |
|---|---|
| 3.7.0 | Connected projects, separate indexes, permissions, dependency graph and recovery |
| 3.8.0 | User-registered inference nodes and streaming |
| 3.9.0 | Model selection policies |
| 3.10.0 | Distributed role assignments, bounded queues and restart |
| 3.11.0 | Infrastructure monitor and optional node telemetry |
| 3.12.0 | Failure testing, credential handling, upgrade and Linux node guide |
| 3.12.1–3.12.2 | Idle connection recovery, test diagnostics and credential filtering |
| 3.13.0 | Bilingual phrase matching, project aliases, explanations and approved local similarity preview |
| 3.13.1 | Masked test copies and search-only value matches |
| 3.13.2–3.13.4 | Marker handling, package layout, upgrades during live sessions and snapshot cleanup |
| 3.14.0 | Local drafts, per-plan budgets, one-step execution, test evidence and recovery |
| 3.15.0 | Scoped decision history, opt-out, retirement and verified links to plans |
| 4.0.0 | Multi-project dependency checks, isolated memory and verified application with explicit folder approvals |
| 4.0.1 | Retry ended goal steps and change an active call limit with consent |
| 4.1.0 | Editable plan templates shared between projects |
| 4.2.0 | Bounded automatic runs in memory with one final review |
| 4.3.0 | Private Markdown exports of plans and pending changes |
| 4.4.0 | Offline guides and narrow terminal output |
| 4.5.0 | Random interruption trials and cleanup of partial writes |
| 5.0.0 | Trials with a local model on copies of real projects |
| 5.1.0 | Fixed coding tasks to compare local models and a model advisor for this Mac |
| 5.2.0 | Repaired and explained edits, measured against the previous format |
| 5.3.0 | Reusable prompt prefix, reading and writing times, context advice |
| 5.4.0 | Reviewed AGENTS.md rules per folder and .agentignore |
| 6.0.0 | Approved test commands with installed packages, offline in a copy |
| 6.1.0 | Preview and rewind a conversation, its recorded writes or both, with an undo point |
| 6.2.0 | Approved diagnostics on copies, comparison against the original and local-only model connections in offline mode |

The Linux node protocol has local coverage. A physical Linux node, PS4 Slim, off-machine network and independent Mac verification remain pending. The earlier multi-project proposal builds on 3.7.0 and is now implemented in 4.0.0. Tests with installed packages need an approved command and still leave out suites that use a network or a database. The recovery trials ran on one Mac, not on multiple machines as the 4.5 target asks. Reassess overlapping work before assigning new numbers.

## 7.0 to 10.0

All of these are written. What each one still needs is in the plan. The full plan with evidence, acceptance criteria and sources is in Spanish in docs/es/ROADMAP-10.md in the development checkout.

| Milestone | Goal |
|---|---|
| 7.0–7.3 · Review | Offer an optional container, accept parts of a diff, commit with approval and support screen readers. |
| 8.0–8.3 · Open standards | Load pinned SKILL.md folders, connect editors over ACP, resume third-party MCP and run on Linux. |
| 9.0–9.3 · Long term | Explain changes to learners, queue bounded work, use several machines and trace each change to its origin. |
| 10.0 · Stable | Keep formats compatible, complete an outside security review and a month of use by at least 20 people. |

## Earlier acceptance targets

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
| 3.1 · Index | Check updated, deleted and proposed sources with /index, /refs and /deps. Python uses the syntax tree. Other supported languages use lexical matches. |
| 3.2 · Test adapters | Discover tools without execution. Verify consent, failure reporting and standalone Python, Node, TypeScript, Rust and Go cases in restricted copies. |
| 3.3 · Extensions | Inspect API 1 plugins and negotiated MCP versions. Block incompatible arguments, stale approvals and invalid responses. Third-party interoperability remains unverified. |
| 3.4 · Privacy | Filter credentials and stale excerpts, limit retained diagnostic and proposal text, keep exact backup and recovery data private. |
| 3.5 · Local resources | Inspect CLI RAM and CPU, model latency and optional system GPU readings. Queue workers under pressure and support single-agent execution. |
| 3.6 · Distribution | Compare reproducible installers, clean installs and upgrades locally. Repeat on a separate Mac before distribution. See UPGRADING.md for platform limits. |
| 4.0–4.2 · Workflows | Bound permissions by project, preview editable workflow templates and test opt-in sandboxed automation with cancellation. |
| 4.3–4.5 · Collaboration | Support explicit review exports, accessible offline help, extension guidance and long recovery tests on multiple machines. |
| 5.0 · Maturity | Demonstrate reliable local coordination, extensibility, isolation, denial, interruption and reversal on real repositories before release. |

Each milestone needs measured acceptance criteria, a restorable backup, an installation check, a recovery check and a record of outstanding work. Version numbers are not deadlines.
