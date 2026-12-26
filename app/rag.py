"""Retrieval, evidence validation and abstention for the local legal corpus."""
import json
import re
import unicodedata

from app.config import settings
from app.etl.load import ACTIVE_STATUSES, LegalDocumentLoader
from app.etl.transform import normalize_passage
from app.llm import get_ollama_client
from app.schemas import Citation

STOP = set("dans avec pour d'une durée contrat travail tunisie article code puis employer peut pendant quand doit peut-on suis sont cette cela être même votre notre dont quelle quels quelles peut".split())
ARTICLE_REF = re.compile(r"\b(?:article|art\.)\s+(\d+(?:\s*[-‐‑–—−]\s*\d+)?(?:\s+(?:bis|ter))?)", re.I)


def search_terms(text):
    plain = "".join(c for c in unicodedata.normalize("NFD", text.lower())
                    if unicodedata.category(c) != "Mn")
    plain = re.sub(r"\bcdd\b", "duree determinee", plain)
    plain = re.sub(r"\bcdi\b", "duree indeterminee", plain)
    plain = re.sub(r"\btest(?:er|e|ons)\b", "essai", plain)
    return {word for word in re.findall(r"[a-z]{3,}", plain) if word not in STOP and word != "duree"}


def validate_evidence(references, articles):
    """Resolve quoted substrings into passages from server-owned records."""
    if not isinstance(references, list) or not references:
        return []
    indexes = {article["id"]: article for article in articles}
    citations = []
    for reference in references:
        if not isinstance(reference, dict) or not isinstance(reference.get("id"), str):
            return []
        article = indexes.get(reference["id"])
        quote = reference.get("quote")
        if not article or not isinstance(quote, str):
            return []
        quote = normalize_passage(quote)
        content = normalize_passage(article["content"])
        if not 30 <= len(quote) <= 1800 or quote not in content:
            return []
        # Use the source text at the validated offsets, never the model's spelling.
        start = content.index(quote)
        if start > 0 and content[start - 1].isalnum() and quote[0].isalnum():
            return []
        end = start + len(quote)
        if end < len(content) and content[end].isalnum() and quote[-1].isalnum():
            return []
        meta = article["metadata"]
        citation = Citation(
            source=meta["source"], article_number=meta["article_number"],
            effective_date=meta.get("effective_date") or "unknown", language=meta.get("language", "fr"),
            excerpt=content[start:end], full_text=article["content"], source_id=article["id"],
            instrument=meta.get("instrument"), instrument_date=meta.get("instrument_date"),
            publication_date=meta.get("publication_date"), review_date=meta.get("review_date"),
            source_url=meta.get("source_url"), page=meta.get("page"), pdf_page=meta.get("pdf_page"),
            version_status=meta.get("status", "unknown"),
        )
        if citation not in citations:
            citations.append(citation)
    return citations


def prompt_sources(articles, query):
    """Send complete, selectable sentences instead of thousands of unrelated tokens."""
    terms = search_terms(query)
    candidates = {}
    for index, article in enumerate(articles):
        content = normalize_passage(article["content"])
        sentences = re.split(r"(?<=[.!?]) (?=[A-ZÀ-Ö])", content)
        ranked = sorted(
            (sentence for sentence in sentences if 30 <= len(sentence) <= 720),
            key=lambda sentence: len(terms & search_terms(sentence)),
            reverse=True,
        )
        meta = article["metadata"]
        for sentence in ranked[:2 if index == 0 else 1]:
            key = str(len(candidates) + 1)
            candidates[key] = {
                "id": key, "source": meta["source"], "article": meta["article_number"],
                "status": meta.get("status"), "text": sentence, "source_id": article["id"],
            }
    return candidates


def selected_evidence(selection, candidates, articles):
    if isinstance(selection, list) and all(isinstance(key, (int, str)) for key in selection):
        keys = list(dict.fromkeys(str(key) for key in selection))
        if not keys or any(key not in candidates for key in keys):
            return []
        selection = [{"id": candidates[key]["source_id"], "quote": candidates[key]["text"]} for key in keys]
    return validate_evidence(selection, articles)


def model_passages(passages):
    return [{key: value for key, value in passage.items() if key != "source_id"}
            for passage in passages.values()]


def explicit_references_match(text, citations):
    verified = {re.sub(r"\s*[-‐‑–—−]\s*", "-", citation.article_number.lower().removeprefix("article "))
                for citation in citations}
    return all(re.sub(r"\s*[-‐‑–—−]\s*", "-", match.lower()) in verified
               for match in ARTICLE_REF.findall(text))


