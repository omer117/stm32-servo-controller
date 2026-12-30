"""tools/hwtest/gdb.py: what run_gdb asks gdb to do."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.hwtest import gdb                                          # noqa: E402


def test_run_gdb_resumes_the_target_before_detaching(monkeypatch):
    # OpenOCD leaves the core halted on a bare detach (seen with OpenOCD 0.12.0 on the NUCLEO), so
    # bytes sent by the host afterwards would reach a stopped CPU.
    seen = []

    def fake_run(args, **kwargs):
        seen.extend(args)
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(gdb, "find_tool", lambda name: name)
    monkeypatch.setattr(gdb.subprocess, "run", fake_run)
    gdb.run_gdb("firmware.elf", ["info registers pc"])
    commands = [seen[i + 1] for i, a in enumerate(seen) if a == "-ex"]
    assert commands[-3:] == ["info registers pc", "monitor resume", "detach"]
