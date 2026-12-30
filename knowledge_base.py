import hashlib
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from threading import RLock

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
KNOWLEDGE = ROOT / "knowledge"
settings = dotenv_values(
    ROOT / (".env.test" if os.getenv("NEXUS_TEST") == "1" else ".env")
)
TOP_K = max(1, min(20, int(os.getenv("RAG_TOP_K", settings.get("RAG_TOP_K", "4")))))
MIN_SCORE = max(
    0.0,
    min(1.0, float(os.getenv("RAG_MIN_SCORE", settings.get("RAG_MIN_SCORE", "0.32")))),
)
lock = RLock()
versions = {}
MODEL = "sentence-transformers/all-MiniLM-L6-v2"


@lru_cache
def backend():
    os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
    import chromadb
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(MODEL, local_files_only=True, device="cpu")
    return model, chromadb.PersistentClient(path=str(ROOT / "vector_db"))


def index_blocks(role, blocks):
    model, client = backend()
    version = hashlib.sha256(repr((MODEL, blocks)).encode()).hexdigest()
    collection = client.get_or_create_collection(
        "nexus_" + role, embedding_function=None, metadata={"hnsw:space": "cosine"}
    )
    if versions.get(role) != version or collection.count() != len(blocks):
        vectors = model.encode(blocks, normalize_embeddings=True) if blocks else None
        ids = [str(i) for i in range(len(blocks))]
        stale = set(collection.get(include=[])["ids"]) - set(ids)
        if stale:
            collection.delete(ids=list(stale))
        if ids:
            collection.upsert(
                ids=ids,
                embeddings=vectors.tolist(),
                documents=blocks,
                metadatas=[{"role": role} for _ in ids],
            )
        versions[role] = version
    return model, collection


def semantic(query, role, blocks):
    model, collection = index_blocks(role, blocks)
    vector = model.encode([query], normalize_embeddings=True)
    results = collection.query(
        query_embeddings=vector.tolist(),
        where={"role": role},
        n_results=min(TOP_K, len(blocks)),
    )
    return [
        doc
        for doc, distance in zip(results["documents"][0], results["distances"][0])
        if doc in blocks and 1 - distance >= MIN_SCORE
    ]


def read_blocks(role):
    blocks = []
    for path in sorted(KNOWLEDGE.glob("*.txt")):
        if path.is_symlink() or (
            role != "admin" and path.name.lower().startswith("admin")
        ):
            continue
        for paragraph in path.read_text(encoding="utf-8").split("\n\n"):
            blocks.extend(
                paragraph[i : i + 800]
                for i in range(0, len(paragraph), 720)
                if paragraph[i : i + 800].strip()
            )
    return list(dict.fromkeys(b.strip() for b in blocks))


def refresh():
    with lock:
        for role in ("user", "admin"):
            index_blocks(role, read_blocks(role))


def retrieve_context(query, role):
    with lock:
        role = "admin" if role == "admin" else "user"
        blocks = read_blocks(role)
        if not blocks:
            if role in versions or (ROOT / "vector_db").exists():
                try:
                    index_blocks(role, [])
                except Exception:
                    logging.warning("Index cleanup deferred")
            return "No knowledge available."
        if re.search(r"paise? (wapas|vapas)|refund", query, re.I):
            query += " return policy refund"
        try:
            return (
                "\n\n".join(semantic(query, role, blocks)) or "No matching knowledge."
            )
        except Exception as exc:
            logging.warning("Semantic retrieval unavailable: %s", type(exc).__name__)
            words = set(re.findall(r"\w{3,}", query.lower())) - set(
                "the this that how what when who where why can does for from are and with about please tell your have you was any".split()
            )

            def score(text):
                return len(words.intersection(re.findall(r"\w+", text.lower())))

            return (
                "\n\n".join(
                    sorted(filter(score, blocks), key=score, reverse=True)[:TOP_K]
                )
                or "No matching knowledge."
            )


if __name__ == "__main__":
    from sentence_transformers import SentenceTransformer

    SentenceTransformer(MODEL)
    refresh()
    print("Role indexes synchronized.")
