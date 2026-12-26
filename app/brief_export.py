"""Unicode case brief with the same editorial palette as the workspace."""
from datetime import date
import json
from io import BytesIO
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

FONTS = Path(__file__).parent / "assets"
WINE = (116, 29, 53)
INK = (36, 29, 32)
MUTED = (98, 86, 91)

MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre")


def legal_date(value):
    try:
        day = date.fromisoformat(value)
        return f"{day.day} {MONTHS[day.month - 1]} {day.year}"
    except (TypeError, ValueError):
        return str(value)


DRAFT_FIELDS = (
    ("Déclaration de la personne", "statement"), ("Faits rapportés", "facts"),
    ("Dates à préciser", "missing_dates"), ("Questions pour l’avocat", "questions"),
    ("Pièces à préparer", "documents"), ("Extrait du contrat sélectionné", "contract_excerpt"),
)


class BrandedPDF(FPDF):
    def header(self):
        self.set_font("Editorial", size=18)
        self.set_text_color(*WINE)
        self.cell(0, 11, "9anounAI", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(220, 207, 208)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(8)

    def footer(self):
        self.set_y(-16)
        self.set_font("Reading", size=10)
        self.set_text_color(*MUTED)
        self.cell(0, 8, f"Fiche de dossier  |  Page {self.page_no()}")

    def paragraph(self, text):
        if not text:
            return
        self.set_font("Reading", size=11)
        self.set_text_color(*INK)
        self.multi_cell(0, 5.4, str(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def section(self, title, content):
        if not content:
            return
        if self.will_page_break(24):
            self.add_page()
        self.ln(5)
        self.set_font("Editorial", size=14)
        self.set_text_color(*WINE)
        self.cell(0, 8, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.paragraph(content)


class CaseBriefExporter:
    def generate_pdf(self, case):
        from app.config import settings

        pdf = BrandedPDF()
        pdf.set_margins(23, 18, 23)
        pdf.set_auto_page_break(True, margin=24)
        pdf.add_font("Editorial", fname=FONTS / "SourceSerif4-Regular.ttf")
        pdf.add_font("Reading", fname=FONTS / "SourceSans3-Regular.ttf")
        pdf.set_title(f"Fiche de dossier {case.id}")
        pdf.set_author("9anounAI")
        pdf.add_page()
        pdf.set_font("Editorial", size=26)
        pdf.set_text_color(*WINE)
        pdf.cell(0, 14, f"Fiche de dossier {case.id}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        first_match = case.match_requests[0] if case.match_requests else None
        if first_match and first_match.lawyer:
            lawyer = first_match.lawyer
            demo = " (profil d’exemple)" if lawyer.is_demo else ""
            pdf.paragraph(f"{lawyer.full_name}{demo}\n{lawyer.city} · {', '.join(lawyer.get_specialties())}")
            statuses = {"pending": "En attente", "accepted": "Acceptée", "declined": "Refusée", "completed": "Terminée"}
            pdf.paragraph(f"Demande {statuses.get(first_match.status, first_match.status).lower()}")
        if case.created_at:
            pdf.paragraph(f"Enregistrée le {case.created_at:%d/%m/%Y}")
        pdf.section("Personne à l’origine du dossier", "\n".join(
            value for value in (case.user_name, case.user_email, case.user_phone) if value
        ))
        pdf.section("Question à l’origine du dossier", case.original_question)
        saved = json.loads(case.reviewed_draft) if case.reviewed_draft else {}
        for label, key in DRAFT_FIELDS:
            pdf.section(label, saved.get(key))
        risk = {"low": "Faible", "medium": "Modéré", "high": "Élevé"}.get(case.risk_level, "Indéterminé")
        pdf.section("Résumé de l’analyse", case.ai_summary)
        pdf.paragraph(f"Niveau de risque indicatif : {risk}")
        if case.detected_specialty:
            pdf.paragraph(f"Domaine proposé : {case.detected_specialty}")
        for citation in json.loads(case.cited_articles or "[]"):
            title = f"{citation.get('source', '')}, {citation.get('article_number', '')}"
            lines = []
            for label, key in (("Loi du", "instrument_date"), ("Publication le", "publication_date"),
                               ("Entrée en vigueur", "effective_date"), ("Relecture le", "review_date"),
                               ("Page du JORT", "page")):
                if citation.get(key) not in (None, "", "unknown"):
                    value = legal_date(citation[key]) if key.endswith("_date") else citation[key]
                    lines.append(f"{label} {value}")
            if citation.get("effective_date") in (None, "", "unknown"):
                lines.append("Entrée en vigueur : date non établie.")
            if citation.get("review_date") in (None, "", "unknown"):
                lines.append("Relecture juridique : non documentée.")
            if citation.get("version_status") == "historical":
                lines.append("Édition historique. Applicabilité actuelle non établie.")
            if citation.get("source_url"):
                lines.append(citation["source_url"])
            if citation.get("excerpt"):
                lines.append(citation["excerpt"])
            pdf.section(title, "\n".join(lines) or "Passage indisponible.")
        pdf.section("Information juridique", settings.legal_disclaimer)
        return BytesIO(pdf.output())
