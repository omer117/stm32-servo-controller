# TC-004: TIM3 PWM Output Validation

| | |
|---|---|
| Test date | 2026-12-13 |
| Device under test | STM32 NUCLEO-F446RE (STM32F446RE) |
| Status | Completed. Results agree closely with the design values. No formal pass/fail tolerance was defined before the test. |

## 1. Objective

Verify on hardware that TIM3 channel 1, configured at register level, produces a 50 Hz PWM signal with a 1.5 ms high pulse on PA6.

## 2. Hardware setup and wiring

| NUCLEO-F446RE | Logic analyzer |
|---|---|
| PA6 (Arduino D12), TIM3_CH1, AF2 | CH0 / D0 |
| GND | GND (common ground, continuity checked with a multimeter) |

## 3. Firmware configuration

| Item | Value |
|---|---|
| Timer / channel | TIM3 / CH1 |
| Timer clock | 16 MHz nominal (reset-default HSI; no clock reconfiguration in firmware) |
| PSC / ARR / CCR1 | 15 / 19999 / 1500 |
| Mode | PWM mode 1, active high, ARR and CCR1 preload enabled, up-counting |
| Source revision | `feccbaf` **plus uncommitted working-tree changes** (including the untracked `timer.c` and `timer.h`) |
| `build/firmware.elf` SHA-256 | `6c723b71373fd8f69554bfa19d45cc77956f99be8c98849aa791c32eb811f562` |

The hash identifies the ELF present in the build directory when this report was written. It was not read back from the target.

## 4. Test equipment

- STM32 NUCLEO-F446RE with on-board ST-LINK
- 8-channel USB logic analyzer (PulseView driver: "Saleae Logic")
- PulseView with libsigrok `0.6.0-git-883c2ac`
- Multimeter (ground continuity)

## 5. Capture settings

| Setting | Value |
|---|---|
| Sample rate | 1 MHz (1 µs per sample) |
| Samples | 100,000 |
| Duration | 100 ms |
| Channel under test | D0 (D1–D7 are not part of this test) |

## 6. Theoretical calculations

```
f_counter = f_timer / (PSC + 1) = 16 MHz / 16   = 1 MHz   (1 µs per tick)
T         = (ARR + 1) / f_counter = 20000 µs    = 20 ms
f_PWM     = 1 / T                               = 50 Hz
t_high    = CCR1 / f_counter                    = 1500 µs
t_low     = T - t_high                          = 18500 µs
D         = CCR1 / (ARR + 1) = 1500 / 20000     = 7.5 %
```

## 7. Test procedure

1. Build and flash the firmware.
2. Connect PA6 to D0 and join the grounds.
3. Capture 100,000 samples at 1 MHz in PulseView.
4. Save the capture as `.sr`.
5. Screenshot the full waveform, then place cursors to measure low time, period and pulse width.
6. Extract every D0 edge index from the raw `.sr` sample data and average over the four complete periods.

The evidence was produced from the capture already loaded in PulseView; no new acquisition was made and the target was not reflashed for the documentation step.

## 8. Results

### 8.1 Expected versus actual (from raw sample data)

| Parameter | Expected | Actual (mean, 4 periods) | Absolute error | Relative error |
|---|---:|---:|---:|---:|
| Frequency | 50 Hz | 49.939 Hz | -0.061 Hz | 0.122 % |
| Period | 20.000 ms | 20.0245 ms | +24.5 µs | 0.123 % |
| High pulse width | 1.5000 ms | 1.5015 ms | +1.5 µs | 0.100 % |
| Low time | 18.500 ms | 18.523 ms | +23 µs | 0.124 % |
| Duty cycle | 7.5 % | 7.498 % | -0.002 percentage points | 0.023 % |

```
D = t_high / T = 1501.5 µs / 20024.5 µs = 7.498 %
```

Edge sample indices (µs from capture start):

| Rising | 2230 | 22259 | 42284 | 62306 | 82328 |
|---|---:|---:|---:|---:|---:|
| **Falling** | 3732 | 23760 | 43785 | 63808 | 83829 |

Spread: period 20022–20029 µs; high time 1501–1502 µs (five pulses); low time 18520–18527 µs.

### 8.2 Cursor readings shown in the screenshots

| Measurement | Cursor span (µs) | Reading | Raw data for the same edges |
|---|---|---:|---:|
| Low time | 23760 → 42284 | 18.508 ms | 18.524 ms |
| Period / frequency | 22259 → 42284 | 20.024 ms / 49.940 Hz | 20.025 ms |
| High pulse width | 22259 → 23760 | 1.501419 ms | 1.501 ms |

Cursors are placed by hand, so their readings are limited by screen-pixel resolution (about 21 µs per pixel in the period and low-time views, about 2 µs in the pulse view). The extra decimals shown by PulseView are not real precision.

An earlier cursor reading of the same capture gave 49.943 Hz, 20.023 ms, 1.501079 ms high, 18.520 ms low and about 7.497 % duty.

## 9. Measurement limitations

- Each edge is quantized to 1 µs.
- The HSI RC oscillator and the analyzer timebase are both uncalibrated. The roughly 0.1 % offset is compatible with HSI factory tolerance, but this test cannot separate the two clock errors.
- One capture, four complete periods, one CCR1 value. Temperature and supply variation were not covered.
- A logic analyzer does not measure voltage levels, rise/fall times or analog signal integrity.
- Servo motion under this signal was not part of this test.
- Screenshots are screen captures, cropped to the PulseView window and converted from JPEG to PNG. No values or waveforms were edited.

## 10. Troubleshooting history

### Issue 1: Intermittent logic analyzer USB communication

- **Symptom:** PulseView reported `Capture failed: generic/unspecified error`.
- **Checks:** standalone analyzer capture verified; capture with both USB devices connected verified; ground continuity checked with a multimeter.
- **Outcome:** capture with common ground eventually succeeded after restarting PulseView and reconnecting the devices.
- **Root cause:** not conclusively established.

### Issue 2: Missing PWM output

- **Symptom:** D0 stayed constantly LOW.
- **Findings:** GDB showed execution inside the delay function of the previous LED-blink firmware and reported that the source file was newer than the executable. TIM3 `CR1`, `PSC`, `ARR` and `CCR1` all read zero.
- **Fix:** clean rebuild and reflash.
- **Verification:** later hardware measurements confirmed the expected PWM behavior.

## 11. Conclusion

TIM3_CH1 on PA6 produces the designed PWM signal: 49.939 Hz, 1.5015 ms high time and 7.498 % duty cycle. All timing values are within about 0.12 % of theory. This agrees closely with the design; no formal acceptance limit had been defined.

## 12. Evidence

- [Full waveform, five pulses over 100 ms](01_pwm_capture.png)
- [Low time cursors](02_low_time.png)
- [Period and frequency cursors](03_period_frequency.png)
- [Pulse width cursors](04_pulse_width.png)
- [Raw capture (sigrok `.sr`)](TC-004_pwm_capture.sr)
- [PulseView view settings (`.pvs`)](TC-004_pwm_capture.pvs)
