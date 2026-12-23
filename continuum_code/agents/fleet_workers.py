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
    ctx = multiprocessing.get_context("spawn")
    for start in range(0, len(requests), size):
        with ExitStack() as stack:
            pending = {}
            for job, model, messages, path in requests[start : start + size]:
                if time.monotonic() >= end:
                    raise ValueError(TIMEOUT)
                directory = stack.enter_context(
                    tempfile.TemporaryDirectory(prefix="continuum-fleet-")
                )
                receive, send = ctx.Pipe(duplex=False)
                pending[stack.enter_context(receive)] = (
                    job,
                    stack.enter_context(observations.request(model)),
                )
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
            while pending:
                left = end - time.monotonic()
                if left <= 0 or not (ready := wait(pending, timeout=left)):
                    raise ValueError(TIMEOUT)
                for pipe in ready:
                    job, record = pending.pop(pipe)
                    yield job, _receive(pipe, meter, record)
