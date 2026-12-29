# Known limitations and future improvements

## Hardware limitations

- **PA6 floats while the MCU is in reset.** Until the firmware configures the pin, nothing on the board drives the PWM line, and the servo signal input sees an undefined level. The logic analyzer read it as high during reset. A connected servo may twitch or move at reset or power-up.
- **The first PWM pulse after reset is not verified** (TC-PROTO-042, NOT RUN). The floating line merges with the start of the first pulse; see [the Phase B report](validation/stage7_phase_b_results.md).

- **There is no position feedback.** GET_ANGLE returns the last accepted angle, not where the servo is. Movement was confirmed by eye, without load; angular accuracy was not measured.

## Future hardware improvements

- Add an external pull-down resistor (about 10 kOhm) from PA6 to GND, so the servo signal stays low during reset.
- With the resistor fitted, run TC-PROTO-042 to validate the width of the first pulse after reset.
