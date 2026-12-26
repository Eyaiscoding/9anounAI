"""Regenerate the one-page fictional contract used by the live upload flow."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fpdf.enums import XPos, YPos
from app.brief_export import BrandedPDF, FONTS, WINE

ROOT = Path(__file__).resolve().parents[1]


class ExamplePDF(BrandedPDF):
    def header(self):
        pass

    def footer(self):
        pass

pdf = ExamplePDF()
pdf.set_margins(23, 23, 23)
pdf.add_font("Editorial", fname=FONTS / "SourceSerif4-Regular.ttf")
pdf.add_font("Reading", fname=FONTS / "SourceSans3-Regular.ttf")
pdf.set_title("Contrat de travail fictif")
pdf.add_page()
pdf.set_font("Editorial", size=24)
pdf.set_text_color(*WINE)
pdf.cell(0, 14, "Contrat à durée déterminée", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
pdf.section("Article 1. Objet", "Remplacement temporaire d’une salariée absente.")
pdf.section("Article 2. Durée", "Du 1er février au 30 avril 2027.")
pdf.section("Article 3. Période d’essai", "Une période d’essai de trente jours est prévue.")
path = ROOT / "frontend" / "public" / "Contrat_exemple.pdf"
path.parent.mkdir(parents=True, exist_ok=True)
pdf.output(path)

