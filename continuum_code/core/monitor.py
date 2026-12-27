"""Local counters only. No paths, prompts or model responses."""

import os
import sys
import time
from pathlib import Path


class Monitor:
    def __init__(self):
        self.last = time.monotonic(), time.process_time()
        self.label = ""

    def sample(self):
        now, cpu = time.monotonic(), time.process_time()
        elapsed = now - self.last[0]
        if elapsed < 0.75 and self.label:
            return self.label
        pct = (cpu - self.last[1]) * 100 / max(0.01, elapsed)
        self.last = now, cpu
        try:
            pages = int(Path("/proc/self/statm").read_text().split()[1])
            memory = f"RAM {pages * os.sysconf('SC_PAGE_SIZE') / 1048576:.0f} MiB"
        except (OSError, ValueError, IndexError):
            import resource

            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            memory = (
                f"Peak {peak / (1048576 if sys.platform == 'darwin' else 1024):.0f} MiB"
            )
        self.label = f"CPU {pct:.0f}%   {memory}"
        return self.label
