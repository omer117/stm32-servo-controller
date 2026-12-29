#!/usr/bin/env python3
"""Flash, RAM and worst-case stack of the firmware image.

Builds into build/measure with the makefile's flags plus -fstack-usage. Stack
depth = per-function frames from GCC, summed along the call graph read from the
disassembly. Indirect calls are not visible there and are listed below; the
script fails if a function with an indirect call is missing from the list.

Needs make and the arm-none-eabi tools on PATH (MSYS2 UCRT64 on Windows).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPU = ["-mcpu=cortex-m4", "-mthumb"]
CFLAGS = " ".join(CPU + ["-std=c11", "-Wall", "-Wextra", "-g", "-O0", "-ffreestanding",
                         "-ffunction-sections", "-fdata-sections", "-I", "firmware/include",
                         "-fstack-usage"])
# 8 words pushed by hardware on exception entry, plus 4 bytes of possible alignment.
EXCEPTION_FRAME = 32 + 4
ISRS = ["USART2_IRQHandler", "SysTick_Handler", "EXTI15_10_IRQHandler"]

INDIRECT = {
    "discard_if_lost": ["critical_enter", "uart_get_error_count", "critical_exit"],
    "check_idle_timeout": ["critical_enter", "systick_millis", "critical_exit"],
    "app_init": ["uart_get_error_count"],
    "answer_request": ["transmit_response"],
    "dispatcher_handle": ["handle_set_angle", "handle_get_angle", "handle_ping",
                          "handle_get_status", "handle_set_limits"],
    "handle_set_angle": ["servo_set_angle"],
    "handle_get_status": ["read_diagnostics"],
    "read_diagnostics": ["uart_get_error_count"],
}

SIZES_C = """
#include "app.h"
struct slot { uint8_t data; uint32_t timestamp_ms; };
char AppContext_total[sizeof(AppContext)];
char RingBuffer_timestamped[sizeof(RingBuffer)];
char RingBuffer_stage6[64 + 3 * 4];
char RingBuffer_array_of_structs[64 * sizeof(struct slot) + 3 * 4];
char PacketParser_size[sizeof(PacketParser)];
char DispatcherContext_size[sizeof(DispatcherContext)];
char AppDependencies_size[sizeof(AppDependencies)];
char ProtocolPacket_size[sizeof(ProtocolPacket)];
"""


# make and the ARM tools live in MSYS2; a Windows Python does not have them on PATH.
MSYS_DIRS = [r"C:\msys64\ucrt64\bin", r"C:\msys64\usr\bin"]


def run(*cmd):
    os.environ["PATH"] = os.pathsep.join([os.environ["PATH"], *MSYS_DIRS])
    cmd = [shutil.which(cmd[0]) or cmd[0], *cmd[1:]]
    return subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main():
    build = ROOT / "build" / "measure"
    shutil.rmtree(build, ignore_errors=True)
    run("make", "BUILD_DIR=build/measure", f"CFLAGS={CFLAGS}", "build/measure/firmware.elf")
    elf = "build/measure/firmware.elf"
    print(run("arm-none-eabi-size", "-A", elf).split("\n.debug")[0])
    print(run("arm-none-eabi-size", elf))

    with tempfile.TemporaryDirectory() as tmp:
        src, obj = Path(tmp) / "sizes.c", Path(tmp) / "sizes.o"
        src.write_text(SIZES_C)
        run("arm-none-eabi-gcc", *CPU, "-std=c11", "-ffreestanding", "-fno-common",
            "-Ifirmware/include", "-c", str(src), "-o", str(obj))
        print("RAM of types, bytes:")
        for line in run("arm-none-eabi-nm", "-S", str(obj)).splitlines():
            parts = line.split()
            if len(parts) == 4:
                print(f"  {parts[3]:32}{int(parts[1], 16):5}")

    frames = {}
    for su in build.rglob("*.su"):
        for line in su.read_text().splitlines():
            location, size, kind = line.split("\t")
            if kind != "static":
                sys.exit(f"non-static stack frame: {location} {kind}")
            frames[location.rsplit(":", 1)[1]] = int(size)

    calls, current, indirect = {}, None, set()
    for line in run("arm-none-eabi-objdump", "-d", elf).splitlines():
        header = re.match(r"^[0-9a-f]+ <(\w+)>:", line)
        if header:
            current = header.group(1)
            calls[current] = set()
            continue
        call = re.search(r"\tb(?:l|\.w|\.n)?\t[0-9a-f]+ <(\w+)>", line)
        if call and current and call.group(1) != current:
            calls[current].add(call.group(1))
        if re.search(r"\tblx\t", line):
            indirect.add(current)

    missing = indirect - set(INDIRECT)
    if missing:
        sys.exit(f"indirect calls without listed targets: {sorted(missing)}")

    def depth(name, path=()):
        if name in path:
            sys.exit(f"recursion through {name}")
        if name not in frames:
            sys.exit(f"no stack usage information for {name}")
        children = calls.get(name, set()) | set(INDIRECT.get(name, []))
        best, chain = 0, []
        for child in children:
            size, sub = depth(child, path + (name,))
            if size > best:
                best, chain = size, sub
        return frames[name] + best, [name] + chain

    thread, chain = depth("Reset_Handler")
    print(f"\nThread mode: {thread} B\n  {' -> '.join(chain)}")
    worst = 0
    for isr in ISRS:
        size, chain = depth(isr)
        worst = max(worst, size)
        print(f"{isr}: {size} B\n  {' -> '.join(chain)}")
    # All three run at the reset priority 0, so none preempts another.
    print(f"\nWorst case: {thread} + {EXCEPTION_FRAME} (exception frame) + {worst} = "
          f"{thread + EXCEPTION_FRAME + worst} B (fault handlers not included)")


if __name__ == "__main__":
    main()
