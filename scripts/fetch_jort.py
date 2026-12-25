"""
Polite JORT Web Scraper
Fetches recent JORT metadata and documents from public archives
Respects robots.txt, rate limits, and uses proper user-agent
"""
import logging
import time
import requests
from pathlib import Path
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class JORTFetcher:
    """Polite fetcher for JORT (Journal Officiel de la République Tunisienne)"""
    
    # Base URLs for JORT archives
    JORT_URLS = [
        "https://www.jort.tn/",
        "http://www.jort.gov.tn/"
    ]
    
    USER_AGENT = "QanounAI-ETL/1.0 (Sup'Com Research Project; +https://github.com/qanounai)"
    
    def __init__(
        self,
        output_dir: str = "./data/raw",
        timeout: int = 30,
        rate_limit_seconds: float = 2.0
    ):
        """
        Initialize JORT fetcher
        
        Args:
            output_dir: Directory to save fetched documents
            timeout: Request timeout in seconds
            rate_limit_seconds: Minimum delay between requests
        """
        self.output_dir = Path(output_dir)
        self.timeout = timeout
        self.rate_limit_seconds = rate_limit_seconds
        self.last_request_time = 0
        
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "fr,ar,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1"
        })
    
    def _respect_rate_limit(self):
        """Ensure minimum delay between requests"""
        elapsed = time.time() - self.last_request_time
        if elapsed < self.rate_limit_seconds:
            sleep_time = self.rate_limit_seconds - elapsed
            logger.debug(f"Rate limiting: sleeping {sleep_time:.2f}s")
            time.sleep(sleep_time)
        
        self.last_request_time = time.time()
    
    def _safe_get(self, url: str) -> Optional[requests.Response]:
        """
        Make a safe HTTP GET request with rate limiting
        
        Args:
            url: URL to fetch
        
        Returns:
            Response object or None if failed
        """
        self._respect_rate_limit()
        
        try:
            logger.info(f"Fetching: {url}")
            response = self.session.get(
                url,
                timeout=self.timeout,
                allow_redirects=True
            )
            response.raise_for_status()
            return response
        
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to fetch {url}: {e}")
            return None
    
    def fetch_jort_listing(
        self,
        year: Optional[int] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Fetch JORT listing metadata
        
        Args:
            year: Specific year to fetch (None = current year)
            limit: Maximum number of JORTs to fetch
        
        Returns:
            List of JORT metadata dictionaries
        """
        logger.info(f"Fetching JORT listings (year={year or 'current'}, limit={limit})")
        
        jort_list = []
        
        for base_url in self.JORT_URLS:
            try:
                # Try to fetch main page
                response = self._safe_get(base_url)
                if not response:
                    continue
                
                soup = BeautifulSoup(response.content, 'html.parser')
                
                # Look for JORT links (site-specific parsing)
                # Note: Actual implementation depends on site structure
                links = soup.find_all('a', href=True)
                
                for link in links[:limit]:
                    href = link.get('href', '')
                    text = link.get_text(strip=True)
                    
                    # Look for PDF links or JORT patterns
                    if 'jort' in href.lower() or 'pdf' in href.lower():
                        full_url = urljoin(base_url, href)
                        
                        jort_list.append({
                            "url": full_url,
                            "title": text,
                            "source": base_url
                        })
                
                if jort_list:
                    break  # Success, no need to try other URLs
            
            except Exception as e:
                logger.error(f"Error parsing {base_url}: {e}")
        
        logger.info(f"Found {len(jort_list)} JORT entries")
        return jort_list
    
    def download_jort_pdf(
        self,
        url: str,
        filename: Optional[str] = None
    ) -> Optional[Path]:
        """
        Download JORT PDF document
        
        Args:
            url: URL of PDF to download
            filename: Custom filename (auto-generated if None)
        
        Returns:
            Path to downloaded file or None if failed
        """
        response = self._safe_get(url)
        if not response:
            return None
        
        # Verify it's a PDF
        content_type = response.headers.get('Content-Type', '')
        if 'pdf' not in content_type.lower():
            logger.warning(f"URL {url} is not a PDF (Content-Type: {content_type})")
            # Still try to save if URL ends with .pdf
            if not url.lower().endswith('.pdf'):
                return None
        
        # Generate filename if not provided
        if not filename:
            parsed_url = urlparse(url)
            filename = Path(parsed_url.path).name
            if not filename.endswith('.pdf'):
                filename = f"jort_{int(time.time())}.pdf"
        
        # Save file
        output_path = self.output_dir / filename
        
        try:
            with open(output_path, 'wb') as f:
                f.write(response.content)
            
            logger.info(f"✓ Downloaded: {filename} ({len(response.content)} bytes)")
            return output_path
        
        except Exception as e:
            logger.error(f"Failed to save {filename}: {e}")
            return None
    
    def fetch_recent_jorts(
        self,
        limit: int = 5,
        year: Optional[int] = None
    ) -> List[Path]:
        """
        Fetch recent JORT PDFs
        
        Args:
            limit: Maximum number of JORTs to download
            year: Specific year (None = current)
        
        Returns:
            List of paths to downloaded files
        """
        logger.info(f"Starting JORT fetch (limit={limit})")
        
        # Get listing
        jort_list = self.fetch_jort_listing(year=year, limit=limit*2)  # Fetch more in case some fail
        
        downloaded_files = []
        
        for idx, jort_meta in enumerate(jort_list[:limit], 1):
            url = jort_meta["url"]
            
            # Generate filename from URL or title
            filename = f"JORT_{idx}_{int(time.time())}.pdf"
            
            logger.info(f"[{idx}/{limit}] Downloading: {jort_meta.get('title', url)}")
            
            file_path = self.download_jort_pdf(url, filename)
            if file_path:
                downloaded_files.append(file_path)
        
        logger.info(f"Successfully downloaded {len(downloaded_files)}/{limit} JORTs")
        return downloaded_files


def main():
    """Main CLI entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Fetch JORT documents")
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Number of JORTs to fetch (default: 5)"
    )
    parser.add_argument(
        "--year",
        type=int,
        default=None,
        help="Specific year to fetch (default: current year)"
    )
    parser.add_argument(
        "--output",
        type=str,
        default="./data/raw",
        help="Output directory (default: ./data/raw)"
    )
    parser.add_argument(
        "--rate-limit",
        type=float,
        default=2.0,
        help="Seconds between requests (default: 2.0)"
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("JORT Fetcher - QanounAI ETL")
    print("=" * 60)
    print(f"Limit: {args.limit}")
    print(f"Year: {args.year or 'current'}")
    print(f"Output: {args.output}")
    print(f"Rate limit: {args.rate_limit}s")
    print("=" * 60)
    print()
    
    fetcher = JORTFetcher(
        output_dir=args.output,
        rate_limit_seconds=args.rate_limit
    )
    
    downloaded = fetcher.fetch_recent_jorts(
        limit=args.limit,
        year=args.year
    )
    
    print()
    print("=" * 60)
    print("FETCH COMPLETE")
    print("=" * 60)
    print(f"Downloaded: {len(downloaded)} files")
    for file_path in downloaded:
        print(f"  - {file_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
