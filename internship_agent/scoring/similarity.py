"""Semantic similarity: pure-Python TF-IDF by default, optional MiniLM embeddings."""
from __future__ import annotations

import logging
import math
import re
from collections import Counter

from ..textutil import ascii_lower

log = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z][a-z0-9+#.\-]*")
STOPWORDS = frozenset(
    """
    the and for with you your our their they them this that these those are is was were
    will would can could should have has had not but from into about over under more most
    than then also all any each other some such only own same very just too can may might
    must shall of to in on at by as or an a we us who whom which what when where why how
    if while during before after above below up down out off again further once here there
    be been being do does did doing i me my myself he him his she her its it who will we
    job role work working team teams company companies candidate candidates experience
    experienced years year strong good great ability able skills skill including etc via
    across within without using use used new well like get make making help please apply
    position positions opportunity opportunities hiring join looking seek seeking
    """.split()
)
_SHORT_KEEP = {"c", "r", "ml", "ai", "js", "go", "c#", "ui", "ux", "qa"}
_TFIDF_GAIN = 4.5
_EMBED_GAIN = 1.5


def tokenize(text: str) -> list[str]:
    out: list[str] = []
    for tok in _TOKEN_RE.findall(ascii_lower(text or "")):
        tok = tok.strip(".-")
        if not tok or tok in STOPWORDS:
            continue
        if len(tok) < 2 and tok not in _SHORT_KEEP:
            continue
        if tok.isdigit():
            continue
        out.append(tok)
    return out


class SimilarityEngine:
    """Scores a job text against the profile text.

    Backends:
      * ``tfidf``      — zero-dependency, deterministic, works fully offline.
      * ``embeddings`` — sentence-transformers MiniLM if installed (optional).
    """

    def __init__(self, profile_text: str, mode: str = "auto", model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        self.profile_text = (profile_text or "")[:6000]
        self.backend = "tfidf"
        self.embeddings_error = ""
        self._model = None
        self._profile_emb = None
        self._doc_embs = None

        if mode != "off" and self.profile_text.strip():
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore

                model = SentenceTransformer(model_name, device="cpu")
                self._profile_emb = model.encode(
                    [self.profile_text[:3500]], normalize_embeddings=True, show_progress_bar=False
                )[0]
                self._model = model
                self.backend = "embeddings"
            except Exception as exc:  # ImportError, download fail, etc.
                self.embeddings_error = str(exc)[:200]
                if mode == "on":
                    log.warning("Embeddings requested but unavailable (%s); falling back to TF-IDF", self.embeddings_error)
                else:
                    log.info("Embeddings unavailable; using TF-IDF (%s)", self.embeddings_error)

        self._profile_tf = Counter(tokenize(self.profile_text))
        self._idf: dict[str, float] = {}
        self._default_idf = 1.0
        self._q_vec: dict[str, float] = {}
        self._q_norm = 1.0
        self._doc_vecs: list[dict[str, float]] = []

    # ------------------------------------------------------------------
    def prepare(self, docs: list[str]) -> None:
        """Fit TF-IDF corpus / precompute doc embeddings for a batch of jobs."""
        if self.backend == "embeddings" and self._model is not None:
            try:
                texts = [(d or "")[:3200] for d in docs]
                if texts:
                    self._doc_embs = self._model.encode(
                        texts, batch_size=16, normalize_embeddings=True,
                        show_progress_bar=False,
                    )
                return
            except Exception as exc:
                log.warning("Embedding batch failed (%s); falling back to TF-IDF", exc)
                self.backend = "tfidf"
                self._model = None
                self._doc_embs = None

        token_lists = [tokenize((d or "")[:4500]) for d in docs]
        n_docs = max(1, len(token_lists))
        df: Counter[str] = Counter()
        for toks in token_lists:
            df.update(set(toks))
        self._idf = {t: math.log((n_docs + 1) / (c + 1)) + 1.0 for t, c in df.items()}
        self._default_idf = math.log(n_docs + 1) + 1.0

        q_vec: dict[str, float] = {}
        for tok, count in self._profile_tf.items():
            q_vec[tok] = (1.0 + math.log(count)) * self._idf.get(tok, self._default_idf)
        self._q_vec = q_vec
        self._q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

        self._doc_vecs = []
        for toks in token_lists:
            tf = Counter(toks)
            vec = {
                tok: (1.0 + math.log(c)) * self._idf.get(tok, self._default_idf)
                for tok, c in tf.items()
            }
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self._doc_vecs.append({t: v / norm for t, v in vec.items()})

    # ------------------------------------------------------------------
    def _tfidf_from_vec(self, doc_vec: dict[str, float], doc_norm: float = 1.0) -> float:
        if not self._q_vec or not doc_vec:
            return 0.0
        dot = sum(w * doc_vec.get(tok, 0.0) for tok, w in self._q_vec.items())
        cos = (dot / self._q_norm) / (doc_norm or 1.0)
        return max(0.0, min(1.0, cos * _TFIDF_GAIN))

    def _ensure_query(self) -> None:
        if self._q_vec or not self._profile_tf:
            return
        self._q_vec = {
            tok: (1.0 + math.log(count)) * self._idf.get(tok, self._default_idf)
            for tok, count in self._profile_tf.items()
        }
        self._q_norm = math.sqrt(sum(v * v for v in self._q_vec.values())) or 1.0

    def _tfidf_from_text(self, text: str) -> float:
        self._ensure_query()
        toks = tokenize((text or "")[:4500])
        if not toks:
            return 0.0
        tf = Counter(toks)
        vec = {
            tok: (1.0 + math.log(c)) * self._idf.get(tok, self._default_idf)
            for tok, c in tf.items()
        }
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return self._tfidf_from_vec(vec, norm)

    # ------------------------------------------------------------------
    def score(self, text: str, index: int | None = None) -> float:
        """Return a 0..1 similarity score for a job text (or prepared index)."""
        if self.backend == "embeddings" and self._profile_emb is not None:
            try:
                if index is not None and self._doc_embs is not None:
                    cos = float(self._doc_embs[index] @ self._profile_emb)
                else:
                    emb = self._model.encode(
                        [(text or "")[:3200]], normalize_embeddings=True,
                        show_progress_bar=False,
                    )[0]
                    cos = float(emb @ self._profile_emb)
                return max(0.0, min(1.0, cos * _EMBED_GAIN))
            except Exception as exc:  # pragma: no cover - runtime safety
                log.warning("Embedding score failed (%s); falling back to TF-IDF", exc)
                self.backend = "tfidf"
        if index is not None and 0 <= index < len(self._doc_vecs):
            return self._tfidf_from_vec(self._doc_vecs[index])
        return self._tfidf_from_text(text)
