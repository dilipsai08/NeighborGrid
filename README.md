# NeighborGrid

**A regulation-aware, multi-agent peer-to-peer (P2P) solar energy marketplace with physics-verified settlement.**

NeighborGrid models a local rooftop-solar community in Hyderabad, India (Telangana, FY 2026–27 tariff structure). Every 15 minutes across a replayable 24-hour day (96 intervals), household agents trade surplus solar energy through a price-band-constrained double auction, while an independent AC power-flow engine verifies that the shared low-voltage (LV) distribution network remains within safe operating limits prior to financial settlement.

> **Core Thesis:** A multi-agent marketplace that discovers mutually beneficial P2P trades inside a legally grounded price band, independently proves physical grid safety via AC load flow, and records immutable, auditable settlements on an append-only ledger.

---

## Regulatory Context & Legal Disclaimer

In Telangana, surplus rooftop solar exported under net metering settles at **₹2.57/kWh** (TGERC FY 2026–27), whereas higher-slab domestic consumers face marginal retail tariffs of **₹7.70–₹10.00/kWh**. This spread creates a compelling economic incentive for localized community energy sharing.

> **Important Disclaimer:** Telangana does not currently have an active regulatory framework for P2P energy trading. While domestic tariff slabs and the surplus export rate are grounded in Telangana (TGERC) structures, **P2P wheeling charges, platform transaction fees, and daily trade caps are explicitly modelled on Delhi (DERC), Uttar Pradesh (UPERC), and Karnataka (KERC) pilot frameworks** and are labelled throughout the configuration and ledger as `simulation_assumption`.

---

## Core Architectural Principles

1. **Strict Separation of Market and Physical Layers**
   Electricity cannot be directed along a chosen path inside a shared LV distribution network. The **Market Layer** (`market/`) performs *financial accounting only*—determining who pays whom from metered injection and consumption. The **Physical Layer** (`sim/network.py`, `agents/guardian.py`) independently evaluates total community net injections via `pandapower` AC load flow to verify voltage and thermal safety.

2. **Deterministic Inner Loop, LLM Intelligence at the Edges**
   Calling large language models for every household across 96 daily intervals introduces latency, cost, and non-reproducibility. NeighborGrid enforces a clean architectural boundary:
   - **Inner Loop (96 × 15-min intervals):** 100% deterministic, seeded Python—fast, auditable, and bit-for-bit reproducible.
   - **Outer Edges (Setup, Knowledge, Exceptions):** Reserved for natural-language owner preference parsing, validated policy RAG over regulatory PDFs, and human-readable explanations of curtailed or rejected trades.

3. **Configuration-Driven Economics**
   No tariff, slab, fee, or trade cap is hardcoded in Python. Every economic parameter resides in versioned YAML files under `config/` with explicit source metadata, effective periods, and regulatory/assumption labels.

4. **Append-Only Ledger (Without Blockchain Overhead)**
   To mirror the auditable settlement layer explored in Indian P2P pilots without unnecessary distributed-ledger complexity, NeighborGrid persists settled trades to an **append-only SQLite ledger** protected by `BEFORE UPDATE` and `BEFORE DELETE` database triggers.

---

## The Four-Agent Architecture

NeighborGrid decomposes marketplace governance into four distinct agent responsibilities communicating through a typed shared state contract (`GridState`):

| Agent | Module | Instances | Role & Responsibility |
| :--- | :--- | :---: | :--- |
| **Policy & Tariff Agent** | `agents/policy_rag.py` | 1 | Validates YAML-backed domestic slabs, Time-of-Day (ToD) adjustments, surplus export floor, wheeling/platform charges, and daily CUF trade caps. *(Extensible with citation-backed RAG over TGERC/DERC/UPERC/KERC PDFs, cross-checked against YAML.)* |
| **Household Agent** | `agents/household.py` | 1 per home (8–20) | A unified class operating dynamically in **buyer**, **seller**, or **idle** mode from each interval's net energy (`load_kw - pv_kw`). Enforces slab-aware ceilings, owner constraints, and remaining daily seller caps. |
| **Market Operator** | `agents/operator.py` | 1 | Collects bids and asks, applies remaining daily seller caps, clears the double auction (`market/double_auction.py`) at midpoint pay-as-matched prices, and writes **only Guardian-approved trades** to the SQLite ledger. |
| **Grid Guardian** | `agents/guardian.py` | 1 | Maps community net injections onto a `pandapower` CIGRE LV feeder (`sim/network.py`), runs AC load flow, checks bus voltage (`0.95–1.05 pu`) and line/transformer loading (`≤100%`), and triggers curtailment/rejection on violation. |

