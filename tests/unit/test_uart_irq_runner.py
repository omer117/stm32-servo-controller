"""Verdict logic of tests/hardware/run_uart_irq_tests.py. No hardware."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "hardware"))

from run_uart_irq_tests import check_framing                          # noqa: E402


def state(rx, errors, last_byte=0x5A, flags=0):
    return {"uart_rx_count": rx, "uart_error_count": errors,
            "uart_last_byte": last_byte, "uart_last_errors": flags}


def test_a_target_reset_during_break_is_inconclusive_not_a_firmware_failure():
    # Measured on the NUCLEO: the ST-LINK turns a serial BREAK into an NRST pulse.
    verdict, details = check_framing(state(rx=4, errors=1), state(rx=0, errors=0), state(rx=1, errors=0))
    assert verdict == "INCONCLUSIVE" and "reset" in details


def test_a_counted_error_without_the_framing_flag_still_fails():
    verdict, _ = check_framing(state(4, 1), state(4, 2, flags=0x08), state(5, 2, flags=0x08))
    assert verdict == "FAIL"


def test_a_detected_and_recovered_framing_error_passes():
    verdict, _ = check_framing(state(4, 1), state(4, 2, flags=0x02), state(5, 2, flags=0x02))
    assert verdict == "PASS"
