#!/usr/bin/env python3
"""Mutation testing of the Stage 7 integration code on isolated copies.

Each mutation is applied to a temporary copy; test_app, test_uart and
test_ring_buffer must notice it. Exit code 1 if a mutation survives or the
unmutated copy fails.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP, UART, RB = "firmware/src/app.c", "firmware/drivers/uart.c", "firmware/drivers/ring_buffer.c"
COMMON = ["firmware/drivers/ring_buffer.c", "firmware/drivers/systick.c", UART]
SUITES = {
    "app": ["tests/integration/test_app.c", APP, *COMMON, "firmware/drivers/crc16.c",
            "firmware/drivers/parser.c", "firmware/drivers/protocol.c",
            "firmware/drivers/dispatcher.c"],
    "uart": ["tests/unit/test_uart.c", *COMMON],
    "ring_buffer": ["tests/unit/test_ring_buffer.c", RB],
}

# (name, file, exact text, replacement)
MUTATIONS = [
    ("no loss check in the loop", APP,
     "        (void)discard_if_lost(context);\n", ""),
    ("no check before dispatch", APP,
     "&context->request) &&\n            !discard_if_lost(context)) {", "&context->request)) {"),
    ("pending bytes not discarded", APP,
     "        ring_buffer_discard_all(&context->rx);\n", ""),
    ("parser not reset on loss", APP,
     "        parser_reset(&context->parser);\n", ""),
    ("UART errors ignored", APP,
     " || errors != context->seen_uart_errors", ""),
    ("overflow ignored", APP,
     "dropped != context->seen_dropped || ", ""),
    ("interrupts unmasked unconditionally", APP,
     "    context->deps.irq_restore(state);\n\n    if (lost)",
     "    context->deps.irq_restore(0U * state);\n\n    if (lost)"),
    ("parser fed with processing time", APP,
     "byte, received_ms, &context->request", "byte, context->deps.millis(), &context->request"),
    ("timeout applied with bytes pending", APP, "    if (idle) {", "    (void)idle;\n    {"),
    ("empty observed before the snapshot", APP,
     "    const uint32_t state = context->deps.irq_save();\n    const bool idle = ring_buffer_is_empty(&context->rx);\n",
     "    const bool idle = ring_buffer_is_empty(&context->rx);\n    const uint32_t state = context->deps.irq_save();\n"),
    ("no idle timeout", APP, "    check_idle_timeout(context);\n}", "    (void)check_idle_timeout;\n}"),
    ("seen errors assumed zero", APP,
     "context->seen_uart_errors = deps->uart_errors();", "context->seen_uart_errors = 0U;"),
    ("error byte queued", UART,
     "            uart_last_errors = errors;\n\n            return;",
     "            uart_last_errors = errors;\n"),
    ("error not counted", UART, "            uart_error_count++;\n", ""),
    ("byte not queued", UART, "(void)ring_buffer_push(rx, data, systick_millis());", "(void)rx;"),
    ("timestamp not captured", UART, "data, systick_millis()", "data, 0U"),
    ("timestamp not stored", RB, "    rb->timestamp_ms[head] = timestamp_ms;\n", ""),
    ("discard does nothing", RB,
     "atomic_store_explicit(&rb->tail, head, memory_order_release);", "(void)head;"),
]


def run(cc, tree, tmp):
    """Return the name of the first failing suite, or None if all pass."""
    for name, files in SUITES.items():
        exe = str(Path(tmp) / f"{name}.exe")
        subprocess.run([cc, "-std=c11", "-g", "-O0", "-DUNITY_EXCLUDE_SETJMP_H",
                        "-Ithird_party/unity/src", "-Ifirmware/include", *files,
                        "third_party/unity/src/unity.c", "-o", exe], cwd=tree, check=True)
        try:
            if subprocess.run([exe], capture_output=True, timeout=30).returncode != 0:
                return name
        except subprocess.TimeoutExpired:
            return name
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default="gcc")
    args = ap.parse_args()
    survivors = []

    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "tree"
        for part in ("firmware", "tests", "third_party"):
            shutil.copytree(ROOT / part, tree / part)
        if run(args.cc, tree, tmp) is not None:
            print("the unmutated copy fails")
            return 1

        for name, file, old, new in MUTATIONS:
            path = tree / file
            original = path.read_text(encoding="utf-8")
            if original.count(old) != 1:
                print(f"stale mutation (text not found once): {name}")
                return 1
            path.write_text(original.replace(old, new), encoding="utf-8")
            caught = run(args.cc, tree, tmp)
            path.write_text(original, encoding="utf-8")
            print(f"{'detected' if caught else 'SURVIVED':8}  {name}" +
                  (f"  ({caught})" if caught else ""))
            if caught is None:
                survivors.append(name)

    print(f"{len(MUTATIONS) - len(survivors)} of {len(MUTATIONS)} mutations detected")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
