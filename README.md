# STM32 Bare-Metal Servo Controller

A servo controller for the STM32F446RE written at register level, without HAL, CMSIS or a C library. A PC sends commands over a CRC-protected binary protocol; the firmware checks them and drives the servo with hardware PWM. The project includes its own protocol tool, a hardware-in-the-loop test setup and traceable validation evidence.

https://github.com/user-attachments/assets/1f1b0496-af33-44e4-9a02-eb9645fcb245

**Status: MVP v1.0.** End-to-end operation is demonstrated on real hardware: UART commands, PWM measured with a logic analyzer, and visually confirmed servo movement.

| Result | |
|---|---|
| Host tests | 155 / 155 C tests, also under ASan and UBSan; 104 / 104 Python tests |
| Hardware tests | 38 of 41 PASS; 1 PARTIAL, 1 NOT RUN, 1 INCONCLUSIVE ([why](docs/validation/final_validation_report.md#1-summary)) |
| Footprint (`-O0`) | 5764 bytes flash, 560 bytes static RAM |
| Reliability | 17851 requests in 60 s, 0 failures, slowest response 7.6 ms seen by the PC |

![PWM on PA6 for each command of the servo run](docs/images/servo_sequence.png)

*PA6 captured one second after each command, with the servo connected. The last command is outside the configured limits: it is rejected and the pulse does not change. [Raw captures](docs/validation/evidence/servo/HW-7-08-servo-motion/20261229T154644Z/).*

## Objectives

- Program the peripherals directly from the reference manual.
- Receive data in interrupts and process it in the main loop, without losing track of errors.
- Define a small binary protocol with written requirements, and trace each one to a test.
- Automate validation on the real board, and report honestly what was not verified.

## Architecture

![Firmware architecture](docs/images/architecture.svg)

The interrupt only stores bytes. Everything from the parser on runs in the main loop (`app_poll()`). The protocol core and the application layer do not touch registers, so the same source files run in the PC tests.

## Hardware and software

| Hardware | Use |
|---|---|
| NUCLEO-F446RE (Cortex-M4, 16 MHz HSI) | Controller; its ST-LINK gives power, SWD and the serial port |
| SG90 servo, external 5 V supply | Actuator |
| FX2 logic analyzer | PWM measurement |

Firmware: C11, GNU Arm toolchain, GNU Make. Tests and tools: Unity, Python, pytest, pyserial, GDB, OpenOCD, ASan/UBSan.

## Bare-metal implementation

| Part | What it does | Source |
|---|---|---|
| Start-up | Own vector table, `.data`/`.bss` initialization and linker script | [startup](firmware/startup/) |
| Registers | Own definitions of the peripherals used | [stm32f446re.h](firmware/device/stm32f446re.h) |
| PWM | TIM3 at 1 MHz: 1 us resolution, 20 ms period; 0..180 degrees maps to 1000..2000 us | [servo.c](firmware/services/servo.c), [timer.c](firmware/drivers/timer.c) |
| UART | Interrupt reception, error flags counted, blocking transmission | [uart.c](firmware/drivers/uart.c) |
| Ring buffer | 64 slots, single producer and consumer, reception time per byte, dropped-byte count | [ring_buffer.c](firmware/lib/ring_buffer.c) |
| Time and critical sections | SysTick at 1 ms; PRIMASK saved and restored | [systick.c](firmware/drivers/systick.c), [critical.c](firmware/drivers/critical.c) |
| Protocol | CRC, parser, serializer, dispatcher | [crc16.c](firmware/lib/crc16.c), [parser.c](firmware/protocol/parser.c), [protocol.c](firmware/protocol/protocol.c), [dispatcher.c](firmware/protocol/dispatcher.c) |
| Application | Main-loop processing, recovery after data loss | [app.c](firmware/app/app.c) |

## Protocol

```text
| 0xAA | 0x55 | Length | Command | Payload (0..32) | CRC lo | CRC hi |
```

CRC-16/CCITT-FALSE over length, command and payload. The host sends one request and waits up to 200 ms for the response.

| ID | Command | Request | Successful response |
|---|---|---|---|
| `0x01` | SET_ANGLE | angle | status |
| `0x02` | GET_ANGLE | | status, last accepted angle |
| `0x03` | PING | | status |
| `0x04` | GET_STATUS | | status, limits, dropped bytes, UART errors |
| `0x05` | SET_LIMITS | min, max | status |

Status codes: `OK`, `UNKNOWN_CMD`, `INVALID_LENGTH`, `OUT_OF_RANGE`, `INVALID_STATE`. Packets with a bad CRC are dropped without a response. Full definition with requirements: [protocol specification](docs/protocol/protocol_specification.md).

## Wiring

```text
   PC ──USB── NUCLEO-F446RE                      SG90 servo
              PA6 / D12 (CN5-5) ───────────────► orange (signal)
              GND       (CN5-7) ──┬────────────► brown  (ground)
                                  │
              External 5 V supply │
                              −  ─┘
                              +  ──────────────► red    (power)
```

Never connect the external +5 V to the NUCLEO. Power the board first, then the servo supply; switch off in the reverse order. Pins, analyzer connection and power sequence: [wiring](docs/hardware/wiring.md).

## Build, test and flash

The project was developed on Windows with MSYS2 (UCRT64). Install the tools once:

```sh
pacman -S make mingw-w64-ucrt-x86_64-{gcc,arm-none-eabi-gcc,gdb-multiarch,openocd,libusb}
python -m pip install -r requirements.txt
```

From the repository root in a UCRT64 shell:

```sh
make                       # build/firmware.elf and firmware.bin
make test                  # C unit and integration tests on the PC
python -m pytest tests -q  # tests of the Python tools and test logic
```

Flash the board, with the servo supply off:

```sh
openocd -f board/st_nucleo_f4.cfg -c "program build/firmware.elf verify reset exit"
```

The test runners flash through GDB and OpenOCD instead; that is the path used during validation. The firmware starts by itself with the servo output at 135 degrees.

## Using the host tool

```sh
python -m tools.hostproto --serial COM3 ping
python -m tools.hostproto --serial COM3 set-angle 90
python -m tools.hostproto --serial COM3 set-limits 45 135
python -m tools.hostproto --serial COM3 get-status
python -m tools.hostproto --sim get-status      # firmware simulator, no board needed
```

The exit code is 0 for `OK`, 1 for an error status and 2 when there is no usable response.

## Demonstration

**Without hardware.** `python tests/hardware/run_protocol_tests.py --sim` compiles the real protocol code for the PC and runs ten of the hardware cases against it.

**With the board, servo and analyzer:**

```sh
python -m tools.hwtest.load_fx2lafw                       # after plugging in the analyzer
python tests/hardware/run_servo_motion.py --serial COM3   # moves the servo and captures PA6
```

Recorded result ([report](docs/validation/evidence/servo/HW-7-08-servo-motion/20261229T154644Z/report.md)):

| Command | Response | Pulse measured on PA6 |
|---|---|---|
| SET_ANGLE 90 | OK | 1504.7 us |
| SET_ANGLE 45 | OK | 1252.7 us |
| SET_ANGLE 135 | OK | 1753.8 us |
| SET_ANGLE 90 | OK | 1503.0 us |
| SET_ANGLE 150, limits 45..135 | OUT_OF_RANGE | 1502.6 us, unchanged |

The operator confirmed the movement by eye when the same sequence was run a minute earlier. The servo was unloaded and its position was not measured.

## Testing

| Level | What runs | Location |
|---|---|---|
| Unit and integration | The real firmware modules on the PC, with fake registers, clock and servo | [tests/unit](tests/unit/), [tests/integration](tests/integration/) |
| Robustness | Fuzzing, sanitizers, comparison with separate Python models, mutation tests | [tests/unit/robustness](tests/unit/robustness/) |
| Simulator | Hardware test cases against the firmware compiled for the PC | [tests/hardware/sim](tests/hardware/sim/) |
| Hardware in the loop | Board driven over UART and GDB, PA6 measured with the analyzer | [tests/hardware](tests/hardware/), [tools/hwtest](tools/hwtest/) |

GitHub Actions builds the firmware and runs the PC tests, the sanitizers and the simulator on every pull request ([workflow](.github/workflows/ci.yml)). Hardware tests run only by hand.

Hardware runs save their raw captures, logs and verdicts, including the failed ones. A test that could not run is never counted as a pass.

Running on the real board found defects that the PC tests had missed, all of them in the test tools. The clearest one: changing the serial timeout while a response was arriving made the ST-LINK port lose bytes, leaving 3 of 50 replies complete. It is fixed and has a regression test.

- [Final validation report](docs/validation/final_validation_report.md): results, requirement traceability, failed attempts
- [Hardware test plan](docs/validation/stage7_hardware_test_plan.md)
- [Raw evidence](docs/validation/evidence/)

## Engineering decisions

| Decision | Reason | Cost |
|---|---|---|
| Interrupt stores bytes, main loop does the rest | Short interrupts, testable logic | Needs a buffer and overflow handling |
| Reception time stored with each byte | The 20 ms timeout stays correct even if processing is late | 256 bytes of RAM |
| Discard all pending data after any loss | The counters cannot tell where the loss happened | May drop a good packet; the host sees a timeout |
| Reject out-of-range values, never clamp them | The host always knows what was applied | |
| One request at a time, no sequence numbers | Simple, and bounds buffer use | Lower throughput; a deliberate recovery after a timeout |
| Blocking transmission | The longest response takes 1.5 ms, well inside the 5.5 ms buffer | The main loop waits meanwhile |
| 135 degree pulse loaded before the timer starts | Avoids a first pulse at the wrong angle | Not confirmed on hardware |

## Known limitations

- PA6 floats while the MCU is in reset, so a powered servo may twitch. The first pulse after reset is not verified.
- There is no position feedback. Accuracy and operation under load were not tested.
- Parity and noise errors were tested on the PC only.
- There is no watchdog, and nothing detects a stack overflow.

Full list: [known limitations and future improvements](docs/known_limitations.md).

## Next steps

- Pull-down resistor on PA6, then validate start-up behaviour.
- Watchdog and a stack guard.
- Position measurement and tests under load.

## Repository layout

```text
firmware/
  app/         main loop and board wiring (main.c), hardware-independent application layer
  protocol/    packet parser, response serializer, command dispatcher
  services/    servo control on top of the timer driver
  lib/         hardware-free building blocks: ring buffer, CRC-16
  drivers/     register-level peripheral drivers: RCC, GPIO, TIM, USART, NVIC, SysTick, PRIMASK
  device/      STM32F446RE register definitions
  startup/     vector table, reset handler, linker script
  demos/       stand-alone experiments, not linked into the firmware (button -> LED interrupt)
tests/         unit, integration, robustness and hardware tests
tools/         host protocol tool, hardware test library, footprint measurement
docs/          protocol, wiring, validation reports and raw evidence
third_party/   Unity test framework
```

Each firmware folder keeps its `.c` and `.h` files together, and includes name the layer (`#include "drivers/timer.h"`). A layer only includes the layers below it: `app` wires everything together, `protocol` uses `lib`, `services` uses `drivers`, and `drivers` use `device` and `lib`.

## License

MIT, see [LICENSE](LICENSE). Unity has its own [license](third_party/unity/LICENSE.txt).
