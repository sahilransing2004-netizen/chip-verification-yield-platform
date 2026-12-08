import numpy as np

from yield_analytics.analyze import (DEFAULT_THR, classify, lot_summary,
                                     wafer_features, wafer_summary)
from yield_analytics.generate_data import SPEC, die_grid, generate


def test_generation_is_deterministic():
    a, _ = generate(5)
    b, _ = generate(5)
    assert a.equals(b)


def test_dataset_shape_and_labels():
    df, lab = generate(1)
    assert df.wafer.nunique() == 40 and len(lab) == 40
    assert set(lab.true_pattern) == {"none", "edge_ring", "cluster", "scratch", "center"}
    xs, _ = die_grid()
    assert len(df) == 40 * len(xs)


def test_bins_match_spec():
    df, _ = generate(2)
    ok = df[df["bin"] == "PASS"]
    assert (ok.idd_leak_uA <= SPEC["idd_leak_uA_max"]).all()
    assert (ok.fmax_MHz >= SPEC["fmax_MHz_min"]).all()
    assert (ok.vmin_V <= SPEC["vmin_V_max"]).all()
    leak = df[df["bin"] == "LEAK"]
    assert (leak.idd_leak_uA > SPEC["idd_leak_uA_max"]).all()


def test_pass_rate_bounds_and_lot3_is_worse():
    df, _ = generate(3)
    w = wafer_summary(df)
    assert w.pass_rate.between(0, 1).all()
    lots = lot_summary(df).set_index("lot").pass_rate
    assert lots[3] < lots.drop(3).mean()      # injected lot-level parametric shift


def test_classifier_detects_synthetic_edge_ring():
    df, _ = generate(4)
    dw = df[df.wafer == 1].copy()
    dw["passed"] = ~(dw.r_norm > 0.85)       # force an edge-ring failure map
    assert classify(wafer_features(dw), DEFAULT_THR) == "edge_ring"


def test_classifier_detects_clean_wafer():
    df, _ = generate(4)
    dw = df[df.wafer == 1].copy()
    dw["passed"] = True
    dw.loc[dw.index[:2], "passed"] = False    # two stray fails only
    assert classify(wafer_features(dw), DEFAULT_THR) == "none"


def test_classifier_detects_synthetic_scratch():
    df, _ = generate(4)
    dw = df[df.wafer == 1].copy()
    dw["passed"] = ~(np.abs(dw.x - dw.y) < 0.6)   # diagonal line of fails
    assert classify(wafer_features(dw), DEFAULT_THR) == "scratch"
