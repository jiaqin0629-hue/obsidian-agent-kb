#!/usr/bin/env python3
"""FastAPI RAG Search Server - standalone service for Obsidian knowledge base."""

import os
import logging
from pathlib import Path
from typing import Optional

import chromadb
from chromadb.config import Settings
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

# ---------- configuration ----------
VAULT_PATH = os.environ.get("VAULT_PATH", "/mnt/d/Obsidian/AgentKB")
CHROMA_PERSIST = os.environ.get("CHROMA_PERSIST", str(Path.home() / "obsidian-rag" / "chroma_db"))
COLLECTION_NAME = os.environ.get("COLLECTION_NAME", "obsidian_notes")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-zh")
PORT = int(os.environ.get("PORT", "8765"))

# ---------- embedding function ----------
_embed_fn = None


def load_embedding_model():
    global _embed_fn
    if _embed_fn is not None:
        return _embed_fn
    from sentence_transformers import SentenceTransformer
    log.info("Loading embedding model %s …", EMBEDDING_MODEL)
    model = SentenceTransformer(EMBEDDING_MODEL)
    _embed_fn = lambda texts: model.encode(texts, show_progress_bar=False, convert_to_numpy=True).tolist()
    log.info("Embedding model loaded.")
    return _embed_fn


# ---------- client init ----------
def get_client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=CHROMA_PERSIST, settings=Settings(anonymized_telemetry=False))


def get_collection(client: chromadb.ClientAPI):
    return client.get_collection(name=COLLECTION_NAME)


# ---------- FastAPI app ----------
app = FastAPI(
    title="Obsidian RAG Search",
    description="Semantic search over Obsidian vault notes",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/search")
def search(
    q: str = Query(..., min_length=1, description="Search query"),
    top_k: int = Query(5, ge=1, le=20, description="Number of results"),
):
    """Semantic search endpoint. Returns matching note chunks with scores."""
    try:
        client = get_client()
        coll = get_collection(client)

        # generate embedding for query
        embed_fn = load_embedding_model()
        query_embedding = embed_fn([q])

        # query chroma
        results = coll.query(
            query_embeddings=query_embedding,
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )

        hits = []
        metas = results["metadatas"]
        # chroma 1.5+ returns metadatas as [[{...}, ...]] - handle both shapes
        if metas and isinstance(metas[0], list):
            metas = metas[0]
        for i in range(len(results["ids"][0])):
            dist = results["distances"][0][i]
            meta = metas[i] if metas else {}
            hits.append({
                "file": meta.get("file", "unknown"),
                "title": meta.get("title", "(untitled)"),
                "chunk_index": meta.get("chunk_index", 0),
                "content": results["documents"][0][i],
                "distance": round(dist, 4),
                "score": round(1.0 - dist, 4),
            })

        return {
            "query": q,
            "top_k": top_k,
            "count": len(hits),
            "results": hits,
        }

    except Exception as e:
        log.error("Search error: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
def health():
    return {"status": "ok", "vault": VAULT_PATH, "collection": COLLECTION_NAME}


@app.get("/stats")
def stats():
    try:
        client = get_client()
        coll = get_collection(client)
        count = coll.count()
        return {"total_chunks": count, "vault": VAULT_PATH}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    log.info("Starting server on port %d …", PORT)
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")