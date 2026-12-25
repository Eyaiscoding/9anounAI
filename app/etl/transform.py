"""
ETL Transform Module - Clean, parse, and structure legal articles
Implements SHA-256 content hashing for deduplication
"""
import logging
import re
import hashlib
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
from datetime import datetime

from app.etl.extract import ExtractedDocument

logger = logging.getLogger(__name__)


@dataclass
class LegalArticle:
    """Structured legal article with metadata"""
    content: str
    source: str
    article_number: str
    effective_date: str
    jort_number: Optional[str]
    status: str  # en_vigueur | modifie | abroge
    verified_by_lawyer: bool
    language: str  # fr | ar
    keywords: List[str]
    section: Optional[str]
    content_hash: str  # SHA-256 hash for deduplication
    extracted_at: str
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        data = asdict(self)
        return data
    
    def to_jsonl(self) -> str:
        """Convert to JSONL format"""
        return json.dumps(self.to_dict(), ensure_ascii=False)


class LegalDocumentTransformer:
    """Transform extracted documents into structured legal articles"""
    
    # Article patterns (French and Arabic)
    ARTICLE_PATTERNS = [
        # French patterns
        r"(?:Article|Art\.?)\s+(?:premier|1er)",  # Article premier, Article 1er
        r"(?:Article|Art\.?)\s+(\d+)(?:-(\d+))?(?:\s+(?:bis|ter))?(?:\s+\(nouveau\))?",  # Article 6-4, Article 23 bis
        # Arabic patterns
        r"(?:الفصل|فصل)\s+(?:الأول|(\d+)(?:-(\d+))?)",  # الفصل الأول, الفصل 6
    ]
    
    # Status keywords
    STATUS_KEYWORDS = {
        "en_vigueur": ["en vigueur", "applicable", "نافذ"],
        "modifie": ["modifié", "amendé", "معدل"],
        "abroge": ["abrogé", "annulé", "ملغى"]
    }
    
    def __init__(self, processed_data_dir: str = "./data/processed"):
        """
        Initialize transformer
        
        Args:
            processed_data_dir: Directory for processed JSONL output
        """
        self.processed_data_dir = Path(processed_data_dir)
        
        if not self.processed_data_dir.exists():
            self.processed_data_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created processed data directory: {self.processed_data_dir}")
        
        self.compiled_patterns = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in self.ARTICLE_PATTERNS]
    
    def transform_all(self, extracted_docs: List[ExtractedDocument]) -> List[LegalArticle]:
        """
        Transform all extracted documents into structured articles
        
        Args:
            extracted_docs: List of extracted documents
        
        Returns:
            List of structured legal articles
        """
        all_articles = []
        
        for doc in extracted_docs:
            try:
                # Clean text
                cleaned_text = self._clean_text(doc.raw_text)
                
                # Parse articles
                articles = self._parse_articles(
                    cleaned_text,
                    doc.metadata,
                    doc.file_path
                )
                
                all_articles.extend(articles)
                logger.info(f"✓ Transformed {doc.metadata.get('filename')}: {len(articles)} articles")
            
            except Exception as e:
                logger.error(f"✗ Failed to transform {doc.metadata.get('filename')}: {e}")
        
        logger.info(f"Total articles extracted: {len(all_articles)}")
        return all_articles
    
    def _clean_text(self, raw_text: str) -> str:
        """
        Clean PDF/HTML extraction artifacts
        
        - Remove page numbers, headers, footers
        - Fix broken Arabic/French whitespace
        - UTF-8 normalization
        """
        text = raw_text
        
        # Remove page numbers (e.g., "Page 1", "1/10", "صفحة 1")
        text = re.sub(r'(?:Page|صفحة)\s*\d+', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\d+\s*/\s*\d+', '', text)
        
        # Remove excessive whitespace
        text = re.sub(r'\n\s*\n\s*\n+', '\n\n', text)
        text = re.sub(r' {2,}', ' ', text)
        
        # Fix broken Arabic text (normalize Arabic characters)
        text = text.replace('\u200e', '')  # LTR mark
        text = text.replace('\u200f', '')  # RTL mark
        text = text.replace('\ufeff', '')  # Zero-width no-break space
        
        # Normalize French diacritics
        text = text.replace('\u00a0', ' ')  # Non-breaking space
        
        # Remove common headers/footers
        header_patterns = [
            r'(?i)République\s+Tunisienne.*?Officiel.*?\n',
            r'(?i)Journal\s+Officiel.*?\n',
            r'الجمهورية\s+التونسية.*?\n',
            r'الرائد\s+الرسمي.*?\n'
        ]
        
        for pattern in header_patterns:
            text = re.sub(pattern, '', text, flags=re.MULTILINE)
        
        return text.strip()
    
    def _parse_articles(
        self,
        cleaned_text: str,
        metadata: Dict[str, Any],
        file_path: str
    ) -> List[LegalArticle]:
        """
        Parse legal articles from cleaned text
        
        Args:
            cleaned_text: Cleaned document text
            metadata: Document metadata
            file_path: Source file path
        
        Returns:
            List of parsed articles
        """
        articles = []
        
        # Find all article positions
        article_positions = []
        
        for pattern in self.compiled_patterns:
            for match in pattern.finditer(cleaned_text):
                # Extract full match text as article number
                full_match = match.group(0).strip()
                article_positions.append({
                    "start": match.start(),
                    "end": match.end(),
                    "number": full_match,  # Full match (e.g., "Article 6-4")
                })
        
        # Sort by position
        article_positions.sort(key=lambda x: x["start"])
        
        if not article_positions:
            logger.warning(f"No articles found in {metadata.get('filename')}")
            return []
        
        # Extract content between articles
        for i, article_pos in enumerate(article_positions):
            start = article_pos["end"]
            end = article_positions[i + 1]["start"] if i + 1 < len(article_positions) else len(cleaned_text)
            
            content = cleaned_text[start:end].strip()
            
            if len(content) < 20:  # Skip very short fragments
                continue
            
            # Build full article text (including article number)
            full_content = f"{article_pos['number']}: {content}"
            
            # Determine source
            source = self._determine_source(metadata, cleaned_text)
            
            # Determine status
            status = self._determine_status(full_content)
            
            # Extract keywords
            keywords = self._extract_keywords(full_content)
            
            # Compute content hash for deduplication
            content_hash = self._compute_content_hash(full_content)
            
            # Determine effective date
            effective_date = self._extract_effective_date(cleaned_text, metadata)
            
            # Create article
            article = LegalArticle(
                content=full_content,
                source=source,
                article_number=article_pos["number"],
                effective_date=effective_date,
                jort_number=self._extract_jort_number(metadata, cleaned_text),
                status=status,
                verified_by_lawyer=False,  # Manual verification required
                language=metadata.get("language", "fr"),
                keywords=keywords,
                section=None,  # Could be extracted from section headers
                content_hash=content_hash,
                extracted_at=datetime.utcnow().isoformat()
            )
            
            articles.append(article)
        
        return articles
    
    def _determine_source(self, metadata: Dict[str, Any], text: str) -> str:
        """Determine the legal source from metadata and content"""
        filename = metadata.get("filename", "")
        
        # Check filename patterns (handle both spaces and underscores)
        filename_lower = filename.lower().replace(" ", "_")
        
        if "code_du_travail" in filename_lower or "code du travail" in text[:500].lower():
            return "Code du travail.pdf"
        elif "code_des_obligations" in filename_lower or "code des obligations" in text[:500].lower():
            return "Code des Obligations et des Contrats.pdf"
        elif "code_commerce" in filename_lower or "code de commerce" in text[:500].lower():
            return "Code de Commerce.pdf"
        elif "startup" in filename_lower or "2018-20" in filename:
            return "Loi n° 2018-20.pdf"
        elif "jort" in filename_lower:
            # Use original filename for JORT files
            return filename
        elif "loi" in filename_lower:
            # Try to extract law number
            law_match = re.search(r"loi[_\s]+n?°?\s*(\d{4}[-_]\d+)", filename, re.IGNORECASE)
            if law_match:
                return f"Loi n° {law_match.group(1).replace('_', '-')}.pdf"
        
        # Fallback to JORT number if available
        if metadata.get("jort_number"):
            return f"jort-journal-officiel-fr-{metadata['jort_year']}-{metadata['jort_number']:03d}.pdf"
        
        # Last resort: use original filename
        return filename
    
    def _determine_status(self, content: str) -> str:
        """Determine article status from content"""
        content_lower = content.lower()
        
        for status, keywords in self.STATUS_KEYWORDS.items():
            if any(kw in content_lower for kw in keywords):
                return status
        
        # Default: assume en_vigueur if not explicitly marked
        return "en_vigueur"
    
    def _extract_keywords(self, content: str) -> List[str]:
        """Extract keywords from article content"""
        keywords = []
        
        # French legal keywords
        french_keywords = [
            "contrat", "travail", "employeur", "salarié", "bail", "loyer",
            "société", "startup", "action", "capital", "impôt", "taxe",
            "licenciement", "préavis", "indemnité", "clause"
        ]
        
        # Arabic legal keywords
        arabic_keywords = [
            "عقد", "عمل", "موظف", "أجير", "إيجار", "كراء",
            "شركة", "أسهم", "ضريبة", "فصل", "تعويض"
        ]
        
        content_lower = content.lower()
        
        for kw in french_keywords + arabic_keywords:
            if kw in content_lower:
                keywords.append(kw)
        
        return keywords[:10]  # Limit to 10 keywords
    
    def _compute_content_hash(self, content: str) -> str:
        """Compute SHA-256 hash of content for deduplication"""
        # Normalize content before hashing (remove extra whitespace)
        normalized = re.sub(r'\s+', ' ', content).strip()
        return hashlib.sha256(normalized.encode('utf-8')).hexdigest()
    
    def _extract_effective_date(
        self,
        text: str,
        metadata: Dict[str, Any]
    ) -> str:
        """Extract effective date from text or metadata"""
        # Try to find date in first 1000 chars
        date_patterns = [
            r"(?:à partir du|à compter du|effective date|en vigueur)\s+(\d{1,2}\s+\w+\s+\d{4})",
            r"(?:à partir du|à compter du|effective date)\s+(\d{1,2}[/-]\d{1,2}[/-]\d{4})",
            r"(\d{1,2}\s+(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)\s+\d{4})",
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})",  # ISO format
        ]
        
        for pattern in date_patterns:
            match = re.search(pattern, text[:2000], re.IGNORECASE)
            if match:
                return match.group(1)
        
        # Try to extract from JORT filename: jort-journal-officiel-fr-2025-061.pdf
        filename = metadata.get("filename", "")
        jort_match = re.search(r"(\d{4})-(\d{3})", filename)
        if jort_match:
            year = jort_match.group(1)
            # Try to find day/month in first pages
            date_match = re.search(r"(\d{1,2})\s+(janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)\s+\d{4}", text[:2000], re.IGNORECASE)
            if date_match:
                return date_match.group(0)
            return f"1 janvier {year}"  # Default to January 1st
        
        # Fallback to JORT year if available
        if metadata.get("jort_year"):
            return f"1 janvier {metadata['jort_year']}"
        
        return "Date inconnue"
    
    def _extract_jort_number(self, metadata: Dict[str, Any], text: str) -> Optional[str]:
        """Extract JORT number"""
        if metadata.get("jort_number"):
            return f"{metadata['jort_year']}-{metadata['jort_number']}"
        
        # Try to find in text
        jort_match = re.search(r"JORT\s+(?:n°\s*)?(\d{4}[-/]\d{2,3})", text[:1000], re.IGNORECASE)
        if jort_match:
            return jort_match.group(1)
        
        return None
    
    def save_to_jsonl(self, articles: List[LegalArticle], filename: str = "articles.jsonl") -> Path:
        """
        Save articles to JSONL file
        
        Args:
            articles: List of legal articles
            filename: Output filename
        
        Returns:
            Path to saved file
        """
        output_path = self.processed_data_dir / filename
        
        with open(output_path, 'w', encoding='utf-8') as f:
            for article in articles:
                f.write(article.to_jsonl() + '\n')
        
        logger.info(f"Saved {len(articles)} articles to {output_path}")
        return output_path
    
    def get_transform_stats(self, articles: List[LegalArticle]) -> Dict[str, Any]:
        """Get statistics about transformed articles"""
        if not articles:
            return {
                "total_articles": 0,
                "by_source": {},
                "by_language": {},
                "by_status": {},
                "unique_hashes": 0
            }
        
        stats = {
            "total_articles": len(articles),
            "by_source": {},
            "by_language": {},
            "by_status": {},
            "unique_hashes": len(set(a.content_hash for a in articles))
        }
        
        for article in articles:
            # Count by source
            source = article.source
            stats["by_source"][source] = stats["by_source"].get(source, 0) + 1
            
            # Count by language
            lang = article.language
            stats["by_language"][lang] = stats["by_language"].get(lang, 0) + 1
            
            # Count by status
            status = article.status
            stats["by_status"][status] = stats["by_status"].get(status, 0) + 1
        
        return stats
