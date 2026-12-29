# STM32 Bare-Metal Servo Controller

> Register-level firmware, custom binary communication protocol, and automated hardware validation.

**Project Status:** In Development (stages 1-5 done: GPIO, PWM/servo, UART and interrupts; next: ring buffer)

## Project Overview

An embedded systems project focused on developing a bare-metal servo controller using the STM32 NUCLEO-F446RE development board.

The project aims to demonstrate firmware development, hardware interfacing, communication protocol design, debugging, and automated validation.

## Project Objectives

- Register-level peripheral programming.
- Servo motor control using PWM.
- Custom binary UART communication protocol.
- Interrupt-driven data reception.
- Ring buffer and packet parsing.
- CRC-16/CCITT error detection.
- Hardware-independent protocol implementation.
- Automated unit and hardware integration tests.
- Signal analysis using a logic analyzer.

## Hardware

| Component | Purpose |
|---|---|
| STM32 NUCLEO-F446RE | Main development board |
| SG90 Servo Motor | Position control |
| 24 MHz Logic Analyzer | UART and PWM signal analysis |
| MB-102 Breadboard | Circuit prototyping |
| Jumper Wires | Electrical connections |
| External Power Supply | Servo power |

## Technology Stack

- C11
- ARM Cortex-M4
- ARM GNU Toolchain
- GNU Make
- GDB / ST-LINK
- Python
- Pytest / Pyserial
- Unity
- GitHub Actions
- PulseView

## System Architecture

Planned data flow:

```text
Host PC
   |
  UART
   |
STM32 USART
   |
RX Interrupt
   |
Ring Buffer
   |
Packet Parser & CRC
   |
Command Dispatcher
   |
PWM Driver
   |
SG90 Servo
```

## Development Roadmap

- [x] Repository initialization
- [x] Hardware setup and GPIO
- [x] Timer and PWM implementation
- [x] UART communication (USART2 polling, 115200 8N1)
- [x] Interrupt-driven reception (NVIC, USART2 ISR, EXTI13 button experiment, error handling)
- [ ] Binary protocol implementation
- [ ] Firmware integration
- [ ] Automated testing
- [ ] Hardware validation
- [ ] Documentation and v1.0 release

## Testing and Validation

The planned validation strategy includes:

- Host-based C unit tests.
- Automated hardware integration tests.
- Negative and boundary-condition testing.
- UART and PWM timing measurements.
- Requirements traceability and validation reporting.

## License

This project is licensed under the MIT License. See the LICENSE file for details.