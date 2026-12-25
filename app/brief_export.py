"""
Case Brief PDF Export with 9anounAI Branding
Generates professional legal case briefs with citations
Brand colors: #955851 (accent), #ecd7d2 (callout), white background
"""
import json
import logging
from datetime import datetime
from io import BytesIO
from typing import Optional

from fpdf import FPDF

from app.database import Case

logger = logging.getLogger(__name__)


class BrandedPDF(FPDF):
    """Custom PDF class with 9anounAI branding"""
    
    # Brand colors
    ACCENT_COLOR = (149, 88, 81)       # #955851 - Headers
    CALLOUT_COLOR = (236, 215, 210)    # #ecd7d2 - Background boxes
    TEXT_COLOR = (40, 40, 40)          # Dark gray for text
    LIGHT_GRAY = (200, 200, 200)       # Borders
    
    def __init__(self):
        super().__init__()
        self.set_auto_page_break(auto=True, margin=20)
    
    def header(self):
        """Page header with 9anounAI branding"""
        # Logo text (since we don't have logo file)
        self.set_font('Arial', 'B', 20)
        self.set_text_color(*self.ACCENT_COLOR)
        self.cell(0, 10, '9anounAI', 0, 0, 'L')
        
        # Subtitle
        self.set_font('Arial', '', 10)
        self.set_text_color(100, 100, 100)
        self.cell(0, 10, 'Legal Case Brief', 0, 1, 'R')
        
        # Line separator
        self.set_draw_color(*self.ACCENT_COLOR)
        self.set_line_width(0.5)
        self.line(10, 20, 200, 20)
        
        self.ln(5)
    
    def footer(self):
        """Page footer"""
        self.set_y(-15)
        self.set_font('Arial', 'I', 8)
        self.set_text_color(150, 150, 150)
        
        # Disclaimer
        self.cell(0, 10, 'AI-Generated Legal Brief - Not Legal Advice', 0, 0, 'L')
        
        # Page number
        self.cell(0, 10, f'Page {self.page_no()}/{{nb}}', 0, 0, 'R')
    
    def section_title(self, title: str):
        """Add section title with accent color"""
        self.set_font('Arial', 'B', 14)
        self.set_text_color(*self.ACCENT_COLOR)
        self.cell(0, 10, title, 0, 1, 'L')
        self.ln(2)
    
    def info_box(self, label: str, value: str, full_width: bool = False):
        """Add info box with label and value"""
        self.set_font('Arial', 'B', 10)
        self.set_text_color(*self.TEXT_COLOR)
        
        if full_width:
            self.cell(0, 8, label, 0, 1)
            self.set_font('Arial', '', 10)
            self.multi_cell(0, 6, value)
        else:
            self.cell(60, 8, label, 0, 0)
            self.set_font('Arial', '', 10)
            self.cell(0, 8, value, 0, 1)
        
        self.ln(2)
    
    def callout_box(self, text: str):
        """Add callout box with background color"""
        # Save current position
        x = self.get_x()
        y = self.get_y()
        
        # Draw background
        self.set_fill_color(*self.CALLOUT_COLOR)
        self.rect(x, y, 190, 20, 'F')
        
        # Add text
        self.set_font('Arial', 'I', 10)
        self.set_text_color(*self.TEXT_COLOR)
        self.multi_cell(190, 6, text, 0, 'L')
        
        self.ln(5)
    
    def risk_badge(self, risk_level: str):
        """Add colored risk level badge"""
        # Risk level colors
        risk_colors = {
            "low": (46, 204, 113),     # Green
            "medium": (241, 196, 15),  # Yellow
            "high": (231, 76, 60)      # Red
        }
        
        color = risk_colors.get(risk_level.lower(), (150, 150, 150))
        
        self.set_font('Arial', 'B', 11)
        self.set_fill_color(*color)
        self.set_text_color(255, 255, 255)
        
        risk_text = f" {risk_level.upper()} "
        self.cell(40, 8, risk_text, 0, 0, 'C', fill=True)
        self.set_text_color(*self.TEXT_COLOR)
        self.ln(10)


