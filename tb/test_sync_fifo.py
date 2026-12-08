"""cocotb verification environment for rtl/sync_fifo.v

Pieces (same roles as a UVM env, in plain Python):
  FifoModel  - reference model / scoreboard (golden behaviour)
  Coverage   - functional coverage bins, sampled every cycle
  cycle()    - driver + monitor: drives one clock cycle, then checks every output
Tests: directed (reset, fill/drain, simultaneous r/w, wraparound, corners, mid-flight reset)
       + constrained-random with phased read/write bias.
"""
import json
import os
import random
from collections import deque

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge

SEED = int(os.environ.get("SEED", "1"))
RANDOM_CYCLES = int(os.environ.get("RANDOM_CYCLES", "20000"))
RESULTS_DIR = os.environ.get("RESULTS_DIR", "results")


# ----------------------------------------------------------------------------
# Reference model
# ----------------------------------------------------------------------------
class FifoModel:
    def __init__(self, depth, width):
        self.depth, self.mask = depth, (1 << width) - 1
        self.reset()

    def reset(self):
        self.q = deque()
        self.rdata = 0
        self.overflow = 0
        self.underflow = 0
        self.writes_total = 0
        self.did_wr = self.did_rd = False

    @property
    def full(self):
        return len(self.q) == self.depth

    @property
    def empty(self):
        return len(self.q) == 0

    def step(self, wr, wd, rd):
        was_full, was_empty = self.full, self.empty
        self.overflow = int(wr and was_full)
        self.underflow = int(rd and was_empty)
        self.did_wr = bool(wr and not was_full)
        self.did_rd = bool(rd and not was_empty)
        if self.did_rd:
            self.rdata = self.q.popleft()
        if self.did_wr:
            self.q.append(wd & self.mask)
            self.writes_total += 1


# ----------------------------------------------------------------------------
# Functional coverage
# ----------------------------------------------------------------------------
BINS = [
    "reset_seen_empty", "fill_to_full", "drain_to_empty", "one_entry_level",
    "almost_full_level", "overflow_attempt", "underflow_attempt",
    "simul_rw_mid", "simul_rw_when_full", "simul_rw_when_empty",
    "pointer_wraparound", "data_all_zeros", "data_all_ones",
    "back_to_back_writes", "back_to_back_reads", "reset_with_data",
]


class Coverage:
    def __init__(self, depth):
        self.depth = depth
        self.hit = {b: 0 for b in BINS}
        self.prev_wr = self.prev_rd = False
        self.prev_count = 0

    def sample(self, m, wr, wd, rd, pre_full, pre_empty, pre_count, wrapped):
        h = self.hit
        if m.full:
            h["fill_to_full"] += 1
        if m.empty and pre_count > 0:
            h["drain_to_empty"] += 1
        if len(m.q) == 1:
            h["one_entry_level"] += 1
        if len(m.q) == self.depth - 1:
            h["almost_full_level"] += 1
        if wr and pre_full:
            h["overflow_attempt"] += 1
        if rd and pre_empty:
            h["underflow_attempt"] += 1
        if wr and rd:
            if pre_full:
                h["simul_rw_when_full"] += 1
            elif pre_empty:
                h["simul_rw_when_empty"] += 1
            else:
                h["simul_rw_mid"] += 1
        if wrapped:
            h["pointer_wraparound"] += 1
        if m.did_wr and wd == 0:
            h["data_all_zeros"] += 1
        if m.did_wr and wd == m.mask:
            h["data_all_ones"] += 1
        if m.did_wr and self.prev_wr:
            h["back_to_back_writes"] += 1
        if m.did_rd and self.prev_rd:
            h["back_to_back_reads"] += 1
        self.prev_wr, self.prev_rd = m.did_wr, m.did_rd

    def percent(self):
        return 100.0 * sum(1 for v in self.hit.values() if v) / len(BINS)


