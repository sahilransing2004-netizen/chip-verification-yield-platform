"""Yield analytics: pass rates, outlier detection, spatial failure-pattern classification.

Method: rule-based classifier on spatial features of failing dies (edge fraction,
centre fraction, DBSCAN cluster size, cluster linearity). Thresholds are tuned on
one dataset (seed 42) and scored on a different, held-out dataset (seed 7).
"""
import itertools
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, precision_score, recall_score

from yield_analytics.generate_data import PATTERNS, generate

DEFAULT_THR = {"min_cluster": 8, "edge_frac": 0.5, "center_frac": 0.5, "linearity": 0.93}


def wafer_summary(df):
    g = df.groupby(["lot", "wafer"])
    out = g["passed"].mean().rename("pass_rate").reset_index()
    return out


def lot_summary(df):
    return df.groupby("lot")["passed"].mean().rename("pass_rate").reset_index()


def bin_pareto(df):
    return df[df["bin"] != "PASS"]["bin"].value_counts()


def wafer_features(dw):
    f = dw[~dw["passed"]]
    feats = {"n_fail": len(f), "edge_frac": 0.0, "center_frac": 0.0,
             "largest_cluster": 0, "linearity": 0.0}
    if len(f) < 3:
        return feats
    feats["edge_frac"] = float((f["r_norm"] > 0.8).mean())
    feats["center_frac"] = float((f["r_norm"] < 0.35).mean())
    pts = f[["x", "y"]].to_numpy(float)
    lab = DBSCAN(eps=1.5, min_samples=3).fit_predict(pts)
    if (lab >= 0).any():
        biggest = np.bincount(lab[lab >= 0]).argmax()
        cl = pts[lab == biggest]
        feats["largest_cluster"] = int(len(cl))
        if len(cl) >= 3:
            ev = np.linalg.eigvalsh(np.cov((cl - cl.mean(0)).T))
            feats["linearity"] = float(ev[-1] / ev.sum()) if ev.sum() > 0 else 0.0
    return feats


def classify(feats, thr):
    if feats["largest_cluster"] < thr["min_cluster"]:
        return "none"
    if feats["edge_frac"] > thr["edge_frac"]:
        return "edge_ring"
    if feats["center_frac"] > thr["center_frac"]:
        return "center"
    if feats["linearity"] > thr["linearity"]:
        return "scratch"
    return "cluster"


def classify_all(df, thr=None):
    thr = thr or DEFAULT_THR
    rows = []
    for (lot, wafer), dw in df.groupby(["lot", "wafer"]):
        ft = wafer_features(dw)
        rows.append({"lot": lot, "wafer": wafer, **ft, "pred_pattern": classify(ft, thr)})
    return pd.DataFrame(rows)


def tune(df, labels):
    feats = {w: wafer_features(dw) for w, dw in df.groupby("wafer")}
    truth = dict(zip(labels.wafer, labels.true_pattern))
    best, best_acc = None, -1
    grid = itertools.product([5, 8, 12, 16], [0.35, 0.5, 0.65], [0.35, 0.5, 0.65], [0.85, 0.9, 0.93, 0.96])
    for mc, ef, cf, lin in grid:
        thr = {"min_cluster": mc, "edge_frac": ef, "center_frac": cf, "linearity": lin}
        acc = np.mean([classify(feats[w], thr) == truth[w] for w in feats])
        if acc > best_acc:
            best, best_acc = thr, acc
    return best, float(best_acc)


def outlier_detection(df, seed=0):
    X = np.column_stack([np.log(df["idd_leak_uA"]), df["fmax_MHz"], df["vmin_V"]])
    X = (X - X.mean(0)) / X.std(0)
    iso = IsolationForest(contamination=0.05, random_state=seed, n_estimators=200).fit(X)
    flagged = iso.predict(X) == -1
    failed = ~df["passed"].to_numpy()
    return {
        "flagged_fraction": float(flagged.mean()),
        "precision_vs_failing_dies": float(precision_score(failed, flagged, zero_division=0)),
        "recall_vs_failing_dies": float(recall_score(failed, flagged, zero_division=0)),
    }


def evaluate(df, labels, thr):
    pred = classify_all(df, thr).merge(labels, on=["lot", "wafer"])
    acc = float((pred.pred_pattern == pred.true_pattern).mean())
    cm = confusion_matrix(pred.true_pattern, pred.pred_pattern, labels=PATTERNS)
    return acc, pd.DataFrame(cm, index=[f"true_{p}" for p in PATTERNS],
                             columns=[f"pred_{p}" for p in PATTERNS]), pred


def main(out="results"):
    os.makedirs(out, exist_ok=True)
    tune_df, tune_lab = generate(42)
    test_df, test_lab = generate(7)
    thr, tune_acc = tune(tune_df, tune_lab)
    test_acc, cm, pred = evaluate(test_df, test_lab, thr)
    default_acc, _, _ = evaluate(test_df, test_lab, DEFAULT_THR)
    lots = lot_summary(test_df)
    report = {
        "die_records_total": int(len(tune_df) + len(test_df)),
        "wafers_total": int(tune_df.wafer.nunique() + test_df.wafer.nunique()),
        "tuned_thresholds": thr,
        "tune_set_accuracy_seed42": round(tune_acc, 3),
        "heldout_accuracy_seed7_tuned": round(test_acc, 3),
        "heldout_accuracy_seed7_default_thresholds": round(default_acc, 3),
        "heldout_confusion_matrix": cm.to_dict(),
        "heldout_lot_pass_rates": {int(r.lot): round(float(r.pass_rate), 4) for r in lots.itertuples()},
        "heldout_overall_yield": round(float(test_df.passed.mean()), 4),
        "heldout_bin_pareto": bin_pareto(test_df).to_dict(),
        "isolation_forest_heldout": outlier_detection(test_df),
    }
    json.dump(report, open(f"{out}/yield_report.json", "w"), indent=2)
    pred.to_csv(f"{out}/heldout_wafer_predictions.csv", index=False)
    test_df.to_csv(f"{out}/heldout_test_data_seed7.csv", index=False)
    print(json.dumps({k: v for k, v in report.items() if k != "heldout_confusion_matrix"}, indent=2))
    print("\nHeld-out confusion matrix (rows=true, cols=pred):")
    print(cm.to_string())
    return report


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results")
