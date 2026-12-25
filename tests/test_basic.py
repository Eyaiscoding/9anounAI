"""
Basic tests to verify system functionality
Run with: pytest tests/
"""
import pytest
from pathlib import Path

from app.chunker import ArticleBasedChunker, LegalArticleChunk
from app.config import settings


def test_config_loads():
    """Test that configuration loads correctly"""
    assert settings.api_port > 0
    assert settings.top_k_retrieval > 0
    assert settings.legal_disclaimer is not None


def test_article_chunker_loads_json():
    """Test that article chunker can load and parse JSON files"""
    chunker = ArticleBasedChunker()
    
    # Test with actual data file
    data_file = Path("data/loi_2025_9_cdd_cdi.json")
    
    if data_file.exists():
        chunks = chunker.chunk_from_json(data_file)
        
        assert len(chunks) > 0, "Should extract at least one article"
        assert all(isinstance(chunk, LegalArticleChunk) for chunk in chunks)
        
        # Check first chunk has required metadata
        first_chunk = chunks[0]
        assert first_chunk.source is not None
        assert first_chunk.article_number is not None
        assert first_chunk.effective_date is not None
        assert first_chunk.language in ["fr", "ar"]
        
        print(f"✓ Successfully loaded {len(chunks)} articles from {data_file.name}")


def test_article_patterns():
    """Test article number detection patterns"""
    chunker = ArticleBasedChunker()
    
    test_cases = [
        "Article 6-4",
        "Article 1",
        "Art. 42",
        "الفصل 6"
    ]
    
    for test_text in test_cases:
        matched = False
        for pattern in chunker.compiled_patterns:
            if pattern.search(test_text):
                matched = True
                break
        
        assert matched, f"Should match pattern: {test_text}"
        print(f"✓ Pattern matched: {test_text}")


def test_chunk_to_dict():
    """Test chunk serialization for ChromaDB"""
    chunk = LegalArticleChunk(
        content="Test article content",
        source="Test Law",
        article_number="Article 1",
        effective_date="2025-01-01",
        status="en_vigueur",
        verified_by_lawyer=True,
        language="fr",
        keywords=["test", "keyword"],
        section="Test Section"
    )
    
    chunk_dict = chunk.to_dict()
    
    assert "content" in chunk_dict
    assert "metadata" in chunk_dict
    assert chunk_dict["metadata"]["source"] == "Test Law"
    assert chunk_dict["metadata"]["article_number"] == "Article 1"
    assert chunk_dict["metadata"]["verified_by_lawyer"] is True
    
    print("✓ Chunk serialization works correctly")


if __name__ == "__main__":
    # Run tests directly
    print("Running QanounAI Basic Tests\n")
    
    test_config_loads()
    print("✓ Config test passed\n")
    
    test_article_patterns()
    print("✓ Pattern test passed\n")
    
    test_chunk_to_dict()
    print("✓ Serialization test passed\n")
    
    test_article_chunker_loads_json()
    print("✓ JSON loading test passed\n")
    
    print("=" * 60)
    print("ALL TESTS PASSED ✓")
    print("=" * 60)
