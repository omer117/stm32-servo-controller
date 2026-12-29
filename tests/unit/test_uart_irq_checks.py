"""Pure-logic tests of the pass/fail rules in tests/hardware/run_uart_irq_tests.py (no hardware)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "hardware"))

import run_uart_irq_tests as t                                      # noqa: E402


def state(rx=0, last=0, errors=0, flags=0):
    return {"uart_rx_count": rx, "uart_last_byte": last, "uart_error_count": errors, "uart_last_errors": flags}


def test_reception_pass_and_fail():
    assert t.check_reception(state(), state(rx=3, last=0x43))[0] == "PASS"
    assert t.check_reception(state(), state(rx=2, last=0x42))[0] == "FAIL"
    assert t.check_reception(state(), state(rx=3, last=0x43, errors=1))[0] == "FAIL"


def test_overrun_in_hardware():
    assert t.check_overrun_in_hardware(0xF8)[0] == "PASS"
    assert t.check_overrun_in_hardware(0xE0)[0] == "FAIL"


def test_overrun_handled():
    assert t.check_overrun_handled(state(errors=1), state(errors=2, flags=t.SR_ORE))[0] == "PASS"
    assert t.check_overrun_handled(state(), state())[0] == "FAIL"
    assert t.check_overrun_handled(state(), state(errors=1, flags=t.SR_FE))[0] == "FAIL"


def test_recovery():
    assert t.check_recovery(state(rx=3, errors=1), state(rx=4, last=0x5A, errors=1))[0] == "PASS"
    assert t.check_recovery(state(rx=3, errors=1), state(rx=4, last=0x5A, errors=2))[0] == "FAIL"


def test_framing_without_error_is_inconclusive_not_fail():
    verdict = t.check_framing(state(), state(), state(rx=1, last=0x5A))[0]
    assert verdict == "INCONCLUSIVE"


def test_framing_detected_and_recovered():
    after_break = state(errors=1, flags=t.SR_FE)
    assert t.check_framing(state(), after_break, state(rx=1, last=0x5A, errors=1, flags=t.SR_FE))[0] == "PASS"
    assert t.check_framing(state(), after_break, state(errors=1, flags=t.SR_FE))[0] == "FAIL"


def test_overall_verdict_priority():
    r = lambda *v: [{"verdict": x} for x in v]                      # noqa: E731
    assert t.overall_verdict(r("PASS", "PASS")) == "PASS"
    assert t.overall_verdict(r("PASS", "INCONCLUSIVE")) == "INCONCLUSIVE"
    assert t.overall_verdict(r("INCONCLUSIVE", "NOT RUN")) == "NOT RUN"
    assert t.overall_verdict(r("NOT RUN", "FAIL")) == "FAIL"
