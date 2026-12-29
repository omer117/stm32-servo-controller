# STM32 Bare-Metal Servo Controller

Register-level firmware for the STM32F446RE (ARM Cortex-M4) that drives an SG90 hobby servo with a hardware PWM timer and is being built to accept commands over a binary UART protocol with CRC-16 framing. No HAL, no RTOS, no vendor libraries: every peripheral is configured directly through its registers, and every result below links to the evidence it comes from.

<!--
Demonstration video: add it here once it is uploaded.
Drag stm32-servo-controller-demo.mp4 into this README in the GitHub web editor (or into any issue
comment) and paste the https://github.com/user-attachments/assets/... link it produces on its own
line. GitHub renders that link as an inline video player.
-->

> **Status (main branch, 2026-12-29).** PWM generation and the servo driver are verified on hardware. The USART2 driver and its RX interrupt are implemented; register configuration is verified on hardware. The protocol core (ring buffer, parser, CRC, dispatcher, serializer) is implemented and tested on the host only, and is **not yet connected** to the UART in the firmware on this branch. See [Known limitations](#known-limitations).

## Contents

- [Project overview](#project-overview)
- [Hardware](#hardware)
- [Software architecture](#software-architecture)
- [Technical implementation](#technical-implementation)
- [Protocol](#protocol)
- [Validation and testing](#validation-and-testing)
- [Engineering decisions](#engineering-decisions)
- [Known limitations](#known-limitations)
- [Build and run](#build-and-run)
- [Repository structure](#repository-structure)
- [Future improvements](#future-improvements)

## Project overview

The goal is a small but complete firmware system: a host PC sends a command such as "set angle to 90", the microcontroller validates the frame, applies the command and answers with a status code.

The project is a learning vehicle for firmware engineering practice, not only for getting a servo to move:

- writing drivers from the reference manual, at register level;
- interrupt-driven I/O and safe data hand-off between an ISR and the main loop;
- designing a binary protocol with a written specification and requirement IDs;
- keeping protocol logic hardware-independent so it can be tested on a PC;
- validating hardware behaviour with a logic analyzer and scripted, repeatable tests that keep their raw evidence.

The servo is driven open-loop. The firmware commands a pulse width; it has **no position feedback**, so the "current angle" it reports is the last requested angle, not a measured position.

## Hardware

| Component | Role |
|---|---|
| STM32 NUCLEO-F446RE | STM32F446RE, ARM Cortex-M4, running from the 16 MHz internal HSI oscillator. On-board ST-LINK for flashing, debugging and the virtual COM port |
| SG90 micro servo | Actuator, driven by a 50 Hz PWM signal |
| TIM3 channel 1 on PA6 (Arduino D12, AF2) | PWM output to the servo signal line |
| USART2 on PA2 (TX) / PA3 (RX), AF7 | 115200 baud, 8N1, through the ST-LINK virtual COM port |
| PC13 user button, PA5 LED | EXTI interrupt experiment |
| 8-channel USB logic analyzer (FX2-based, fx2lafw) | PWM timing measurements, captures stored as `.sr` files |
| External power supply | Powers the servo so its current draw does not load the board; common ground with the NUCLEO |

## Software architecture

![Firmware architecture and validation status](docs/images/architecture.svg)

Data flow of a request, as specified:

```text
Host tool --UART--> USART2 RX interrupt --> Ring buffer --> Packet parser (+ CRC check)
                                                                  |
                                                                  v
Host tool <--UART-- UART TX <-- Response serializer <-- Command dispatcher --> Servo driver --> TIM3 PWM
```

The colours in the diagram show what is true on `main` today. The protocol modules exist and are tested on the host, but the firmware's `main()` does not yet feed received bytes into the ring buffer or send responses; that wiring, a millisecond time base for the parser timeout and the host tool are the next stage.

The dispatcher does not call the servo driver directly. The servo command and the diagnostic counters are injected as function pointers, and `dispatcher_handle()` returns a response packet that the caller serializes and transmits. This is what lets the same code run unchanged in the host tests.

## Technical implementation

**Register-level peripheral configuration.** RCC clock gates, GPIO modes and alternate functions, TIM3, USART2, NVIC and EXTI are configured through a hand-written register map (`firmware/include/stm32f446re.h`) with `_Static_assert` checks on register offsets. Startup code and the vector table are written in C (`firmware/startup/startup.c`) with a custom linker script.

**PWM generation with TIM3.** The timer runs at 16 MHz / (PSC + 1) = 1 MHz, so one count is 1 µs. ARR = 19999 gives a 20 ms period (50 Hz). PWM mode 1 with ARR and CCR1 preload enabled, so a new pulse width takes effect at the next update event instead of mid-period.

**Servo driver.** `servo_set_angle()` maps 0..180 degrees linearly to a 1000..2000 µs pulse (`1000 + 50 * angle / 9`, integer arithmetic) and writes it to CCR1. Angles of 180 and above are clamped to 2000 µs in the driver; range checking against the configurable logical limits happens earlier, in the dispatcher.

**Interrupt-driven UART reception.** The USART2 interrupt (IRQ38) reads the status register, then the data register (the read sequence that clears the error flags), and counts every interrupt that reports a parity, framing, noise or overrun error. BRR is computed from the peripheral clock and the baud rate.

**Single-producer / single-consumer ring buffer.** A 64-slot byte queue (63 bytes usable, one slot distinguishes full from empty) with C11 `_Atomic` head and tail indices, intended for the ISR as the only producer and the main loop as the only consumer. When it is full, new bytes are dropped and counted rather than overwriting unread data.

**Binary protocol, parser and CRC.** Frames are `AA 55 | Length | Command ID | Payload (0..32) | CRC16`. The parser is a byte-at-a-time state machine with reset-and-search resynchronisation, an inter-byte timeout (20 ms, configurable) and explicit handling of edge cases such as `AA AA 55`. The CRC is CRC-16/CCITT-FALSE, covering Length, Command ID and Payload.

**Command dispatcher and serializer.** Five commands (SET_ANGLE, GET_ANGLE, PING, GET_STATUS, SET_LIMITS) and five status codes. The dispatcher validates length, value and state before changing anything, so a rejected command never changes the requested angle, the limits or the PWM output. Serialization is explicit byte by byte (little endian), never a `memcpy` of a struct, so the wire format does not depend on padding or host endianness.

**Error counters.** GET_STATUS reports the ring buffer's dropped-byte count and the UART error count as `uint32_t` values that wrap naturally.

**Automated hardware tests.** Python runners in `tests/hardware/` attach to the running target through OpenOCD and GDB, call firmware functions or read registers, capture pins with the logic analyzer through a small native fx2lafw driver (`tools/hwtest/`), and write a report with a verdict, the raw `.sr` capture and plots. A run that cannot execute is reported as NOT RUN and never counted as a pass.

## Protocol

The full specification, with requirement IDs (REQ-PROTO-xxx), sequence diagrams and known-answer frames, is in [`docs/protocol/protocol_specification.md`](docs/protocol/protocol_specification.md).

### Frame format

```text
+------+------+--------+------------+-----------------+--------+--------+
| 0xAA | 0x55 | Length | Command ID | Payload (0..32) | CRC lo | CRC hi |
+------+------+--------+------------+-----------------+--------+--------+
              |<------------- CRC coverage ---------->|
```

Length counts payload bytes only, so a frame is 6 to 38 bytes. All multi-byte fields are little endian.

### Commands

| Request | Response | Command | Request payload | Response payload |
|---|---|---|---|---|
| `0x01` | `0x81` | SET_ANGLE | angle (1 byte) | status |
| `0x02` | `0x82` | GET_ANGLE | none | status, last requested angle |
| `0x03` | `0x83` | PING | none | status |
| `0x04` | `0x84` | GET_STATUS | none | status, min, max, dropped bytes (u32), UART errors (u32) |
| `0x05` | `0x85` | SET_LIMITS | min, max | status |

Every response payload starts with a status byte. An error response carries the status byte only.

| Code | Name | Meaning |
|---|---|---|
| `0x00` | STATUS_OK | Command accepted |
| `0x01` | STATUS_UNKNOWN_CMD | Command ID not supported |
| `0x02` | STATUS_INVALID_LENGTH | Payload length wrong for this command |
| `0x03` | STATUS_OUT_OF_RANGE | Value outside the permitted range |
| `0x04` | STATUS_INVALID_STATE | New limits would exclude the current requested angle |

A frame with a bad CRC, or with Length above 32, is discarded without a response. Frames whose Command ID has bit 7 set (responses) are ignored.

### CRC

| Parameter | Value |
|---|---|
| Algorithm | CRC-16/CCITT-FALSE (also catalogued as CRC-16/IBM-3740) |
| Polynomial | `0x1021` |
| Initial value | `0xFFFF` |
| Reflect in / out | No / No |
| Final XOR | `0x0000` |
| Check value of `"123456789"` | `0x29B1` |

Example: a `PING` request is `AA 55 00 03 6C 2D`, its OK response is `AA 55 01 83 00 67 B5`.

## Validation and testing

Every number here comes from a report or a test run in this repository. "Host" means the test runs on a PC with native gcc; it says nothing about behaviour on the board.

### Unit tests (host, Unity)

`make test` builds and runs the C unit tests with the [Unity](third_party/unity) framework, compiled against the real firmware sources:

| Module | Tests |
|---|---:|
| Ring buffer | 19 |
| CRC-16 | 25 |
| Parser | 38 |
| Protocol / serializer | 7 |
| Dispatcher | 21 |

The Python hardware-test library (edge detection, PWM tolerance model, `.sr` reader, UART check rules) has 22 pytest tests that need no hardware.

### Integration test (host)

`make test-integration`: 9 tests that push raw bytes through ring buffer, parser, dispatcher and serializer and compare the response bytes and the logical state after every step, including the known-answer frames from the specification.

### Robustness, differential and mutation tests (host)

Scripts in [`tests/unit/robustness/`](tests/unit/robustness/README.md), outside `make test`:

| Check | Result with the default seeds |
|---|---|
| CRC cross-check against Python `binascii.crc_hqx` and a bit-wise reference | 77,576 inputs agree; 14 specification frames match |
| Parser vs. an independent Python model of the framing rules | 271,057 bytes, identical behaviour on every byte |
| Dispatcher vs. an independent Python model of the specification | 200,000 requests, identical responses |
| Mutation testing of the parser (one planted bug at a time) | 15 of 15 mutations detected by the unit tests |
| Mutation testing of the dispatcher and serializer | 17 of 17 non-equivalent mutations detected; one equivalent mutant survives as expected |
| AddressSanitizer + UndefinedBehaviorSanitizer (Linux) | all unit and integration tests pass; 19.7 M fuzzed bytes through the parser with no sanitizer report |

All host results above were reproduced from a clean checkout of `main` on Linux (gcc) on 2026-12-29. The firmware also builds with `arm-none-eabi-gcc`.

### Hardware tests

| Test | What it checks | Result | Evidence |
|---|---|---|---|
| TC-004 | TIM3 CH1 PWM on PA6 with CCR1 = 1500 | 49.939 Hz (expected 50), high pulse 1.5015 ms (expected 1.5000), all errors below 0.13 % | [report](docs/validation/evidence/pwm/TC-004-timers-pwm/TC-004_report.md) |
| TC-006..009 | `servo_set_angle()` at 135, 0, 180 and 200 (out of range, must clamp), run on target through GDB | **PASS**: CCR1 exactly 1750 / 1000 / 2000 / 2000; measured pulses 1753.96 / 1002.75 / 2004.04 / 2004.64 µs | [report](docs/validation/evidence/servo/TC-006-009-servo-angle/20261216T155512Z/report.md) |
| TC-010 | `servo_set_angle(63)` | **PASS**: CCR1 1350, pulse 1353.62 µs | [report](docs/validation/evidence/servo/TC-006-009-servo-angle/20261221T130712Z/report.md) |
| TC-011..019 | USART2 register configuration (clock gate, AF7 on PA2/PA3, BRR, CR1..CR3) | **PASS** | [report](docs/validation/evidence/uart/TC-011-019-usart2-config/20261222T094844Z/report.md) |

<p align="center">
  <img src="docs/validation/evidence/servo/TC-006-009-servo-angle/20261216T155512Z/TC-006_angle135.png" width="720" alt="Logic analyzer capture of PA6 after servo_set_angle(135): 50 Hz PWM with a 1.75 ms high pulse">
</p>

How the hardware verdicts are judged: the CCR1 register must match exactly, because it is an integer the firmware writes. Frequency and pulse width are allowed about 1.5 % because TIM3 runs from the uncalibrated internal HSI oscillator, whose own tolerance is about 1 %; the duty cycle, a ratio in which the clock error cancels, is checked to within two sample periods. Before each run, `compare-sections` proves that the flash holds the same ELF that GDB uses.

The first TC-011..019 run failed: it exposed a wrong bit in `rcc_enable_usart2()` (bit 7 instead of bit 17 of `RCC_APB1ENR`). The bug was fixed and the failing run is kept in the evidence folder next to the passing one.

### Not yet verified

- TC-020..024 (interrupt reception on hardware, overrun injection and recovery, framing error by BREAK): runner written, **not run** on the board. A manual framing-error check was inconclusive through the ST-LINK virtual COM port.
- All protocol tests at hardware level (TC-PROTO-015..019, 023, 026): **not run**, because the protocol is not connected to the UART on this branch.
- The angles above are commanded pulse widths. Physical servo angles were not measured.

## Engineering decisions

**Register-level instead of HAL.** The point of the project is to understand what the hardware actually does. Writing drivers from the reference manual forced decisions that a HAL hides: clock gating, alternate-function mapping, write-1-to-clear flags, the read sequence that clears UART error flags. The cost is more code to verify, which is why register values are checked by automated tests.

**Interrupt-driven RX instead of polling.** At 115200 baud a byte arrives about every 87 µs. A polling loop would lose bytes whenever the main loop is busy; the RX interrupt reads each byte as it arrives and keeps the ISR short.

**A ring buffer between the ISR and the main loop.** The ISR should only move a byte and return. Parsing, CRC and command handling belong in the main loop. An SPSC queue with one writer and one reader needs no lock, only atomic index updates, and a full buffer drops new bytes and counts them, so data loss is visible in GET_STATUS rather than silent.

**Parser, dispatcher and serializer as separate modules.** The parser only turns bytes into validated frames. The dispatcher only turns a request into state changes and a response. The serializer only turns a packet into bytes. Each can be tested on its own, and the mutation tests show that the unit tests notice when any one of them breaks.

**Dependency injection for testability.** The dispatcher receives the servo command and the diagnostic reader as function pointers. On the board they will point at the real driver; in tests they point at stubs that record calls. The protocol core includes no peripheral header and runs unchanged on the host.

**Blocking UART TX (current driver).** `uart_send_byte()` polls the TXE flag. It is simple and easy to reason about, and a maximum-size 38-byte response takes about 3.3 ms on the wire, well inside the 200 ms host timeout. The downside is that the CPU waits during transmission, and bytes that arrive meanwhile rely on the RX interrupt and the ring buffer to absorb them. An interrupt- or DMA-driven TX queue would remove the wait.

## Known limitations

- **Protocol not wired in firmware on `main`.** The ISR counts received bytes and errors but does not push them into the ring buffer yet, and `main()` does not run the parser or send responses.
- **No millisecond time base on `main`.** The parser's inter-byte timeout takes the current time as an argument and is tested on the host; the firmware does not yet provide that time.
- **No host tool on `main`.** The host side of the protocol, including the recovery step after a response timeout (REQ-PROTO-006), is specified but not implemented here.
- **Open-loop servo.** No position feedback; GET_ANGLE returns the last requested angle. Software limits do not replace mechanical calibration: an angle inside 0..180 can still push a particular SG90 into its end stop.
- **Uncalibrated clock.** The board runs from the internal HSI, so absolute timing (PWM frequency, baud rate) is only as accurate as that oscillator.
- **Not verified on hardware:** interrupt reception tests, framing, parity and noise error handling, sustained back-to-back reception, ISR latency.

## Build and run

### Prerequisites

- `arm-none-eabi-gcc` (ARM GNU Toolchain) and GNU Make
- OpenOCD and GDB (`gdb-multiarch` or `arm-none-eabi-gdb`) for flashing and the hardware tests
- A native `gcc` for host tests (on Windows: MSYS2 UCRT64)
- Python 3.10+ with `pytest`, `numpy` and `pyserial` for the hardware runners

### Build the firmware

```sh
make            # build/firmware.elf and build/firmware.bin
make clean
```

### Flash

```sh
openocd -f board/st_nucleo_f4.cfg
# in another terminal
arm-none-eabi-gdb build/firmware.elf -ex "target extended-remote :3333" \
    -ex "monitor reset halt" -ex "load" -ex "compare-sections" -ex "monitor reset run"
```

### Wiring

| From | To |
|---|---|
| PA6 (D12) | Servo signal line and logic analyzer D0 |
| External supply + | Servo V+ |
| External supply GND, NUCLEO GND, analyzer GND | Servo GND, all common |
| USB (ST-LINK) | PC: power, debug and USART2 virtual COM port |

### Run the tests

```sh
make test                                   # unit + integration tests (host)
python -m pytest tests/unit -q              # hardware-test library self-tests (host)
python tests/unit/robustness/diff_parser.py # robustness scripts, see their README

# on the board (OpenOCD running or --start-openocd, PulseView closed)
python tests/hardware/run_servo_angle_tests.py
python tests/hardware/run_uart_tests.py
```

Hardware runs write their reports, raw captures and plots under `docs/validation/evidence/`.

## Repository structure

```text
firmware/
  drivers/          rcc, gpio, timer, servo, uart, nvic, exti,
                    ring_buffer, crc16, parser, protocol, dispatcher
  include/          headers and the register map (stm32f446re.h)
  src/main.c        board bring-up
  startup/          vector table, reset handler, linker script
tests/
  unit/             Unity tests per module, pytest tests for tools/hwtest
  unit/robustness/  differential, mutation, sanitizer and fuzz scripts
  integration/      byte stream to response bytes, through the whole protocol core
  hardware/         automated on-target test runners
tools/hwtest/       GDB, OpenOCD, logic analyzer capture and PWM analysis helpers
docs/
  protocol/         protocol specification
  validation/       stage reports and evidence (captures, logs, results.json)
  images/           diagrams
third_party/unity/  Unity test framework
```

## Future improvements

- Connect the ISR, ring buffer, parser, dispatcher and UART TX in the firmware, with a SysTick millisecond time base.
- Host tool for sending commands and the timeout recovery step.
- Run the interrupt and protocol hardware tests and archive their evidence.
- Interrupt- or DMA-driven UART TX.
- Continuous integration for the host tests.

## License

MIT. See [LICENSE](LICENSE).
