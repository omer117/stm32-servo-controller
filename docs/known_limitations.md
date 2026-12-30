# Known limitations and future improvements

## Hardware

- **PA6 floats while the MCU is in reset.** Until the firmware configures the pin, nothing on the board drives the PWM line, and the servo signal input sees an undefined level. The logic analyzer read it as high during reset. A connected servo may twitch or move at reset or power-up.
- **The first PWM pulse after reset is not verified** (TC-PROTO-042, NOT RUN). The floating line merges with the start of the first pulse; see the [phase B report](validation/stage7_phase_b_results.md).
- **Servo behaviour at reset is not verified** (HW-7-08 is PARTIAL).
- **There is no position feedback.** GET_ANGLE returns the last accepted angle, not where the servo is. Movement was confirmed by eye, without load. Accuracy, repeatability and operation under load were not tested.
- **The clock is the uncalibrated internal oscillator.** The PWM frequency measured 49.90 to 49.94 Hz.

## Firmware

- `uart_send_byte()` waits for the transmitter without a timeout, and there is no watchdog.
- The linker script reserves no stack region and nothing detects an overflow.
- Loss handling is conservative: after a dropped byte or UART error all pending data is discarded, possibly including a good packet.
- Sending many requests without waiting for responses overflows the 63-byte receive buffer. This is detected and recovered from, but requests are lost.
- Limits are kept in RAM only.
- The release was built and tested at `-O0`. Optimized builds link but were not run.

## Verification gaps

- Parity and noise errors were tested on the host only. Framing errors were verified on the board by HW-7-13; TC-024, which uses a BREAK, stays INCONCLUSIVE.
- The wrap-around of the UART error counter has no test (REQ-PROTO-073 is PARTIAL).
- `run_servo_motion.py`, `load_fx2lafw.py` and `plot_servo_run.py` have no unit tests.
- The hardware tools were used on one Windows PC with one board and one analyzer.
- The host recovery procedure is implemented but awaits approval (OQ-08); see the [final report](validation/final_validation_report.md#8-decision-needed-oq-08-host-recovery-after-a-timeout).

## Future improvements

Hardware:

- Add an external pull-down resistor (about 10 kOhm) from PA6 to GND, so the servo signal stays low during reset.
- With the resistor fitted, run TC-PROTO-042 and the reset part of HW-7-08.
- Measure the servo's position, also under load.
- Inject parity and noise errors with a second serial adapter.

Software:

- Continuous integration for the firmware build and the host tests.
- Watchdog, transmit timeout and a stack guard.
- Unit tests for the remaining tools, and a test for the error counter wrap-around.