class CaseBriefExporter:
    """Export case briefs to PDF format"""
    
    def __init__(self):
        pass
    
    def _sanitize_text(self, text: str) -> str:
        """Remove special Unicode characters not supported by Arial font"""
        if not text:
            return ""
        
        # Replace common French ligatures and special chars
        replacements = {
            'œ': 'oe',
            'Œ': 'OE',
            'æ': 'ae',
            'Æ': 'AE',
            '€': 'EUR',
            '—': '-',
            '–': '-',
            '"': '"',
            '"': '"',
            ''': "'",
            ''': "'",
            '…': '...'
        }
        
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        # Encode to latin-1 and back to remove any other unsupported chars
        try:
            text = text.encode('latin-1', errors='ignore').decode('latin-1')
        except:
            pass
        
        return text
    
    def generate_pdf(self, case: Case) -> BytesIO:
        """
        Generate PDF case brief from Case object
        
        Args:
            case: Case database object
        
        Returns:
            BytesIO buffer containing PDF data
        """
        pdf = BrandedPDF()
        pdf.alias_nb_pages()
        pdf.add_page()
        
        # Title
        pdf.set_font('Arial', 'B', 18)
        pdf.set_text_color(*BrandedPDF.ACCENT_COLOR)
        pdf.cell(0, 12, 'Case Brief & Legal Analysis', 0, 1, 'C')
        pdf.ln(5)
        
        # Case metadata section
        pdf.section_title('Case Information')
        pdf.info_box('Case ID:', f"#{case.id}")
        pdf.info_box('Created:', case.created_at.strftime('%d %B %Y at %H:%M') if case.created_at else "N/A")
        pdf.info_box('Language:', case.language.upper())
        
        if case.detected_specialty:
            pdf.info_box('Specialty:', case.detected_specialty)
        
        # Risk level with badge
        if case.risk_level:
            pdf.set_font('Arial', 'B', 10)
            pdf.cell(60, 8, 'Risk Level:', 0, 0)
            pdf.risk_badge(case.risk_level)
        
        pdf.ln(5)
        
        # User information (if provided)
        if case.user_name or case.user_email:
            pdf.section_title('Contact Information')
            if case.user_name:
                pdf.info_box('Name:', case.user_name)
            if case.user_email:
                pdf.info_box('Email:', case.user_email)
            if case.user_phone:
                pdf.info_box('Phone:', case.user_phone)
            pdf.ln(5)
        
        # Original question
        pdf.section_title('Legal Question')
        pdf.set_font('Arial', '', 11)
        pdf.set_text_color(*BrandedPDF.TEXT_COLOR)
        pdf.multi_cell(0, 6, self._sanitize_text(case.original_question))
        pdf.ln(5)
        
        # AI Analysis summary
        if case.ai_summary:
            pdf.section_title('AI Analysis Summary')
            pdf.callout_box(self._sanitize_text(case.ai_summary))
        
        # Legal citations
        if case.cited_articles:
            try:
                citations = json.loads(case.cited_articles)
                if citations:
                    pdf.section_title('Legal Citations & References')
                    
                    for idx, citation in enumerate(citations[:10], 1):  # Limit to 10 citations
                        pdf.set_font('Arial', 'B', 10)
                        pdf.set_text_color(*BrandedPDF.ACCENT_COLOR)
                        pdf.cell(0, 8, f"{idx}. {citation.get('article_number', 'N/A')}", 0, 1)
                        
                        pdf.set_font('Arial', '', 9)
                        pdf.set_text_color(*BrandedPDF.TEXT_COLOR)
                        
                        # Source and date
                        source = citation.get('source', 'N/A')
                        date = citation.get('effective_date', 'N/A')
                        pdf.cell(0, 6, f"   Source: {source}", 0, 1)
                        pdf.cell(0, 6, f"   Effective Date: {date}", 0, 1)
                        
                        # Excerpt
                        excerpt = citation.get('excerpt', '')
                        if excerpt:
                            # Truncate long excerpts
                            if len(excerpt) > 300:
                                excerpt = excerpt[:297] + "..."
                            pdf.set_font('Arial', 'I', 9)
                            pdf.multi_cell(0, 5, f"   Excerpt: {self._sanitize_text(excerpt)}")
                        
                        pdf.ln(3)
            
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse citations for case #{case.id}")
        
        # Disclaimer section
        pdf.ln(10)
        pdf.section_title('Important Disclaimer')
        pdf.set_font('Arial', '', 9)
        pdf.set_text_color(*BrandedPDF.TEXT_COLOR)
        
        disclaimer_text = (
            "This document is an AI-generated legal preparation brief created by 9anounAI. "
            "It is intended for informational purposes only and does NOT constitute legal advice, "
            "legal opinion, or professional counsel. The AI analysis is based on available legal texts "
            "and may not reflect recent changes in legislation or jurisprudence. "
            "\n\nFor specific legal guidance applicable to your situation, please consult with a "
            "qualified lawyer registered with the Tunisian Bar Association (Ordre des Avocats)."
        )
        
        pdf.multi_cell(0, 5, disclaimer_text)
        
        # Footer info
        pdf.ln(5)
        pdf.set_font('Arial', 'I', 8)
        pdf.set_text_color(150, 150, 150)
        pdf.cell(0, 5, f"Generated by 9anounAI Legal Platform | {datetime.now().strftime('%d/%m/%Y %H:%M')}", 0, 1, 'C')
        
        # Share token (optional, for lawyer access)
        if hasattr(case, 'share_token') and case.share_token:
            pdf.ln(5)
            pdf.set_font('Arial', '', 8)
            pdf.cell(0, 5, f"Share Token: {case.share_token}", 0, 1, 'C')
        
        # Generate PDF to buffer (handle both bytes/bytearray and str across fpdf2 versions)
        buffer = BytesIO()
        raw_output = pdf.output()
        pdf_output = raw_output.encode('latin-1') if isinstance(raw_output, str) else bytes(raw_output)
        buffer.write(pdf_output)
        buffer.seek(0)
        
        logger.info(f"Generated PDF brief for case #{case.id}")
        return buffer
    
    def generate_filename(self, case: Case) -> str:
        """
        Generate standardized filename for case brief PDF
        
        Args:
            case: Case database object
        
        Returns:
            Filename string
        """
        timestamp = datetime.now().strftime('%Y%m%d')
        return f"9anounAI-brief-{case.id}-{timestamp}.pdf"
