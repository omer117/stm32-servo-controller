#!/usr/bin/env python3
"""Unity tests and the parser fuzz run under ASan + UBSan (Linux or WSL).

MSYS2 gcc on Windows has no libasan/libubsan, so this does not run there.
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TESTS = {
    "ring_buffer": ["firmware/drivers/ring_buffer.c"],
    "crc16": ["firmware/drivers/crc16.c"],
    "parser": ["firmware/drivers/parser.c", "firmware/drivers/crc16.c"],
    "protocol": ["firmware/drivers/protocol.c", "firmware/drivers/crc16.c"],
    "dispatcher": ["firmware/drivers/dispatcher.c"],
    "systick": ["firmware/drivers/systick.c"],
    "uart": ["firmware/drivers/uart.c", "firmware/drivers/ring_buffer.c",
             "firmware/drivers/systick.c"],
    "servo": ["firmware/drivers/servo.c", "firmware/drivers/timer.c"],
}
# Software integration test, kept in tests/integration.
INTEGRATION = {
    "protocol_path": ["firmware/drivers/ring_buffer.c", "firmware/drivers/crc16.c",
                      "firmware/drivers/parser.c", "firmware/drivers/protocol.c",
                      "firmware/drivers/dispatcher.c"],
}
INTEGRATION["app"] = ["firmware/src/app.c", "firmware/drivers/uart.c",
                      "firmware/drivers/systick.c", *INTEGRATION["protocol_path"]]
FLAGS = ["-std=c11", "-Wall", "-Wextra", "-g", "-O1",
         "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
         "-Ifirmware/include"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default="gcc")
    ap.add_argument("--seed", default="0x1021", help="fuzz seed")
    ap.add_argument("--frames", default="1000000", help="fuzz frame count")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        suites = [(n, f"tests/unit/test_{n}.c", src) for n, src in TESTS.items()]
        suites += [(n, f"tests/integration/test_{n}.c", src) for n, src in INTEGRATION.items()]
        for name, test, sources in suites:
            exe = str(Path(tmp) / name)
            subprocess.run([args.cc, *FLAGS, "-DUNITY_EXCLUDE_SETJMP_H", "-Ithird_party/unity/src",
                            test, "third_party/unity/src/unity.c",
                            *sources, "-o", exe], cwd=ROOT, check=True)
            out = subprocess.run([exe], capture_output=True, text=True)
            summary = [x for x in out.stdout.splitlines() if " Tests " in x]
            print(f"{name}: {summary[0] if summary else 'no summary'}")
            if out.returncode != 0:
                print(out.stdout + out.stderr)
                return 1

        exe = str(Path(tmp) / "fuzz")
        subprocess.run([args.cc, *FLAGS, "tests/unit/robustness/fuzz_parser.c",
                        *TESTS["parser"], "-o", exe], cwd=ROOT, check=True)
        sys.stdout.flush()
        return subprocess.run([exe, args.seed, args.frames]).returncode


if __name__ == "__main__":
    sys.exit(main())
