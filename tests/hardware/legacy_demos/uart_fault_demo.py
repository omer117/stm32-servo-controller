import subprocess
import time
import re
import serial

ELF = "build/firmware.elf"
OPENOCD = ["openocd", "-f", "board/st_nucleo_f4.cfg"]

FE_MASK = 1 << 1


def get_address(name):
    output = subprocess.check_output(
        ["arm-none-eabi-nm", ELF], text=True
    )

    for line in output.splitlines():
        parts = line.split()

        if len(parts) == 3 and parts[2] == name:
            return int(parts[0], 16)

    raise RuntimeError(f"Symbol not found: {name}")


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

    command = f'init; halt; echo "RESULT {reads}"; resume; shutdown'

    output = subprocess.check_output(
        OPENOCD + ["-c", command],
        stderr=subprocess.STDOUT,
        text=True
    )

    match = re.search(
        r"RESULT\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)",
        output
    )

    if not match:
        raise RuntimeError(output)

    return tuple(int(v, 0) for v in match.groups())


# Flash firmware
subprocess.run(
    OPENOCD + ["-c", f"program {ELF} verify reset exit"],
    check=True
)

time.sleep(0.5)

with serial.Serial("COM3", 115200, timeout=2) as port:

    # Inject a framing error
    port.send_break(duration=0.05)
    time.sleep(0.1)

    before = read_state()

    # Test recovery
    port.write(b"Z")
    port.flush()
    time.sleep(0.1)

    after = read_state()


error_detected = before[2] > 0
framing_error = (before[3] & FE_MASK) != 0

recovered = (
    after[0] == before[0] + 1
    and after[1] == 0x5A
    and after[2] == before[2]
)

print("Error count:", before[2])
print(f"Error flags: 0x{before[3]:02X}")
print("Framing error detected:", framing_error)
print("Recovery:", recovered)

passed = error_detected and framing_error and recovered

print("PASS" if passed else "FAIL")
raise SystemExit(0 if passed else 1)