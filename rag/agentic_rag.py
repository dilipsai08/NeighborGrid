"""Self-correcting Agentic RAG pipeline with YAML regulatory validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict

from config.loader import CONFIG_DIR, load_all
from rag.llm import LLMClient, get_llm_client
from rag.store import DATA_DIR, PolicyRetriever, RetrievedChunk
from rag.validator import ValidationResult, validate_answer_against_config


_DOMAIN_EXPANSIONS: dict[str, str] = {
    "fee": "wheeling platform transaction charge GST",
    "fees": "wheeling platform transaction charge GST",
    "charge": "wheeling platform transaction fee surcharge",
    "cap": "daily trade cap CUF installed capacity",
    "limit": "daily trade cap CUF installed capacity",
    "export": "surplus solar export settlement rate 2.57",
    "sell": "surplus solar export settlement rate floor",
    "buy": "domestic consumption slab marginal rate buyer ceiling",
    "slab": "domestic tariff schedule units TGSPDCL",
    "tod": "time of day peak solar hours adjustment",
    "legal": "Telangana P2P framework disclaimer simulation assumption",
    "penalty": "under-injection settlement agreed price retail tariff",
}


@dataclass(frozen=True)
class RAGResponse:
    question: str
    answer: str
    citations: list[str]
    validation: ValidationResult
    attempts: int
    used_rewrites: list[str]
    provider: str
    legal_disclaimer: str
    trace: list[str] = field(default_factory=list)


class _RAGState(TypedDict):
    question: str
    query: str
    attempt: int
    retrieved: list[RetrievedChunk]
    relevant: bool
    rewrites: list[str]
    answer: str
    citations: list[str]
    validation: ValidationResult | None
    trace: list[str]


class AgenticRAG:
    """Self-correcting RAG pipeline: plan -> retrieve -> grade -> rewrite -> synthesize -> validate."""

    def __init__(
        self,
        retriever: PolicyRetriever | None = None,
        tariffs: dict[str, Any] | None = None,
        charges: dict[str, Any] | None = None,
        llm: LLMClient | None = None,
        use_llm: bool | None = False,
        config_dir: Path = CONFIG_DIR,
        data_dir: Path = DATA_DIR,
        relevance_threshold: float = 0.18,
        max_rewrites: int = 2,
    ) -> None:
        if tariffs is None or charges is None:
            loaded = load_all(config_dir)
            tariffs = tariffs or loaded["tariffs"]
            charges = charges or loaded["charges"]
        self.tariffs = tariffs
        self.charges = charges
        self.retriever = retriever or PolicyRetriever.from_data_dir(data_dir)
        self.llm = llm or get_llm_client(use_llm=use_llm)
        self.relevance_threshold = relevance_threshold
        self.max_rewrites = max_rewrites

    @property
    def legal_disclaimer(self) -> str:
        return str(self.charges["metadata"]["legal_disclaimer"])

    def _plan_query(self, state: _RAGState) -> _RAGState:
        cleaned = " ".join(state["question"].strip().split())
        state["query"] = cleaned
        state["trace"].append(f"plan_query: {cleaned!r}")
        return state

    def _retrieve(self, state: _RAGState) -> _RAGState:
        state["attempt"] += 1
        hits = self.retriever.retrieve(state["query"], top_k=3)
        state["retrieved"] = hits
        top_score = hits[0].score if hits else 0.0
        state["trace"].append(
            f"retrieve(attempt={state['attempt']}): {len(hits)} chunk(s), top_score={top_score:.4f}"
        )
        return state

    def _grade_relevance(self, state: _RAGState) -> _RAGState:
        top_score = state["retrieved"][0].score if state["retrieved"] else 0.0
        state["relevant"] = top_score >= self.relevance_threshold
        state["trace"].append(
            f"grade_relevance: relevant={state['relevant']} "
            f"(top_score={top_score:.4f} vs threshold={self.relevance_threshold:.2f})"
        )
        return state

    def _rewrite_query(self, state: _RAGState) -> _RAGState:
        original = state["query"]
        if self.llm.provider_name != "offline-deterministic":
            rewritten = self.llm.generate(
                prompt=(
                    "Rewrite this energy-regulation question into concise search keywords "
                    "for TGERC/DERC/UPERC/KERC P2P solar documents.\n"
                    f"Question: {original}"
                ),
                system_instruction="Return only the rewritten search query, no extra text.",
            )
            rewritten = rewritten or original
        else:
            extras: list[str] = []
            lower = original.lower()
            for key, expansion in _DOMAIN_EXPANSIONS.items():
                if key in lower:
                    extras.append(expansion)
            if not extras:
                extras.append("TGERC domestic tariff wheeling platform fee surplus export cap")
            rewritten = f"{original} {' '.join(extras)}"

        state["query"] = rewritten
        state["rewrites"].append(rewritten)
        state["trace"].append(f"rewrite_query: {rewritten!r}")
        return state

    def _synthesize(self, state: _RAGState) -> _RAGState:
        hits = state["retrieved"]
        citations = sorted({f"{h.chunk.source} [{h.chunk.status}]" for h in hits})
        state["citations"] = citations

        if not hits:
            state["answer"] = (
                "No relevant policy excerpts were found in the local corpus. "
                f"Note: {self.legal_disclaimer}"
            )
            state["trace"].append("synthesize: empty retrieval")
            return state

        context = "\n\n".join(
            f"[{h.chunk.source} | {h.chunk.status}]\n{h.chunk.text}" for h in hits
        )
        if self.llm.provider_name != "offline-deterministic":
            answer = self.llm.generate(
                prompt=(
                    f"Answer the question strictly from the policy excerpts below. "
                    f"Cite sources verbatim and do not invent any INR or percentage figures.\n\n"
                    f"Excerpts:\n{context}\n\nQuestion: {state['question']}"
                ),
                system_instruction=(
                    "You are NeighborGrid's Policy & Tariff Agent. "
                    "Never invent tariff rates. Always note Telangana P2P rules are assumptions."
                ),
            )
            state["answer"] = answer
        else:
            bullets = [f"- ({h.chunk.source}) {h.chunk.text}" for h in hits]
            state["answer"] = (
                f"Grounded answer for: {state['question']}\n"
                + "\n".join(bullets)
                + f"\nDisclaimer: {self.legal_disclaimer}"
            )
        state["trace"].append(f"synthesize: provider={self.llm.provider_name}")
        return state

    def _validate(self, state: _RAGState) -> _RAGState:
        validation = validate_answer_against_config(state["answer"], self.tariffs, self.charges)
        state["validation"] = validation
        state["trace"].append(
            f"validate_yaml: ok={validation.ok}, "
            f"matched={len(validation.matched_figures)}, "
            f"unverified={len(validation.unverified_figures)}"
        )
        return state

    def _should_rewrite(self, state: _RAGState) -> str:
        if state["relevant"] or state["attempt"] > self.max_rewrites:
            return "synthesize"
        return "rewrite_query"

    def ask(self, question: str) -> RAGResponse:
        """Run the self-correcting Agentic RAG graph on `question`."""
        initial: _RAGState = {
            "question": question,
            "query": question,
            "attempt": 0,
            "retrieved": [],
            "relevant": False,
            "rewrites": [],
            "answer": "",
            "citations": [],
            "validation": None,
            "trace": [],
        }

        state = self._run_graph(initial)
        validation = state["validation"] or ValidationResult(ok=False, warnings=["validation skipped"])
        return RAGResponse(
            question=question,
            answer=state["answer"],
            citations=state["citations"],
            validation=validation,
            attempts=state["attempt"],
            used_rewrites=state["rewrites"],
            provider=self.llm.provider_name,
            legal_disclaimer=self.legal_disclaimer,
            trace=state["trace"],
        )

    def _run_graph(self, initial: _RAGState) -> _RAGState:
        try:
            from langgraph.graph import END, StateGraph  # type: ignore[import-not-found]
        except ImportError:
            state = self._plan_query(initial)
            while True:
                state = self._retrieve(state)
                state = self._grade_relevance(state)
                if self._should_rewrite(state) == "synthesize":
                    break
                state = self._rewrite_query(state)
            state = self._synthesize(state)
            state = self._validate(state)
            return state

        graph = StateGraph(_RAGState)
        graph.add_node("plan_query", self._plan_query)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("grade_relevance", self._grade_relevance)
        graph.add_node("rewrite_query", self._rewrite_query)
        graph.add_node("synthesize", self._synthesize)
        graph.add_node("validate", self._validate)

        graph.set_entry_point("plan_query")
        graph.add_edge("plan_query", "retrieve")
        graph.add_edge("retrieve", "grade_relevance")
        graph.add_conditional_edges(
            "grade_relevance",
            self._should_rewrite,
            {"rewrite_query": "rewrite_query", "synthesize": "synthesize"},
        )
        graph.add_edge("rewrite_query", "retrieve")
        graph.add_edge("synthesize", "validate")
        graph.add_edge("validate", END)

        app = graph.compile()
        return app.invoke(initial)
