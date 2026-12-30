# Servo demonstration

- Run (UTC): 20261229T162832Z
- Source revision: `224e802` (dirty working tree)
- Verdict (protocol and PWM): **PASS**
- Stopped: no
- Final state: limits 0 - 180 deg restored, angle 90 deg
- Physical movement: not judged by this script; needs the operator's observation
- Flash was not compared with the ELF: no debugger is attached while the servo is powered

| Step | Action | Result | Expected pulse [us] | Measured pulse [us] | Frequency [Hz] |
|---|---|---|---|---|---|
| 1 | PING | PASS | - | - | - |
| 2 | SET ANGLE: 90 deg (neutral) | PASS | 1500 | 1502.8 | 49.9 |
| 3 | SET ANGLE: 45 deg (first movement) | PASS | 1250 | 1253.2 | 49.87 |
| 4 | SET ANGLE: 135 deg (opposite movement) | PASS | 1750 | 1754.2 | 49.87 |
| 5 | SET ANGLE: 90 deg (return to neutral) | PASS | 1500 | 1502.3 | 49.92 |
| 6 | SET LIMITS: 60 - 120 deg | PASS | - | - | - |
| 7 | INVALID ANGLE REQUEST: 150 deg | PASS | 1500 | 1504.0 | 49.87 |
| 8 | SET ANGLE: 120 deg (within the new limits) | PASS | 1666 | 1670.8 | 49.86 |
| 9 | GET STATUS | PASS | - | - | - |
| 10 | RESTORE: angle 90 deg, limits 0 - 180 deg | PASS | 1500 | 1504.0 | 49.86 |

Every request and response with its time is in `results.json`, the terminal output in `demo.log`.
