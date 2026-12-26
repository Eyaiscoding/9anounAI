from dataclasses import replace
from io import BytesIO
from pathlib import Path
import json

from fastapi.testclient import TestClient
from fpdf import FPDF
from pypdf import PdfReader, PdfWriter
import pytest

from app import main
from app.config import settings
from app.contract_analyzer import ContractAnalyzer, ContractFileError, split_page
from app.database import Case, Lawyer, MatchRequest, get_session, init_database
from app.etl.extract import ExtractedDocument, LegalDocumentExtractor
from app.etl.load import LegalDocumentLoader
from app.etl.transform import LegalDocumentTransformer, normalize_passage
from app.matchmaking import LawyerMatcher
from app.rag import LegalRAG, validate_evidence

ROOT = Path(__file__).resolve().parents[1]
LABOUR = ROOT / "data" / "raw" / "jort-journal-officiel-fr-2025-061.pdf"
PROHIBITION = "Il n'est pas permis de prévoir une période d'essai dans un contrat de travail à durée déterminée."


@pytest.fixture(scope="module")
def labour():
    return LegalDocumentTransformer().transform_all([LegalDocumentExtractor().extract_pdf(LABOUR)])


def pdf(text=None, encrypted=False):
    if text is None:
        writer = PdfWriter()
        writer.add_blank_page(480, 600)
        if encrypted:
            writer.encrypt("fiction")
        output = BytesIO()
        writer.write(output)
        return output.getvalue()
    file = FPDF()
    file.add_page()
    file.set_font("Helvetica", size=12)
    file.multi_cell(0, 7, text)
    return bytes(file.output())


def test_actual_jort_heading_and_evidence(labour):
    code = {a.article_number: a for a in labour if a.source == "Code du travail"}
    assert {"Article 6-2", "Article 6-3", "Article 6-4"} <= code.keys()
    original = normalize_passage(PdfReader(LABOUR).pages[1].extract_text())
    for article in ["Article 6-2", "Article 6-3", "Article 6-4"]:
        assert code[article].page == 1296
        assert code[article].pdf_page == 2
        assert code[article].source_url.endswith("#page=2")
        assert not code[article].verified_by_lawyer
        assert code[article].effective_date is None
        assert code[article].publication_date == "2025-05-23"
        assert code[article].instrument_date == "2025-05-21"
        assert code[article].section.startswith("Article 1")
    assert PROHIBITION in original
    assert PROHIBITION in normalize_passage(code["Article 6-4"].content)
    assert PROHIBITION not in normalize_passage(code["Article 6-3"].content)
    assert "réputé conclu pour une durée indéterminée." in normalize_passage(code["Article 6-2"].content)
    assert "l'article 6-4 (nouveau) du présent Code" in normalize_passage(code["Article 17"].content)
    assert any(a.source == "Loi n° 2025-9" and a.article_number == "Article 1" and a.status == "unknown" for a in labour)


def test_synthetic_headings_and_status():
    raw = ("Art. premier — Est modifié le texte de l’article 6.\n\n"
           "Article 6 \n − 4 (nouveau) : Règle au sens de l’article 7 bis du présent Code.\n"
           "Cette disposition vise un texte abrogé.\n\n"
           "Article 7\u00a0bis : Ancienne règle.\n"
           "Art. 8 ter. Règle remplacée.")
    doc = ExtractedDocument("fixture.txt", raw, "html", {
        "article_statuses": {"Article 7 bis": "abroge", "Article 8 ter": "superseded"},
    }, "test")
    articles = LegalDocumentTransformer().transform_all([doc])
    assert [a.article_number for a in articles] == ["Article 1", "Article 6-4", "Article 7 bis", "Article 8 ter"]
    assert [a.status for a in articles] == ["unknown", "unknown", "abroge", "superseded"]
    assert "l’article 7 bis du présent Code" in articles[1].content
    assert all(a.effective_date is None and a.publication_date is None for a in articles)


class TestEncoder:
    __test__ = False

    @staticmethod
    def name():
        return "test_encoder"

    def __call__(self, input):
        return [[1.0, float("période" in t.lower()), float("juridique" in t.lower())] for t in input]

    def embed_query(self, input):
        return self(input)

    def get_config(self):
        return {}

    @staticmethod
    def build_from_config(config):
        return TestEncoder()


@pytest.fixture
def corpus(tmp_path, labour):
    loader = LegalDocumentLoader(tmp_path / "chroma", tmp_path / "processed", "test_legal",
                                 create=True, embedding_function=TestEncoder())
    loader.load_articles(labour[:8])
    return loader


