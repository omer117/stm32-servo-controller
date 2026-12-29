import subprocess
import time
import re
import serial

ELF = "build/firmware.elf"
PORT = "COM3"
BAUD_RATE = 115200

OPENOCD = ["openocd", "-f", "board/st_nucleo_f4.cfg"]


# Find variable addresses in the ELF file
def get_address(name):
    output = subprocess.check_output(
        ["arm-none-eabi-nm", ELF], text=True
    )

    for line in output.splitlines():
        parts = line.split()

        if len(parts) == 3 and parts[2] == name:
            return int(parts[0], 16)

    raise RuntimeError(f"Symbol not found: {name}")


count_addr = get_address("uart_rx_count")
byte_addr = get_address("uart_last_byte")


# Flash and start the firmware
subprocess.run(
    OPENOCD + ["-c", f"program {ELF} verify reset exit"],
    check=True
)

time.sleep(0.5)


# Send three bytes
with serial.Serial(PORT, BAUD_RATE, timeout=2) as port:
    for value in b"ABC":
        port.write(bytes([value]))
        port.flush()
        time.sleep(0.1)


# Read the variables without resetting the MCU
command = (
    f'init; halt; '
    f'echo "IRQ_RESULT '
    f'[read_memory {count_addr:#x} 32 1] '
    f'[read_memory {byte_addr:#x} 8 1]"; '
    f'resume; shutdown'
)

result = subprocess.check_output(
    OPENOCD + ["-c", command],
    stderr=subprocess.STDOUT,
    text=True
)

match = re.search(r"IRQ_RESULT\s+(\S+)\s+(\S+)", result)

if not match:
    print(result)
    raise RuntimeError("NOT RUN: Memory read failed")

count = int(match.group(1), 0)
last_byte = int(match.group(2), 0)


# Validate results
print(f"RX count:  {count}")
print(f"Last byte: 0x{last_byte:02X}")

passed = count == 3 and last_byte == 0x43

print("PASS" if passed else "FAIL")

raise SystemExit(0 if passed else 1)