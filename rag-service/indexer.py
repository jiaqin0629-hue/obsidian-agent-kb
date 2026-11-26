#!/usr/bin/env python3
"""Obsidian RAG Indexer - watches a vault and maintains a Chroma vector store."""

import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Optional, Callable

import chromadb
from chromadb.config import Settings
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

# ---------- configuration ----------
VAULT_PATH = os.environ.get("VAULT_PATH", "/mnt/d/Obsidian/AgentKB")
CHROMA_PERSIST = os.environ.get("CHROMA_PERSIST", str(Path.home() / "obsidian-rag" / "chroma_db"))
COLLECTION_NAME = os.environ.get("COLLECTION_NAME", "obsidian_notes")
CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", "800"))
CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", "100"))
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-zh")

# ---------- embedding function ----------
_embed_fn: Optional[Callable[[list[str]], list[list[float]]]] = None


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


# ---------- chunking ----------
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)


def chunk_note(text: str, max_chunk: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[dict]:
    """Return list of dicts with 'title' and 'content' keys."""
    # Split by headings
    sections: list[tuple[Optional[str], str]] = []
    last_end = 0
    
    for m in _HEADING_RE.finditer(text):
        title = m.group(2).strip()
        snippet = text[last_end:m.start()]
        if snippet.strip():
            sections.append((None, snippet.strip()))
        sections.append((title, ""))
        last_end = m.end()
    
    tail = text[last_end:]
    if tail.strip():
        sections.append((None, tail.strip()))
    
    # Build chunks
    chunks: list[dict] = []
    current_title = ""
    current_content = ""
    
    for title, content in sections:
        if title:
            if current_content.strip():
                full = f"# {current_title}\n{current_content}".strip()
                chunks.append({"title": current_title, "content": full})
            current_title = title
            current_content = ""
        else:
            current_content += ("\n\n" + content) if current_content else content
    
    if current_content.strip():
        full = f"# {current_title}\n{current_content}".strip()
        chunks.append({"title": current_title or "(untitled)", "content": full})
    
    # Split oversized chunks
    final: list[dict] = []
    for chunk in chunks:
        text_block = chunk["content"]
        if len(text_block) <= max_chunk:
            final.append(chunk)
            continue
        start = 0
        while start < len(text_block):
            end = start + max_chunk
            segment = text_block[start:end]
            break_at = segment.rfind("\n\n", 0, max_chunk)
            if break_at > max_chunk * 0.5:
                segment = text_block[start:start + break_at + 2]
            final.append({"title": chunk["title"], "content": segment})
            start += max_chunk - overlap
    
    return final


# ---------- document hash ----------
def _file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()[:16]


# ---------- client init ----------
def get_client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=CHROMA_PERSIST, settings=Settings(anonymized_telemetry=False))


def get_collection(client: chromadb.ClientAPI) -> chromadb.Collection:
    return client.get_or_create_collection(name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"})


# ---------- indexer class ----------
class Indexer:
    def __init__(self):
        self.client = get_client()
        self.coll = get_collection(self.client)
        self._file_state: dict[str, str] = {}
        self._load_state()
        log.info("Chroma collection %r has %d documents", COLLECTION_NAME, self.coll.count())

    def _state_path(self) -> Path:
        return Path(CHROMA_PERSIST) / "indexer_state.json"

    def _load_state(self):
        sp = self._state_path()
        if sp.exists():
            try:
                self._file_state = json.loads(sp.read_text())
                log.info("Loaded state for %d files.", len(self._file_state))
            except Exception as e:
                log.warning("Could not load state: %s", e)
                self._file_state = {}

    def _save_state(self):
        self._state_path().write_text(json.dumps(self._file_state))

    def _rel(self, p: Path) -> str:
        return str(p.relative_to(VAULT_PATH))

    def _chunk_id(self, rel: str, idx: int) -> str:
        return f"{rel}::{idx}"

    def index_file(self, path: Path):
        rel = self._rel(path)
        new_hash = _file_hash(path)
        old_hash = self._file_state.get(rel)
        if old_hash == new_hash:
            return
        text = path.read_text(encoding="utf-8", errors="replace")
        chunks = chunk_note(text)
        if not chunks:
            return
        ids_to_del = [self._chunk_id(rel, i) for i in range(len(chunks))]
        existing = set(self.coll.get(ids=ids_to_del)["ids"]) if ids_to_del else set()
        if existing:
            self.coll.delete(ids=list(existing))
        
        docs = [c["content"] for c in chunks]
        titles = [c["title"] for c in chunks]
        embed_fn = load_embedding_model()
        embeds = embed_fn(docs)
        
        self.coll.add(
            ids=[self._chunk_id(rel, i) for i in range(len(chunks))],
            documents=docs,
            metadatas=[
                {
                    "file": rel,
                    "chunk_index": i,
                    "total_chunks": len(chunks),
                    "title": titles[i] or "(untitled)",
                }
                for i in range(len(chunks))
            ],
            embeddings=embeds,
        )
        self._file_state[rel] = new_hash
        self._save_state()
        log.info("Indexed %d chunks from %s", len(chunks), rel)

    def delete_file(self, path: Path):
        rel = self._rel(path)
        h = self._file_state.pop(rel, None)
        if not h:
            return
        existing = self.coll.get(where={"file": rel}, include=["ids"])
        if existing["ids"]:
            self.coll.delete(ids=existing["ids"])
        self._save_state()
        log.info("Deleted index for %s", rel)

    def index_all(self):
        md_files = sorted(Path(VAULT_PATH).rglob("*.md"))
        log.info("Full re-index: %d .md files found", len(md_files))
        for f in md_files:
            try:
                self.index_file(f)
            except Exception as e:
                log.error("Failed to index %s: %s", f, e)
        log.info("Full re-index complete. State has %d entries.", len(self._file_state))


# ---------- watchdog handler ----------
class VaultHandler(FileSystemEventHandler):
    def __init__(self, indexer: Indexer):
        self.idx = indexer

    def on_created(self, event: FileSystemEvent):
        if not event.is_directory and event.src_path.endswith(".md"):
            log.info("NEW: %s", event.src_path)
            self.idx.index_file(Path(event.src_path))

    def on_modified(self, event: FileSystemEvent):
        if not event.is_directory and event.src_path.endswith(".md"):
            log.info("MODIFIED: %s", event.src_path)
            self.idx.index_file(Path(event.src_path))

    def on_deleted(self, event: FileSystemEvent):
        if not event.is_directory and event.src_path.endswith(".md"):
            log.info("DELETED: %s", event.src_path)
            self.idx.delete_file(Path(event.src_path))


# ---------- CLI ----------
def cmd_index_all():
    idx = Indexer()
    idx.index_all()


def cmd_watch():
    idx = Indexer()
    idx.index_all()
    observer = Observer()
    handler = VaultHandler(idx)
    observer.schedule(handler, VAULT_PATH, recursive=True)
    log.info("Watching %s … (Ctrl+C to stop)", VAULT_PATH)
    observer.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("Stopping watcher.")
        observer.stop()
    observer.join()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "watch":
        cmd_watch()
    else:
        cmd_index_all()