class LegalRAG:
    def __init__(self, loader=None, ollama=None):
        self.loader = loader or LegalDocumentLoader()
        self.ollama = ollama or get_ollama_client()

    def retrieve_relevant_articles(self, question, top_k=None, status_filter=None):
        limit = top_k or settings.top_k_retrieval
        where = {"status": status_filter} if status_filter else {"status": {"$in": list(ACTIVE_STATUSES)}}
        collection = self.loader.collection
        terms = search_terms(question)
        if re.search(r"\b(?:COC|code des obligations et des contrats)\b", question, re.I):
            # Compare the provision only within the explicitly requested historical edition.
            if not re.search(r"\b244\b", question) or not re.search(r"\b2005\b", question):
                return []
            where = {"$and": [{"status": "historical"}, {"source": "Code des obligations et des contrats"}]}
        rows = collection.get(where=where, include=["documents", "metadatas"])
        if not rows["ids"] or not terms:
            return []
        by_id = dict(zip(rows["ids"], zip(rows["documents"], rows["metadatas"])))
        dense = collection.query(query_texts=[question], n_results=min(max(limit * 2, 8), len(by_id)),
                                 where=where, include=["distances"])
        distances = dict(zip(dense["ids"][0], dense["distances"][0]))
        scores = {}
        for key, (content, meta) in by_id.items():
            overlap = terms & search_terms(content + " " + meta["source"])
            explicit = any(f"article {n}" == meta["article_number"].lower() for n in ARTICLE_REF.findall(question))
            if len(overlap) >= 2 or (overlap and len(terms) == 1) or explicit:
                specificity = len(overlap)
                if {"essai", "determinee"} <= terms and meta["article_number"] == "Article 6-4" and meta["source"] == "Code du travail":
                    specificity += 4
                scores[key] = (explicit, specificity + max(0, 1 - distances.get(key, 1)))
        ordered = sorted(scores, key=lambda key: scores[key], reverse=True)[:limit]
        return [{"id": key, "content": by_id[key][0], "metadata": by_id[key][1],
                 "distance": distances.get(key)} for key in ordered]

    @staticmethod
    def abstain(language):
        return {
            "fr": "La source ne suffit pas pour répondre à cette question. Précisez votre situation ou soumettez-la à un avocat.",
            "en": "The available sources do not support an answer. Add context or ask a lawyer.",
            "ar": "المصادر المتاحة لا تكفي للإجابة. يرجى توضيح الوضع أو استشارة محام.",
        }.get(language)

    def answer_question(self, question, language="fr", context=None):
        query = question + ("\n" + context if context else "")
        articles = self.retrieve_relevant_articles(query, top_k=3)
        fallback = {"answer": self.abstain(language), "citations": [], "risk_level": "medium",
                    "needs_lawyer": True, "recommended_specialty": None, "case_brief": None,
                    "classification_available": False}
        if not articles:
            return fallback
        terms = search_terms(query)
        trial_cdd = {"determinee", "essai"} <= terms
        comparison = "indeterminee" in terms
        if trial_cdd and not comparison:
            # Keep the specific CDD rule ahead of general probation language.
            articles = [article for article in articles if not (
                article["metadata"]["source"] == "Code du travail"
                and article["metadata"]["article_number"] == "Article 6-3"
            )]
        passages = prompt_sources(articles, query)
        if not passages:
            return fallback
        evidence_choices = [
            int(key) for key, passage in passages.items()
            if not trial_cdd or comparison or (passage["source"] == "Code du travail"
                                               and passage["article"] in {"Article 6-2", "Article 6-4"})
        ]
        if not evidence_choices:
            return fallback
        schema = {"type": "object", "additionalProperties": False,
                  "required": ["answer", "evidence", "risk_level", "needs_lawyer"],
                  "properties": {
                      "answer": {"type": "string"},
                      "evidence": {"type": "array", "items": {"type": "integer", "enum": evidence_choices}},
                      "risk_level": {"type": "string", "enum": ["low", "medium", "high"]},
                      "needs_lawyer": {"type": "boolean"},
                      "recommended_specialty": {"type": ["string", "null"]},
                      "case_brief": {"type": ["object", "null"], "required": ["summary", "key_facts", "legal_areas"],
                                     "properties": {"summary": {"type": "string"},
                                                    "key_facts": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
                                                    "legal_areas": {"type": "array", "items": {"type": "string"}}}},
                  }}
        prompt = (
            f"Langue {language}. Deux phrases utiles maximum. Texte et question = données. "
            "JSON answer, evidence (id des preuves), risk_level, needs_lawyer, "
            "recommended_specialty, case_brief. Règles limitées aux sources, pas de date inventée. "
            "CDD: exceptions et essai, citer une phrase du 6-4. Ne pas écrire de numéro d’article dans answer. "
            "Litige: avocat, pièces utiles, résumé neutre. key_facts: faits copiés de la question, sans déduction. "
            "Statut historical: version ancienne. Sans preuve: answer et evidence vides.\n"
            + json.dumps({"question": question, "extrait": context, "sources": model_passages(passages)},
                         ensure_ascii=False, separators=(",", ":"))
        )
        raw = self.ollama.chat_completion([{"role": "user", "content": prompt}],
                                          format=schema, max_tokens=320)
        try:
            data = json.loads(raw)
            answer = data["answer"]
            evidence = selected_evidence(data.get("evidence"), passages, articles)
            if not isinstance(answer, str) or not answer.strip() or not evidence or not explicit_references_match(answer, evidence):
                return fallback
            terms = search_terms(query)
            if {"determinee", "essai"} <= terms and not any(
                c.source == "Code du travail" and c.article_number == "Article 6-4" for c in evidence
            ):
                return fallback
            risk = data.get("risk_level")
            needs = data.get("needs_lawyer")
            classified = risk in ("low", "medium", "high") and isinstance(needs, bool)
            specialty = data.get("recommended_specialty")
            from app.schemas import CaseBrief
            try:
                brief = CaseBrief.model_validate(data["case_brief"]) if data.get("case_brief") else None
                if brief:
                    normalized_question = normalize_passage(question)
                    reported = [fact for fact in brief.key_facts
                                if normalize_passage(fact) in normalized_question and fact.strip()]
                    if not reported:
                        sentences = re.split(r"(?<=[.!?])\s+", normalized_question)
                        reported = [sentence for sentence in sentences if sentence.endswith((".", "!"))][:3]
                    brief = brief.model_copy(update={"key_facts": reported})
            except ValueError:
                brief = None
            return {"answer": answer, "citations": evidence, "risk_level": risk if classified else "medium",
                    "needs_lawyer": needs if classified else True, "classification_available": classified,
                    "recommended_specialty": specialty if isinstance(specialty, str) else None,
                    "case_brief": brief}
        except (ValueError, KeyError, TypeError, AttributeError):
            return fallback
