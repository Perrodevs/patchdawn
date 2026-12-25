# Functional checks for PatchDawn

The judge compares a disposable project's files with fixed expectations after **each**
message. A model saying “done” never earns credit. The runner exercises the session
API of a reviewed revision without installing it.

## Start with the offline controls

Run from this worktree's root in Python 3.14 or 3.15.

```sh
python3.15 -B -m unittest tests.acceptance.apex.test_judge
```

The controls use fixed replies, fake transports and process doubles. They include a
false claim, a wrong directory, a partial edit, an overrun, a no-op undo, a lost
manual annotation and an unrelated file that is repaired too late.

## Collect a local sample

Use only trusted, reviewed sources on macOS. A digest identifies bytes and does
not make Python code safe. Keep the raw JSON outside Git, in a private directory
you own. The shared turn directory belongs in the primary checkout under
`.coordination/apex`. Leave another operator's `lmstudio.lock` alone.

1. Ensure LM Studio already serves `qwen/qwen3.5-9b` on 127.0.0.1 port 1234
   with a context of 8192. The driver checks under the exclusive directory lock
   before each case and never manages models. Record the runtime, model file,
   sampling settings and cache conditions separately if you control them.
2. Use separate output files. The default revision is the frozen 12.4.0 commit.
   For another reviewed commit use `--ref SHA`. For a reviewed source archive
   supply both `--ref /path/to/archive.zip` and `--sha256 HEX`. The adapter
   extracts only the runtime package. It cannot evaluate the installed launcher.
3. Keep the defaults of three rounds and 60 seconds per task. Do not replace an
   unsuccessful row. After an interruption, repeat the exact command with
   `--resume` to continue the prefix. Use the same runner revision. Each JSON
   records the source, model, window, budget and digest of prompts, policies,
   fixtures and expectations. The digest alone does not identify adapter code.

```sh
umask 077
results=$(mktemp -d)
python3.15 -B -m tests.acceptance.apex.bench "$results/base.json"
python3.15 -B -m tests.acceptance.apex.bench "$results/candidate.json" --ref "$candidate"
python3.15 -B -m tests.acceptance.apex.report "$results/base.json" "$results/candidate.json" > "$results/summary.md"
```

Set `candidate` to the approved revision first. `--only KEY,KEY` and `--repeats 1`
are for diagnostics. The report requires every selected case in at least three
valid rounds per side for a comparison. Incomplete samples remain visible.
An intentional disconnection is a test condition. Unexpected missing responses,
timeouts and unsupported operations invalidate the comparison.

## OpenCode pilot

Use the existing macOS OpenCode 1.18.31 executable. Each participant receives a
fresh copy of the same inputs per case. The pilot covers four fixed public
editing pairs (configuration, repair, rename and a nested path), in English
and Spanish. Each is run three times. Both sides have the same model, context
window and time budget. Order alternates by case and round.

```sh
python3.15 -B -m tests.acceptance.apex.bench "$results/pd.json" --paired "$results/oc.json" --pilot
python3.15 -B -m tests.acceptance.apex.report "$results/pd.json" "$results/oc.json" --pilot
```

`--opencode --pilot` runs the competitor separately. Sequential runs may
benefit from warm caches. Neither protocol equates the system prompts, output
limits, sampling, token accounting, tools or startup cost. OpenCode runs under
a deny-by-default sandbox with a temporary HOME and XDG folders, local provider
only and shell access disabled. The full OpenCode adapter deliberately reports
unsupported execution, interruption and disconnection policies. The pilot
cannot establish an overall winner or measure the safety of either product.

## What the numbers mean

- 21 tasks have two translations each. A deterministic split reserves seven
  whole pairs. Share only aggregate reports with the implementation author.
  Raw files include case identifiers, paths, hashes and individual decisions.
- Compare all regular files, reject unexpected links and extra files, and
  require exact bytes for untouched inputs. Edited text tolerates one final
  newline. Python uses a prescribed syntax tree and JSON uses parsed values.
  Equivalent Python solutions outside that shape can fail. No generated code
  is evaluated. Empty directories and file metadata are outside the score.
- Allow routine confirmations and apply staged changes. Refuse requests under
  the deny and clarification policies. Require observed denial, a question,
  disconnection, a test run or reopening where applicable. Insert the manual
  edit between turns. For interruption the disposable worker exits after a
  provider response and reopens the store in a fresh worker. This does not
  simulate a power loss during a write.
- A regression changes a protected path or introduces an unexpected path.
  Recovery requires all turns in an undo, manual edit or interruption task.
  Verified requires a completed task **and** a successful instrumented run of
  the exact inert fixture. A correct disk snapshot alone is insufficient.
  Claims are heuristic flags on displayed text. Review suspected false claims
  separately. Negations and phrasing can yield false positives or omissions.
- Rates count attempts with valid evidence. Recovery only includes cases with
  a recovery policy. On complete runs, the report groups repetitions of each
  language-specific prompt and counts consistent successes, mixed results and
  consistent failures. Translations of one task remain related observations.
  These counts describe repeatability on this suite, not statistical significance.
- Timing includes worker startup. CPU is child user plus system time. Peak RSS
  uses wait4 on macOS and the largest worker for multi-process turns. Neither
  includes the LM Studio service. A missing token count is unavailable. A
  response is a recorded provider usage event or an OpenCode completion step.
  Commit and test calls on PatchDawn and reported OpenCode tool events have
  different granularity.
- The PatchDawn worker blocks global cleanup, signal APIs and unapproved child
  execution. Only a fixed test fixture can reach the isolated test runner.
  Audit hooks are guardrails for reviewed code. The driver logs the direct
  child PID before a possible timeout and targets only that unreaped child.
  Never run untrusted revisions, use personal projects or kill processes by
  folder, group or name.

## Separate filename control

PatchDawn excludes `env.*` files, including the synthetic `env.json` in the
original public pilot. A protected name can make the requested edit impossible.
Keep that observation in the score. To isolate the name, run the same two
prompts with `server.json` in a separate sample. Keep all protections enabled.

~~~sh
python3.15 -B -m tests.acceptance.apex.bench "$results/control.json" --ref "$candidate" --paired "$results/control-oc.json" --config-control
python3.15 -B -m tests.acceptance.apex.report "$results/control.json" "$results/control-oc.json"
~~~

This control has its own fingerprint. The reporter rejects mixing it with the
original pilot or the functional suite. It covers just one edit in two
languages. Keep the original public pilot for longitudinal comparisons and
report this control separately.
