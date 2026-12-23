# Local evaluation

Run `python3 -m tools.evaluate_local` from the development checkout on macOS with LM Studio and Ollama running locally. It sends one synthetic file and the same objective to each installed candidate, never chat history. It makes no provider switch, model download or fallback request. A server may load a model into RAM. Output is JSON lines from this developer check only.

For each size the program builds and scans a temporary project. The large case adds 1,200 unrelated modules. The task specifies the target file, as in a single /parallel assignment. Both tests must pass under the standard restricted runner and the original workspace must remain unchanged. Controls must first detect the broken calculation, catch an induced shipping regression after a fix and accept a clean fix. These deterministic controls and test_evaluation.py are separate from live inference.

## December 22, 2026 · local run

| Files | Model | Outcome | Seconds including candidate check | Input / output tokens |
|---:|---|---|---:|---:|
| 2 | LM Studio · qwen/qwen3.5-9b | Passed | 2.125 | 185 / 98 |
| 2 | Ollama · smollm2:135m | Rejected | 3.460 | 226 / 1,200 |
| 1,202 | LM Studio · qwen/qwen3.5-9b | Passed | 2.207 | 185 / 96 |
| 1,202 | Ollama · smollm2:135m | Rejected | 2.928 | 226 / 1,200 |

Setup and scan of the large fixture took 0.124 s. Both servers returned usage. The smaller model reached the configured output ceiling twice and supplied no acceptable edit. The rejection leaves the project intact. The extra files measure project scanning and test-copy costs. This run does not test autonomous file discovery, whole-repository reasoning or long sessions. A single run per case on one Mac cannot establish relative model quality or throughput.

## December 23, 2026 · real projects and interruption trials

Continuum ran on disposable copies with LM Studio and qwen/qwen3.5-9b on one Apple Silicon Mac. A script answered the approval questions. Storage, model requests, restricted tests, writes and rollback were real.

| Code | Automatic run of two steps | Calls | Interrupted run | Rollback |
|---|---|---:|---|---|
| FerruBlox · one Rust module | Both functions added, 22.9 s | 3 | Unchanged | Restored exactly |
| Continuum Code · Python package with 2 test modules | Both functions added, 15.8 s | 2 | Unchanged | Restored exactly |
| Bundled Python example | Both functions added, 42.3 s | 5 | Unchanged | Restored exactly |

The call count leaves out one call from the interrupted run. Declining the final review left every copy unchanged. Existing tests passed, but they do not cover the new functions, so a passing step is no proof that a new function is right. `/goal next` applied its step in this run. In an earlier run the model returned no changes for the Rust and example projects, and the step stayed unfinished.

DevPulse, FerruBlox, RetroMusic and Continuum Code cannot run their complete test suites in the restricted copy. They need external packages, C++ or access to the system. Test those projects with their own tools.

The interruption trial kills a real session at random moments with SIGKILL while a scripted model edits two files. It found a hidden partial copy left in the project after 31 and 82 kills. After the fix, five runs covered 1,018 kills and 15,532 recorded changes with no lost, repeated or partial write. These runs simulate process death, not a power failure.