def test_repeated_etl_and_version_isolation(corpus, labour):
    original, digest = corpus._snapshot()
    repeat = corpus.load_articles(labour[:8])
    assert repeat["new_articles"] == 0 and repeat["skipped_articles"] == len(original)
    assert repeat["snapshot_hash"] == digest
    # Same stable source ID, different content and hash. The active collection is preserved.
    changed = [replace(labour[0], content="Version modifiée.", content_hash="test updated hash"), *labour[1:8]]
    with pytest.raises(ValueError, match="nouvelle collection"):
        corpus.load_articles(changed)
    assert corpus._snapshot() == (original, digest)
    other = LegalDocumentLoader(corpus.processed_data_dir.parent / "chroma", collection_name="test_future",
                                create=True, embedding_function=TestEncoder())
    other.load_articles(changed)
    assert other.collection.count() == len(original) and other._snapshot()[1] != digest
    assert corpus._snapshot()[1] == digest


class LegalModel:
    def __init__(self, mismatch=False, broken=False, risk="high"):
        self.mismatch = mismatch
        self.broken = broken
        self.risk = risk

    def chat_completion(self, messages, **kwargs):
        if self.broken:
            raise RuntimeError("fixture timeout")
        data = json.loads(messages[-1]["content"].split("\n")[-1])
        source = next(s for s in data["sources"] if s["article"] == "Article 6-4")
        if "clauses" in data or "essai" in data.get("question", ""):
            source = next((s for s in data["sources"] if s["text"] == PROHIBITION), source)
        evidence = [999] if self.mismatch else [int(source["id"])]
        if "clauses" in data:
            result = []
            for clause in data["clauses"]:
                affirm = "Une période d'essai" in clause["text"] and "durée déterminée" in data["contexte"]
                result.append({"id": clause["id"], "severity": "red" if affirm else "green",
                               "explanation": "Le Code du travail exclut la période d’essai en CDD.",
                               "evidence": evidence if affirm else []})
            return json.dumps({"findings": result})
        return json.dumps({"answer": "L’article 6-4 exclut une période d’essai en CDD.",
                           "evidence": evidence, "risk_level": self.risk, "needs_lawyer": True,
                           "recommended_specialty": "Droit Social",
                           "case_brief": {"summary": "Dispute synthétique", "key_facts": ["CDD"], "legal_areas": ["Travail"]}
                           if self.risk == "high" else None})


def test_retrieval_and_source_mismatch(corpus, tmp_path):
    question = "En 2026, puis-je recruter un développeur en CDD uniquement pour le tester sur un poste permanent en Tunisie ?"
    rag = LegalRAG(corpus, LegalModel(risk="low"))
    # For the founder question CDD vocabulary is enough to retrieve 6-4.
    answer = rag.answer_question(question)
    assert answer["citations"][0].article_number == "Article 6-4"
    assert ("cas exceptionnels" in answer["citations"][0].excerpt
            or answer["citations"][0].excerpt == PROHIBITION)
    assert answer["citations"][0].instrument_date == "2025-05-21"
    medium = LegalRAG(corpus, LegalModel(risk="medium")).answer_question("Mon CDD a été rompu pendant la période d’essai. Quels documents préparer ?")
    assert medium["risk_level"] == "medium" and medium["needs_lawyer"] and medium["case_brief"] is None
    assert not rag.answer_question("Quelle est la distance de Neptune à Uranus ?")["citations"]
    assert not rag.answer_question("Quelle est la règle du COC pour un contrat de location ?")["citations"]
    empty = LegalDocumentLoader(tmp_path / "empty", collection_name="test_empty", create=True,
                                embedding_function=TestEncoder())
    assert not LegalRAG(empty, LegalModel()).answer_question(question)["citations"]
    assert not LegalRAG(corpus, LegalModel(mismatch=True)).answer_question(question)["citations"]
    with pytest.raises(RuntimeError, match="timeout"):
        LegalRAG(corpus, LegalModel(broken=True)).answer_question(question)
    assert validate_evidence([{"id": "wrong", "quote": PROHIBITION}], rag.retrieve_relevant_articles(question)) == []


@pytest.mark.parametrize(("kind", "trial", "expected"), [
    ("déterminée", "Une période d'essai de trente jours est prévue.", 1),
    ("déterminée", "La rémunération est versée à la fin du mois.", 0),
    ("déterminée", "Aucune période d'essai n'est prévue.", 0),
    ("indéterminée", "Une période d'essai de trente jours est prévue.", 0),
])
def test_contract_context(corpus, kind, trial, expected):
    model = LegalModel()
    analyzer = ContractAnalyzer(LegalRAG(corpus, model), model)
    raw = f"Contrat de travail à durée {kind}\nArticle 1. Objet\nRemplacement temporaire d'une salariée absente.\nArticle 2. Essai\n{trial}"
    result = analyzer.analyze_contract(BytesIO(pdf(raw)))
    assert len(result["flagged_clauses"]) == expected
    assert result["review_status"] == "complete"
    if expected:
        flag = result["flagged_clauses"][0]
        assert flag.severity == "red" and result["overall_risk"] == "medium"
        assert flag.evidence[0].article_number == "Article 6-4"
        assert result["pages"][0]["text"][flag.start:flag.end] == flag.clause_text


