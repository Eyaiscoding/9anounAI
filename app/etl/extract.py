"""
ETL Extract Module - Extract text from PDF and HTML legal documents
Supports JORT PDFs and official Tunisian legal texts
"""
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import re

# PDF extraction
try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

# HTML extraction
try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

logger = logging.getLogger(__name__)


@dataclass
class ExtractedDocument:
    """Represents an extracted legal document"""
    file_path: str
    raw_text: str
    file_type: str  # 'pdf' or 'html'
    metadata: Dict[str, Any]
    extraction_method: str


class LegalDocumentExtractor:
    """Extract text from PDF and HTML legal documents"""
    
    def __init__(self, raw_data_dir: str = "./data/raw"):
        """
        Initialize extractor
        
        Args:
            raw_data_dir: Directory containing raw legal documents
        """
        self.raw_data_dir = Path(raw_data_dir)
        
        if not self.raw_data_dir.exists():
            self.raw_data_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created raw data directory: {self.raw_data_dir}")
    
    def extract_all(self) -> List[ExtractedDocument]:
        """
        Extract text from all supported documents in raw data directory
        
        Returns:
            List of extracted documents
        """
        extracted_docs = []
        
        # Extract PDFs
        pdf_files = list(self.raw_data_dir.glob("**/*.pdf"))
        logger.info(f"Found {len(pdf_files)} PDF files")
        
        for pdf_path in pdf_files:
            try:
                doc = self.extract_pdf(pdf_path)
                if doc:
                    extracted_docs.append(doc)
                    logger.info(f"✓ Extracted: {pdf_path.name}")
            except Exception as e:
                logger.error(f"✗ Failed to extract {pdf_path.name}: {e}")
        
        # Extract HTML files
        html_files = list(self.raw_data_dir.glob("**/*.html")) + \
                     list(self.raw_data_dir.glob("**/*.htm"))
        logger.info(f"Found {len(html_files)} HTML files")
        
        for html_path in html_files:
            try:
                doc = self.extract_html(html_path)
                if doc:
                    extracted_docs.append(doc)
                    logger.info(f"✓ Extracted: {html_path.name}")
            except Exception as e:
                logger.error(f"✗ Failed to extract {html_path.name}: {e}")
        
        logger.info(f"Successfully extracted {len(extracted_docs)} documents")
        return extracted_docs
    
    def extract_pdf(self, pdf_path: Path) -> Optional[ExtractedDocument]:
        """
        Extract text from PDF file
        
        Args:
            pdf_path: Path to PDF file
        
        Returns:
            ExtractedDocument or None if extraction fails
        """
        # Try PyMuPDF first (better quality)
        if HAS_PYMUPDF:
            try:
                return self._extract_pdf_pymupdf(pdf_path)
            except Exception as e:
                logger.warning(f"PyMuPDF extraction failed for {pdf_path.name}: {e}")
        
        # Fallback to pypdf
        if HAS_PYPDF:
            try:
                return self._extract_pdf_pypdf(pdf_path)
            except Exception as e:
                logger.error(f"pypdf extraction failed for {pdf_path.name}: {e}")
        
        raise RuntimeError(
            "No PDF library available. Install: pip install pymupdf or pip install pypdf"
        )
    
    def _extract_pdf_pymupdf(self, pdf_path: Path) -> ExtractedDocument:
        """Extract PDF using PyMuPDF (better quality, handles Arabic)"""
        doc = fitz.open(pdf_path)
        
        text_parts = []
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text()
            text_parts.append(text)
        
        doc.close()
        
        raw_text = "\n".join(text_parts)
        
        # Extract basic metadata
        metadata = self._extract_pdf_metadata(pdf_path, raw_text)
        
        return ExtractedDocument(
            file_path=str(pdf_path),
            raw_text=raw_text,
            file_type="pdf",
            metadata=metadata,
            extraction_method="pymupdf"
        )
    
    def _extract_pdf_pypdf(self, pdf_path: Path) -> ExtractedDocument:
        """Extract PDF using pypdf (fallback)"""
        reader = PdfReader(pdf_path)
        
        text_parts = []
        for page in reader.pages:
            text = page.extract_text()
            text_parts.append(text)
        
        raw_text = "\n".join(text_parts)
        
        # Extract basic metadata
        metadata = self._extract_pdf_metadata(pdf_path, raw_text)
        
        return ExtractedDocument(
            file_path=str(pdf_path),
            raw_text=raw_text,
            file_type="pdf",
            metadata=metadata,
            extraction_method="pypdf"
        )
    
    def _extract_pdf_metadata(self, pdf_path: Path, raw_text: str) -> Dict[str, Any]:
        """Extract metadata from PDF filename and content"""
        metadata = {
            "filename": pdf_path.name,
            "file_size": pdf_path.stat().st_size
        }
        
        # Try to extract JORT number from filename or content
        # Pattern: JORT_2025_015 or JORT-2025-015
        jort_pattern = r"JORT[_-](\d{4})[_-](\d{2,3})"
        
        # Check filename
        filename_match = re.search(jort_pattern, pdf_path.name, re.IGNORECASE)
        if filename_match:
            metadata["jort_year"] = filename_match.group(1)
            metadata["jort_number"] = filename_match.group(2)
        
        # Check content (first 1000 chars)
        content_match = re.search(jort_pattern, raw_text[:1000], re.IGNORECASE)
        if content_match and "jort_year" not in metadata:
            metadata["jort_year"] = content_match.group(1)
            metadata["jort_number"] = content_match.group(2)
        
        # Detect language (French or Arabic)
        arabic_chars = len(re.findall(r'[\u0600-\u06FF]', raw_text[:2000]))
        french_chars = len(re.findall(r'[a-zA-ZÀ-ÿ]', raw_text[:2000]))
        
        if arabic_chars > french_chars:
            metadata["language"] = "ar"
        else:
            metadata["language"] = "fr"
        
        return metadata
    
    def extract_html(self, html_path: Path) -> Optional[ExtractedDocument]:
        """
        Extract text from HTML file
        
        Args:
            html_path: Path to HTML file
        
        Returns:
            ExtractedDocument or None if extraction fails
        """
        if not HAS_BS4:
            raise RuntimeError("BeautifulSoup4 not installed. Install: pip install beautifulsoup4")
        
        try:
            with open(html_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Remove script and style tags
            for tag in soup(['script', 'style', 'nav', 'header', 'footer']):
                tag.decompose()
            
            # Extract text
            raw_text = soup.get_text(separator='\n', strip=True)
            
            # Extract metadata
            metadata = self._extract_html_metadata(html_path, soup, raw_text)
            
            return ExtractedDocument(
                file_path=str(html_path),
                raw_text=raw_text,
                file_type="html",
                metadata=metadata,
                extraction_method="beautifulsoup4"
            )
        
        except Exception as e:
            logger.error(f"HTML extraction failed for {html_path.name}: {e}")
            return None
    
    def _extract_html_metadata(
        self,
        html_path: Path,
        soup: Any,
        raw_text: str
    ) -> Dict[str, Any]:
        """Extract metadata from HTML"""
        metadata = {
            "filename": html_path.name,
            "file_size": html_path.stat().st_size
        }
        
        # Try to extract title
        title_tag = soup.find('title')
        if title_tag:
            metadata["title"] = title_tag.get_text(strip=True)
        
        # Try to extract meta description
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc:
            metadata["description"] = meta_desc.get('content', '')
        
        # Detect language
        html_tag = soup.find('html')
        if html_tag and html_tag.get('lang'):
            lang = html_tag.get('lang', '').lower()
            if 'ar' in lang:
                metadata["language"] = "ar"
            elif 'fr' in lang:
                metadata["language"] = "fr"
        else:
            # Fallback: detect from content
            arabic_chars = len(re.findall(r'[\u0600-\u06FF]', raw_text[:2000]))
            french_chars = len(re.findall(r'[a-zA-ZÀ-ÿ]', raw_text[:2000]))
            metadata["language"] = "ar" if arabic_chars > french_chars else "fr"
        
        return metadata
    
    def get_extraction_stats(self, docs: List[ExtractedDocument]) -> Dict[str, Any]:
        """Get statistics about extracted documents"""
        if not docs:
            return {
                "total_documents": 0,
                "by_type": {},
                "by_language": {},
                "total_characters": 0
            }
        
        stats = {
            "total_documents": len(docs),
            "by_type": {},
            "by_language": {},
            "total_characters": sum(len(doc.raw_text) for doc in docs)
        }
        
        # Count by file type
        for doc in docs:
            file_type = doc.file_type
            stats["by_type"][file_type] = stats["by_type"].get(file_type, 0) + 1
        
        # Count by language
        for doc in docs:
            lang = doc.metadata.get("language", "unknown")
            stats["by_language"][lang] = stats["by_language"].get(lang, 0) + 1
        
        return stats
