"""Draw docs/runs.png from the logger export.

    python docs/plot_runs.py

The car crosses the timing beacon at the start and end of each run, so the
importer's even-numbered laps are the 14 timed runs and the odd ones are the
time spent waiting in between.
"""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from import_darab import parse_darab_file

INK, SOFT, GRID, OTHER, BEST = "#14213D", "#51607A", "#E3E8F1", "#A9B6CE", "#0033A0"

_, rows = parse_darab_file(str(ROOT / "10_12_25_SCCA.txt"))
laps = {}
for row in rows:
    if row["lap_number"] % 2 == 0:
        laps.setdefault(row["lap_number"], []).append(row)
runs = [laps[n] for n in sorted(laps)]
times = [max(r["laptime_s"] for r in run) for run in runs]
best = times.index(min(times))

plt.rcParams.update({"font.size": 12, "text.color": INK, "axes.labelcolor": SOFT,
                     "xtick.color": SOFT, "ytick.color": SOFT, "axes.edgecolor": GRID})
fig, (speed, bars) = plt.subplots(2, 1, figsize=(11, 7.6), height_ratios=[1.5, 1])

for i, run in enumerate(runs):
    style = dict(color=BEST, lw=2.6, zorder=3) if i == best else dict(color=OTHER, lw=1.1, zorder=2)
    speed.plot([r["lapdist_m"] for r in run], [r["gps_speed_kmh"] for r in run], **style)
speed.set_title(f"Speed along the course (km/h). Run {best + 1}, the fastest, is in blue.", loc="left", weight="bold")
speed.set_xlabel("Distance into the run (m)")
speed.set_xlim(0, 627)
speed.set_ylim(0, 100)
speed.grid(axis="y", color=GRID)

numbers = range(1, len(runs) + 1)
drawn = bars.bar(numbers, times, width=0.62, color=[BEST if i == best else OTHER for i in range(len(runs))])
bars.bar_label(drawn, [f"{t:.1f}" for t in times], padding=3, color=INK, fontsize=11)
bars.set_title("Time for each run (seconds)", loc="left", weight="bold")
bars.set_xlabel("Run")
bars.set_xticks(numbers)
bars.set_yticks([])
bars.set_ylim(0, 60)

for ax in (speed, bars):
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
fig.tight_layout(h_pad=2)
fig.savefig(ROOT / "docs" / "runs.png", dpi=150, facecolor="white")
