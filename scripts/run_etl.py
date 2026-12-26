"""Build and compare an isolated legal snapshot before activating it."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings
from app.etl.extract import LegalDocumentExtractor
from app.etl.load import LegalDocumentLoader
from app.etl.transform import LegalDocumentTransformer


def run_etl_pipeline(raw_data_dir="./data/raw", processed_data_dir=None, chroma_db_dir=None,
                     force_update=False, collection_name=None):
    started = perf_counter()
    extractor = LegalDocumentExtractor(raw_data_dir=raw_data_dir)
    docs = extractor.extract_all()
    transformer = LegalDocumentTransformer(processed_data_dir or settings.processed_data_dir)
    articles = transformer.transform_all(docs)
    if not articles:
        raise ValueError("Aucun article n'a été extrait.")
    loader = LegalDocumentLoader(chroma_db_dir, processed_data_dir, collection_name, create=True)
    load = loader.load_articles(articles, force_update=force_update)
    transformer.save_to_jsonl(articles)
    stats = {
        "extract": extractor.get_extraction_stats(docs),
        "transform": transformer.get_transform_stats(articles),
        "load": load, "collection": loader.get_collection_stats(),
    }
    sources = sorted({a.source_file for a in articles})
    loader.save_audit_log(stats, sources)
    return {"collection": loader.collection_name, "seconds": round(perf_counter() - started, 2), "source_files": sources, **stats}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", default="./data/raw")
    parser.add_argument("--processed-dir", default=settings.processed_data_dir)
    parser.add_argument("--chroma-dir", default=settings.chromadb_persist_dir)
    parser.add_argument("--collection", default=settings.chroma_collection)
    parser.add_argument("--force-update", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run_etl_pipeline(args.raw_dir, args.processed_dir, args.chroma_dir,
                                      args.force_update, args.collection), ensure_ascii=False, indent=2))
