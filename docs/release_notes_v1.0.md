# MVP v1.0

First complete version of a register-level servo controller for the STM32F446RE, with a CRC-protected UART protocol, a PC tool and automated hardware validation.

## Included

- 50 Hz servo PWM on TIM3, 0..180 degrees as 1000..2000 us.
- Interrupt-driven USART2 reception with a time-stamped ring buffer and error counters.
- Binary protocol with five commands: SET_ANGLE, GET_ANGLE, PING, GET_STATUS, SET_LIMITS.
- Configurable angle limits, a 20 ms inter-byte timeout and recovery after lost data.
- Python host tool, firmware simulator and hardware-in-the-loop test runners.

## Validation

- Host: 155 / 155 C tests, also under ASan and UBSan; 82 / 82 Python tests; fuzzing and mutation tests.
- Hardware: 34 of 37 test IDs PASS. HW-7-08 is PARTIAL, TC-PROTO-042 is NOT RUN and TC-024 is INCONCLUSIVE.
- 5764 bytes of flash, 560 bytes of static RAM, at `-O0`.

Details: [final validation report](validation/final_validation_report.md).

## Known limitations

- The PWM pin floats during reset; the first pulse and the servo's behaviour at reset are not verified.
- No position feedback; mechanical accuracy and operation under load were not tested.
- Framing, parity and noise errors were tested on the PC only.
- No watchdog and no stack overflow detection.

Full list: [known limitations](known_limitations.md).
