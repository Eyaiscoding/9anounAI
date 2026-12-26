"""A narrow, transparent contract check supported by an identified JORT sentence."""
import re

from app.etl.transform import normalize_passage
from app.rag import validate_evidence
from app.schemas import FlaggedClause

PROBATION_PROHIBITION = (
    "Il n'est pas permis de prévoir une période d'essai dans un contrat de travail à durée déterminée."
)
CDD_TITLE = re.compile(r"\b(?:cdd|contrat (?:de travail )?à durée déterminée)\b", re.I)
CDI_TITLE = re.compile(r"\b(?:cdi|contrat (?:de travail )?à durée indéterminée)\b", re.I)
YEAR_IN_DATE = re.compile(r"\b\d{1,2}\s+[a-zéû]+\s+(20\d{2})\b", re.I)
# These patterns recognize an express stipulation. Conditional and negated phrases
# remain in the general review, along with clauses that merely mention probation.
AFFIRMATIVE = re.compile(
    r"(?:^|\n|[.!?]\s+)\s*(?:"
    r"(?:une|la) période d'essai (?:[^.!?\n]{1,70} )?"
    r"(?:est|sera) (?:prévue|fixée|stipulée|convenue|applicable)"
    r"|(?:ce|le|présent) contrat (?:prévoit|comporte|comprend) une période d'essai"
    r")\b",
    re.I,
)
CONDITION = re.compile(r"\b(?:aucun(?:e)?|jamais|sauf|seulement si|sous réserve|n['’]est|n['’]en)\b|\bne\b", re.I)


def check_cdd_probation(contract_title, opening_text, clauses, rag):
    if not CDD_TITLE.search(contract_title) or CDI_TITLE.search(contract_title):
        return {}
    # Flag current-form draft clauses. Historical or transition dates require individual review.
    years = [int(year) for year in YEAR_IN_DATE.findall(opening_text)]
    if not years or min(years) <= 2025:
        return {}
    matches = []
    for clause in clauses:
        original = clause.text.replace("’", "'")
        for sentence in re.split(r"(?<=[.!?])\s+|\n\n", original):
            if AFFIRMATIVE.search(sentence) and not CONDITION.search(sentence):
                matches.append(clause)
                break
    if not matches:
        return {}
    sources = rag.retrieve_relevant_articles("CDD, période d’essai, Code du travail, article 6-4", top_k=3)
    article = next((row for row in sources
                    if row["metadata"]["source"] == "Code du travail"
                    and row["metadata"]["article_number"] == "Article 6-4"
                    and PROBATION_PROHIBITION in normalize_passage(row["content"])), None)
    if not article:
        return {}
    citations = validate_evidence([{"id": article["id"], "quote": PROBATION_PROHIBITION}], sources)
    if not citations:
        return {}
    return {clause.id: FlaggedClause(
        clause_id=clause.id, clause_text=clause.text, severity="red", page=clause.page,
        start=clause.start, end=clause.end, label=clause.label, title=clause.title,
        explanation="Le Code du travail exclut la période d’essai en CDD.",
        cited_article="Code du travail, article 6-4", evidence=citations,
        suggested_revision="Faire vérifier la suppression de la clause d’essai.",
        verification_method="statutory_check",
    ) for clause in matches}

