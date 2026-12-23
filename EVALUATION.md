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
