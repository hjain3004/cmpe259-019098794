"""Optional semantic matching for invoice line descriptions."""
from functools import lru_cache
import math
import re

MODEL = 'sentence-transformers/all-MiniLM-L6-v2'
# Development comparison: grass seed / fescue 0.446; fertilizer 0.361.
THRESHOLD = 0.42


@lru_cache(maxsize=1)
def load_model():
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(MODEL, device='cpu', local_files_only=True)
    except (ImportError, OSError, RuntimeError):
        return None


def semantic_matches(query: str, descriptions: list[str]) -> list[tuple[int, float]]:
    model = load_model()
    if model is None or not descriptions:
        return []
    # Require an explicitly requested weight to match; similarity alone can
    # confuse different bag sizes.
    words = {'one': '1', 'two': '2', 'three': '3', 'four': '4', 'five': '5', 'ten': '10'}
    normalized = re.sub(r'\b(one|two|three|four|five|ten)[-\s]+(?=pounds?\b)',
                        lambda m: words[m.group(1).lower()] + ' ', query, flags=re.I)
    weight = re.search(r'\b(\d+)\s*(?:lb|lbs|pounds?)\b', normalized, re.I)
    meaning = normalized.strip() or query
    vectors = model.encode([meaning, *descriptions], normalize_embeddings=True, show_progress_bar=False)
    q = vectors[0]
    def cosine(a, b):
        numerator = sum(float(x) * float(y) for x, y in zip(a, b))
        denom = math.sqrt(sum(float(x)**2 for x in a) * sum(float(y)**2 for y in b))
        return numerator / denom if denom else 0.0
    ranked = []
    for i, (description, vector) in enumerate(zip(descriptions, vectors[1:])):
        if weight and not re.search(r'\b' + re.escape(weight.group(1)) + r'\s*(?:lb|lbs|pounds?)\b', description, re.I):
            continue
        score = cosine(q, vector)
        if score >= THRESHOLD:
            ranked.append((i, score))
    return sorted(ranked, key=lambda item: (-item[1], item[0]))
