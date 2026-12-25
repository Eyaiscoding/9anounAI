"""
ChromaDB ingestion with article-based chunking
Loads legal documents from /data/ and indexes them with full metadata
"""
import chromadb
from chromadb.config import Settings
from pathlib import Path
from typing import List, Optional
import logging

from app.config import settings
from app.chunker import ArticleBasedChunker, LegalArticleChunk

logger = logging.getLogger(__name__)


class LegalDocumentIngestor:
    """Handles ingestion of legal articles into ChromaDB"""
    
    COLLECTION_NAME = "tunisian_legal_articles"
    
    def __init__(self, persist_directory: Optional[str] = None):
        """Initialize ChromaDB client and collection"""
        persist_dir = persist_directory or settings.chromadb_persist_dir
        
        # Create persistent ChromaDB client
        self.client = chromadb.PersistentClient(
            path=persist_dir,
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        
        # Get or create collection
        try:
            self.collection = self.client.get_collection(
                name=self.COLLECTION_NAME
            )
            logger.info(f"Loaded existing collection: {self.COLLECTION_NAME}")
        except Exception:
            self.collection = self.client.create_collection(
                name=self.COLLECTION_NAME,
                metadata={"description": "Tunisian legal articles with verified metadata"}
            )
            logger.info(f"Created new collection: {self.COLLECTION_NAME}")
        
        self.chunker = ArticleBasedChunker()
    
    def reset_collection(self):
        """Delete and recreate collection (useful for re-indexing)"""
        try:
            self.client.delete_collection(name=self.COLLECTION_NAME)
            logger.info(f"Deleted collection: {self.COLLECTION_NAME}")
        except Exception as e:
            logger.warning(f"Could not delete collection: {e}")
        
        self.collection = self.client.create_collection(
            name=self.COLLECTION_NAME,
            metadata={"description": "Tunisian legal articles with verified metadata"}
        )
        logger.info(f"Created fresh collection: {self.COLLECTION_NAME}")
    
    def ingest_chunks(self, chunks: List[LegalArticleChunk]) -> int:
        """
        Add legal article chunks to ChromaDB
        ChromaDB will automatically generate embeddings using its default model
        """
        if not chunks:
            logger.warning("No chunks to ingest")
            return 0
        
        # Prepare data for ChromaDB
        documents = []
        metadatas = []
        ids = []
        
        for idx, chunk in enumerate(chunks):
            chunk_dict = chunk.to_dict()
            documents.append(chunk_dict["content"])
            metadatas.append(chunk_dict["metadata"])
            
            # Generate unique ID: source_article_idx
            chunk_id = f"{chunk.source.replace(' ', '_')}_{chunk.article_number.replace(' ', '_')}_{idx}"
            ids.append(chunk_id)
        
        try:
            self.collection.add(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )
            logger.info(f"Successfully ingested {len(chunks)} article chunks")
            return len(chunks)
        
        except Exception as e:
            logger.error(f"Error ingesting chunks: {e}")
            raise
    
    def ingest_from_directory(self, data_dir: Path, reset: bool = False) -> dict:
        """
        Ingest all legal documents from a directory
        
        Args:
            data_dir: Path to directory containing legal JSON/Markdown files
            reset: If True, delete existing data before ingesting
        
        Returns:
            Dictionary with ingestion statistics
        """
        if reset:
            self.reset_collection()
        
        # Get all chunks from directory
        chunks = self.chunker.chunk_directory(data_dir)
        
        if not chunks:
            logger.warning(f"No legal articles found in {data_dir}")
            return {
                "success": False,
                "message": "No articles found",
                "articles_indexed": 0,
                "sources_processed": []
            }
        
        # Ingest into ChromaDB
        num_ingested = self.ingest_chunks(chunks)
        
        # Get unique sources
        sources = list(set(chunk.source for chunk in chunks))
        
        return {
            "success": True,
            "message": f"Successfully indexed {num_ingested} articles from {len(sources)} sources",
            "articles_indexed": num_ingested,
            "sources_processed": sources
        }
    
    def get_collection_stats(self) -> dict:
        """Get statistics about the indexed collection"""
        try:
            count = self.collection.count()
            return {
                "indexed_articles": count,
                "database_ready": True
            }
        except Exception as e:
            logger.error(f"Error getting collection stats: {e}")
            return {
                "indexed_articles": 0,
                "database_ready": False
            }
    
    def query_articles(
        self,
        query_text: str,
        n_results: int = 5,
        status_filter: str = "en_vigueur"
    ) -> dict:
        """
        Query the collection for relevant legal articles
        
        Args:
            query_text: User's question or search query
            n_results: Number of results to return
            status_filter: Filter by article status (en_vigueur, abroge, modifie)
        
        Returns:
            Dictionary with documents, metadatas, and distances
        """
        try:
            # Build where filter for status
            where_filter = None
            if status_filter:
                where_filter = {"status": status_filter}
            
            results = self.collection.query(
                query_texts=[query_text],
                n_results=n_results,
                where=where_filter
            )
            
            return results
        
        except Exception as e:
            logger.error(f"Error querying collection: {e}")
            return {
                "documents": [[]],
                "metadatas": [[]],
                "distances": [[]]
            }


def run_ingestion(data_dir: str = "./data", reset: bool = True):
    """
    Standalone function to run data ingestion
    Can be called from command line or API endpoint
    """
    logging.basicConfig(level=logging.INFO)
    
    data_path = Path(data_dir)
    if not data_path.exists():
        logger.error(f"Data directory not found: {data_dir}")
        return
    
    ingestor = LegalDocumentIngestor()
    result = ingestor.ingest_from_directory(data_path, reset=reset)
    
    print("\n" + "="*60)
    print("INGESTION COMPLETE")
    print("="*60)
    print(f"Status: {'SUCCESS' if result['success'] else 'FAILED'}")
    print(f"Articles indexed: {result['articles_indexed']}")
    print(f"Sources processed: {len(result['sources_processed'])}")
    for source in result['sources_processed']:
        print(f"  - {source}")
    print("="*60)


if __name__ == "__main__":
    # Run ingestion when executed directly
    run_ingestion()
