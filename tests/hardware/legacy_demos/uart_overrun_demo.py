import subprocess
import time
import re
import serial


ELF = "build/firmware.elf"
OPENOCD = ["openocd", "-f", "board/st_nucleo_f4.cfg"]

PORT = "COM3"
BAUD_RATE = 115200

ORE_MASK = 1 << 3

NVIC_ICER1 = 0xE000E184
NVIC_ISER1 = 0xE000E104
USART2_SR = 0x40004400

USART2_IRQ_MASK = 1 << 6


def get_address(name):
    output = subprocess.check_output(
        ["arm-none-eabi-nm", ELF],
        text=True
    )

    for line in output.splitlines():
        parts = line.split()

        if len(parts) == 3 and parts[2] == name:
            return int(parts[0], 16)

    raise RuntimeError(f"Symbol not found: {name}")


def debug_command(command):
    return subprocess.check_output(
        OPENOCD + [
            "-c",
            f"init; halt; {command}; resume; shutdown"
        ],
        stderr=subprocess.STDOUT,
        text=True
    )


def read_state():
    variables = [
        ("uart_rx_count", 32),
        ("uart_last_byte", 8),
        ("uart_error_count", 32),
        ("uart_last_errors", 32),
    ]

    reads = " ".join(
        f"[read_memory {get_address(name):#x} {width} 1]"
        for name, width in variables
    )

    output = debug_command(f'echo "RESULT {reads}"')

    match = re.search(
        r"RESULT\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)",
        output
    )

    if not match:
        raise RuntimeError(output)

    return tuple(int(value, 0) for value in match.groups())


# 1. Flash and start firmware

subprocess.run(
    OPENOCD + ["-c", f"program {ELF} verify reset exit"],
    check=True
)

time.sleep(0.5)


with serial.Serial(PORT, BAUD_RATE, timeout=2) as port:

    # 2. Disable USART2 interrupt in NVIC

    debug_command(
        f"mww {NVIC_ICER1:#x} {USART2_IRQ_MASK:#x}"
    )

    try:

        # 3. Generate an overrun error

        port.write(b"ABC")
        port.flush()
        time.sleep(0.1)

        # 4. Verify ORE directly in hardware

        output = debug_command(
            f'echo "ORE_STATUS '
            f'[read_memory {USART2_SR:#x} 32 1]"'
        )

        match = re.search(
            r"ORE_STATUS\s+(\S+)", output
        )

        if not match:
            raise RuntimeError(output)

        status = int(match.group(1), 0)

        overrun = (status & ORE_MASK) != 0

    finally:

        # 5. Restore USART2 interrupt

        debug_command(
            f"mww {NVIC_ISER1:#x} {USART2_IRQ_MASK:#x}"
        )

    time.sleep(0.1)

    before = read_state()

    # 6. Verify recovery

    port.write(b"Z")
    port.flush()
    time.sleep(0.1)

    after = read_state()


# 7. Validate results

error_handled = (
    before[2] > 0
    and (before[3] & ORE_MASK) != 0
)

recovered = (
    after[0] == before[0] + 1
    and after[1] == 0x5A
    and after[2] == before[2]
)

passed = overrun and error_handled and recovered


# 8. Print test results

print("\n--- UART Overrun Test ---")

print(f"USART status: 0x{status:08X}")
print("Hardware overrun:", overrun)
print("Error count:", before[2])
print(f"Error flags: 0x{before[3]:02X}")
print("Error handled:", error_handled)
print(f"Last received byte: 0x{after[1]:02X}")
print("Recovery:", recovered)

print("\nOverall:", "PASS" if passed else "FAIL")

raise SystemExit(0 if passed else 1)