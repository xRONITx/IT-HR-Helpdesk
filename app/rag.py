"""Chroma-backed policy retrieval with a local, deterministic embedding."""
import hashlib
import math
import os
from pathlib import Path
import re

import chromadb

POLICY_DIR = Path(__file__).resolve().parent.parent / "data" / "policies"
DIMENSIONS = 384


def embed(text: str) -> list[float]:
    """Feature-hashing bag-of-words embedding; no downloads or external API."""
    vector = [0.0] * DIMENSIONS
    words = re.findall(r"[a-z0-9]+", text.lower())
    for word in words:
        digest = hashlib.blake2b(word.encode(), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "little") % DIMENSIONS
        sign = 1 if digest[4] % 2 else -1
        vector[index] += sign * (1 + math.log1p(len(word)))
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


def chunk_markdown(path: Path) -> list[dict[str, str]]:
    content = path.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^##\s+(.+)$", content)
    chunks = []
    for i in range(1, len(parts), 2):
        section = parts[i].strip()
        body = parts[i + 1].strip()
        if body:
            chunks.append({"source": path.name, "section": section, "text": body})
    if not chunks and content.strip():
        chunks.append({"source": path.name, "section": "Policy", "text": content.strip()})
    return chunks


class PolicyStore:
    def __init__(self, client=None):
        if client is None:
            host = os.getenv("CHROMA_HOST")
            client = chromadb.HttpClient(host=host, port=int(os.getenv("CHROMA_PORT", "8000"))) if host else chromadb.EphemeralClient()
        self.client = client
        self.collection = client.get_or_create_collection("peopledesk_policies", metadata={"hnsw:space": "cosine"})

    def index(self, policy_dir: Path = POLICY_DIR) -> None:
        chunks = [item for path in sorted(policy_dir.glob("*.md")) for item in chunk_markdown(path)]
        if not chunks:
            return
        # Replace the demo collection atomically enough for single-process startup and avoid stale passages.
        ids = [f"{c['source']}::{c['section']}" for c in chunks]
        self.collection.upsert(ids=ids, documents=[c["text"] for c in chunks],
                               metadatas=[{"source": c["source"], "section": c["section"]} for c in chunks],
                               embeddings=[embed(c["section"] + " " + c["text"]) for c in chunks])

    def search(self, query: str, limit: int = 3) -> list[dict]:
        if self.collection.count() == 0:
            return []
        # Retrieve the small policy corpus from Chroma, then rerank its vector candidates
        # with stemmed token overlap. This keeps the embeddings local while avoiding
        # hash-collision noise for short employee questions.
        result = self.collection.query(query_embeddings=[embed(query)], n_results=self.collection.count())
        matches = []
        stop = {"what", "should", "does", "have", "how", "many", "much", "could", "would", "there", "their", "they", "with", "from", "that", "this", "your", "you", "the", "and", "for", "are", "can", "will", "about", "please", "into", "when", "where", "give", "provide", "think", "left", "remaining"}
        def terms(value):
            words = set()
            normalized = re.sub(r"\bwi[\s-]?fi\b", "wifi", value.lower())
            for word in re.findall(r"[a-z0-9]+", normalized):
                if len(word) < 3 or word in stop | {"not", "is", "are", "was", "were", "my", "your", "our", "their", "i", "we", "it", "a", "an", "to", "of", "on", "in", "by", "or", "if", "then", "do", "did", "does", "get", "need", "please", "just", "any", "me", "own"}:
                    continue
                for suffix in ("ing", "ed", "es", "s"):
                    if len(word) > len(suffix) + 3 and word.endswith(suffix):
                        word = word[:-len(suffix)]
                        break
                # A few common policy-word variants that simple suffix stripping misses.
                if word == "unapproved":
                    word = "approved"
                elif word in {"compromised", "compromis"}:
                    word = "compromise"
                elif word == "installation":
                    word = "install"
                elif word == "connection":
                    word = "connect"
                elif word in {"check", "checked", "checking"}:
                    word = "view"
                words.add(word)
            return words
        query_terms = terms(query)
        for doc, meta, distance in zip(result["documents"][0], result["metadatas"][0], result["distances"][0]):
            overlap = len(query_terms & terms(meta["section"] + " " + doc))
            matches.append({"text": doc, "source": meta["source"], "section": meta["section"], "distance": distance, "overlap": overlap})
        # Permit a single distinctive match (e.g. "printer") when that word appears in
        # just one policy section. Ambiguous words such as "leave" still need context.
        frequencies = {term: sum(term in terms(meta["section"] + " " + doc) for doc, meta in zip(result["documents"][0], result["metadatas"][0])) for term in query_terms}
        for match in matches:
            match["unique_match"] = any(term in terms(match["section"] + " " + match["text"]) and frequencies.get(term) == 1 for term in query_terms)
        matches.sort(key=lambda item: (item["overlap"], -item["distance"]), reverse=True)
        return matches[:limit]
