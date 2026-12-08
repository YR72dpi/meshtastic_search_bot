import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

FIRST_AID_DIR = Path(__file__).resolve().parent.parent / "emergency" / "first-aid"
INDEX_PATH = FIRST_AID_DIR / "cas.json"
INDEX_CACHE_PATH = FIRST_AID_DIR / "tfidf-index.json"

MIN_WORD_LENGTH = 4
# Prefix stemming: "etouffe" and "etouffement" -> "etouff"
STEM_LENGTH = 6
# Fields of the indexed case files: the most meaningful ones
INDEXED_FIELDS = ("titre", "titreCourt", "requetes", "gestes")

_WORD = re.compile(r"\w+")


# ---------------------------------------------------------------------------
# Reading case files
# ---------------------------------------------------------------------------

def _load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def _case_numbers() -> list[int]:
    index = _load_json(INDEX_PATH)
    return [cas["numero"] for niveau in index["niveaux"] for cas in niveau["cas"]]


def _source_fingerprint() -> str:
    digest = hashlib.sha256()
    paths = [INDEX_PATH, *(FIRST_AID_DIR / f"{numero}.json" for numero in _case_numbers())]
    for path in paths:
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _case_text(case: dict) -> str:
    """Indexed text of a case: concatenation of the INDEXED_FIELDS fields."""
    parts = []
    for field in INDEXED_FIELDS:
        value = case.get(field, "")
        parts.extend(value if isinstance(value, list) else [value])
    return " ".join(parts)


# ---------------------------------------------------------------------------
# TF-IDF
# ---------------------------------------------------------------------------

def tokenize(text: str) -> list[str]:
    """Lowercase words, without accents, more than two characters, stemmed."""
    normalized = unicodedata.normalize("NFKD", text.lower())
    ascii_text = "".join(c for c in normalized if not unicodedata.combining(c))
    return [w[:STEM_LENGTH] for w in _WORD.findall(ascii_text) if len(w) >= MIN_WORD_LENGTH]


def _term_frequency(words: list[str]) -> dict[str, float]:
    counts = Counter(words)
    total = len(words) or 1
    return {word: count / total for word, count in counts.items()}


def _norm(vector: dict[str, float]) -> float:
    return math.sqrt(sum(value * value for value in vector.values()))


@lru_cache(maxsize=1)
def _build_index() -> tuple[dict[int, dict[str, float]], dict[str, float]]:
    """Returns (TF-IDF vectors per case, IDF per word)."""
    fingerprint = _source_fingerprint()
    if INDEX_CACHE_PATH.exists():
        cached = _load_json(INDEX_CACHE_PATH)
        if cached["source_fingerprint"] == fingerprint:
            print("[EMERGENCY] Loading the prebuilt TF-IDF index", flush=True)
            vectors = {}
            for numero, vector in cached["vectors"].items():
                vectors[int(numero)] = vector
                print(f"[EMERGENCY] Case {numero} loaded from the TF-IDF index", flush=True)
            return vectors, cached["idf"]

    print("[EMERGENCY] Building the TF-IDF index", flush=True)

    documents = {
        numero: tokenize(_case_text(_load_json(FIRST_AID_DIR / f"{numero}.json")))
        for numero in _case_numbers()
    }

    doc_count = len(documents)
    doc_freq = Counter(word for words in documents.values() for word in set(words))
    idf = {
        word: math.log((1 + doc_count) / (1 + freq)) + 1
        for word, freq in doc_freq.items()
    }

    vectors = {}
    for numero, words in documents.items():
        vectors[numero] = {
            w: tf * idf[w] for w, tf in _term_frequency(words).items()
        }
        print(f"[EMERGENCY] Case {numero} indexed", flush=True)

    cache = {
        "source_fingerprint": fingerprint,
        "vectors": vectors,
        "idf": idf,
    }
    temporary_path = INDEX_CACHE_PATH.with_suffix(".tmp")
    temporary_path.write_text(json.dumps(cache), encoding="utf-8")
    if INDEX_CACHE_PATH.exists():
        INDEX_CACHE_PATH.unlink()
    temporary_path.replace(INDEX_CACHE_PATH)

    return vectors, idf


def find_case(query: str) -> int | None:
    """Number of the case closest to the query (cosine similarity), or None."""
    vectors, idf = _build_index()

    words = [w for w in tokenize(query) if w in idf]
    if not words:
        return None
    query_vector = {w: tf * idf[w] for w, tf in _term_frequency(words).items()}
    query_norm = _norm(query_vector)

    best_case, best_score = None, 0.0
    for numero, vector in vectors.items():
        dot = sum(weight * vector.get(word, 0.0) for word, weight in query_vector.items())
        score = dot / (query_norm * _norm(vector)) if dot else 0.0
        if score > best_score:
            best_case, best_score = numero, score

    print(f"[EMERGENCY] Case {best_case} (score {best_score:.3f})", flush=True)
    return best_case


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------

def get_cas_gestes(numero: int) -> str:
    """Returns the steps for the requested case, numbered one per line."""
    gestes = _load_json(FIRST_AID_DIR / f"{numero}.json")["gestes"]
    return "\n".join(f"{index}. {geste}" for index, geste in enumerate(gestes, start=1))
