#!/usr/bin/env python3
"""Mutation test: plant one bug at a time in a COPY of the sources and check
that test_parser.c fails. The working tree is only read.

Exit status 1 if a mutation survives. A mutation whose target text no longer
exists stops the run: update the table below to match the new source.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
P, C = "firmware/drivers/parser.c", "firmware/drivers/crc16.c"
M = [
 ("M1 length > 32 -> >= 32", P, "byte > PROTOCOL_MAX_PAYLOAD", "byte >= PROTOCOL_MAX_PAYLOAD"),
 ("M2 overlapping header broken", P, "} else if (byte != PROTOCOL_HEADER_0) {", "} else {"),
 ("M3 received CRC byte order swapped", P,
  ["parser->received_crc = byte;", "parser->received_crc |= (uint16_t)((uint16_t)byte << 8U);"],
  ["parser->received_crc = (uint16_t)((uint16_t)byte << 8U);", "parser->received_crc |= byte;"]),
 ("M4 CRC validation skipped", P, "if (parser->received_crc != parser->calculated_crc) {", "if (0) {"),
 ("M5 publish before final byte", P, "parser->state = PARSER_READ_CRC_HIGH;",
  "parser->state = PARSER_READ_CRC_HIGH; if (byte == (parser->calculated_crc & 0xFFU)) { publish(parser, packet); return true; }"),
 ("M6a timeout boundary < -> <=", P, "< parser->timeout_ms", "<= parser->timeout_ms"),
 ("M6b timeout boundary off by one early", P, "< parser->timeout_ms", "< parser->timeout_ms - 1U"),
 ("M7 restart on AA 55 inside payload", P, "parser->payload_index++;",
  "if (parser->payload_index > 0U && parser->packet.payload[parser->payload_index - 1U] == 0xAAU && byte == 0x55U) { parser->calculated_crc = CRC16_CCITT_INIT; parser->state = PARSER_READ_LENGTH; break; } parser->payload_index++;"),
 ("M8 timeout not rollover safe", P, "(uint32_t)(now_ms - parser->last_byte_ms) < parser->timeout_ms", "now_ms < parser->last_byte_ms + parser->timeout_ms"),
 ("M9 last byte time not updated", P, "parser->last_byte_ms = now_ms;", "if (parser->state == PARSER_WAIT_AA) { parser->last_byte_ms = now_ms; }"),
 ("M10 no timeout check on late byte", P, "(void)parser_check_timeout(parser, now_ms);", ""),
 ("M11 rejected 0xAA not reused", P, "(byte == PROTOCOL_HEADER_0) ? PARSER_WAIT_55 : PARSER_WAIT_AA", "PARSER_WAIT_AA"),
 ("M12 stale payload published", P, "(i < parser->packet.length) ? parser->packet.payload[i] : 0U", "parser->packet.payload[i]"),
 ("M13 CRC not re-initialised per frame", P, "            parser->calculated_crc = CRC16_CCITT_INIT;\n            parser->state = PARSER_READ_LENGTH;", "            parser->state = PARSER_READ_LENGTH;"),
 ("M14 length byte left out of CRC", P, "        parser->calculated_crc = crc16_update(parser->calculated_crc, byte);\n        parser->state = PARSER_READ_CMD;", "        parser->state = PARSER_READ_CMD;"),
]

def copy_tree(dest):
    for sub in ("firmware", "tests/unit", "third_party"):
        shutil.copytree(ROOT / sub, dest / sub, ignore=shutil.ignore_patterns("__pycache__"))


def failures(cc, d):
    """Build and run test_parser in d. Returns the names of what failed."""
    exe = d / "test_parser.exe"
    subprocess.run([cc, "-std=c11", "-g", "-DUNITY_EXCLUDE_SETJMP_H", "-Ithird_party/unity/src",
                    "-Ifirmware/include", "tests/unit/test_parser.c", "third_party/unity/src/unity.c",
                    C, P, "-o", str(exe)], cwd=d, check=True)
    try:
        out = subprocess.run([str(exe)], cwd=d, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return ["hang"]
    failed = re.findall(r":test_(\w+):FAIL", out.stdout)
    if not failed and out.returncode != 0:
        return ["crash"]
    return failed


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default="gcc")
    args = ap.parse_args()
    survivors = 0

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "baseline"
        copy_tree(base)
        if failures(args.cc, base):
            sys.exit("the unmodified sources fail their tests: mutation results would mean nothing")

        for title, f, old, new in M:
            d = Path(tmp) / title.split()[0]
            copy_tree(d)
            s = (d / f).read_text(encoding="utf-8")
            for o, n in zip([old] if isinstance(old, str) else old,
                            [new] if isinstance(new, str) else new):
                if s.count(o) != 1:
                    sys.exit(f"{title}: target text not found exactly once: {o!r}")
                s = s.replace(o, n)
            (d / f).write_text(s, encoding="utf-8")
            failed = failures(args.cc, d)
            survivors += not failed
            print(f"{title}: {'DETECTED' if failed else 'SURVIVED'} ({len(failed)}) " + ", ".join(failed[:4]))

    print(f"{len(M) - survivors} of {len(M)} mutations detected")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
