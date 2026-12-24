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

## December 23, 2026 · edits, speed and installed packages in 6.0

The 30 tasks of `/eval` ran on one M5 Pro with 24 GB, an 8,192 token context and three attempts per task. The old column uses the 5.0 edit handling. Each cell adds three runs.

| Model | Old edits | 6.0 edits | Line numbers instead of text |
|---|---:|---:|---:|
| qwen2.5-coder-7b-instruct | 59 of 90 | 77 of 90 | 21 of 30, one run |
| qwen/qwen3.5-9b | 82 of 90 | 82 of 90 | Not measured |

The gain is clear for the weaker model and absent for the stronger one, so the goal of improving two models was not met. Some fixes came from reading failures in these same tasks, so other code may gain less. Edits by line number did worse with the first model and were discarded. One later run of each model with the PatchDawn name gave 26 and 27 of 30.

The wording of the instructions matters as much as the edit format. A draft that put conversation first solved 94 of 120 tasks with qwen/qwen3.5-9b over four runs, and returned no edits in 13 of them. The previous wording solved 54 of 60 and never did that. The version in use answers in the user's language, adds one sentence about conversation and solved 54 of 60. Other models were not measured.

| Three questions about different files after a long chat, qwen/qwen3.5-9b | 5.0 | 6.0 |
|---|---:|---:|
| First message | 2.5 s | 2.5 s |
| Second and third | 2.4 s | 1.2 s |

When every message is about the same file, both versions answer in about 0.9 s.

`/test setup` and `/test` ran the complete suites of two private projects offline in a copy. The TypeScript project passed 53 Vitest tests in 1.3 s and the Rust project passed 49 Cargo tests in 9.5 s. Size, mode and date of every project file stayed the same. Small projects with jest, pytest and serde passed, failed with a deliberate bug and blocked a package that tried to read files, open connections and start programs. No Mac other than this one was used.

## December 23, 2026 · real projects and interruption trials

Continuum ran on disposable copies with LM Studio and qwen/qwen3.5-9b on one Apple Silicon Mac. A script answered the approval questions. Storage, model requests, restricted tests, writes and rollback were real.

| Code | Automatic run of two steps | Calls | Interrupted run | Rollback |
|---|---|---:|---|---|
| Private Rust project · one module | Both functions added, 22.9 s | 3 | Unchanged | Restored exactly |
| Continuum Code · Python package with 2 test modules | Both functions added, 15.8 s | 2 | Unchanged | Restored exactly |
| Bundled Python example | Both functions added, 42.3 s | 5 | Unchanged | Restored exactly |

The call count leaves out one call from the interrupted run. Declining the final review left every copy unchanged. Existing tests passed, but they do not cover the new functions, so a passing step is no proof that a new function is right. `/goal next` applied its step in this run. In an earlier run the model returned no changes for the Rust and example projects, and the step stayed unfinished.

Three private projects and Continuum Code cannot run their complete test suites in the restricted copy. They need external packages, C++ or access to the system. Since 6.0, `/test setup` covers the TypeScript and Rust projects.

The interruption trial kills a real session at random moments with SIGKILL while a scripted model edits two files. It found a hidden partial copy left in the project after 31 and 82 kills. After the fix, five runs covered 1,018 kills and 15,532 recorded changes with no lost, repeated or partial write. These runs simulate process death, not a power failure.

## December 24, 2026 · 10.0.0

The 30 tasks of `/eval` ran three times per model with `/eval run --repeat 3` in LM Studio, on the same Mac and with three attempts per task. Test suites were running on the Mac during part of the measurement, so the times are not comparable with other runs.

| Model | Solved | Range of 30 | Previous measurement, before 6.5 |
|---|---:|---:|---:|
| qwen/qwen3.5-9b | 83 of 90 | 27–28 | 86 of 90 |
| qwen2.5-coder-7b-instruct | 76 of 90 | 25–26 | 77 of 90 |

Neither model improved. The small drops do not establish a regression with three runs.

| Task | qwen3.5-9b | qwen2.5-coder-7b |
|---|---:|---:|
| calculator | 0 of 3 | 0 of 3 |
| build-order | 1 of 3 | 0 of 3 |
| quoted-fields | 2 of 3 | 0 of 3 |
| two-files | 2 of 3 | 3 of 3 |
| extract | 3 of 3 | 1 of 3 |
| signature-change | 3 of 3 | 1 of 3 |
| locate-message | 3 of 3 | 2 of 3 |

Every other task passed in all six runs. The first model failed with five wrong results and two edits that did not apply. The second had seven of each. Only two models on one Mac were measured, and the tasks are small, so these numbers do not predict results on a real project.
