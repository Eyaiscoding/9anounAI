"""
ETL Load Module - Incremental upsert to ChromaDB with deduplication
Uses SHA-256 content_hash to skip unchanged articles
"""
import logging
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
import chromadb
from chromadb.config import Settings

from app.etl.transform import LegalArticle

logger = logging.getLogger(__name__)


class LegalDocumentLoader:
    """Load legal articles into ChromaDB with incremental updates"""
    
    COLLECTION_NAME = "tunisian_legal_articles"
    AUDIT_LOG_FILE = "etl_runs.json"
    
    def __init__(
        self,
        persist_directory: str = "./chroma_db",
        processed_data_dir: str = "./data/processed"
    ):
        """
        Initialize loader
        
        Args:
            persist_directory: ChromaDB persistence directory
            processed_data_dir: Directory containing processed JSONL files
        """
        self.persist_directory = persist_directory
        self.processed_data_dir = Path(processed_data_dir)
        
        # Initialize ChromaDB client
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=False
            )
        )
        
        # Get or create collection
        try:
            self.collection = self.client.get_collection(name=self.COLLECTION_NAME)
            logger.info(f"Loaded existing collection: {self.COLLECTION_NAME}")
        except Exception:
            self.collection = self.client.create_collection(
                name=self.COLLECTION_NAME,
                metadata={"description": "Tunisian legal articles with verified metadata"}
            )
            logger.info(f"Created new collection: {self.COLLECTION_NAME}")
        
        # Load existing hashes for deduplication
        self.existing_hashes = self._load_existing_hashes()
        logger.info(f"Loaded {len(self.existing_hashes)} existing article hashes")
    
    def _load_existing_hashes(self) -> Dict[str, str]:
        """
        Load content hashes of existing articles in ChromaDB
        
        Returns:
            Dict mapping content_hash to ChromaDB ID
        """
        try:
            # Get all articles from collection
            results = self.collection.get(
                include=["metadatas"]
            )
            
            hash_map = {}
            if results and results["metadatas"]:
                for idx, metadata in enumerate(results["metadatas"]):
                    content_hash = metadata.get("content_hash")
                    if content_hash:
                        chroma_id = results["ids"][idx]
                        hash_map[content_hash] = chroma_id
            
            return hash_map
        
        except Exception as e:
            logger.warning(f"Could not load existing hashes: {e}")
            return {}
    
    def load_articles(
        self,
        articles: List[LegalArticle],
        force_update: bool = False
    ) -> Dict[str, Any]:
        """
        Load articles into ChromaDB with incremental upsert
        
        Args:
            articles: List of legal articles to load
            force_update: If True, update all articles even if unchanged
        
        Returns:
            Dictionary with load statistics
        """
        if not articles:
            logger.warning("No articles to load")
            return {
                "new_articles": 0,
                "updated_articles": 0,
                "skipped_articles": 0,
                "failed_articles": 0,
                "total_processed": 0
            }
        
        new_count = 0
        updated_count = 0
        skipped_count = 0
        failed_count = 0
        
        # Batch preparation
        documents_to_add = []
        metadatas_to_add = []
        ids_to_add = []
        
        documents_to_update = []
        metadatas_to_update = []
        ids_to_update = []
        
        for article in articles:
            try:
                content_hash = article.content_hash
                
                # Check if article already exists
                if content_hash in self.existing_hashes and not force_update:
                    skipped_count += 1
                    continue
                
                # Prepare metadata
                metadata = {
                    "source": article.source,
                    "article_number": article.article_number,
                    "effective_date": article.effective_date,
                    "jort_number": article.jort_number or "",
                    "status": article.status,
                    "verified_by_lawyer": article.verified_by_lawyer,
                    "language": article.language,
                    "keywords": ",".join(article.keywords),
                    "section": article.section or "",
                    "content_hash": article.content_hash,
                    "extracted_at": article.extracted_at
                }
                
                # Generate ChromaDB ID (source_article_hash)
                safe_source = article.source.replace(" ", "_").replace("/", "_")
                safe_article = article.article_number.replace(" ", "_").replace("/", "_")
                chroma_id = f"{safe_source}_{safe_article}_{content_hash[:8]}"
                
                # Decide: add new or update existing
                if content_hash not in self.existing_hashes:
                    # New article
                    documents_to_add.append(article.content)
                    metadatas_to_add.append(metadata)
                    ids_to_add.append(chroma_id)
                    new_count += 1
                else:
                    # Update existing
                    existing_id = self.existing_hashes[content_hash]
                    documents_to_update.append(article.content)
                    metadatas_to_update.append(metadata)
                    ids_to_update.append(existing_id)
                    updated_count += 1
            
            except Exception as e:
                logger.error(f"Failed to prepare article {article.article_number}: {e}")
                failed_count += 1
        
        # Batch insert new articles
        if documents_to_add:
            try:
                self.collection.add(
                    documents=documents_to_add,
                    metadatas=metadatas_to_add,
                    ids=ids_to_add
                )
                logger.info(f"✓ Added {len(documents_to_add)} new articles")
            except Exception as e:
                logger.error(f"✗ Failed to add articles: {e}")
                failed_count += len(documents_to_add)
                new_count = 0
        
        # Batch update existing articles
        if documents_to_update:
            try:
                self.collection.update(
                    documents=documents_to_update,
                    metadatas=metadatas_to_update,
                    ids=ids_to_update
                )
                logger.info(f"✓ Updated {len(documents_to_update)} articles")
            except Exception as e:
                logger.error(f"✗ Failed to update articles: {e}")
                failed_count += len(documents_to_update)
                updated_count = 0
        
        # Update existing hashes cache
        for idx, chroma_id in enumerate(ids_to_add):
            self.existing_hashes[metadatas_to_add[idx]["content_hash"]] = chroma_id
        
        stats = {
            "new_articles": new_count,
            "updated_articles": updated_count,
            "skipped_articles": skipped_count,
            "failed_articles": failed_count,
            "total_processed": len(articles)
        }
        
        logger.info(
            f"Load complete: {new_count} new, {updated_count} updated, "
            f"{skipped_count} skipped, {failed_count} failed"
        )
        
        return stats
    
    def load_from_jsonl(
        self,
        jsonl_path: Path,
        force_update: bool = False
    ) -> Dict[str, Any]:
        """
        Load articles from JSONL file
        
        Args:
            jsonl_path: Path to JSONL file
            force_update: If True, update all articles even if unchanged
        
        Returns:
            Load statistics
        """
        articles = []
        
        with open(jsonl_path, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    data = json.loads(line)
                    article = LegalArticle(**data)
                    articles.append(article)
                except Exception as e:
                    logger.error(f"Failed to parse line {line_num} in {jsonl_path.name}: {e}")
        
        logger.info(f"Loaded {len(articles)} articles from {jsonl_path.name}")
        return self.load_articles(articles, force_update)
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the loaded collection"""
        try:
            total_count = self.collection.count()
            
            # Get sample to analyze
            sample_results = self.collection.get(
                limit=min(1000, total_count),
                include=["metadatas"]
            )
            
            stats = {
                "total_articles": total_count,
                "by_source": {},
                "by_language": {},
                "by_status": {}
            }
            
            if sample_results and sample_results["metadatas"]:
                for metadata in sample_results["metadatas"]:
                    # Count by source
                    source = metadata.get("source", "Unknown")
                    stats["by_source"][source] = stats["by_source"].get(source, 0) + 1
                    
                    # Count by language
                    lang = metadata.get("language", "unknown")
                    stats["by_language"][lang] = stats["by_language"].get(lang, 0) + 1
                    
                    # Count by status
                    status = metadata.get("status", "unknown")
                    stats["by_status"][status] = stats["by_status"].get(status, 0) + 1
            
            return stats
        
        except Exception as e:
            logger.error(f"Error getting collection stats: {e}")
            return {
                "total_articles": 0,
                "by_source": {},
                "by_language": {},
                "by_status": {}
            }
    
    def save_audit_log(
        self,
        run_stats: Dict[str, Any],
        source_files: List[str]
    ) -> Path:
        """
        Save ETL run audit log
        
        Args:
            run_stats: Statistics from ETL run
            source_files: List of source files processed
        
        Returns:
            Path to audit log file
        """
        audit_file = self.processed_data_dir / self.AUDIT_LOG_FILE
        
        # Load existing log
        audit_log = []
        if audit_file.exists():
            try:
                with open(audit_file, 'r', encoding='utf-8') as f:
                    audit_log = json.load(f)
            except Exception as e:
                logger.warning(f"Could not load existing audit log: {e}")
        
        # Add new entry
        new_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "source_files": source_files,
            "statistics": run_stats
        }
        
        audit_log.append(new_entry)
        
        # Save updated log
        with open(audit_file, 'w', encoding='utf-8') as f:
            json.dump(audit_log, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Saved audit log to {audit_file}")
        return audit_file
    
    def get_last_etl_run(self) -> Optional[Dict[str, Any]]:
        """Get information about the last ETL run"""
        audit_file = self.processed_data_dir / self.AUDIT_LOG_FILE
        
        if not audit_file.exists():
            return None
        
        try:
            with open(audit_file, 'r', encoding='utf-8') as f:
                audit_log = json.load(f)
            
            if audit_log:
                return audit_log[-1]  # Return most recent entry
        
        except Exception as e:
            logger.error(f"Error reading audit log: {e}")
        
        return None
    
    def reset_collection(self):
        """Delete and recreate collection (WARNING: destructive)"""
        try:
            self.client.delete_collection(name=self.COLLECTION_NAME)
            logger.info(f"Deleted collection: {self.COLLECTION_NAME}")
        except Exception as e:
            logger.warning(f"Could not delete collection: {e}")
        
        self.collection = self.client.create_collection(
            name=self.COLLECTION_NAME,
            metadata={"description": "Tunisian legal articles with verified metadata"}
        )
        
        self.existing_hashes = {}
        logger.info(f"Created fresh collection: {self.COLLECTION_NAME}")
