# Stage 7 hardware test plan

Date: 2026-12-29. This is the plan. Results are in the
[final validation report](final_validation_report.md).

## Equipment

| Level | What is needed |
|---|---|
| nucleo | NUCLEO-F446RE and its ST-LINK USB cable (virtual COM port and SWD). Nothing wired. |
| analyzer | The above, plus the FX2 logic analyzer: D0 to PA6, common GND. Servo disconnected. |
| servo | The above board, plus the SG90 on PA6 with its external 5 V supply and common GND. |

Software: Python 3 with `pyserial` and `numpy`; MSYS2 UCRT64 with `make`, `arm-none-eabi-gcc`,
`gdb-multiarch` and `openocd`; `libusb-1.0` for the analyzer; host `gcc` for the simulator.
Close PulseView and other GDB sessions first.

## Commands

```sh
python tests/hardware/run_protocol_tests.py --list
python tests/hardware/run_protocol_tests.py --sim                                   # no board
python tests/hardware/run_protocol_tests.py --serial COM3                           # nucleo
python tests/hardware/run_protocol_tests.py --serial COM3 --manual                  # nucleo, with HW-7-07
python tests/hardware/run_protocol_tests.py --serial COM3 --equipment analyzer
python tests/hardware/run_protocol_tests.py --serial COM3 --equipment servo --manual
python -m tools.hostproto --serial COM3 get-status                                  # by hand
```

The board must already run `build/firmware.elf`; the runner compares the flash with the ELF and
reports NOT RUN on a mismatch. It flashes **only** with `--flash`. It does reset the controller and,
for some cases, masks IRQ38 or writes unused RAM through the debugger.

Board reports are written to `docs/validation/evidence/protocol/stage7/<UTC time>/`, simulation
reports to `build/protocol-sim/`.

## Cases run by `run_protocol_tests.py`

| Test ID | Title | Requirements (REQ-PROTO-) | Equipment | Mode | Stimulus | Expected result |
|---|---|---|---|---|---|---|
| TC-PROTO-016 | Limits are not persistent | 084 | nucleo | auto | SET_LIMITS 45..150, controller reset, GET_STATUS | Limits 45..150 before, 0..180 after |
| TC-PROTO-018 | Round trip of every command | 001, 003, 030..033 | nucleo | auto | After reset, one of each command at 115200 8N1 | Exact response bytes, each within 200 ms |
| TC-PROTO-019 | Corrupted request | 002, 004, 090 | nucleo | auto | SET_ANGLE 90 with one CRC bit flipped | No response within 200 ms; angle unchanged |
| TC-PROTO-023 | Counters are zero after reset | 071 | nucleo | auto | Provoke a UART error and an overflow, controller reset, GET_STATUS | Both non-zero before the reset, both 0 after it |
| TC-PROTO-026 | Host recovery after a timeout | 003, 006, 096 | nucleo | auto | Send half a frame and wait for a response | Timeout; next request refused until recovery, which drains and gets PING OK |
| HW-7-02 | UART error counting and recovery | 072, 105 | nucleo | auto | Overrun injected by masking IRQ38 after a half sent request | Error count +1, angle unchanged, next PING answered |
| HW-7-03 | Ring buffer overflow and recovery | 007, 070 | nucleo | auto | 60 GET_STATUS requests written at once | Dropped count > 0, fewer responses than requests, next PING answered |
| HW-7-04 | Inter-byte timeout | 096, 103 | nucleo | auto | PING split by 5 ms, then split by 100 ms (19/20 ms cannot be resolved from a PC) | First answered, second not; next PING answered |
| HW-7-05 | Continuous Stop-and-Wait traffic | 002, 003, 109 | nucleo | auto | 1000 requests, mixed commands | No timeout or bad response, counters stay 0, every response within 200 ms |
| HW-7-01 | SysTick period | 111 | nucleo | auto | Read the millisecond counter twice, 10 s apart, without halting the CPU | Rate within 1.5 % of 1000 per second (HSI tolerance plus margin) |
| HW-7-06 | Stack high-water mark | - | nucleo | auto | Fill unused stack with a pattern, run every command and an overflow, read it back | Deepest use at most the static estimate of 356 bytes |
| HW-7-07 | Button and LED still work | - | nucleo | manual | Press the blue button B1 | Green LED LD2 lights |
| HW-7-09 | Rejected requests and angle limits | 041, 042, 081, 082, 092..095 | nucleo | auto | SET_LIMITS 60..120; angles at and beyond both limits; invalid ranges, lengths and command IDs | Each rejection returns its specified status and leaves angle and limits unchanged |
| TC-PROTO-015 | SET_LIMITS does not move the servo | 083 | analyzer | auto | SET_ANGLE 90, capture, SET_LIMITS 45..135, capture | 1500 us pulse in both captures |
| TC-PROTO-017 | SET_ANGLE drives the PWM | 040, 042 | analyzer | auto | SET_ANGLE 45, 90, 135, then the out of range value 200 | Pulse 1250, 1500, 1750 us; unchanged after the rejection |
| TC-PROTO-042 | First PWM pulse after reset | 110 | analyzer | auto | Capture PA6 while the controller is reset | The first pulse is 1750 us |
| HW-7-10 | Limits and rejected requests leave the PWM unchanged | 041, 081, 082, 090, 093, 094 | analyzer | auto | SET_LIMITS 60..120, both limits, then angles outside them, invalid limits, a wrong length and a corrupted SET_ANGLE | 1333 and 1666 us at the limits; the pulse does not change after any rejected request |
| HW-7-08 | Servo motion | 040, 110 | servo | manual | Reset, then SET_ANGLE 45, 90, 135 | No jump at reset; the horn moves to each angle |

