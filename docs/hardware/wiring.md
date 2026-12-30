# Hardware connections

Board: NUCLEO-F446RE. The PC connects to the ST-LINK USB port, which carries power, programming and the serial link (USART2, PA2/PA3, 115200 8N1).

## Logic analyzer (for measurements only)

| Analyzer | NUCLEO |
|---|---|
| D0 | PA6: CN10 pin 13 |
| D1, for `run_uart_line_tests.py` only | PA2 (MCU TX): CN3, pin marked RX |
| D2, for `run_uart_line_tests.py` only | PA3 (MCU RX): CN3, pin marked TX |
| GND | CN10 pin 9 |

PA2 and PA3 are not available on CN10 by default: solder bridges SB62 and SB63 are open.

## SG90 servo with an external supply

| Servo wire | Goes to |
|---|---|
| Orange (signal) | PA6: D12 (CN5 pin 5), the same net as CN10 pin 13 |
| Red (power) | External supply +5 V. **Never to the NUCLEO.** |
| Brown (ground) | External supply ground |

One more wire joins the external supply ground to a NUCLEO GND pin (CN5 pin 7, next to D12). Without this common ground the signal has no reference.

## Order of operations

1. Wire with the USB cable unplugged and the external supply off.
2. Plug in the USB cable, so the firmware is running and driving PA6.
3. Switch the external supply on.
4. To disconnect: supply off first, then USB.

Do not reset or reflash the MCU while the servo is powered: PA6 floats during reset ([known limitations](../known_limitations.md)).
