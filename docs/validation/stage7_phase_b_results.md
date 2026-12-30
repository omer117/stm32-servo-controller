# Stage 7, Phase B: PWM output and servo motion

## Part 1: PWM output on PA6 (logic analyzer, no servo)

Date: 2026-12-29. Board: NUCLEO-F446RE. FX2 / fx2lafw logic analyzer on PA6 (D0, CN10 pin 13) and GND (CN10 pin 9). Servo and external supply disconnected. Firmware source unchanged since `316666a`; flash compared against the ELF before the runs.

## Results

| Test | Verdict | Measured | Evidence |
|---|---|---|---|
| TC-006..008, 010: angles 135, 0, 180, 63 | PASS | 1752.0, 1001.7, 2003.5, 1353.0 us; 49.90..49.94 Hz | `evidence/servo/TC-006-009-servo-angle/20261229T151719Z/` |
| TC-009: angle 200 clamped to 2000 us | PASS (second run) | 2003.3 us | `.../20261229T151801Z/` |
| TC-PROTO-015: SET_LIMITS does not move the output | PASS | 1502.9 then 1502.7 us | `evidence/protocol/stage7/20261229T151824Z/` |
| TC-PROTO-017: SET_ANGLE 45, 90, 135, rejected 200 | PASS | 1252.4, 1502.6, 1752.8 us; 1753.0 us after the rejection | same report |
| HW-7-10: limit enforcement and rejected requests | PASS | 1334.9 and 1669.1 us at limits 60 and 120; 1668.5 us after all rejections | same report |
| TC-PROTO-042: first pulse after reset | **NOT RUN** | see below | `capture_07.sr` in the same directory |

Pulse widths read about 0.2 % long and the frequency about 0.2 % low, consistent with the uncalibrated 16 MHz HSI.

## Start-up pulse: not measurable with this wiring

During reset PA6 is a floating input and the analyzer reads it high. The first firmware pulse begins while the line already reads high, so the two merge into one high stretch (412 ms in `20261229T151606Z/capture_07.sr`) and the start of the first pulse cannot be seen. The low time that follows is 18.272 ms, which fits a 1.75 ms first pulse in a 20 ms period; this is an inference, not a measurement.

A pull-down resistor (about 10 kOhm) from PA6 to GND would hold the line low during reset. The same floating line reaches the servo signal input in the finished system.

## Other observations

- Two captures lost USB transfers from the analyzer (`short acquisition`, TC-PROTO-017 and TC-009). Both cases passed when run again; the failed runs are kept (`20261229T151606Z`, `20261229T151719Z`).
- Part 1 checked only the PWM signal, not servo movement.

## Part 2: servo motion

SG90 on an external 5 V supply with common ground, mechanically unloaded, analyzer still on PA6. Commands went over the serial port only (`tests/hardware/run_servo_motion.py`). No debugger was attached and the MCU was not reset or flashed while the servo was powered; the limits set at the start were still in force at the end of each run, which confirms no reset.

Sequence: SET_ANGLE 90, 45, 135, 90, then 150 with limits 45..135 (must be rejected without movement).

| Check | Verdict | Result | Evidence |
|---|---|---|---|
| Status and GET_ANGLE at each step | PASS (both runs) | 0, 0, 0, 0, then 3 (OUT_OF_RANGE) with the angle still 90 | `evidence/servo/HW-7-08-servo-motion/20261229T154522Z/` and `20261229T154644Z/` |
| PWM at each step | PASS (second run) | 1504.7, 1252.7, 1753.8, 1503.0 us; 1502.6 us after the rejection | `20261229T154644Z/` |
| Physical movement | PASS (operator observation) | The operator watched the first run and reported it visually successful | reported by the operator on 2026-12-29 |
| HW-7-08, behaviour at reset | **NOT RUN** | Excluded: no intentional reset while the servo is powered | |

HW-7-08 is therefore PARTIAL. The first run has no PWM data: the analyzer had lost its RAM firmware when it was replugged. `python -m tools.hwtest.load_fx2lafw` reloads it, and the sequence was then repeated.

The movement result is one overall visual report, not a measurement. The physical angle was not measured, and the servo carried no load.
