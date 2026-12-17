"""
Semantic text-similarity ranking for Agent3.

Agent1 already turns every image into structured text (category, tags,
dominant colors) via its CLIP/Gemini/Ollama hybrid -- so Agent3 doesn't
need to re-analyze image pixels at all. It compares TEXT to TEXT: a
"context query" built from Agent2's context_brief against a short
pseudo-caption built per image, using a small free sentence-embedding
model (all-MiniLM-L6-v2 -- ~80MB, MIT-licensed, no API key, fast enough
on CPU for a library of hundreds of images).

Loaded lazily and cached at process level, same pattern as
integrations/clip_labeler.py: importing this module must stay cheap so
MOCK_MODE runs keep working without the model (or even the
sentence-transformers package) installed.
"""

from functools import lru_cache

from utils.logger import get_logger

logger = get_logger("SemanticRanker")

MODEL_NAME = "all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def _load_model():
    """Loaded once per process and cached -- mirrors
    integrations/clip_labeler.py's _load_model. The import is INSIDE this
    function, not at module level, so agents/agent3_context_selector.py
    can be imported (and its keyword-only fallback path can run) even if
    sentence-transformers isn't installed."""
    from sentence_transformers import SentenceTransformer

    logger.info(f"Loading sentence-transformer model '{MODEL_NAME}' (first call only)...")
    return SentenceTransformer(MODEL_NAME)


def semantic_similarities(query: str, documents: list[str]) -> list[float]:
    """Returns one cosine similarity per document, in the same order as
    `documents`, each clamped to [0, 1] (negative cosine similarity just
    means 'unrelated', not a meaningful negative signal here -- clamping
    keeps the combination with the keyword score in agents/agent3_context_selector.py
    well-behaved).

    Raises whatever the underlying model raises (ImportError if the
    package isn't installed, network/HF errors on first-time model
    download, etc.) -- the caller (agent3) is responsible for catching
    this and falling back to keyword-only scoring; this function stays
    simple and just does the actual embedding + similarity math."""
    from sentence_transformers import util

    model = _load_model()
    query_embedding = model.encode(query, convert_to_tensor=True)
    doc_embeddings = model.encode(documents, convert_to_tensor=True)

    scores = util.cos_sim(query_embedding, doc_embeddings)[0]
    return [max(0.0, float(s)) for s in scores]
