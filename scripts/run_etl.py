"""
ETL Pipeline Runner
Execute full Extract → Transform → Load pipeline
"""
import logging
import sys
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.etl.extract import LegalDocumentExtractor
from app.etl.transform import LegalDocumentTransformer
from app.etl.load import LegalDocumentLoader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def run_etl_pipeline(
    raw_data_dir: str = "./data/raw",
    processed_data_dir: str = "./data/processed",
    chroma_db_dir: str = "./chroma_db",
    force_update: bool = False,
    reset_db: bool = False
):
    """
    Run full ETL pipeline
    
    Args:
        raw_data_dir: Directory with raw PDF/HTML documents
        processed_data_dir: Directory for processed JSONL output
        chroma_db_dir: ChromaDB persistence directory
        force_update: If True, update all articles even if unchanged
        reset_db: If True, reset ChromaDB before loading (WARNING: destructive)
    """
    start_time = datetime.now()
    
    print("=" * 70)
    print("QANOUNAI ETL PIPELINE")
    print("=" * 70)
    print(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Raw data: {raw_data_dir}")
    print(f"Processed data: {processed_data_dir}")
    print(f"ChromaDB: {chroma_db_dir}")
    print(f"Force update: {force_update}")
    print(f"Reset DB: {reset_db}")
    print("=" * 70)
    print()
    
    try:
        # STEP 1: EXTRACT
        print("=" * 70)
        print("STEP 1: EXTRACT - Loading raw documents")
        print("=" * 70)
        
        extractor = LegalDocumentExtractor(raw_data_dir=raw_data_dir)
        extracted_docs = extractor.extract_all()
        
        if not extracted_docs:
            print("❌ No documents extracted. Add PDF/HTML files to", raw_data_dir)
            return
        
        extract_stats = extractor.get_extraction_stats(extracted_docs)
        print(f"\n✓ Extracted {extract_stats['total_documents']} documents:")
        print(f"  - By type: {extract_stats['by_type']}")
        print(f"  - By language: {extract_stats['by_language']}")
        print(f"  - Total characters: {extract_stats['total_characters']:,}")
        print()
        
        # STEP 2: TRANSFORM
        print("=" * 70)
        print("STEP 2: TRANSFORM - Parsing articles and computing hashes")
        print("=" * 70)
        
        transformer = LegalDocumentTransformer(processed_data_dir=processed_data_dir)
        articles = transformer.transform_all(extracted_docs)
        
        if not articles:
            print("❌ No articles parsed from documents")
            return
        
        transform_stats = transformer.get_transform_stats(articles)
        print(f"\n✓ Parsed {transform_stats['total_articles']} articles:")
        print(f"  - By source:")
        for source, count in transform_stats['by_source'].items():
            print(f"    • {source}: {count}")
        print(f"  - By language: {transform_stats['by_language']}")
        print(f"  - By status: {transform_stats['by_status']}")
        print(f"  - Unique hashes: {transform_stats['unique_hashes']}")
        print()
        
        # Save to JSONL
        jsonl_path = transformer.save_to_jsonl(articles)
        print(f"✓ Saved to: {jsonl_path}\n")
        
        # STEP 3: LOAD
        print("=" * 70)
        print("STEP 3: LOAD - Upserting to ChromaDB")
        print("=" * 70)
        
        loader = LegalDocumentLoader(
            persist_directory=chroma_db_dir,
            processed_data_dir=processed_data_dir
        )
        
        # Reset database if requested
        if reset_db:
            print("⚠️  Resetting ChromaDB collection...")
            loader.reset_collection()
            print("✓ Collection reset complete\n")
        
        # Load articles
        load_stats = loader.load_articles(articles, force_update=force_update)
        
        print(f"\n✓ Load complete:")
        print(f"  - New articles: {load_stats['new_articles']}")
        print(f"  - Updated articles: {load_stats['updated_articles']}")
        print(f"  - Skipped (unchanged): {load_stats['skipped_articles']}")
        print(f"  - Failed: {load_stats['failed_articles']}")
        print(f"  - Total processed: {load_stats['total_processed']}")
        print()
        
        # Get collection stats
        collection_stats = loader.get_collection_stats()
        print("✓ ChromaDB collection stats:")
        print(f"  - Total articles in DB: {collection_stats['total_articles']}")
        print(f"  - By source:")
        for source, count in collection_stats['by_source'].items():
            print(f"    • {source}: {count}")
        print()
        
        # Save audit log
        source_files = [doc.metadata.get('filename', 'unknown') for doc in extracted_docs]
        
        combined_stats = {
            "extract": extract_stats,
            "transform": transform_stats,
            "load": load_stats,
            "collection": collection_stats
        }
        
        audit_path = loader.save_audit_log(combined_stats, source_files)
        print(f"✓ Audit log saved: {audit_path}\n")
        
        # COMPLETE
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        print("=" * 70)
        print("ETL PIPELINE COMPLETE ✓")
        print("=" * 70)
        print(f"End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Duration: {duration:.2f}s")
        print(f"Articles indexed: {collection_stats['total_articles']}")
        print("=" * 70)
    
    except Exception as e:
        logger.error(f"ETL pipeline failed: {e}", exc_info=True)
        print(f"\n❌ ETL PIPELINE FAILED: {e}")
        sys.exit(1)


def main():
    """CLI entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Run QanounAI ETL pipeline")
    parser.add_argument(
        "--raw-dir",
        type=str,
        default="./data/raw",
        help="Raw data directory (default: ./data/raw)"
    )
    parser.add_argument(
        "--processed-dir",
        type=str,
        default="./data/processed",
        help="Processed data directory (default: ./data/processed)"
    )
    parser.add_argument(
        "--chroma-dir",
        type=str,
        default="./chroma_db",
        help="ChromaDB directory (default: ./chroma_db)"
    )
    parser.add_argument(
        "--force-update",
        action="store_true",
        help="Update all articles even if unchanged"
    )
    parser.add_argument(
        "--reset-db",
        action="store_true",
        help="Reset ChromaDB before loading (WARNING: deletes existing data)"
    )
    
    args = parser.parse_args()
    
    # Confirm destructive operations
    if args.reset_db:
        response = input(
            "\n⚠️  WARNING: This will DELETE all existing articles in ChromaDB.\n"
            "Type 'yes' to confirm: "
        )
        if response.lower() != 'yes':
            print("Aborted.")
            sys.exit(0)
    
    run_etl_pipeline(
        raw_data_dir=args.raw_dir,
        processed_data_dir=args.processed_dir,
        chroma_db_dir=args.chroma_dir,
        force_update=args.force_update,
        reset_db=args.reset_db
    )


if __name__ == "__main__":
    main()