def test_long_clauses_duplicate_text_and_partial(corpus):
    clause_text = "Une période d'essai de trente jours est prévue. " + "Le détail est annexé au contrat. " * 10
    raw = "Contrat à durée déterminée\nArticle 1. Essai\n" + clause_text + "\nArticle 2. Essai\n" + clause_text
    clauses = split_page(raw, 2)
    assert clauses[0].text == clauses[1].text and clauses[0].start != clauses[1].start
    assert len(clauses[0].text) > 200
    model = LegalModel(broken=True)
    result = ContractAnalyzer(LegalRAG(corpus, model), model).analyze_contract(BytesIO(pdf(raw)))
    assert result["review_status"] == "incomplete" and result["unreviewed_count"] == 2
    assert result["overall_risk"] == "medium"


@pytest.mark.parametrize(("data", "error"), [(pdf(), "pdf_unreadable"), (b"%PDF-broken", "pdf_corrupt"),
                                             (pdf(encrypted=True), "pdf_encrypted")])
def test_invalid_pdfs(corpus, data, error):
    analyzer = ContractAnalyzer(LegalRAG(corpus, LegalModel()), LegalModel())
    with pytest.raises(ContractFileError, match=error):
        analyzer.extract_pages(BytesIO(data))


def signup(client, name, suffix):
    result = client.post("/api/auth/signup", json={
        "email": f"{suffix}@example.com", "full_name": name, "password": "FakePass-456789",
    })
    assert result.status_code == 200, result.text
    return result.json()


