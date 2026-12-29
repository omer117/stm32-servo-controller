"""Plot one PWM pulse per step from the captures of a run_servo_motion.py run (needs matplotlib).

Usage (from the project root):
    python tools/plot_servo_run.py docs/validation/evidence/servo/HW-7-08-servo-motion/<run> docs/images/servo_sequence.png
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                      # noqa: E402
import numpy as np                                                   # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.hwtest.sr_format import read_sr                           # noqa: E402

run, output = Path(sys.argv[1]), Path(sys.argv[2])
steps = json.loads((run / "results.json").read_text(encoding="utf-8"))["steps"]
fig, axes = plt.subplots(len(steps), 1, sharex=True, figsize=(9, 6))
for ax, step in zip(axes, steps):
    angle = step["command"].split()[-1]
    capture = read_sr(run / f"step{step['step']}_angle{angle}.sr")
    level = np.asarray(capture.channel(0)).astype(int)
    rise = np.flatnonzero(np.diff(level) == 1)[0] + 1
    begin, end = int(rise - 0.25e-3 * capture.samplerate), int(rise + 2.25e-3 * capture.samplerate)
    begin = max(begin, 0)
    ax.plot((np.arange(begin, end) - rise) / capture.samplerate * 1e3, level[begin:end], color="#1f5fa8", lw=1.8)
    outcome = "accepted" if step["status"] == 0 else f"rejected, stays at {step['get_angle']}°"
    ax.set_title(f"{step['step']}. {step['command']}: {outcome}, mean pulse {step['pulse_us']} us",
                 loc="left", fontsize=10)
    ax.set_yticks([0, 1], ["low", "high"])
    ax.set_ylim(-0.2, 1.2)
    ax.grid(axis="x", alpha=0.3)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
axes[-1].set_xlabel("time from the rising edge [ms]")
fig.suptitle(f"PA6 during the servo run {run.name}, logic analyzer at 4 MS/s", fontsize=11)
fig.tight_layout()
fig.savefig(output, dpi=110)
