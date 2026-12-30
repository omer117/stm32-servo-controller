# hwtest - hardware-in-the-loop test helpers

Drive the target with GDB (no reflash) and measure its pins with the FX2 logic analyzer.

```
python tests/hardware/run_servo_angle_tests.py            # TC-006..TC-009 (needs OpenOCD + analyzer free)
python tests/hardware/run_servo_angle_tests.py --only TC-007 --start-openocd
python tests/hardware/run_servo_angle_tests.py --analyze-only docs/validation/evidence/servo/TC-006-009-servo-angle/<run>
python tests/hardware/run_uart_tests.py                   # TC-011..TC-019 USART2 register configuration (GDB only)
python tests/hardware/run_uart_irq_tests.py [--serial COM3] # TC-020..TC-024 interrupt RX + error handling (needs the ST-LINK COM port)
python tests/hardware/run_protocol_tests.py --sim         # stage 7 cases against the firmware simulator
python tests/hardware/run_servo_motion.py                 # servo motion + PWM capture, serial and analyzer only, no reset
python -m tools.hwtest.load_fx2lafw                       # reload the analyzer firmware after it was unplugged
python -m pytest tests/unit -q                            # library self-tests, no hardware
```

Preconditions: close PulseView and any other gdb attached to OpenOCD (both hold their device exclusively).
Results go to `docs/validation/evidence/servo/TC-006-009-servo-angle/<UTC stamp>/` (`.sr` captures, PNG plots, `results.json`, `report.md`).
Exit code 0 = all PASS, 1 = a FAIL, 2 = something could not run (never reported as PASS).

| Module | Purpose | Verified on hardware |
|---|---|---|
| `fx2lafw.py` | native capture via libusb (sigrok-cli is not installed) | yes |
| `load_fx2lafw.py` | uploads the fx2lafw firmware that comes with PulseView; no unit tests | yes, once |
| `capture.py` | backend switch; `sigrok-cli` backend | native yes, sigrok-cli no |
| `sr_format.py` | read/write PulseView `.sr` | yes |
| `pwm.py` | edges, frequency, pulse, duty, tolerance model | yes |
| `gdb.py` | batch GDB over OpenOCD | yes |
| `uart.py` | UART decoder for a captured channel | synthetic signals only |
| `target.py` | clean build + flash verification shared by the runners | yes (build); flash path used by TC-011..024 |

New test = new case table + checks in `tests/hardware/`, reusing these modules.
