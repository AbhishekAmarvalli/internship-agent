"""Optional local LLM explanation via TinyLlama (llama-cpp-python). Off by default."""
from __future__ import annotations

import logging

from ..config import Config
from ..models import Job, Match, Profile

log = logging.getLogger(__name__)

_MAX_PROMPT_CHARS = 1800


class LlmExplainer:
    def __init__(self, cfg: Config) -> None:
        self._llm = None
        self.available = False
        self.error = ""
        if not cfg.llm.enabled:
            return
        if not cfg.llm_model_path.exists():
            self.error = f"model file not found: {cfg.llm_model_path}"
            return
        try:
            from llama_cpp import Llama  # type: ignore

            self._llm = Llama(
                model_path=str(cfg.llm_model_path),
                n_ctx=2048,
                n_threads=2,
                verbose=False,
            )
            self.available = True
        except Exception as exc:
            self.error = str(exc)[:200]
            log.warning("LLM unavailable: %s", self.error)

    def explain(self, profile: Profile, job: Job, match: Match) -> str:
        if not self.available or self._llm is None:
            return ""
        prompt = (
            "<|system|>\nYou are a concise internship advisor. Reply in 2 short sentences. "
            "Explain why this internship fits the candidate and name one skill to learn.\n"
            f"<|user|>\nCandidate skills: {', '.join(profile.skills[:20])}\n"
            f"Top projects: {', '.join(p.get('name', '') for p in profile.projects[:5])}\n"
            f"Job: {job.title} at {job.company}\n"
            f"Job description: {job.description[:900]}\n"
            f"Matched skills: {', '.join(match.breakdown.get('matched_skills', [])[:8])}\n"
            f"Missing skills: {', '.join(match.gaps[:5])}\n"
            "<|assistant|>\n"
        )[: _MAX_PROMPT_CHARS + 400]
        try:
            result = self._llm(
                prompt,
                max_tokens=90,
                temperature=0.2,
                stop=["<|user|>", "</s>", "\n\n\n"],
            )
            text = (result["choices"][0]["text"] or "").strip()
            return " ".join(text.split())[:400]
        except Exception as exc:  # pragma: no cover - optional feature
            log.warning("LLM explanation failed: %s", exc)
            return ""
