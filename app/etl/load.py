"""Versioned, validated Chroma snapshots for the legal corpus."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

from app.config import settings

ENCODER = "chroma-onnx-all-MiniLM-L6-v2"
FORMAT = "legal-v2"
ACTIVE_STATUSES = ("unknown", "en_vigueur", "modifie")


class LegalDocumentLoader:
    AUDIT_LOG_FILE = "etl_runs.json"

    def __init__(self, persist_directory=None, processed_data_dir=None, collection_name=None,
                 *, create=False, embedding_function=None):
        self.processed_data_dir = Path(processed_data_dir or settings.processed_data_dir)
        self.collection_name = collection_name or settings.chroma_collection
        self.encoder = embedding_function if embedding_function is not None else DefaultEmbeddingFunction()
        self.client = chromadb.PersistentClient(
            path=str(persist_directory or settings.chromadb_persist_dir),
            settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False),
        )
        metadata = {"schema": FORMAT, "encoder": ENCODER}
        if create:
            self.collection = self.client.get_or_create_collection(
                self.collection_name, metadata=metadata, configuration={"hnsw": {"space": "cosine"}},
                embedding_function=self.encoder,
            )
        else:
            self.collection = self.client.get_collection(
                self.collection_name, embedding_function=self.encoder,
            )
        if any((self.collection.metadata or {}).get(key) != val for key, val in metadata.items()):
            raise ValueError("Cette collection doit être reconstruite dans un nouvel index.")

    @staticmethod
    def _entry(article):
        metadata = {key: value for key, value in article.to_dict().items()
                    if value is not None and key not in {"keywords", "content", "extracted_at"}}
        return article.content, metadata

    def load_articles(self, articles, force_update=False):
        target = {article.source_id: self._entry(article) for article in articles}
        if not target or len(target) != len(articles):
            raise ValueError("Le corpus est vide ou contient des identifiants ambigus.")
        previous, _ = self._snapshot()
        if previous and target != previous:
            raise ValueError("Le corpus a changé. Construisez une nouvelle collection et conservez celle-ci pour le retour arrière.")
        write = list(target) if force_update else [key for key in target if key not in previous]
        self._upsert(target, write)
        observed, snapshot_hash = self._snapshot()
        if target != observed:
            raise RuntimeError("La collection ne correspond pas aux documents et métadonnées attendus.")
        return {
            "new_articles": len(set(write) - previous.keys()),
            "updated_articles": len(set(write) & previous.keys()),
            "skipped_articles": len(target) - len(write),
            "failed_articles": 0,
            "total_processed": len(target),
            "snapshot_hash": snapshot_hash,
        }

    def _upsert(self, target, ids):
        # One batch makes each small, versioned corpus an all-or-nothing publication.
        if ids:
            self.collection.upsert(ids=ids, documents=[target[key][0] for key in ids],
                                   metadatas=[target[key][1] for key in ids])

    def _snapshot(self):
        rows = self.collection.get(include=["documents", "metadatas"])
        records = dict(zip(rows["ids"], zip(rows["documents"], rows["metadatas"])))
        canonical = json.dumps(records, ensure_ascii=False, sort_keys=True)
        return records, hashlib.sha256(canonical.encode()).hexdigest()

    def get_collection_stats(self):
        records, snapshot_hash = self._snapshot()
        result = {"total_articles": len(records), "snapshot_hash": snapshot_hash}
        for key in ("source", "language", "status"):
            counts = {}
            for _, metadata in records.values():
                value = metadata[key]
                counts[value] = counts.get(value, 0) + 1
            result[f"by_{key}"] = counts
        return result

    def save_audit_log(self, run_stats, source_files):
        self.processed_data_dir.mkdir(parents=True, exist_ok=True)
        path = self.processed_data_dir / self.AUDIT_LOG_FILE
        log = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        log.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "collection": self.collection_name, "encoder": ENCODER,
            "source_files": source_files, "statistics": run_stats,
        })
        pending = path.with_suffix(".tmp")
        pending.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
        pending.replace(path)
        return path

    def get_last_etl_run(self):
        path = self.processed_data_dir / self.AUDIT_LOG_FILE
        if path.exists():
            log = json.loads(path.read_text(encoding="utf-8"))
            return next((run for run in reversed(log) if run.get("collection") == self.collection_name), None)
        return None