Verdicts: PASS, FAIL, NOT RUN (an infrastructure problem or missing equipment), and SIM-PASS or
SIM-FAIL for simulated runs, which are not evidence about the hardware.

## Existing hardware scripts

Run these as well.

| Test ID | Check | Requirements | Equipment | Command (in `tests/hardware/`) | Flashes the board |
|---|---|---|---|---|---|
| TC-006..010 | `servo_set_angle()` pulse, frequency, duty | REQ-PROTO-040 | analyzer | `run_servo_angle_tests.py` | no |
| HW-7-08 without the reset part | Servo motion with PWM capture, over the serial port only | REQ-PROTO-040, 042 | servo and analyzer | `run_servo_motion.py` | no, and never resets |
| TC-011..019 | USART2, clock and pin configuration | REQ-PROTO-001 | nucleo | `run_uart_tests.py` | **yes** |
| TC-020..024 | Interrupt reception, overrun, recovery, BREAK | REQ-PROTO-072 | nucleo | `run_uart_irq_tests.py` | **yes** |

## UART line tests

```sh
python tests/hardware/run_uart_line_tests.py --serial COM3
```

HW-7-11..14: both UART lines decoded, end angles over UART, framing error by a baud rate mismatch, 60 s of traffic. Analyzer on PA6, PA2 and PA3 ([wiring](../hardware/wiring.md)), servo **disconnected**. Resets the board, never flashes it.

## What the board tests cannot show

| Behaviour | Why | Covered by |
|---|---|---|
| Pending data discarded on loss (REQ-PROTO-106) | The 20 ms timeout also cleans up the parser before the PC can tell the difference | `test_app.c`, `mutate_app.py` |
| Acceptance point (REQ-PROTO-108) | Needs an error between two instructions | `test_app.c` |
| Critical section and idle snapshot race (REQ-PROTO-104, 107) | Same | `test_app.c`, disassembly |
| 19 ms against 20 ms (REQ-PROTO-096) | USB serial timing jitter | `test_app.c`, parser tests |
| Parity and noise errors | No proven way to inject them | `test_uart.c` |
| Millisecond counter wrap (REQ-PROTO-111) | 49.7 days | `test_app.c` |

## What the simulator does and does not model

It compiles the real `app.c`, UART interrupt body, ring buffer, parser, dispatcher and serializer
for the PC. It models 87 us per byte, blocking transmission, the 1 ms tick and a masked USART2
interrupt. It does not model CPU time, the PWM timer, USB latency, electrical errors, `main.c`,
the start-up code or `critical.c`. A SIM-PASS shows that the test logic and the protocol behaviour
agree, not that the board will pass.

## Host recovery step (proposed, needs approval)

REQ-PROTO-006 requires a recovery step and leaves its content open (OQ-08). `HostClient.recover()`
implements this proposal:

1. Discard input until the line has been quiet for 250 ms (longer than the 200 ms response
   timeout, so a late response cannot be taken for the next one).
2. Send one PING and require STATUS_OK.

The failed request is not repeated, and the client refuses new requests until recovery succeeds.
Whether the failed request was executed stays unknown; GET_ANGLE or GET_STATUS can tell.

## Known limitations still open

- `uart_send_byte()` has no timeout and there is no watchdog. No test provokes a stuck TXE.
- Loss handling is conservative and may drop a good packet.
- The first PWM pulse (TC-PROTO-042) is not verified. CPU time per byte has no test.
- HW-7-06 sees only the deepest path that the test traffic happened to reach, within a 4 KiB window.
- TC-PROTO-042 needs a pull-down resistor on PA6: the pin floats during reset.
- `run_protocol_tests.py --equipment servo` resets the MCU. With a powered servo use
  `run_servo_motion.py` instead.
- The servo cases are operator observations, not measurements.
