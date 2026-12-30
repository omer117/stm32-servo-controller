# Stage 7, Phase A: NUCLEO-only hardware validation

Date: 2026-12-29. Board: NUCLEO-F446RE on its ST-LINK USB cable (virtual COM port). No servo, no external supply, no logic analyzer.

Firmware: built from commit `316666a`, ELF SHA-256 `53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678`, flash compared against the ELF with `compare-sections`. No firmware source was changed in this phase. The working tree also holds the uncommitted host-side fixes listed below, so reports say "dirty".

The robustness checks of phase C were run here; see the [final validation report](final_validation_report.md).

## Results

| Set | Verdict | Evidence |
|---|---|---|
| TC-011..019, USART2 configuration | PASS | `evidence/uart/TC-011-019-usart2-config/20261229T150257Z/` |
| TC-020..023, interrupt reception and overrun | PASS | `evidence/uart/TC-020-024-usart2-irq/20261229T150434Z/` |
| TC-024, framing error by BREAK | INCONCLUSIVE | same report |
| TC-PROTO-016, 018, 019, 023, 026 | PASS | `evidence/protocol/stage7/20261229T150936Z/` |
| HW-7-01..06, HW-7-09 | PASS | same report |
| HW-7-07, button and LED | PASS (operator observation) | Operator pressed B1 and saw LD2 light; GPIOA_ODR then read `0x00000020` (PA5 high). The automated report lists this case as NOT RUN. |

Measured: SysTick 998.5 ticks per second; 1000 consecutive requests with no failure, worst response 6.0 ms as seen by the PC (limit 200 ms); deepest stack use seen 340 bytes (static estimate 356).

## Not covered by this phase

PWM frequency and pulse width, start-up pulse, and servo movement (TC-PROTO-015, 017, 042, HW-7-08) need the analyzer or the servo: **NOT RUN**. The angles checked here are the controller's logical state (GET_ANGLE), not a measured output or a physical position.

## Defects found and fixed (all in the PC-side tools)

| Symptom | Root cause | Fix |
|---|---|---|
| TC-020, 022, 023 FAIL: firmware received nothing (run `145720Z`) | A GDB detach left the CPU halted under OpenOCD 0.12.0, so bytes were sent to a stopped processor | `tools/hwtest/gdb.py` sends `monitor resume` before detach |
| PING replies arrived with bytes missing | `SerialTransport` assigned `serial.timeout` while the reply was in flight; pyserial then reconfigures the port and the ST-LINK virtual COM port loses data (3/50 complete replies with the assignment, 50/50 without) | `tools/hostproto/transport.py` polls `in_waiting` and leaves the port settings alone |
| TC-024 reported FAIL | The ST-LINK turns a serial BREAK into an NRST pulse (RCC_CSR.PINRSTF set, millisecond counter restarts), so no framing error reaches USART2 | The runner reports INCONCLUSIVE when the counters go backwards |
| Protocol reports said `image_check: not run` although the check had run | Default label never overwritten | `tests/hardware/board_bench.py` records the result |

Each fix has a unit test that failed before it. Framing-error (and parity, noise) handling remains verified on the host only.
