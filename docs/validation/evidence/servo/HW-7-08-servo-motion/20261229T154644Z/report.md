# Servo motion sequence (HW-7-08, without the reset part)

- Run (UTC): 20261229T154644Z
- Source revision: `ee1031d`, local ELF SHA-256 `53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678`
- Flash was not compared with the ELF in this run: no debugger is attached while the servo is powered
- Protocol and PWM verdict: **PASS**
- Physical movement: judged by the operator, not by this script
- before: angle 90, limits 0..180
- after: angle 90, limits 45..135, dropped 0, UART errors 0
- no_reset: True

| Step | Command | Status (expected) | GET_ANGLE (expected) | Pulse us (expected) | PWM |
|---|---|---|---|---|---|
| 1 | SET_ANGLE 90 | 0 (0) | 90 (90) | 1504.7 (1500 +/- 23.1) | PASS |
| 2 | SET_ANGLE 45 | 0 (0) | 45 (45) | 1252.7 (1250 +/- 19.4) | PASS |
| 3 | SET_ANGLE 135 | 0 (0) | 135 (135) | 1753.8 (1750 +/- 26.9) | PASS |
| 4 | SET_ANGLE 90 | 0 (0) | 90 (90) | 1503.0 (1500 +/- 23.1) | PASS |
| 5 | SET_ANGLE 150 | 3 (3) | 90 (90) | 1502.6 (1500 +/- 23.1) | PASS |
