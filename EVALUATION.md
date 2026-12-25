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

## December 24, 2026 · verified fixes, before 10.2

Three tasks accounted for 15 of the 21 failures above. Those runs recorded
only the last outcome. A fresh diagnostic run on `48c9e38` with the same
three tasks showed why that can be misleading.

- **calculator** (6 historical failures). The 7B model tried to pop an empty
  stack twice, then sent an edit that did not match the file. The 9B model's
  first edit triggered the credential filter. It never ran, so its correctness
  is unknown.
- **build-order** (5). The 7B model missed a prerequisite that appeared only
  as a dependency and reported a cycle. Two retries made no change.
  The 9B model passed on its first try.
- **quoted-fields** (4). The 7B model split a quoted comma, then produced
  invalid Python, then missed the source fragment. The 9B model passed on
  its first try.

All three 7B results ended as `edit` even though an earlier change applied
and failed its check. Now `/eval show` lists retries in order. `check` means
a change ran against the fixed check and failed, including syntax errors.
`edit` means the proposed edit was rejected before execution. A response
without edits counts as `nothing`. Only the outcome labels are added to the
saved evaluation. Local prompts distinguish these retries and ask the model
to trace boundary cases when implementing a Python stub.

### Six held-out variants

We fixed two variants per family before measuring. Each changes the prompt,
function name and hidden examples. Each stub failed its check and each
reference solution passed in both checkouts. The six cases are separate from
the 30 tasks in `/eval`. Each cell shows solves out of two, from `48c9e38`
to the candidate.

| LM Studio model | calculator | build-order | quoted-fields | Total |
|---|---:|---:|---:|---:|
| qwen2.5-coder-7b-instruct | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 of 6 |
| qwen/qwen3.5-9b | 0 → 0 | 1 → 2 | 1 → 1 | 2 → 3 of 6 |

The 7B model did not improve. Its final failures went from five failed
checks and one rejected edit to two failed checks, three rejected edits
and one reply without changes. The 9B model gained `jobs` and `cells`, kept
`courses` and lost `columns`. Its final failures went from one failed check
and three rejected edits to two failed checks and one rejected edit.
Every solve came on the first attempt. Neither model solved a calculator
variant. One run per case on one Mac cannot establish a general improvement.

We used the same M5 Pro with 24 GB, Python 3.15, an 8,192-token context,
three attempts per case, at most 12 calls per case, 3,000 output tokens per
call and a 300-second inference budget per case. The 7B model used 18 calls
and 12 retries in each checkout. The 9B model used 13 calls and six retries
in each. Other work ran concurrently, so we do not compare elapsed times.

During these runs the added guidance reached the model after a literal `\n`
instead of a line break. That was corrected afterwards and the comparison
was not repeated.

To repeat the comparison, use two disposable checkouts. Copy
[the same cases](tests/acceptance/verified_cases.py) to the matching path
in the older checkout. Load each model locally in LM Studio with the context
above and run the corresponding command in both checkouts.

```sh
python3 -B -m tests.acceptance.verified_cases qwen2.5-coder-7b-instruct
python3 -B -m tests.acceptance.verified_cases qwen/qwen3.5-9b
```

### What the CLI can verify

With permission, `/test` compares the original and a pending proposal in
separate restricted copies. `/team` uses its existing two runs. Only the
built-in Python `unittest` runner reports individual test methods. The same
test files and completed methods must run, at least one method must fail
before the change, and the proposal must pass. A green baseline, a skipped
case, a discovery error or an incomplete report cannot demonstrate a fix.
The result is evidence for those tests only. The project code runs in the
same process as its tests and can influence their output. A flaky test can
also change its result. The comparison grants no additional write permission.

## Asking for a function in plain words

On 2026-12-24 Qwen3.5 9B in LM Studio decided whether plain messages in Spanish
and English were about PatchDawn or for the AI. Most normal messages were written
to look like a request, for example “make the title bigger” in a web project.

| In a project | Right function | Nothing or wrong | Normal messages with a question |
| --- | --- | --- | --- |
| Lists used to adjust | 69 of 80 | 9 and 2 | 3 of 159 |
| Last list | 33 of 40 | 7 and 0 | 0 of 70 |

A right function counts when it was offered or left as a hint. In a chat the last
list gave 27 of 34 and one normal message of 70 with a question. The last list
helped to choose the second check, so it is not fully independent. No beginner has
been observed yet. Each decision took about a quarter of a second on an M5 Pro.

```sh
python3 -B -m tests.acceptance.easy_wishes qwen/qwen3.5-9b project
```

## Research statements against sources

On 2026-12-24 two local models compared 29 short statements in Spanish with
quotes in Spanish or English. A case is right when the program says that the
quote supports, denies, limits or does not settle the statement. The program
asks twice and both answers have to agree before it accepts support. Fifteen
cases were used to choose the wording and fourteen were written afterwards.

| Model in LM Studio | Right | False supports |
| --- | --- | --- |
| Qwen3.5 9B, first run | 23 of 29 | 1 |
| Qwen3.5 9B, second run | 25 of 29 | 0 |
| Qwen2.5 Coder 7B, one run | 20 of 29 | 4 |

A false support is the worst error, since it can make a statement look
checked. The usual mistake of both models is to see a denial where the quote
only limits a date or a condition. The cases are few and simple. They do not
measure long pages or whole reports.

```sh
python3 -B -m tests.acceptance.research_judge qwen/qwen3.5-9b
```

Twelve easy questions, such as what a black hole is or how many bones the body
has, were asked to the complete quick mode with Qwen3.5 9B and real services.
Version 12.1.1 could leave them without an answer, because the model skipped
words when it copied a quote. Since 12.2.0 the model points to a sentence and the
program copies it. In the last run 11 of 12 answers had the expected fact, in 14 to
30 seconds each. The other one failed while Wikipedia asked for a pause, and had
been right in an earlier run. The same twelve questions were used to adjust the
program, so this shows that easy questions work and not how often others do.

```sh
python3 -B -m tests.acceptance.research_basics qwen/qwen3.5-9b
```

The complete command was also tried with real services on that day:
Wikipedia, Stack Overflow, GitHub, OpenAlex, Europe PMC, arXiv and Hacker
News. Quick took 20 to 35 seconds, verify 15 to 35 and deep 65 to 90.
Marginalia answered once and then timed out in every run. A real SearXNG
2026.12.23 in a local container answered both searches tried. Brave and Reddit
were tested only with invented replies, because they need an account.

## December 24, 2026 · choice of model, not released

`/router auto` was compared with itself before the change. No model was called. The
test uses the published results of the 10.0.0 section: 30 tasks, three rounds and two
models. For each task the router saw one round without that task, and its choice was
scored with the task it did not see. There are four cases, because either model can be
the loaded one and the two names were also exchanged.

| Policy | Solved, four cases | Loads another model |
|---|---:|---:|
| Before | 318 of 360 | 180 of 360 |
| Now | 318 of 360 | 0 of 360 |
| Always the loaded model | 318 of 360 | 0 of 360 |

The new choice solves the same and does not load a model without a reason. It does not
solve more. The earlier one broke ties by the alphabet, so its result was 83 of 90 with
the real names and 76 of 90 with the names exchanged. A first version followed any
difference in the results. It reached 321 and loaded another model 86 times, so it was
discarded: with 30 tasks the two models cannot be told apart from chance.

When the difference is clear, the router does change. That was tested only with
invented results, because these two models do not differ enough.

```sh
python3 -B -m tests.acceptance.adaptive_routing
```
