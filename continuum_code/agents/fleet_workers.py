"""Run a bounded batch of approved inference requests in separate processes."""

import json
import multiprocessing
import os
import signal
import tempfile
import time
from contextlib import ExitStack
from multiprocessing.connection import wait

from continuum_code.core import task_resources, usage
from continuum_code.memory import observations
from continuum_code.models import providers

SECONDS = 120
MAX_REPLY = 250_000
TIMEOUT = "Fleet timed out. Remaining jobs cancelled."


def _worker(pipe, directory, model, messages, path, output, meter):
    # No session, tool loop or project directory. The parent owns cancellation.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    with pipe, usage.capture() as counts:
        try:
            os.chdir(directory)
            task_resources.current.set(meter)
            result = providers.ask(
                model,
                messages,
                edit_path=path,
                review_only=path is None,
                output_limit=output,
                approved_destination=model.node,
            )
        except (OSError, ValueError, RecursionError):
            # A transport exception may contain credentials, paths or model output.
            result = {"error": "Inference failed. Check the model and connection."}
        timings = meter.latencies if meter else []
        payload = json.dumps([result, counts, timings]).encode()
        if len(payload) > MAX_REPLY:
            payload = json.dumps(
                [{"error": "Worker response too large."}, counts, timings]
            ).encode()
        pipe.send_bytes(payload)


def _reap(child):
    if child.pid is not None:
        if child.is_alive():
            child.terminate()
        child.join(timeout=0.5)
        if child.is_alive():
            child.kill()
            child.join()
    child.close()


def _receive(pipe, meter, record):
    try:
        result, counts, timings = json.loads(pipe.recv_bytes(MAX_REPLY))
        if not isinstance(result, dict):
            raise TypeError
    except (EOFError, OSError, ValueError, TypeError, RecursionError):
        result = {"error": "Worker stopped without a valid response."}
        record(result)
        return result
    record(result, generated=counts[-1][1] if counts else None)
    if meter:
        meter.latencies.extend(timings)
    if (ledger := usage.ledger.get()) is not None:
        ledger.extend(counts)
    return result


def _launch(stack, request, output, meter):
    """Start one isolated worker. The stack owns everything it needs."""
    job, model, messages, path = request
    ctx = multiprocessing.get_context("spawn")
    directory = stack.enter_context(
        tempfile.TemporaryDirectory(prefix="continuum-fleet-")
    )
    receive, send = ctx.Pipe(duplex=False)
    stack.enter_context(receive)
    record = stack.enter_context(observations.request(model))
    slot = meter.worker_slot() if meter else None
    with send:
        child = ctx.Process(
            target=_worker,
            args=(send, directory, model, messages, path, output, slot),
        )
        stack.callback(_reap, child)
        # Avoid interruption between spawning and recording the PID.
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
        try:
            child.start()
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)
    return receive, (job, record)


def run(requests):
    """Yield (job_id, result) as requests finish. Close on early exit."""
    if not 1 <= len(requests) <= 2 or len({r[0] for r in requests}) != len(requests):
        raise ValueError("Expected one or two distinct fleet jobs.")
    if any(
        not model.node and model.provider not in providers.LOCAL
        for _, model, *_ in requests
    ):
        raise ValueError("Fleet requires a local model or an approved node.")
    meter = task_resources.current.get()
    output = task_resources.reserve(len(requests), 1200)
    end = time.monotonic() + task_resources.timeout(SECONDS)
    size = 1 if meter and meter.workers == 1 else 2
    for start in range(0, len(requests), size):
        with ExitStack() as stack:
            pending = {}
            for request in requests[start : start + size]:
                if time.monotonic() >= end:
                    raise ValueError(TIMEOUT)
                pipe, entry = _launch(stack, request, output, meter)
                pending[pipe] = entry
            while pending:
                left = end - time.monotonic()
                if left <= 0 or not (ready := wait(pending, timeout=left)):
                    raise ValueError(TIMEOUT)
                for pipe in ready:
                    job, record = pending.pop(pipe)
                    yield job, _receive(pipe, meter, record)


def stream(pull):
    """Yield (job_id, result) and call pull() for more whenever a machine is free.

    One slow or silent machine never holds back the others. Its worker ends before
    its job can go anywhere else, so a late answer cannot arrive twice.
    """
    meter = task_resources.current.get()
    pending = {}
    stop = None
    try:
        while True:
            for request in () if stop else pull():
                try:
                    output = task_resources.reserve(1, 1200)
                    node = request[1].node
                    seconds = max(SECONDS, node.timeout) if node else SECONDS
                    end = time.monotonic() + task_resources.timeout(seconds)
                except ValueError as exc:
                    # A spent limit starts nothing new. Work under way may finish.
                    stop = exc
                    break
                with ExitStack() as stack:
                    pipe, entry = _launch(stack, request, output, meter)
                    pending[pipe] = (*entry, end, stack.pop_all())
            if not pending:
                break
            left = min(end for *_, end, _ in pending.values()) - time.monotonic()
            ready = wait(list(pending), timeout=max(0, left))
            now = time.monotonic()
            late = [p for p, (*_, end, _) in pending.items() if end <= now]
            for pipe in ready or late:
                job, record, _, stack = pending.pop(pipe)
                with stack:
                    if ready:
                        result = _receive(pipe, meter, record)
                    else:
                        result = {"error": "The machine did not answer in time."}
                        record(result)
                yield job, result
    finally:
        for *_, stack in pending.values():
            stack.close()
    if stop:
        raise stop
