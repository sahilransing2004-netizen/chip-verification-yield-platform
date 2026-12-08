"""Simulate wafer-sort test data. ALL DATA IS SYNTHETIC (no real fab data).

Each wafer is a grid of dies (radius R). Per die we simulate 3 parametric test
results plus a hard (functional) failure flag, then inject one known spatial
defect pattern per wafer so the analytics can be scored against ground truth.
"""
import numpy as np
import pandas as pd

R = 12  # wafer radius in dies
SPEC = {"idd_leak_uA_max": 25.0, "fmax_MHz_min": 470.0, "vmin_V_max": 0.70}
PATTERNS = ["none", "edge_ring", "cluster", "scratch", "center"]
PATTERN_COUNTS = {"none": 16, "edge_ring": 6, "cluster": 8, "scratch": 6, "center": 4}


def die_grid():
    xs, ys = np.meshgrid(np.arange(-R, R + 1), np.arange(-R, R + 1))
    xs, ys = xs.ravel(), ys.ravel()
    keep = xs**2 + ys**2 <= R**2
    return xs[keep], ys[keep]


def _bin(leak, fmax, vmin, hard):
    if hard:
        return "FUNC"
    if leak > SPEC["idd_leak_uA_max"]:
        return "LEAK"
    if fmax < SPEC["fmax_MHz_min"]:
        return "SPEED"
    if vmin > SPEC["vmin_V_max"]:
        return "VMIN"
    return "PASS"


def generate(seed=42, n_lots=4, wafers_per_lot=10):
    rng = np.random.default_rng(seed)
    xs, ys = die_grid()
    r = np.sqrt(xs**2 + ys**2) / R
    n = len(xs)

    schedule = [p for p, c in PATTERN_COUNTS.items() for _ in range(c)]
    assert len(schedule) == n_lots * wafers_per_lot, "pattern counts must match wafer count"
    rng.shuffle(schedule)

    rows, labels = [], []
    for w in range(n_lots * wafers_per_lot):
        lot = w // wafers_per_lot + 1
        pattern = schedule[w]
        leak = np.exp(rng.normal(np.log(12.0), 0.25, n))
        fmax = rng.normal(500.0, 15.0, n)
        vmin = rng.normal(0.62, 0.02, n)
        hard = rng.random(n) < 0.015           # random point defects

        if lot == 3:                           # parametric lot-level shift
            vmin += 0.025
            fmax -= 10.0

        if pattern == "edge_ring":
            m = r > 0.82
            leak[m] *= rng.uniform(2.5, 4.0, m.sum())
        elif pattern == "cluster":
            ang = rng.uniform(0, 2 * np.pi)
            rad = rng.uniform(0.35, 0.8) * R
            cx, cy = rad * np.cos(ang), rad * np.sin(ang)
            wgt = np.exp(-((xs - cx) ** 2 + (ys - cy) ** 2) / (2 * 2.0**2))
            fmax -= 60.0 * wgt
            vmin += 0.10 * wgt
        elif pattern == "scratch":
            th = rng.uniform(0, np.pi)
            off = rng.uniform(-0.4, 0.4) * R
            dist = np.abs(-np.sin(th) * xs + np.cos(th) * ys - off)
            hard |= (dist < 0.6) & (rng.random(n) < 0.9)
        elif pattern == "center":
            vmin[r < 0.3] += 0.12

        bins = [_bin(leak[i], fmax[i], vmin[i], hard[i]) for i in range(n)]
        rows.append(pd.DataFrame({
            "lot": lot, "wafer": w + 1, "x": xs, "y": ys, "r_norm": r,
            "idd_leak_uA": leak, "fmax_MHz": fmax, "vmin_V": vmin, "bin": bins,
        }))
        labels.append({"wafer": w + 1, "lot": lot, "true_pattern": pattern})

    df = pd.concat(rows, ignore_index=True)
    df["passed"] = df["bin"] == "PASS"
    return df, pd.DataFrame(labels)


if __name__ == "__main__":
    import sys
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 42
    out = sys.argv[2] if len(sys.argv) > 2 else "results"
    import os
    os.makedirs(out, exist_ok=True)
    df, lab = generate(seed)
    df.to_csv(f"{out}/test_data_seed{seed}.csv", index=False)
    lab.to_csv(f"{out}/wafer_labels_seed{seed}.csv", index=False)
    print(f"seed {seed}: {len(df)} die records, {df.wafer.nunique()} wafers, overall yield {df.passed.mean():.1%}")
