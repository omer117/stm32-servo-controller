#!/usr/bin/env python3
"""Mutation test for the dispatcher and the serializer: plant one bug at a time
in a COPY of the sources and check that a test fails. The working tree is only read.

Exit status 1 if a mutation does not behave as listed. A mutation whose target
text no longer exists stops the run: update the table below.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
D, P = "firmware/drivers/dispatcher.c", "firmware/drivers/protocol.c"
SUITES = {
    "protocol": ["tests/unit/test_protocol.c", P, "firmware/drivers/crc16.c"],
    "dispatcher": ["tests/unit/test_dispatcher.c", D],
    "integration": ["tests/integration/test_protocol_path.c", D, P, "firmware/drivers/crc16.c",
                    "firmware/drivers/parser.c", "firmware/drivers/ring_buffer.c"],
}

RANGE = ("if (angle > DISPATCHER_ANGLE_LIMIT || angle < context->min_angle ||\n"
         "        angle > context->max_angle) {")
CALL = "    context->deps.set_angle(angle);\n"
COMMIT = "    context->min_angle = min;\n    context->max_angle = max;\n"

M = [
    ("remove SET_ANGLE range validation", D, RANGE, "if (0) {"),
    ("servo invoked before validation", D,
     [CALL, "    (void)response;\n    if (angle >"],
     ["", "    (void)response;\n    context->deps.set_angle(angle);\n    if (angle >"]),
    ("state updated despite rejection", D, "        return STATUS_OUT_OF_RANGE;\n    }\n\n" + CALL,
     "        context->current_angle = angle;\n        return STATUS_OUT_OF_RANGE;\n    }\n\n" + CALL),
    ("no current-angle check in SET_LIMITS", D,
     "if (context->current_angle < min || context->current_angle > max) {", "if (0) {"),
    ("equal limits rejected", D, "if (min > max ||", "if (min >= max ||"),
    ("diagnostic byte order swapped", D, "(uint8_t)(value >> shift)", "(uint8_t)(value >> (24U - shift))"),
    ("response bit omitted", D, "(uint8_t)(request->command_id | PROTOCOL_RESPONSE_BIT)",
     "request->command_id"),
    ("CRC bytes reversed", P,
     "buffer[n++] = (uint8_t)(crc & 0xFFU);\n    buffer[n++] = (uint8_t)(crc >> 8U);",
     "buffer[n++] = (uint8_t)(crc >> 8U);\n    buffer[n++] = (uint8_t)(crc & 0xFFU);"),
    ("output capacity check removed", P, "if (capacity < size) {", "if (0) {"),
    ("incoming response gets a reply", D,
     "if ((request->command_id & PROTOCOL_RESPONSE_BIT) != 0U) {", "if (0) {"),
    ("central length check removed", D, "request->length != command->request_length", "0"),
    ("SET_LIMITS upper bound removed", D, "|| max > DISPATCHER_ANGLE_LIMIT", ""),
    ("min committed before validation", D, "    (void)response;\n    /* Validate everything",
     "    (void)response;\n    context->min_angle = min;\n    /* Validate everything"),
    ("SET_LIMITS moves the servo", D, COMMIT, COMMIT + "    context->deps.set_angle(min);\n"),
    ("missing servo dependency accepted", D, "deps->set_angle == NULL ||", ""),
    ("serializer length limit removed", P, "|| packet->length > PROTOCOL_MAX_PAYLOAD", ""),
    ("CRC skips the length byte", P, "    crc = crc16_update(crc, packet->length);\n", ""),
    # Equivalent mutant: the invariant keeps max_angle <= 180, so no sequence of
    # requests can tell this check is gone. It stays as a second line of defence.
    ("redundant 180 check in SET_ANGLE removed", D, "angle > DISPATCHER_ANGLE_LIMIT || ", ""),
]
EQUIVALENT = {"redundant 180 check in SET_ANGLE removed"}


def copy_tree(dest):
    for sub in ("firmware", "tests", "third_party"):
        shutil.copytree(ROOT / sub, dest / sub, ignore=shutil.ignore_patterns("__pycache__"))


def failures(cc, d):
    """Build and run every suite in d. Returns 'suite.test' for what failed."""
    failed = []
    for name, sources in SUITES.items():
        exe = d / f"{name}.exe"
        subprocess.run([cc, "-std=c11", "-g", "-DUNITY_EXCLUDE_SETJMP_H", "-Ithird_party/unity/src",
                        "-Ifirmware/include", *sources, "third_party/unity/src/unity.c",
                        "-o", str(exe)], cwd=d, check=True)
        try:
            out = subprocess.run([str(exe)], cwd=d, capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            failed.append(f"{name}.hang")
            continue
        found = [f"{name}.{t}" for t in re.findall(r":test_(\w+):FAIL", out.stdout)]
        if not found and out.returncode != 0:
            found = [f"{name}.crash"]
        failed += found
    return failed


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default="gcc")
    ap.add_argument("--verbose", action="store_true", help="list every failing test")
    args = ap.parse_args()
    unexpected = 0

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "baseline"
        copy_tree(base)
        if failures(args.cc, base):
            sys.exit("the unmodified sources fail their tests: mutation results would mean nothing")

        for i, (title, f, old, new) in enumerate(M, 1):
            d = Path(tmp) / f"m{i}"
            copy_tree(d)
            s = (d / f).read_text(encoding="utf-8")
            for o, n in zip([old] if isinstance(old, str) else old,
                            [new] if isinstance(new, str) else new):
                if s.count(o) != 1:
                    sys.exit(f"{title}: target text not found exactly once: {o!r}")
                s = s.replace(o, n)
            (d / f).write_text(s, encoding="utf-8")
            failed = failures(args.cc, d)
            unexpected += bool(failed) == (title in EQUIVALENT)
            word = "DETECTED" if failed else "SURVIVED"
            note = " (equivalent mutant, expected)" if title in EQUIVALENT and not failed else ""
            shown = failed if args.verbose else failed[:3]
            print(f"M{i} {title}: {word} ({len(failed)}){note} " + ", ".join(shown))

    killable = len(M) - len(EQUIVALENT)
    print(f"{killable} non-equivalent mutations; unexpected results: {unexpected}")
    return 1 if unexpected else 0


if __name__ == "__main__":
    sys.exit(main())
