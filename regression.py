"""Run the testbench over many seeds; write results/regression_summary.json."""
import json
import sys
import time
from pathlib import Path

from run_sim import run

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
t0 = time.time()
runs, tests, failed = [], 0, 0
for seed in range(1, N + 1):
    s = run(seed=seed, build_dir="build", waves=False)
    tests += s["total"]
    failed += s["failed"]
    cov = json.load(open(Path("results") / f"coverage_seed{seed}.json"))
    runs.append({"seed": seed, **s, "coverage": cov["functional_coverage_percent"]})
    print(f"seed {seed:>3}: {s['total'] - s['failed']}/{s['total']} pass, coverage {cov['functional_coverage_percent']}%")
summary = {"simulations": N, "tests_executed": tests, "tests_failed": failed,
           "runtime_s": round(time.time() - t0, 1), "runs": runs}
json.dump(summary, open("results/regression_summary.json", "w"), indent=2)
print(f"\nREGRESSION: {N} simulations, {tests} tests, {failed} failed, {summary['runtime_s']}s")
sys.exit(1 if failed else 0)
