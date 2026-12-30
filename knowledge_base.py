import hashlib
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from threading import RLock

ROOT = Path(__file__).resolve().parent
KNOWLEDGE = ROOT / "knowledge"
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


def semantic(query, role, blocks):
    model, client = backend()
    version = hashlib.sha256(repr((MODEL, blocks)).encode()).hexdigest()
    collection = client.get_or_create_collection(
        "nexus_" + role, embedding_function=None, metadata={"hnsw:space": "cosine"}
    )
    if versions.get(role) != version:
        vectors = model.encode(blocks, normalize_embeddings=True)
        ids = [str(i) for i in range(len(blocks))]
        stale = set(collection.get(include=[])["ids"]) - set(ids)
        if stale:
            collection.delete(ids=list(stale))
        collection.upsert(ids=ids, embeddings=vectors.tolist(), documents=blocks)
        versions[role] = version
    vector = model.encode([query], normalize_embeddings=True)
    results = collection.query(
        query_embeddings=vector.tolist(), n_results=min(4, len(blocks))
    )
    return [doc for doc in results["documents"][0] if doc in blocks]


def retrieve_context(query, role):
    with lock:
        role = "admin" if role == "admin" else "user"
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
        if not blocks:
            return "No knowledge available."
        if re.search(r"paise? (wapas|vapas)|refund", query, re.I):
            query += " return policy refund"
        try:
            return "\n\n".join(semantic(query, role, blocks))
        except Exception as exc:
            logging.warning("Semantic retrieval unavailable: %s", type(exc).__name__)
            words = set(re.findall(r"\w+", query.lower()))

            def score(text):
                return len(words.intersection(re.findall(r"\w+", text.lower())))

            return (
                "\n\n".join(sorted(filter(score, blocks), key=score, reverse=True)[:4])
                or "Use available tools."
            )


if __name__ == "__main__":
    from sentence_transformers import SentenceTransformer

    SentenceTransformer(MODEL)
    for role in ["user", "admin"]:
        print(
            role,
            retrieve_context("Can I send back an unused purchase?", role).splitlines()[
                0
            ],
        )
        assert role in versions
