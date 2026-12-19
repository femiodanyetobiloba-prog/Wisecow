"""Check the CPU and memory calculations and the console alert rules."""

from contextlib import redirect_stdout
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import system_health as health


class SystemTests(unittest.TestCase):
    def test_cpu_uses_the_change_between_samples(self):
        # Total grows by 100 and idle by 25, so CPU usage is 75%.
        with patch.object(health, "cpu_counters", side_effect=[(200, 90), (300, 115)]):
            with patch("time.sleep"):
                self.assertAlmostEqual(health.cpu_percent(), 75)

    def test_memory_uses_available_memory(self):
        data = "MemTotal: 1000 kB\nMemFree: 50 kB\nMemAvailable: 200 kB\n"
        with patch("builtins.open", return_value=io.StringIO(data)):
            self.assertAlmostEqual(health.memory_percent(), 80)

    def test_running_processes_only(self):
        from unittest.mock import Mock
        running, asleep, gone = Mock(), Mock(), Mock()
        running.read_bytes.return_value = b"4 (task with space) R 1"
        asleep.read_bytes.return_value = b"5 (task) S 1"
        gone.read_bytes.side_effect = FileNotFoundError
        with patch.object(Path, "glob", return_value=[running, asleep, gone]):
            self.assertEqual(health.running_processes(), 1)

    def test_alert_and_normal_exit_codes(self):
        args = SimpleNamespace(path="/", cpu_limit=80, memory_limit=85,
                               disk_limit=90, process_limit=100)
        disk = SimpleNamespace(total=1000, used=900)
        with patch.object(health, "cpu_percent", return_value=80), \
             patch.object(health, "memory_percent", return_value=86), \
             patch.object(health, "running_processes", return_value=101), \
             patch("shutil.disk_usage", return_value=disk):
            first = io.StringIO()
            with redirect_stdout(first):
                self.assertEqual(health.report(args), 1)
            self.assertEqual(first.getvalue().count("ALERT"), 4)
            args.cpu_limit = args.memory_limit = args.disk_limit = 95
            args.process_limit = 120
            second = io.StringIO()
            with redirect_stdout(second):
                self.assertEqual(health.report(args), 0)
            self.assertEqual(second.getvalue().count("OK"), 4)

    @unittest.skipUnless(Path("/proc/meminfo").exists(), "Requires Linux /proc")
    def test_live_linux_data(self):
        total, idle = health.cpu_counters()
        self.assertGreater(total, 0)
        self.assertTrue(0 <= idle <= total)
        self.assertTrue(0 <= health.memory_percent() <= 100)
        self.assertGreaterEqual(health.running_processes(), 0)


if __name__ == "__main__":
    unittest.main()
