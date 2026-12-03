# RollForge

RollForge is a standalone Python 3.11+ deterministic futures roll, integer collateral ledger, and portfolio risk analysis toolkit. Built exclusively with the Python standard library, it models multi-contract futures strips across energy, metals, rates, and grain, enforces exact integer-cent settlement and forced-liquidation rules, reconciles continuous-series roll gaps against realized cash equity, and evaluates downstream portfolio shortfall distributions.

## Project Structure

* `rollforge/`: Core futures simulation, accounting, and research modules:
  * `model.py`: Immutable integer-tick, lot, fee, order, session, and roll-rule data structures (`Contract`, `Quote`, `Session`, `Market`, `Fees`, `Order`, `Entry`, `RollRule`).
  * `ledger.py`: Exact integer-cent settlement engine handling collateral interest, daily variation margin, order netting, expiry enforcement, and margin-call forced liquidations.
  * `rolls.py`: Causal next-session roll signal evaluation (expiry buffer and volume confirmation) and order generation.
  * `attribution.py`: Independent ledger verification, family-level variation breakdown, drawdown tracking, and non-cash roll-gap accounting.
  * `continuous.py`: Causal forward-adjusted continuous series stitching and raw-vs-stitched gap diagnostics.
  * `collateral.py`: Post-settlement collateral headroom analysis and frozen-book margin shock reporting.
  * `stress.py`: Matched historical/synthetic shock constructors and sequential stress comparisons.
  * `study.py`: Out-of-sample roll-rule ranking, matched holdout evaluation, and fee sensitivity analysis.
  * `risk.py`: Fixed-capital normalized ledger return extraction, multi-method scenario comparison, and non-overlapping walk-forward risk forecasting.
  * `fixtures.py`: Deterministic synthetic futures market and order stream generators.
  * `feed.py`: Line-delimited JSON serialization and validation for market tapes and order streams.
  * `candidate.py`: Target interface stubs (`replay`, `simulate`, `analyze`) for indexed settlement, causal roll simulation, and attribution verification.
* `riskforge/`: Standard-library scenario generation (`historical`, `block`, `gaussian`, `student-t`, `filtered`) and Expected Shortfall valuation toolkit used for downstream portfolio risk studies.
* `tests/`: Unit test suite covering integer settlement, collateral headroom, continuous stitching, out-of-sample studies, and scenario generation.
* Top-level CLI scripts:
  * `inspect_rolls.py`: Runs full roll simulations, continuous-gap diagnostics, stress tests, scenario comparisons, and walk-forward risk studies.
  * `study_rules.py`: Evaluates and ranks calendar/liquidity roll rules out-of-sample alongside fee sensitivity sweeps.
  * `collateral_report.py`: Reports post-settlement free collateral and frozen-book margin shock shortfalls.
  * `evaluate.py`: Runs verification gates (`ledger`, `rolls`, `attribution`) and runtime benchmarks comparing reference and candidate implementations.

## Commands & Usage

Run all commands from the project root directory using Python 3.11 or newer.

### 1. Run the Unit Test Suite

```bash
python -m unittest discover -s tests -v
```

### 2. Run Roll, Stress, and Portfolio Risk Studies

```bash
python inspect_rolls.py --days 60 --seed 701 --cash 650000
```

Optional flags: `--input <path>` to load a persisted JSONL market tape, `--save-market <path>` to export the generated tape, and `--entries` to include full session-by-session ledger snapshots in the JSON output.

### 3. Run Out-of-Sample Roll Rule & Fee Sensitivity Studies

```bash
python study_rules.py --seed 701 --episodes 3 --days 65 --cash 650000
```

### 4. Run Collateral Headroom & Margin Shock Reports

```bash
python collateral_report.py --seed 701 --days 60 --cash 650000 --multiplier-bps 20000
```

### 5. Run Verification Gates & Benchmarks

Measure the reference ledger baseline runtime:

```bash
python evaluate.py --reference-only --days 300 --seed 701
```

Verify candidate implementations against the exact oracle gates (`ledger`, `rolls`, `attribution`) or run head-to-head benchmarks:

```bash
python evaluate.py --gate all --seed 701
python evaluate.py --benchmark --days 500 --seed 701
```
