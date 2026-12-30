# Servo motion sequence (HW-7-08, without the reset part)

- Run (UTC): 20261229T154522Z
- Source revision: `ee1031d`, local ELF SHA-256 `53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678`
- Flash was not compared with the ELF in this run: no debugger is attached while the servo is powered
- Protocol and PWM verdict: **NOT RUN**
- Physical movement: judged by the operator, not by this script
- before: angle 135, limits 0..180
- after: angle 90, limits 45..135, dropped 0, UART errors 0
- no_reset: True

| Step | Command | Status (expected) | GET_ANGLE (expected) | Pulse us (expected) | PWM |
|---|---|---|---|---|---|
| 1 | SET_ANGLE 90 | 0 (0) | 90 (90) | None (1500 +/- None) | NOT RUN (fx2lafw version query failed (rc=-7); is the fx2lafw firmware loaded?) |
| 2 | SET_ANGLE 45 | 0 (0) | 45 (45) | None (1250 +/- None) | NOT RUN (fx2lafw version query failed (rc=-7); is the fx2lafw firmware loaded?) |
| 3 | SET_ANGLE 135 | 0 (0) | 135 (135) | None (1750 +/- None) | NOT RUN (fx2lafw version query failed (rc=-7); is the fx2lafw firmware loaded?) |
| 4 | SET_ANGLE 90 | 0 (0) | 90 (90) | None (1500 +/- None) | NOT RUN (fx2lafw version query failed (rc=-7); is the fx2lafw firmware loaded?) |
| 5 | SET_ANGLE 150 | 3 (3) | 90 (90) | None (1500 +/- None) | NOT RUN (fx2lafw version query failed (rc=-7); is the fx2lafw firmware loaded?) |
