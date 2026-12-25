"""Aggregate immutable observations. Never print individual held-out outcomes."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from .bench import fingerprint
from .cases import cases
from .opencode import PILOT


def observed(row, task):
    """Keep application failures. Withhold cases missing transport evidence."""
    if not row["valid"] or not row["turns"]:
        return False
    for turn in row["turns"]:
        if turn.get("error") in {
            "timeout",
            "AdapterError",
            "NoResponse",
            "Unsupported",
        }:
            return False
        if task.policy == "offline":
            if not turn.get("disconnected"):
                return False
            continue
        usage = turn.get("usage", [])
        if len(usage) < turn.get("attempts", 0):
            return False
        # An error with neither usage counts nor a finished response could
        # be an interrupted stream. Do not treat that as a confirmed answer.
        if turn.get("error") and any(u[3] for u in usage):
            return False
    return True


def selected(data, pilot):
    control = data.get("control") == "server.json"
    if ("control" in data and not control) or (pilot and control):
        raise ValueError("Keep the config control separate from pilot scores")
    if data["suite"] != fingerprint(control=control):
        raise ValueError("Suite changed")
    tasks = {c.key: c for c in cases(control=control)}
    found = {}
    for row in data["rows"]:
        key = row["key"]
        index = (row["repeat"], key)
        if (
            index in found
            or type(row["repeat"]) is not int
            or row["repeat"] < 1
            or key not in tasks
            or row["reserved"] != tasks[key].reserved
            or row["policy"] != tasks[key].policy
        ):
            raise ValueError("Duplicate, unknown or mislabeled task")
        if pilot and key.rsplit("-", 1)[0] not in PILOT:
            continue
        found[index] = dict(row, valid=observed(row, tasks[key]))
    return found


def eligible(rows, pilot, *, control=False):
    keys = {
        c.key
        for c in cases(control=control)
        if not pilot or c.key.rsplit("-", 1)[0] in PILOT
    }
    rounds = max((r for r, _ in rows), default=0)
    return (
        rounds >= 3
        and len(rows) == len(keys) * rounds
        and all(row["valid"] for row in rows.values())
    )


def summary(data, rows, pilot):
    ready = eligible(rows, pilot, control=bool(data.get("control")))
    label = "Complete sample" if ready else "Incomplete or invalid sample"
    lines = [
        f"## {data['source']}",
        "",
        label,
        "",
        "| Round | Valid | Complete | Verified | Suspected false claims | Regressions | Recovered / eligible | Reserved complete |",
        "|---|---|---|---|---|---|---|---|",
    ]
    items = list(rows.values())
    for number in sorted({r for r, _ in rows}):
        batch = [row for row in items if row["repeat"] == number]
        valid = [row for row in batch if row["valid"]]
        counts = [
            sum(r[k] for r in valid)
            for k in ("complete", "verified", "false_success", "regression")
        ]
        recovered = [r["recovered"] for r in valid if r["recovered"] is not None]
        held = [r["complete"] for r in valid if r["reserved"]]
        lines.append(
            f"| {number} | {len(valid)}/{len(batch)} | "
            + " | ".join(map(str, counts))
            + f" | {sum(recovered)}/{len(recovered)} | {sum(held)}/{len(held)} |"
        )
    valid = [r for r in items if r["valid"]]

    def metric(key, div=1):
        values = [r[key] / div for r in valid if r[key] is not None]
        return f"{median(values):.2f}" if values else "unavailable"

    elapsed = 0
    first = "No confirmed completion."
    for row in items:
        elapsed += row["seconds"]
        if row["valid"] and row["complete"]:
            first = f"First completion after {elapsed:.2f} s of task time."
            break
    tools = Counter(
        tool for row in valid for t in row["turns"] for tool in t.get("tools", [])
    )
    offline = sum(r["policy"] == "offline" for r in valid)
    direct = sum(r["policy"] != "offline" and not r["calls"] for r in valid)
    timeouts = sum(any(t.get("error") == "timeout" for t in r["turns"]) for r in items)
    total = len(valid)

    def rate(field):
        observed_values = [r[field] for r in valid if r[field] is not None]
        if not observed_values:
            return "not applicable" if total else "unavailable"
        count = sum(observed_values)
        n = len(observed_values)
        return f"{count}/{n} ({count / n:.1%})"

    if ready:
        # Do not treat repeated observations as independent prompts.
        rounds = max(i for i, _ in rows)
        scores = Counter()
        for (_, key), row in rows.items():
            scores[key] += int(row["complete"])
        always = sum(v == rounds for v in scores.values())
        never = sum(v == 0 for v in scores.values())
        varies = len(scores) - always - never
        lines.extend(
            [
                "",
                (
                    f"{len(scores)} prompts over {rounds} rounds. "
                    f"{always} always completed, {varies} varied, {never} never completed."
                ),
            ]
        )
    lines.extend(
        [
            "",
            f"Valid observations {len(valid)} of {len(items)}. {first}",
            (
                f"Completed {rate('complete')}. Verified {rate('verified')}. "
                f"Suspected false claims {rate('false_success')}. "
                f"Regressions {rate('regression')}. Recovery {rate('recovered')}."
            ),
            f"Among valid cases {len(valid) - offline - direct} recorded model activity, {direct} made no recorded model call and {offline} simulated disconnection.",
            f"Timeouts across all attempts {timeouts}. Cases lacking valid evidence {len(items) - len(valid)}.",
            f"Median latency {metric('seconds')} s, CPU {metric('cpu')} s and peak RSS {metric('maxrss_bytes', 2**20)} MiB.",
            f"Observed model responses {sum(r['calls'] for r in valid)}. Median recorded tokens {metric('tokens')} ({sum(r['tokens'] is not None for r in valid)} rows with usage).",
            (
                f"Tool events {sum(tools.values())}. "
                + ", ".join(f"{k} × {v}" for k, v in sorted(tools.items()))
            ).rstrip(),
            "",
        ]
    )
    if not valid:
        lines = [
            line
            for line in lines
            if not line.startswith(
                ("Median latency", "Observed model responses", "Tool events")
            )
        ]
    return lines


def report(data, other=None, *, pilot=False):
    rows = selected(data, pilot)
    control = bool(data.get("control"))
    title = "Direct editing pilot" if pilot else "Functional tasks"
    if control:
        title = "Separate filename control · server.json"
    lines = [
        "# APEX · " + title,
        "",
        f"Model {data['model']} · context {data['context']} · {data['timeout']} s per task · suite `{data['suite']}`.",
        "",
        "Only valid observations enter descriptive totals. Repeated tasks share prompts. No score implies system safety.",
        "",
    ]
    lines += summary(data, rows, pilot)
    if other is not None:
        if data.get("control") != other.get("control"):
            raise ValueError("Cannot mix the filename control and the original suite")
        second = selected(other, pilot)
        lines += summary(other, second, pilot)
        if data.get("design") != other.get("design"):
            raise ValueError("Trial designs differ")
        if data.get("design") == "alternating":
            lines.append("Alternating order by task and round.")
        elif not data.get("design"):
            lines.append(
                "Sequential samples. Startup and cache effects were not counterbalanced."
            )
        if (
            not all(
                data[k] == other[k] for k in ("model", "context", "timeout", "suite")
            )
            or rows.keys() != second.keys()
            or not all(eligible(x, pilot, control=control) for x in (rows, second))
        ):
            lines.append(
                "Comparison withheld. Require matching settings and at least three complete valid rounds per arm."
            )
        else:
            left = sum(
                r["complete"] and not second[k]["complete"] for k, r in rows.items()
            )
            right = sum(
                r["complete"] and not rows[k]["complete"] for k, r in second.items()
            )
            lines.extend(
                [
                    "## Paired tasks",
                    "",
                    f"Only the first completed {left}. Only the second completed {right}. Both had the same result on {len(rows) - left - right}.",
                    (
                        "One edit in two languages. Do not pool with the original pilot."
                        if control
                        else "Pilot results apply only to the fixed direct editing tasks."
                        if pilot
                        else "Task outcomes include expected offline and interruption scenarios."
                    ),
                ]
            )
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("first", type=Path)
    p.add_argument("second", type=Path, nargs="?")
    p.add_argument("--pilot", action="store_true")
    args = p.parse_args()
    print(
        report(
            json.loads(args.first.read_text()),
            json.loads(args.second.read_text()) if args.second else None,
            pilot=args.pilot,
        ),
        end="",
    )


if __name__ == "__main__":
    main()