@pytest.fixture
def api_client(monkeypatch, tmp_path, corpus):
    monkeypatch.setattr(settings, "sqlite_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "chromadb_persist_dir", str(tmp_path / "startup-index"))
    monkeypatch.setattr(settings, "processed_data_dir", str(tmp_path / "processed"))
    def unavailable_model(*_args, **_kwargs):
        raise RuntimeError("isolated test")
    monkeypatch.setattr(main, "initialize_ollama_client", unavailable_model)
    engine = init_database()
    with get_session(engine) as session:
        for i, city in enumerate(["Tunis", "Tunis", "Sousse"], 1):
            session.add(Lawyer(full_name=f"Maître Émilie Exemple {i}", email=f"law{i}@example.com",
                               city=city, specialties="Droit du Travail,Droit Social",
                               bar_number=f"DEMO{i}", verified=True, accepting_cases=i < 3, is_demo=True))
        session.commit()
    model = LegalModel()
    rag = LegalRAG(corpus, model)
    monkeypatch.setattr(main, "rag_system", rag)
    monkeypatch.setattr(main, "contract_analyzer", ContractAnalyzer(rag, model))
    main.limiter.reset()
    with TestClient(main.app, raise_server_exceptions=False) as client:
        # Lifespan initializes real services only when the application starts normally.
        monkeypatch.setattr(main, "rag_system", rag)
        monkeypatch.setattr(main, "contract_analyzer", ContractAnalyzer(rag, model))
        yield client


def test_case_idempotency_and_pdf_access(api_client, monkeypatch):
    client = api_client
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200 and "4 ans" not in openapi.text
    assert client.get("/api/lawyers", params={"city": "Tunis", "specialty": "Droit Social"}).json()["count"] == 2
    assert client.get("/api/lawyers", params={"city": "Inconnue"}).json()["count"] == 0
    user = signup(client, "Éléonore Œuvre Ç " + "Nom Long " * 14, "personne1")
    other = signup(client, "Personne Démonstration 2", "personne2")
    token = {"Authorization": "Bearer " + user["access_token"]}
    other_token = {"Authorization": "Bearer " + other["access_token"]}
    assert client.get("/api/auth/me", headers=token).json()["user"]["id"] == user["user"]["id"]
    assert client.post("/api/auth/login", json={"email": "personne1@example.com", "password": "invalid"}).status_code == 401
    question = "Mon employeur a rompu mon CDD pendant la période d’essai. Quels documents préparer ?"
    response = client.post("/api/chat", json={"question": question})
    assert response.json()["needs_lawyer"] and response.json()["case_brief"]["summary"]
    analysis_ref = response.json()["analysis_ref"]
    assert client.post("/api/matchmaking/request", json={"question": question, "lawyer_id": 2}).status_code == 401
    # Mid-flow classification reference prevents a second inference.
    monkeypatch.setattr(main, "analyze_question", lambda *a: pytest.fail("unexpected second inference"))
    body = {"question": question, "lawyer_id": 2, "analysis_ref": analysis_ref,
            "request_id": "demo-test-idempotency-key", "draft": {
                "statement": "Déclaration corrigée : l’employeur a écrit « fin d’essai ».", "facts": "Ligne 1\nLigne 2",
                "documents": "Pièce justifiée.\n" * 100,
            }}
    assert client.post("/api/matchmaking/request", headers=token, json={**body, "lawyer_id": 3}).status_code == 404
    response = client.post("/api/matchmaking/request", headers=token, json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    replay = client.post("/api/matchmaking/request", headers=token, json=body)
    assert result["case_id"] == replay.json()["case_id"]
    assert result["match"]["lawyer_id"] == 2 and result["match"]["status"] == "pending"
    assert result["case"]["reviewed_draft"]["statement"] == body["draft"]["statement"]
    path = f"/api/matchmaking/cases/{result['case_id']}"
    assert client.get(path, headers=token).status_code == 200
    assert client.get(path, headers=other_token).status_code == 403
    assert client.get(path + "/export-pdf", headers=other_token).status_code == 403
    exported = client.get(path + "/export-pdf", headers=token)
    assert exported.status_code == 200 and exported.headers["content-type"] == "application/pdf"
    reader = PdfReader(BytesIO(exported.content))
    assert len(reader.pages) > 1
    full_text = "\n".join(page.extract_text() for page in reader.pages)
    assert "Éléonore Œuvre Ç" in full_text and body["draft"]["statement"] in full_text
    assert "Ligne 1\nLigne 2" in full_text and "Maître Émilie Exemple 2" in full_text
    assert "d’essai" not in client.get("/api/matchmaking/share/" + result["share_token"]).text
    with get_session() as session:
        assert session.query(Case).count() == session.query(MatchRequest).count() == 1


def test_failed_match_rolls_back(api_client, monkeypatch):
    client = api_client
    user = signup(client, "Compte Fictif", "roll")
    original = LawyerMatcher.create_match_request

    def fail(self, *args, **kwargs):
        original(self, *args, **kwargs)
        raise RuntimeError("fixture transaction failure")
    monkeypatch.setattr(LawyerMatcher, "create_match_request", fail)
    response = client.post("/api/matchmaking/request", headers={"Authorization": "Bearer " + user["access_token"]},
                           json={"question": "Mon CDD a été rompu pendant la période d’essai.", "lawyer_id": 2})
    assert response.status_code == 500
    with get_session() as session:
        assert session.query(Case).count() == session.query(MatchRequest).count() == 0



def test_historical_coc_is_explicit(tmp_path):
    doc = LegalDocumentExtractor().extract_html(ROOT / "data" / "raw" / "coc-2005-article-244.html")
    articles = LegalDocumentTransformer().transform_all([doc])
    assert len(articles) == 1
    article = articles[0]
    assert article.article_number == "Article 244" and article.status == "historical"
    assert article.instrument_date == "2005-08-15" and article.effective_date is None
    assert article.source_url == "https://www.wipo.int/wipolex/en/text/201900"
    loader = LegalDocumentLoader(tmp_path / "historical", collection_name="test_historical",
                                 create=True, embedding_function=TestEncoder())
    loader.load_articles(articles)
    rag = LegalRAG(loader, LegalModel())
    assert not rag.retrieve_relevant_articles("Le COC autorise-t-il d’exclure la faute lourde aujourd’hui ?")
    assert rag.retrieve_relevant_articles("Que dit l’article 244 du COC dans l’édition de 2005 ?")[0]["id"] == article.source_id

@pytest.mark.parametrize(("trial", "expected"), [
    ("Une période d'essai de trente jours est prévue.", 1),
    ("Aucune période d'essai n'est prévue.", 0),
])
def test_direct_cdd_check_survives_a_model_timeout(corpus, trial, expected):
    model = LegalModel(broken=True)
    raw = ("Contrat à durée déterminée\nArticle 1. Durée\nDu 1er février au 30 avril 2027.\n"
           "Article 2. Essai\n" + trial)
    result = ContractAnalyzer(LegalRAG(corpus, model), model).analyze_contract(BytesIO(pdf(raw)))
    assert result["review_status"] == "incomplete"
    assert len(result["flagged_clauses"]) == expected
    if expected:
        assert result["flagged_clauses"][0].verification_method == "statutory_check"
        assert result["flagged_clauses"][0].evidence[0].excerpt == PROHIBITION