# ----------------------------------------------------------------------------
# Environment
# ----------------------------------------------------------------------------
class Env:
    def __init__(self, dut):
        self.dut = dut
        self.depth = int(dut.DEPTH.value)
        self.width = int(dut.DATA_WIDTH.value)
        self.model = FifoModel(self.depth, self.width)
        self.cov = Coverage(self.depth)
        self.rng = random.Random(SEED)
        self.cycles = 0
        self.checks = 0

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, unit="ns").start())
        self.dut.rst_n.value = 1
        self.dut.wr_en.value = 0
        self.dut.rd_en.value = 0
        self.dut.wdata.value = 0

    async def reset(self, cycles=2):
        d = self.dut
        had_data = len(self.model.q) > 0
        d.rst_n.value = 0
        d.wr_en.value = 0
        d.rd_en.value = 0
        for _ in range(cycles):
            await RisingEdge(d.clk)
        await FallingEdge(d.clk)
        d.rst_n.value = 1
        self.model.reset()
        self.cov.prev_wr = self.cov.prev_rd = False
        self._check_outputs()
        self.cov.hit["reset_seen_empty"] += 1
        if had_data:
            self.cov.hit["reset_with_data"] += 1

    def _check_outputs(self):
        d, m = self.dut, self.model
        got = dict(
            full=int(d.full.value), empty=int(d.empty.value),
            count=int(d.count.value), rdata=int(d.rdata.value),
            overflow=int(d.overflow.value), underflow=int(d.underflow.value),
        )
        exp = dict(
            full=int(m.full), empty=int(m.empty), count=len(m.q),
            rdata=m.rdata, overflow=m.overflow, underflow=m.underflow,
        )
        for k in exp:
            assert got[k] == exp[k], (
                f"cycle {self.cycles}: {k} mismatch, DUT={got[k]} MODEL={exp[k]} "
                f"(model occupancy={len(m.q)})"
            )
        self.checks += len(exp)

    async def cycle(self, wr, wd, rd):
        d, m = self.dut, self.model
        pre_full, pre_empty, pre_count = m.full, m.empty, len(m.q)
        w_before = m.writes_total
        d.wr_en.value = int(wr)
        d.wdata.value = wd
        d.rd_en.value = int(rd)
        m.step(wr, wd, rd)
        wrapped = (m.writes_total // self.depth) > (w_before // self.depth)
        await RisingEdge(d.clk)
        await FallingEdge(d.clk)
        self.cycles += 1
        self._check_outputs()
        self.cov.sample(m, wr, wd, rd, pre_full, pre_empty, pre_count, wrapped)

    async def idle(self, n=1):
        for _ in range(n):
            await self.cycle(0, 0, 0)

    def rand_word(self):
        return self.rng.getrandbits(self.width)


async def make_env(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    return env


# Coverage accumulates across tests inside one simulation run.
_ENV_COV = {}


def _share(env):
    if "cov" in _ENV_COV:
        env.cov = _ENV_COV["cov"]
    else:
        _ENV_COV["cov"] = env.cov


# ----------------------------------------------------------------------------
# Directed tests
# ----------------------------------------------------------------------------
@cocotb.test()
async def test_reset_state(dut):
    env = await make_env(dut)
    _share(env)
    env.cov.hit["reset_seen_empty"] += 1
    assert int(dut.empty.value) == 1 and int(dut.full.value) == 0
    assert int(dut.count.value) == 0


@cocotb.test()
async def test_single_write_read(dut):
    env = await make_env(dut)
    _share(env)
    await env.cycle(1, 0xA5, 0)
    await env.idle(2)
    await env.cycle(0, 0, 1)
    await env.idle(1)
    assert int(dut.rdata.value) == 0xA5


@cocotb.test()
async def test_fill_overflow_drain_underflow(dut):
    env = await make_env(dut)
    _share(env)
    for i in range(env.depth):
        await env.cycle(1, env.rand_word(), 0)
    assert int(dut.full.value) == 1
    for _ in range(3):                      # overflow attempts must be ignored
        await env.cycle(1, env.rand_word(), 0)
    for _ in range(env.depth):
        await env.cycle(0, 0, 1)
    assert int(dut.empty.value) == 1
    for _ in range(3):                      # underflow attempts must be ignored
        await env.cycle(0, 0, 1)


@cocotb.test()
async def test_overflow_keeps_oldest_word(dut):
    env = await make_env(dut)
    _share(env)
    for i in range(env.depth):
        await env.cycle(1, i + 1, 0)        # fill with 1, 2, 3 ... 16
    assert int(dut.full.value) == 1
    await env.cycle(1, 0xEE, 0)             # overflow attempt: 0xEE must be dropped
    assert int(dut.count.value) == env.depth
    await env.cycle(0, 0, 1)                # first read must return the oldest word
    await env.idle(1)
    assert int(dut.rdata.value) == 1


@cocotb.test()
async def test_simultaneous_rw_all_levels(dut):
    env = await make_env(dut)
    _share(env)
    await env.cycle(1, 0x11, 1)             # simultaneous when empty (write only)
    for _ in range(4):                      # mid-level simultaneous
        await env.cycle(1, env.rand_word(), 1)
    for _ in range(env.depth):              # fill
        await env.cycle(1, env.rand_word(), 0)
    for _ in range(3):                      # simultaneous when full (read only)
        await env.cycle(1, env.rand_word(), 1)
        await env.cycle(1, env.rand_word(), 0)


@cocotb.test()
async def test_pointer_wraparound(dut):
    env = await make_env(dut)
    _share(env)
    for _ in range(env.depth * 6):          # many laps around the memory
        await env.cycle(1, env.rand_word(), 0)
        await env.cycle(0, 0, 1)


@cocotb.test()
async def test_data_corners(dut):
    env = await make_env(dut)
    _share(env)
    for v in (0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80):
        await env.cycle(1, v, 0)
    for _ in range(6):
        await env.cycle(0, 0, 1)


@cocotb.test()
async def test_reset_with_data_inside(dut):
    env = await make_env(dut)
    _share(env)
    for _ in range(5):
        await env.cycle(1, env.rand_word(), 0)
    await env.reset()                       # reset mid-flight
    await env.cycle(1, 0x3C, 0)             # FIFO must work normally after reset
    await env.cycle(0, 0, 1)
    await env.idle(1)
    assert int(dut.rdata.value) == 0x3C


# ----------------------------------------------------------------------------
# Constrained-random test (phased bias: write-heavy, read-heavy, balanced, bursts)
# ----------------------------------------------------------------------------
@cocotb.test()
async def test_constrained_random(dut):
    env = await make_env(dut)
    _share(env)
    phases = [(0.8, 0.3), (0.3, 0.8), (0.5, 0.5), (0.95, 0.95), (0.1, 0.1)]
    per_phase = RANDOM_CYCLES // len(phases)
    for p_wr, p_rd in phases:
        for _ in range(per_phase):
            wr = env.rng.random() < p_wr
            rd = env.rng.random() < p_rd
            await env.cycle(wr, env.rand_word(), rd)
    dut._log.info(
        f"random done: seed={SEED} cycles={env.cycles} checks={env.checks}"
    )


# ----------------------------------------------------------------------------
# Report (runs last)
# ----------------------------------------------------------------------------
@cocotb.test()
async def test_zz_coverage_report(dut):
    env = await make_env(dut)
    _share(env)
    cov = env.cov
    os.makedirs(RESULTS_DIR, exist_ok=True)
    out = {
        "seed": SEED,
        "functional_coverage_percent": round(cov.percent(), 2),
        "bins": cov.hit,
    }
    with open(os.path.join(RESULTS_DIR, f"coverage_seed{SEED}.json"), "w") as f:
        json.dump(out, f, indent=2)
    dut._log.info(f"functional coverage = {cov.percent():.1f}%")
    assert cov.percent() == 100.0, f"coverage holes: {[b for b,v in cov.hit.items() if not v]}"