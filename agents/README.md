# NeighborGrid Agents Specification

This directory implements the four agent types in NeighborGrid. Follow the design boundary: **deterministic logic in the 15-minute simulation loop; LLMs only at the edges (setup, RAG lookups, and explanations).**

---

## 1. `household.py` — Household Agent
- **Instances:** One per home (start with 8–10; scales to 8–20).
- **Mode:** Single unified class that acts in **seller** or **buyer** mode based on net forecast—do not create separate seller/buyer classes.
- **Job:**
  - Sets floor/ceiling prices and submits bids/asks from solar/load forecasts, battery state of charge (`soc`), monthly consumption slab, and owner preferences.
  - Slab-aware pricing:
    - Low-slab homes (< 200 units/month, marginal rate ₹3.40–4.80) have low buyer ceilings after wheeling/platform fees and rarely buy P2P.
    - High-slab homes (> 300 units/month, marginal rate ₹9.00–10.00) are natural P2P buyers.
    - True surplus seller floor is anchored to the TGERC export settlement rate (₹2.57/kWh).
- **LLM vs. Deterministic:**
  - Bidding/pricing strategy is **rule-based / optimization-based**.
  - **LLM** is used only at setup/override time to convert natural-language owner preferences into structured constraints.

---

## 2. `policy_rag.py` — Policy & Tariff Agent
- **Instances:** 1
- **Job:**
  - Agentic RAG over `data/` tariff orders and P2P pilot regulations (TGERC, DERC, UPERC, KERC).
  - Supplies domestic slabs, surplus export rate, wheeling/platform charges, ToD adjustments, and daily trade caps (e.g., 20% of CUF of installed capacity).
  - Explains why a trade was priced or capped the way it was.
- **LLM vs. Deterministic:**
  - **LLM + retrieval** backed by a **validator** (must cross-check retrieved figures against `config/tariffs.yaml` / `config/charges.yaml` and never invent regulatory numbers).

---

## 3. `operator.py` — Market Operator
- **Instances:** 1
- **Job:**
  - Collects bids and asks for interval `t`.
  - Runs the double auction (`market/double_auction.py`) within the legal price band supplied by the Policy & Tariff Agent.
  - Applies wheeling and platform fees and produces settlement (`market/settlement.py`).
  - Handles re-clear requests from the Grid Guardian (up to `iteration = 2`).
- **LLM vs. Deterministic:**
  - **Deterministic engine** for clearing, fees, and settlement.
  - **LLM** only for generating explanations of unusual/re-cleared outcomes.

---

## 4. `guardian.py` — Grid Guardian
- **Instances:** 1
- **Job:**
  - Maps proposed net injections (from cleared trades + baseline loads/PV) onto the `pandapower` CIGRE LV network (`sim/network.py`).
  - Runs AC load flow to check bus voltage limits and line/transformer loading limits.
  - If violations occur: rejects or curtails violating trades and triggers a re-clear edge back to the Market Operator (max 2 loops).
  - Explains the physical cause of any curtailment or rejection.
- **LLM vs. Deterministic:**
  - **Deterministic** `pandapower` power-flow check and curtailment rules.
  - **LLM** only for human-readable explanations of grid violations.
