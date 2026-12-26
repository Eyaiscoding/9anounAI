"""Structure locally sourced statutes without treating cross-references as headings."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re
import unicodedata

from app.etl.extract import ExtractedDocument
from app.etl.transform_paths import EXCLUDED_FILES, SOURCES

DASH = r"[-‐‑–—−]"
HEADING = re.compile(
    rf"^[ \t]*(?P<form>Article|Art\.?|الفصل)[ \t]+"
    rf"(?P<number>premier|1er|الأول|\d+(?:[ \t]*\n?[ \t]*{DASH}[ \t]*\n?[ \t]*\d+)?"
    r"(?:[ \t]+(?:bis|ter|quater|quinquies|sexies))?)"
    r"(?P<alin>[ \t]+premier alinéa)?(?:[ \t]*\(\s*nouveau\s*\))?"
    rf"[ \t]*(?:[:.—–]|-)",
    re.MULTILINE | re.IGNORECASE,
)
FINANCE_HEADING = re.compile(
    r"^[ 	]*(?P<form>Art\.|Article)[ 	]+(?P<number>premier|\d+)[ 	]*"
    r"(?:\(nouveau\)[ 	]*)?[-–—:]", re.IGNORECASE | re.MULTILINE,
)
HEADER = re.compile(
    r"(?im)^\s*(?:Page (\d+)\s+Journal Officiel[^\n]*?N°\s*\d+|"
    r"N°\s*\d+\s+Journal Officiel[^\n]*?Page (\d+))[ \t]*"
)
SIGNATURE = re.compile(r"(?im)^Tunis, le .+$")
END_NOTES = re.compile(r"(?ims)^_{4,}[^\n]*\n\(1\) Travaux pr.paratoires[^\n]*\n.*?\d{4}\.[ \t]*")
SECTION = re.compile(r"(?im)^(?:Chapitre|Titre)\s+[^\n]+\n[^\n]+\n")

@dataclass
class LegalArticle:
    content: str
    source: str
    article_number: str
    effective_date: str | None
    jort_number: str | None
    status: str
    verified_by_lawyer: bool
    language: str
    keywords: list[str]
    section: str | None
    content_hash: str
    extracted_at: str
    instrument_date: str | None = None
    publication_date: str | None = None
    review_date: str | None = None
    instrument: str | None = None
    source_url: str | None = None
    page: int | None = None
    pdf_page: int | None = None
    source_file: str | None = None
    source_hash: str | None = None

    def to_dict(self):
        return asdict(self)

    @property
    def source_id(self):
        identity = json.dumps([self.source_file, self.source, self.article_number], ensure_ascii=False)
        return hashlib.sha256(identity.encode()).hexdigest()


def normalize_text(raw: str, *, normalize_numbers=True) -> str:
    raw = unicodedata.normalize("NFC", raw).replace("\r\n", "\n")
    raw = raw.translate(str.maketrans({"\u00a0": " ", "\u202f": " ", "\u200e": None,
                                      "\u200f": None, "\ufeff": None}))
    if not normalize_numbers:
        return raw
    return re.sub(rf"(?<=\d)[ \t]*(?:\n[ \t]*)?{DASH}[ \t]*(?:\n[ \t]*)?(?=\d)", "-", raw)


def normalize_passage(text: str) -> str:
    """Compare legal quotations allowing typography and whitespace only."""
    text = normalize_text(text).translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'}))
    return " ".join(text.split())


class LegalDocumentTransformer:
    def __init__(self, processed_data_dir="./data/processed"):
        self.processed_data_dir = Path(processed_data_dir)

    def transform_all(self, extracted_docs):
        articles = {}
        for doc in extracted_docs:
            for article in self.transform(doc):
                if article.source_id in articles:
                    raise ValueError(f"Ambiguous article identity: {article.source} {article.article_number}")
                articles[article.source_id] = article
        return list(articles.values())

    def transform(self, doc: ExtractedDocument):
        name = doc.metadata.get("filename", Path(doc.file_path).name)
        if name in EXCLUDED_FILES:
            return []
        pages = doc.metadata.get("pages") or doc.raw_text.split("\f")
        first, last, instrument, instrument_date, publication, journal, url = SOURCES.get(
            name,
            (1, len(pages), doc.metadata.get("title", name), None, None, None, None),
        )
        if name.startswith("jort-") and name not in SOURCES:
            raise ValueError(f"Declare the instrument and page range for {name} before indexing.")
        body_parts = []
        page_ranges = []
        offset = 0
        for number, raw in enumerate(pages[first - 1:last], first):
            raw = normalize_text(raw, normalize_numbers=not name.endswith("2025-148.pdf"))
            # PDF 148 places these two headings on the last line of their title.
            if name.endswith("2025-148.pdf"):
                raw = re.sub(r"[ \t]+(?=Art\. (?:32|57) [–-])", "\n", raw)
            header = HEADER.match(raw)
            printed = int(header[1] or header[2]) if header else None
            if header:
                raw = raw[header.end():]
            raw = END_NOTES.sub("", raw)
            # A signature closes the selected law even if another begins on the same page.
            end = SIGNATURE.search(raw)
            raw = raw[:end.start()] if end else raw
            page_ranges.append((offset, printed, number))
            part = raw.strip() + "\n"
            body_parts.append(part)
            offset += len(part)
            if end:
                break
        body = "".join(body_parts)
        pattern = FINANCE_HEADING if name.endswith("2025-148.pdf") else HEADING
        headings = list(pattern.finditer(body))
        if name.endswith("2025-148.pdf"):
            main_headings = []
            for heading in headings:
                expected = str(len(main_headings) + 1)
                if heading["number"].lower() in ({"1", "1er", "premier"} if expected == "1" else {expected}):
                    main_headings.append(heading)
            if main_headings[-1]["number"] != "110":
                raise ValueError("Finances 2026: la succession des articles principaux est incomplète.")
            headings = main_headings
        parent = None
        articles = []
        source_bytes = Path(doc.file_path)
        source_hash = hashlib.sha256(
            source_bytes.read_bytes() if source_bytes.is_file() else doc.raw_text.encode()
        ).hexdigest()
        for i, heading in enumerate(headings):
            number = " ".join(heading["number"].lower().split())
            if number in {"premier", "1er"}:
                number = "1"
            if heading.groupdict().get("alin"):
                number += ", premier alinéa"
            formal = heading["form"].lower()
            if formal.startswith("art") and formal != "article":
                parent = number
            elif number == "1":
                parent = "1"
            amended = instrument == "Loi n° 2025-9" and formal == "article" and number != "1"
            source = "Code du travail" if amended else instrument
            end = headings[i+1].start() if i+1 < len(headings) else len(body)
            content = SECTION.sub("", body[heading.end():end]).strip()
            if not content:
                continue
            article_page = next(p for p in reversed(page_ranges) if p[0] <= heading.start())
            language = doc.metadata.get("language", "fr")
            id_label = "الفصل" if language == "ar" else "Article"
            article_number = f"{id_label} {number}"
            section = f"Article {parent} de la {instrument}" if amended else None
            default_status = "historical" if name == "coc-2005-article-244.html" else "unknown"
            status = doc.metadata.get("article_statuses", {}).get(article_number, default_status)
            if status not in {"unknown", "en_vigueur", "modifie", "abroge", "superseded", "historical"}:
                raise ValueError(f"Unexpected article status: {status}")
            page_url = f"{url}#page={article_page[2]}" if url and url.endswith(".pdf") else url
            articles.append(LegalArticle(
                content=content, source=source, article_number=article_number, effective_date=None,
                jort_number=journal, status=status, verified_by_lawyer=False, language=language,
                keywords=[], section=section, content_hash=hashlib.sha256(content.encode()).hexdigest(),
                extracted_at=datetime.now(timezone.utc).isoformat(), instrument_date=instrument_date,
                publication_date=publication, instrument=instrument, source_url=page_url,
                page=article_page[1], pdf_page=article_page[2], source_file=name, source_hash=source_hash,
            ))
        return articles

    def save_to_jsonl(self, articles):
        self.processed_data_dir.mkdir(parents=True, exist_ok=True)
        path = self.processed_data_dir / "articles.jsonl"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            "".join(json.dumps(a.to_dict(), ensure_ascii=False) + "\n" for a in articles), encoding="utf-8"
        )
        temporary.replace(path)
        return path

    def get_transform_stats(self, articles):
        counts = {}
        for key in ("source", "language", "status"):
            groups = {}
            for article in articles:
                value = getattr(article, key)
                groups[value] = groups.get(value, 0) + 1
            counts[f"by_{key}"] = groups
        return {"total_articles": len(articles), "unique_hashes": len({a.content_hash for a in articles}), **counts}
