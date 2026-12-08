"""Bug-injection (mutation) testing: break the RTL in known ways and check the
testbench FAILS. A mutant that still passes = a hole in the verification."""
import json
import shutil
from pathlib import Path

from run_sim import run

SRC = Path("rtl/sync_fifo.v").read_text()
MUTANTS = [
    ("full_off_by_one",        "assign full  = (cnt == DEPTH);", "assign full  = (cnt == DEPTH-1);"),
    ("empty_off_by_one",       "assign empty = (cnt == 0);",     "assign empty = (cnt == 1);"),
    ("overflow_not_blocked",   "wire do_wr = wr_en && !full;",   "wire do_wr = wr_en;"),
    ("underflow_not_blocked",  "wire do_rd = rd_en && !empty;",  "wire do_rd = rd_en;"),
    ("count_ignores_simul_rd", "2'b01:   cnt <= cnt - 1'b1;",    "2'b01:   cnt <= cnt;"),
    ("count_ignores_simul_wr", "2'b10:   cnt <= cnt + 1'b1;",    "2'b10:   cnt <= cnt;"),
    ("write_ptr_stuck",        "wptr      <= wptr + 1'b1;",      "wptr      <= wptr;"),
    ("read_ptr_skips",         "rptr  <= rptr + 1'b1;",          "rptr  <= rptr + 2'd2;"),
    ("data_bit_corrupt",       "mem[wptr] <= wdata;",            "mem[wptr] <= {wdata[DATA_WIDTH-1:1], 1'b0};"),
    ("reset_keeps_count",      "cnt       <= {(AW+1){1'b0}};",   "cnt       <= cnt;"),
    ("reset_keeps_wptr",       "wptr      <= {AW{1'b0}};",       "wptr      <= wptr;"),
    ("overflow_flag_stuck_0",  "overflow  <= wr_en && full;",    "overflow  <= 1'b0;"),
    ("underflow_flag_stuck_0", "underflow <= rd_en && empty;",   "underflow <= 1'b0;"),
    ("simul_when_full_writes", "wire do_wr = wr_en && !full;",   "wire do_wr = wr_en && (!full || rd_en);"),
]
Path("build/mutants").mkdir(parents=True, exist_ok=True)
report, killed = [], 0
for name, old, new in MUTANTS:
    assert SRC.count(old) == 1, f"pattern for {name} not unique/found"
    mp = Path(f"build/mutants/{name}.v")
    mp.write_text(SRC.replace(old, new))
    s = run(seed=1, rtl=str(mp), build_dir=f"build/mut_{name}", results_dir="build/mut_results", random_cycles=20000)
    is_killed = s["failed"] > 0
    killed += is_killed
    report.append({"mutant": name, "killed": is_killed, "failing_tests": s["failures"]})
    print(f"{'KILLED  ' if is_killed else 'SURVIVED'} {name}  ({s['failed']} tests failed)")
score = 100.0 * killed / len(MUTANTS)
json.dump({"mutants": len(MUTANTS), "killed": killed, "mutation_score_percent": round(score, 1),
           "detail": report}, open("results/mutation_report.json", "w"), indent=2)
print(f"\nMUTATION SCORE: {killed}/{len(MUTANTS)} = {score:.1f}%")
