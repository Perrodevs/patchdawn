import ctypes
import subprocess
import sys
import unittest
from unittest.mock import patch

from continuum_code.core import telemetry


@unittest.skipUnless(sys.platform == "darwin", "macOS readings")
class Telemetry(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("sys.platform", "darwin"))
        self.enterContext(patch("os.cpu_count", return_value=8))
        self.libc = self.enterContext(patch("ctypes.CDLL"))
        self.run = self.enterContext(
            patch("continuum_code.core.telemetry.subprocess.run")
        )

    def test_hardware_reads_current_pressure_without_launching_ioreg(self):
        levels = iter([1, 4, None])

        def sysctl(name, out, length, new, size):
            self.assertEqual((new, size), (None, 0))
            if name == b"hw.memsize":
                kind, value = ctypes.c_uint64, 24 * 1024**3
            else:
                self.assertEqual(name, b"kern.memorystatus_vm_pressure_level")
                kind, value = ctypes.c_int, next(levels)
                if value is None:
                    return -1
            self.assertEqual(
                ctypes.cast(length, ctypes.POINTER(ctypes.c_size_t)).contents.value,
                ctypes.sizeof(kind),
            )
            ctypes.cast(out, ctypes.POINTER(kind)).contents.value = value
            return 0

        self.libc.return_value.sysctlbyname.side_effect = sysctl
        for pressure in (1, 4, None):
            self.assertEqual(telemetry.hardware(), (24576, 8, pressure))
        self.run.assert_not_called()

    def test_unavailable_sysctl_and_unknown_cpu_count(self):
        self.libc.side_effect = OSError
        with patch("os.cpu_count", return_value=None):
            self.assertEqual(telemetry.hardware(), (None, None, None))

    def test_unsupported_platform_skips_macos_probes(self):
        with (
            patch.object(telemetry.desktop, "MAC", False),
            patch.object(telemetry.desktop, "memory", return_value=2048),
        ):
            self.assertEqual(telemetry.hardware(), (2048, 8, None))
            self.assertIsNone(telemetry.gpu_percent())
        self.libc.assert_not_called()
        self.run.assert_not_called()

    def test_gpu_reports_busiest_accelerator_and_preserves_zero(self):
        self.run.return_value.stdout = (
            b'{"Device Utilization %"=14,"Renderer Utilization %"=98}\n'
            b'{"Device Utilization %" = 32.5}'
        )
        self.assertEqual(telemetry.gpu_percent(), 32.5)
        self.assertLessEqual(self.run.call_args.kwargs["timeout"], 1)
        self.assertEqual(self.run.call_args.kwargs["stderr"], subprocess.DEVNULL)
        for n in (0, 100):
            self.run.return_value.stdout = f'"Device Utilization %"={n}'.encode()
            self.assertEqual(telemetry.gpu_percent(), n)

    def test_invalid_gpu_counters_are_unknown(self):
        for value in (b"101", b"-1", b"1.2.3", b"unknown", b""):
            self.run.return_value.stdout = b'"Device Utilization %"=' + value
            self.assertIsNone(telemetry.gpu_percent())

    def test_gpu_query_fails_quietly(self):
        self.run.side_effect = [
            FileNotFoundError(),
            subprocess.TimeoutExpired("ioreg", 0.5),
            subprocess.CalledProcessError(1, "ioreg"),
        ]
        with patch("builtins.print") as log:
            for _ in range(3):
                self.assertIsNone(telemetry.gpu_percent())
            log.assert_not_called()
