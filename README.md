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
| **Policy & Tariff Agent** | `agents/policy_rag.py` | 1 | Validates YAML-backed domestic slabs, ToD adjustments, surplus export floor, wheeling/platform charges, and daily CUF trade caps. Exposes `answer_policy_question()`, backed by a self-correcting Agentic RAG pipeline (`rag/`) with deterministic YAML figure validation. |
| **Household Agent** | `agents/household.py` | 1 per home (8–20) | A unified class operating dynamically in **buyer**, **seller**, or **idle** mode from each interval's net energy (`load_kw - pv_kw`). Includes `parse_owner_preferences()` for setup/override conversion of natural-language limits into structured `HouseholdConstraints`. |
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

## Self-Correcting Agentic RAG Pipeline (`rag/`)

At the policy knowledge edge, NeighborGrid implements a bounded, self-correcting Agentic RAG graph (powered by `LangGraph` when installed, with a pure-Python fallback of the same node graph):

```text
Question → Plan Query → Retrieve (data/) → Grade Relevance
                                               ├── Weak (attempt ≤ 2) → Rewrite Query → Retrieve
                                               └── Strong             → Synthesize (with citations)
                                                                          → YAML Validator (config/*.yaml)
                                                                          → Grounded Answer + Disclaimer
```

- **Pluggable LLM adapter (`rag/llm.py`):** Uses **Google Gemini (`google-genai`, `gemini-2.5-flash`)** when `GEMINI_API_KEY` is configured in `.env`, and falls back cleanly to a deterministic offline client for zero-cost testing.
- **Hallucination Guardrail (`rag/validator.py`):** Extracts every `₹`/`INR` and `%` claim in the generated answer and cross-checks it against `config/tariffs.yaml` and `config/charges.yaml`, flagging any unverified figure.

---

## Repository Structure

```text
neighborgrid/
├── config/          # tariffs.yaml, charges.yaml, scenario.yaml, and loader.py
├── data/            # Policy & pilot-assumption reference corpus for retrieval
├── sim/             # solar.py (pvlib), load.py, network.py (pandapower CIGRE LV)
├── market/          # pricing.py, double_auction.py, settlement.py (SQLite ledger)
├── agents/          # policy_rag.py, household.py, operator.py, guardian.py
├── rag/             # llm.py, store.py, validator.py, agentic_rag.py
├── graph/           # state.py, workflow.py, and langgraph_workflow.py
├── eval/            # metrics.py, baselines.py, scenarios.py
├── api/             # FastAPI backend (/health, /config, /simulate, /evaluate, /policy/ask)
├── ui/web/          # React + Vite monochrome dashboard (Golden Ratio 1.618:1 layout)
├── tests/           # Unit, integration, and API test suites (42 passing tests)
├── run_stage1.py    # Configuration & shared-state verification runner
├── run_stage2.py    # 96-interval solar, load & AC load-flow runner (+ stress test)
├── run_stage3.py    # Double auction & SQLite settlement runner
├── run_stage4.py    # End-to-end 4-agent guarded daily simulation CLI
├── run_stage5.py    # Multi-scenario evaluation vs. net/gross/unguarded baselines
└── run_stage6.py    # Agentic RAG, preference parser & LangGraph interval demo
```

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

### 3. Run Multi-Scenario Evaluation Baselines
```bash
python run_stage5.py --weather all
# Optional: export structured JSON report
python run_stage5.py --weather all --json eval_results.json
```

### 4. Run Agentic RAG & LangGraph Demo
```bash
# Offline deterministic mode (zero API cost)
python run_stage6.py

# Live Gemini mode (requires pip install -r requirements-stage6.txt and GEMINI_API_KEY in .env)
python run_stage6.py --use-llm
```

### 5. Launch the FastAPI Backend & React Monochrome Dashboard
```bash
# Terminal 1 — REST API (interactive Swagger docs at http://127.0.0.1:8000/docs)
pip install -r requirements-stage7.txt
uvicorn api.main:app --reload

# Terminal 2 — React + Vite Frontend (http://localhost:5173)
cd ui/web
npm install
npm run dev
```

For production, `npm run build` outputs a minified bundle with `sourcemap: false` (~79 kB gzipped).

### 6. Run the Automated Test Suite
```bash
pytest -q tests
```

### Verified Evaluation Results (10 Households, Seed `20261210`)

| Scenario | Net Metering Bill | Gross Metering Bill | P2P Guarded Bill | Savings vs. NM | Traded kWh | Self-Consumption | Gini | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`sunny`** | ₹407.98 | ₹761.51 | **₹270.12** | **+₹137.86** | `28.204` | `47.6% → 68.7%` | `0.371` | `0` |
| **`cloudy`** | ₹549.26 | ₹902.79 | **₹440.01** | **+₹109.25** | `22.707` | `80.9% → 100.0%` | `0.316` | `0` |
| **`high_solar`** | ₹357.98 | ₹711.53 | **₹215.42** | **+₹142.56** | `29.064` | `41.5% → 60.5%` | `0.374` | `0` |

---

## Roadmap

NeighborGrid's end-to-end stack—simulation engine, evaluation baselines, `LangGraph` workflow wrapper, self-correcting Agentic RAG pipeline, FastAPI backend, and React + Vite monochrome dashboard—is implemented and verified (`42/42` tests passing, production bundle built cleanly). Planned research extensions include:

- **External Regulatory PDF Corpus & Chroma Backend:** Indexing full TGERC, DERC, UPERC, and KERC PDF orders alongside the built-in reference corpus and YAML validator.
- **High-Penetration Voltage-Rise Scenario:** Adding a weaker feeder / higher-PV community preset to trigger and visualize real unguarded overvoltage violations.

---

## License & Citation

This project is an open research and engineering simulation. If you reference the architecture or tariff modelling approach, please retain the regulatory assumption disclaimer noting that Telangana P2P market rules are modelled on external Indian pilot frameworks.
