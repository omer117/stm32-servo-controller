"""Board side of the protocol runner with GDB, serial port, OpenOCD and analyzer faked."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "hardware"))

import board_bench                                                  # noqa: E402
from tools.hwtest.gdb import GdbResult                              # noqa: E402
from tools.hwtest.sr_format import Capture                          # noqa: E402
from tools.hwtest.target import NotRun                              # noqa: E402

MATCHED = "Section .isr_vector, range 0x8000000 -- 0x80001c4: matched."


class FakeGdb:
    def __init__(self, stdout=MATCHED, stderr="", values=None):
        self.calls = []
        self.stdout, self.stderr, self.values = stdout, stderr, values or {}

    def __call__(self, elf, commands, port):
        self.calls.append(commands)
        return GdbResult(self.stdout, self.stderr, dict(self.values))


class Null:
    """Stands for the transport and for OpenOCD."""

    def __init__(self):
        self.closed = self.exited = False

    def reset_input(self):
        pass

    def sleep(self, seconds):
        pass

    def now(self):
        return 0.0

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.exited = True


def bench(tmp_path, gdb, **kwargs):
    elf = tmp_path / "firmware.elf"
    elf.write_bytes(b"elf")
    args = dict(run_gdb=gdb, transport=Null(), openocd=Null(), sleep=lambda s: None,
                describe=lambda elf: {"elf": "x"})
    args.update(kwargs)
    return board_bench.BoardBench(elf, "COM99", 3333, tmp_path, **args)


def all_commands(gdb):
    return [c for call in gdb.calls for c in call]


def test_entering_checks_the_image_and_never_flashes_by_default(tmp_path):
    gdb = FakeGdb()
    with bench(tmp_path, gdb) as b:
        assert b.simulated is False
    assert "compare-sections" in all_commands(gdb)
    assert "load" not in all_commands(gdb)


@pytest.mark.parametrize("output", ["Section .text: MIS-MATCHED!\n" + MATCHED, ""])
def test_a_different_image_on_the_board_is_not_tested(tmp_path, output):
    gdb = FakeGdb(stdout=output)
    openocd = Null()
    with pytest.raises(NotRun):
        with bench(tmp_path, gdb, openocd=openocd):
            pass
    assert "load" not in all_commands(gdb)
    assert openocd.exited


def test_flash_only_when_asked(tmp_path):
    gdb = FakeGdb()
    built = []
    with bench(tmp_path, gdb, flash=True, build=lambda root, log: built.append(root)):
        pass
    assert built and "load" in all_commands(gdb)


def test_missing_elf(tmp_path):
    b = bench(tmp_path, FakeGdb())
    b.elf.unlink()
    with pytest.raises(NotRun):
        b.__enter__()


def test_reset_and_irq_mask_commands(tmp_path):
    gdb = FakeGdb()
    b = bench(tmp_path, gdb)
    b.client.needs_recovery = True
    b.reset()
    assert gdb.calls[-1] == ["monitor reset run"] and not b.client.needs_recovery
    b.mask_uart_irq(True)
    assert gdb.calls[-1] == ["set variable *(volatile unsigned int *)0xe000e184 = 0x40"]
    b.mask_uart_irq(False)
    assert gdb.calls[-1] == ["set variable *(volatile unsigned int *)0xe000e104 = 0x40"]


def dump(words):
    lines = []
    for i in range(0, len(words), 8):
        lines.append(f"0x{0x2001F000 + 4 * i:08x}: " + " ".join(f"{w:08x}" for w in words[i:i + 8]) + " ")
    return "\n".join(lines) + "\n"


def test_stack_high_water_mark(tmp_path):
    words = [0xA5A5A5A5] * 1024
    words[1024 - 50] = 0x08000123           # deepest write: 200 bytes below the top
    words[-1] = 0
    b = bench(tmp_path, FakeGdb(stderr=dump(words)))
    assert b.stack_used() == 200


def test_incomplete_stack_dump_is_not_a_result(tmp_path):
    b = bench(tmp_path, FakeGdb(stderr=dump([0xA5A5A5A5] * 100)))
    with pytest.raises(NotRun):
        b.stack_used()


def test_tick_rate_is_read_without_halting(tmp_path):
    values = iter([0xFFFFFF00, 0x00002610])              # wraps in between: 10000 ticks
    times = iter([100.0, 110.0])
    gdb = FakeGdb(values={"ms_address": 0x2000021C})
    b = bench(tmp_path, gdb, read_word=lambda address: next(values), clock=lambda: next(times))
    ticks, seconds = b.measure_ticks(10.0)
    assert (ticks, seconds) == (0x2710, pytest.approx(10.0))
    assert len(gdb.calls) == 1                             # one attach, for the address only


def test_operator_questions_need_manual_mode(tmp_path):
    with pytest.raises(NotRun):
        bench(tmp_path, FakeGdb()).ask("?")
    assert bench(tmp_path, FakeGdb(), manual=True, answer=lambda q: "y").ask("?") is True
    assert bench(tmp_path, FakeGdb(), manual=True, answer=lambda q: "n").ask("?") is False
    with pytest.raises(NotRun):
        bench(tmp_path, FakeGdb(), manual=True, answer=lambda q: "").ask("?")


def pwm_bits(fs, high_us, total_s, period_s=0.02, start_s=0.0, stop_s=None):
    t = np.arange(int(fs * total_s)) / fs
    on = (t >= start_s) & (t < (total_s if stop_s is None else stop_s))
    return on & (((t - start_s) % period_s) < high_us * 1e-6)


def test_first_pulse_after_the_reset_gap():
    fs = 1_000_000
    before = pwm_bits(fs, 1500, 0.6, stop_s=0.1)                 # running image
    after = pwm_bits(fs, 1750, 0.6, start_s=0.4)                 # after the reset
    bits = (before | after).astype(np.uint8)
    bits[200_000:200_005] = 1                                    # glitch while floating
    assert board_bench.first_pulse_after_gap(bits, fs) == pytest.approx(1750, abs=1)


def test_no_gap_means_no_first_pulse():
    bits = pwm_bits(1_000_000, 1750, 0.3).astype(np.uint8)
    assert board_bench.first_pulse_after_gap(bits, 1_000_000) is None


def test_pulse_capture_without_a_signal_is_not_run(tmp_path):
    def capture(rate, duration, save_as=None):
        return Capture(np.zeros(int(rate * duration), np.uint8), rate)

    with pytest.raises(NotRun):
        bench(tmp_path, FakeGdb(), capture=capture).capture_pulse_us(1500)


def test_pulse_capture_measures_d0(tmp_path):
    def capture(rate, duration, save_as=None):
        return Capture(pwm_bits(rate, 1500, duration, start_s=0.003).astype(np.uint8), rate)

    pulse, tolerance = bench(tmp_path, FakeGdb(), capture=capture).capture_pulse_us(1500)
    assert pulse == pytest.approx(1500, abs=1) and 0 < tolerance < 30


def test_the_report_records_that_the_image_was_checked(tmp_path):
    with bench(tmp_path, FakeGdb(), describe=lambda elf: {"image_check": "not run"}) as b:
        assert b.environment["image_check"].startswith("flash identical to ELF")
