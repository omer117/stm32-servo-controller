# Robustness tests for the protocol core

Extra host checks beyond `make test`. They are **not** part of `make test` or of the firmware
build, and they say nothing about behaviour on the board.

## Dependencies

| Script | Needs | Runs on |
|---|---|---|
| `crosscheck_crc16.py` | Python 3.10+ (standard library only), gcc that can build shared libraries | Windows (MSYS2 UCRT64), Linux |
| `diff_parser.py` | same | Windows (MSYS2 UCRT64), Linux |
| `mutate_parser.py` | Python 3.10+, gcc | Windows (MSYS2 UCRT64), Linux |
| `run_sanitizers.py` (uses `fuzz_parser.c`) | Python 3.10+, gcc with libasan and libubsan | Linux or WSL only |
| `diff_dispatcher.py` | same as `diff_parser.py` | Windows (MSYS2 UCRT64), Linux |
| `mutate_dispatcher.py` | Python 3.10+, gcc | Windows (MSYS2 UCRT64), Linux |

On Windows, the Python and gcc bitness must match (both 64-bit). `C:\\msys64\\ucrt64\\bin` must be
on `PATH`, or pass `--cc C:/msys64/ucrt64/bin/gcc.exe` (its directory is still needed on `PATH`
for the compiler's own DLLs). `TMP` must point to a writable directory, or gcc fails with
`Cannot create temporary file in C:\\WINDOWS\\`.

## Commands

Run from the repository root.

```sh
python tests/unit/robustness/crosscheck_crc16.py
python tests/unit/robustness/diff_parser.py
python tests/unit/robustness/mutate_parser.py
python tests/unit/robustness/diff_dispatcher.py
python tests/unit/robustness/mutate_dispatcher.py
```

```sh
# in WSL / Linux
python3 tests/unit/robustness/run_sanitizers.py
```

Every script accepts `--cc <compiler>` and exits non-zero on failure.

## Seeds and sizes

| Script | Option | Default | Generator |
|---|---|---|---|
| `crosscheck_crc16.py` | `--seed` | `0x1021` | Python `random.Random` |
| `diff_parser.py` | `--seed`, `--frames` | `55`, `20000` | Python `random.Random` |
| `run_sanitizers.py` | `--seed`, `--frames` | `0x1021`, `1000000` | xorshift32 in `fuzz_parser.c` |
| `mutate_parser.py` | none | deterministic | - |
| `diff_dispatcher.py` | `--seed`, `--requests` | `16`, `200000` | Python `random.Random` |
| `mutate_dispatcher.py` | none | deterministic | - |

The same seed gives the same input on the same Python version. A different Python version may
generate a different stream from the same seed; `fuzz_parser.c` does not depend on a library
generator. To explore further, pass other seeds; record the seed of any failure.

## Expected output with the default seeds

| Script | Result |
|---|---|
| `crosscheck_crc16.py` | 77576 inputs agree; 14 specification frames match |
| `diff_parser.py` | 271057 bytes agree; 7722 packets accepted |
| `run_sanitizers.py` | 19 / 25 / 38 / 7 / 21 unit and 9 integration tests pass; 19703666 bytes fuzzed (parser only), 314404 packets, no report |
| `mutate_parser.py` | 15 of 15 mutations detected |
| `diff_dispatcher.py` | 200000 requests agree; 19433 servo calls |
| `mutate_dispatcher.py` | 17 non-equivalent mutations detected; M18 survives as expected |

The counts change when the parser, the tests or the generators change.

## Maintenance

- `mutate_parser.py` edits copies by exact text match. After changing `parser.c`, a mutation whose
  text is gone stops the run until its entry is updated.
- `diff_dispatcher.py` holds its own model of sections 4 and 5 of the specification. Change it
  from the specification, not from the C code.
- `diff_parser.py` holds its own model of the framing rules (timeout 20 ms, maximum length 32).
  Change it together with REQ-PROTO-096..099, and write the change from the specification, not
  from the C code.

## Stage 7 integration code

`mutate_app.py` injects 18 defects into `app.c`, the UART interrupt body and the ring buffer, on
temporary copies, and expects `test_app`, `test_uart` or `test_ring_buffer` to fail for each.
Needs Python 3.10+ and gcc; `python tests/unit/robustness/mutate_app.py`. Expected:
`18 of 18 mutations detected`. `run_sanitizers.py` also covers the systick, uart, servo and app
suites.
