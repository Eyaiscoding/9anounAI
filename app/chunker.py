"""
Article-based legal text chunker with metadata extraction
NO arbitrary character-count chunking - splits by Article X / الفصل X patterns
"""
import re
import json
from typing import List, Dict, Any
from pathlib import Path


class LegalArticleChunk:
    """Represents a single legal article chunk with full metadata"""
    
    def __init__(
        self,
        content: str,
        source: str,
        article_number: str,
        effective_date: str,
        status: str = "en_vigueur",
        verified_by_lawyer: bool = False,
        language: str = "fr",
        keywords: List[str] = None,
        section: str = None
    ):
        self.content = content
        self.source = source
        self.article_number = article_number
        self.effective_date = effective_date
        self.status = status
        self.verified_by_lawyer = verified_by_lawyer
        self.language = language
        self.keywords = keywords or []
        self.section = section
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for ChromaDB storage"""
        return {
            "content": self.content,
            "metadata": {
                "source": self.source,
                "article_number": self.article_number,
                "effective_date": self.effective_date,
                "status": self.status,
                "verified_by_lawyer": self.verified_by_lawyer,
                "language": self.language,
                "keywords": ",".join(self.keywords),
                "section": self.section or ""
            }
        }


class ArticleBasedChunker:
    """
    Legal text chunker that splits by article boundaries
    Supports French (Article X) and Arabic (الفصل X) patterns
    """
    
    # Regex patterns for article detection
    ARTICLE_PATTERNS = [
        r"Article\s+(\d+(?:-\d+)?(?:\s+bis)?)",  # Article 6-4, Article 23 bis
        r"Art\.\s+(\d+(?:-\d+)?)",                # Art. 42
        r"الفصل\s+(\d+(?:-\d+)?)",                # Arabic: الفصل 6
    ]
    
    def __init__(self):
        self.compiled_patterns = [re.compile(p, re.IGNORECASE) for p in self.ARTICLE_PATTERNS]
    
    def chunk_from_json(self, json_path: Path) -> List[LegalArticleChunk]:
        """
        Load and chunk legal articles from JSON file
        
        Expected JSON structure:
        {
            "metadata": {
                "source": "...",
                "effective_date": "...",
                "status": "...",
                ...
            },
            "articles": [
                {
                    "article_number": "Article 1",
                    "content": "...",
                    "metadata": {"keywords": [...], "section": "..."}
                },
                ...
            ]
        }
        """
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        doc_metadata = data.get("metadata", {})
        articles_data = data.get("articles", [])
        
        chunks = []
        for article in articles_data:
            article_meta = article.get("metadata", {})
            
            chunk = LegalArticleChunk(
                content=article.get("content", ""),
                source=doc_metadata.get("source", "Unknown"),
                article_number=article.get("article_number", "Unknown"),
                effective_date=doc_metadata.get("effective_date", "Unknown"),
                status=doc_metadata.get("status", "en_vigueur"),
                verified_by_lawyer=doc_metadata.get("verified_by_lawyer", False),
                language=doc_metadata.get("language", "fr"),
                keywords=article_meta.get("keywords", []),
                section=article_meta.get("section")
            )
            chunks.append(chunk)
        
        return chunks
    
    def chunk_from_markdown(self, md_path: Path, default_metadata: Dict[str, Any]) -> List[LegalArticleChunk]:
        """
        Chunk Markdown file by detecting article boundaries
        Fallback for unstructured text files
        """
        with open(md_path, "r", encoding="utf-8") as f:
            text = f.read()
        
        chunks = []
        
        # Find all article positions
        article_positions = []
        for pattern in self.compiled_patterns:
            for match in pattern.finditer(text):
                article_positions.append({
                    "start": match.start(),
                    "number": match.group(0),
                    "content_start": match.end()
                })
        
        # Sort by position
        article_positions.sort(key=lambda x: x["start"])
        
        # Extract content between articles
        for i, article_pos in enumerate(article_positions):
            start = article_pos["content_start"]
            end = article_positions[i + 1]["start"] if i + 1 < len(article_positions) else len(text)
            
            content = text[start:end].strip()
            
            if content:  # Only create chunk if there's content
                chunk = LegalArticleChunk(
                    content=f"{article_pos['number']}: {content}",
                    source=default_metadata.get("source", "Unknown"),
                    article_number=article_pos["number"],
                    effective_date=default_metadata.get("effective_date", "Unknown"),
                    status=default_metadata.get("status", "en_vigueur"),
                    verified_by_lawyer=default_metadata.get("verified_by_lawyer", False),
                    language=default_metadata.get("language", "fr"),
                    keywords=[],
                    section=None
                )
                chunks.append(chunk)
        
        return chunks
    
    def chunk_directory(self, data_dir: Path) -> List[LegalArticleChunk]:
        """
        Process all legal documents in a directory
        Supports .json and .md files
        """
        all_chunks = []
        
        for file_path in data_dir.glob("*"):
            if file_path.suffix == ".json":
                try:
                    chunks = self.chunk_from_json(file_path)
                    all_chunks.extend(chunks)
                    print(f"✓ Loaded {len(chunks)} articles from {file_path.name}")
                except Exception as e:
                    print(f"✗ Error processing {file_path.name}: {e}")
            
            elif file_path.suffix == ".md":
                # For Markdown files, metadata should be in frontmatter or separate config
                default_meta = {
                    "source": file_path.stem,
                    "effective_date": "Unknown",
                    "status": "en_vigueur",
                    "verified_by_lawyer": False,
                    "language": "fr"
                }
                try:
                    chunks = self.chunk_from_markdown(file_path, default_meta)
                    all_chunks.extend(chunks)
                    print(f"✓ Loaded {len(chunks)} articles from {file_path.name}")
                except Exception as e:
                    print(f"✗ Error processing {file_path.name}: {e}")
        
        return all_chunks
