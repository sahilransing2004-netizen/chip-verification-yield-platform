"""Build + run the cocotb testbench on Icarus Verilog for one seed.
usage: python run_sim.py [--seed N] [--rtl rtl/sync_fifo.v] [--build-dir build] [--waves]
Exit code 0 = all tests passed."""
import argparse
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from cocotb_tools.runner import get_runner

ROOT = Path(__file__).parent.resolve()


def run(seed=1, rtl="rtl/sync_fifo.v", build_dir="build", waves=False,
        results_dir="results", random_cycles=20000, quiet=True):
    build = ROOT / build_dir / f"seed{seed}"
    os.environ["SEED"] = str(seed)
    os.environ["RESULTS_DIR"] = str(ROOT / results_dir)
    os.environ["RANDOM_CYCLES"] = str(random_cycles)
    os.environ["PYTHONPATH"] = str(ROOT / "tb") + os.pathsep + os.environ.get("PYTHONPATH", "")
    runner = get_runner("icarus")
    runner.build(sources=[ROOT / rtl], hdl_toplevel="sync_fifo",
                 build_dir=build, always=True, waves=waves)
    xml = runner.test(hdl_toplevel="sync_fifo", test_module="test_sync_fifo",
                      test_dir=ROOT / "tb", build_dir=build, seed=seed,
                      waves=waves, results_xml=build / "results.xml")
    return summarize(Path(xml))


def summarize(xml_path):
    root = ET.parse(xml_path).getroot()
    total = failed = 0
    failures = []
    for tc in root.iter("testcase"):
        total += 1
        if tc.find("failure") is not None or tc.find("error") is not None:
            failed += 1
            failures.append(tc.get("name"))
    return {"total": total, "failed": failed, "failures": failures}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rtl", default="rtl/sync_fifo.v")
    ap.add_argument("--build-dir", default="build")
    ap.add_argument("--waves", action="store_true")
    a = ap.parse_args()
    s = run(a.seed, a.rtl, a.build_dir, a.waves)
    print(f"seed={a.seed} tests={s['total']} failed={s['failed']} {s['failures']}")
    sys.exit(1 if s["failed"] else 0)
