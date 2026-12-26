# Ranges are physical PDF pages, inclusive. Section boundaries were checked against the PDFs.
SOURCES = {
    "coc-2005-article-244.html": (
        1, 1, "Code des obligations et des contrats", "2005-08-15", None, None,
        "https://www.wipo.int/wipolex/en/text/201900",
    ),
    "jort-journal-officiel-fr-2025-061.pdf": (
        2, 5, "Loi n° 2025-9", "2025-05-21", "2025-05-23", "61",
        "https://lake.jort.tn/journal-officiel/fr/2025/061.pdf",
    ),
    "jort-journal-officiel-fr-2025-148.pdf": (
        2, 27, "Loi de finances 2026 (loi n° 2025-17)", "2025-12-12", "2025-12-12", "148",
        "https://jort.tn/view/journal-officiel/fr/2025/148/",
    ),
    "Loi n° 2018-20.pdf": (
        1, 3, "Startup Act (loi n° 2018-20)", "2018-04-17", "2018-04-20", "32",
        None,
    ),
}
# The supplied issue contains decrees and orders. It does not contain Law 2024-41.
EXCLUDED_FILES = {"jort-journal-officiel-fr-2024-096.pdf"}


def supported_pdf_pages(filename: str, page_count: int) -> tuple[int, int]:
    if filename in EXCLUDED_FILES:
        return 1, 0
    if filename in SOURCES:
        first, last, *_ = SOURCES[filename]
        if last > page_count:
            raise ValueError(f"Source PDF is incomplete: {filename}")
        return first, last
    return 1, page_count