---

## How Each 15-Minute Interval Executes

Across a replayable 24-hour day (`t = 0..95`), the workflow enforces an *"agent proposes, physics verifies"* cycle:

```text
1. Forecast     →  Generate seeded PV (pvlib) and slab-calibrated load (sim/)
2. Policy       →  Policy & Tariff Agent publishes price band, fees & daily caps
3. Bidding      →  Each Household Agent submits a Bid (buy), Ask (sell), or None
4. Clearing     →  Market Operator runs price-band-constrained double auction
5. Verification →  Grid Guardian runs pandapower AC load flow on net injections
                     ├── Safe               → Settle & append to SQLite ledger
                     └── Unsafe (iter < 2)  → Curtail orders & re-clear (Step 4)
                         Unsafe (iter == 2) → Reject; settle zero unapproved trades
```

The capped re-clear loop (`iteration ∈ {0, 1, 2}`) prevents unbounded oscillation while ensuring no financially cleared trade is ever settled when network safety limits are breached.

---

## Repository Structure

```text
neighborgrid/
├── config/          # tariffs.yaml, charges.yaml, scenario.yaml, and loader.py
├── sim/             # solar.py (pvlib), load.py, network.py (pandapower CIGRE LV)
├── market/          # pricing.py, double_auction.py, settlement.py (SQLite ledger)
├── agents/          # policy_rag.py, household.py, operator.py, guardian.py
├── graph/           # state.py (shared contracts) and workflow.py (re-clear loop)
├── tests/           # Unit and integration test suites (29 passing tests)
├── run_stage1.py    # Configuration & shared-state verification runner
├── run_stage2.py    # 96-interval solar, load & AC load-flow runner (+ stress test)
├── run_stage3.py    # Double auction & SQLite settlement runner
└── run_stage4.py    # End-to-end 4-agent guarded daily simulation CLI
```

*Upcoming modules in the architecture:* `eval/` (comparative baselines and fairness/revenue metrics), `data/` (regulatory PDF corpus for validated Policy RAG), `api/` (FastAPI service layer), and `ui/` (interactive Streamlit dashboard).

---

## Getting Started

All runners are environment-neutral Python CLI scripts designed to execute identically on local machines and in Google Colab.

### 1. Install Dependencies
```bash
pip install -r requirements-stage2.txt
```

### 2. Run the Full Guarded Daily Simulation
```bash
# Weather presets: sunny | cloudy | high_solar
python run_stage4.py --weather sunny

# Optional: persist settled trades to an append-only SQLite database
python run_stage4.py --weather sunny --db neighborgrid_ledger.db
```

### 3. Run the Automated Test Suite
```bash
pytest -q tests
```

### Sample Output (Baseline Sunny Day — 10 Households, Seed `20261210`)
```text
NeighborGrid Stage 4 guarded workflow completed.
Weather: sunny | Seed: 20261210 | Intervals: 96
Intervals -> settled: 44, re-cleared: 0, rejected: 0, no-deal: 52
Ledger -> trades: 276, traded: 28.204 kWh, weighted avg: INR 5.34/kWh, fees: INR 52.18
Grid -> max voltage: 1.0032 pu, max loading: 2.77%, violation intervals: 0
```

---

## Evaluation Framework & Roadmap

NeighborGrid's simulation engine is complete and verified (`29/29` unit and integration tests passing). Planned research extensions include:

- **Comparative Baselines (`eval/`):** Benchmarking P2P + Grid Guardian against (1) net metering only, (2) gross metering, and (3) unguarded P2P across summer sunny, cloudy, and high-solar stress scenarios.
- **Quantitative Metrics:** Community savings distribution (Gini fairness across low- and high-slab homes), local solar self-consumption, grid violations avoided, and DISCOM revenue impact.
- **Validated Policy RAG & LLM Edges:** Chroma vector store over TGERC/DERC/UPERC/KERC regulatory orders with strict YAML numerical validation, natural-language owner preference parsing, and exception-only trade explanations.
- **Interactive Dashboard (`api/`, `ui/`):** FastAPI backend paired with a Streamlit dashboard visualizing feeder bus voltages, live clearing prices, and cumulative savings.

---

## License & Citation

This project is an open research and engineering simulation. If you reference the architecture or tariff modelling approach, please retain the regulatory assumption disclaimer noting that Telangana P2P market rules are modelled on external Indian pilot frameworks.
