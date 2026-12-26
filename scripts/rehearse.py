"""Exercise the jury scenario through a live local API and time the real stages."""
import argparse
import getpass
import json
from pathlib import Path
from time import perf_counter

import requests

from preflight import QUESTION

EMPLOYEE = "Mon employeur a rompu mon CDD pendant la période d’essai. Je conteste cette rupture. Quels documents dois-je préparer pour un avocat ?"


def checked(response):
    response.raise_for_status()
    return response.json()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--email", required=True)
    parser.add_argument("--pdf", type=Path, default=Path(".verification/dossier-repetition.pdf"))
    args = parser.parse_args()
    base = args.url.rstrip("/") + "/api"
    password = getpass.getpass("Mot de passe du compte fictif : ")
    session = requests.Session()
    credentials = {"email": args.email, "password": password}
    auth = checked(session.post(base + "/auth/login", json=credentials, timeout=20))
    headers = {"Authorization": "Bearer " + auth["access_token"]}
    jurystart = perf_counter()
    sample = Path(__file__).resolve().parents[1] / "frontend" / "public" / "Contrat_exemple.pdf"
    with sample.open("rb") as file:
        analysis = checked(session.post(base + "/analyze-contract", files={"file": (sample.name, file, "application/pdf")}, timeout=115))
    flags = analysis["flagged_clauses"]
    print(f"Contrat {perf_counter() - jurystart:.2f} s, {len(flags)} clause(s), état {analysis['review_status']}.", flush=True)
    assert any(e["article_number"] == "Article 6-4" for f in flags for e in f["evidence"]), "Aucune preuve 6-4 pour le contrat."
    start = perf_counter()
    answer = checked(session.post(base + "/chat", json={"question": QUESTION, "language": "fr"}, timeout=115))
    print(f"Question du fondateur {perf_counter() - start:.2f} s, {len(answer['citations'])} citation(s).", flush=True)
    assert any(c["article_number"] == "Article 6-4" for c in answer["citations"]), "Preuve 6-4 absente."
    start = perf_counter()
    answer = checked(session.post(base + "/chat", json={"question": EMPLOYEE, "language": "fr"}, timeout=115))
    assert answer["needs_lawyer"] or answer["risk_level"] == "high", "Orientation professionnelle absente."
    lawyers = checked(session.get(base + "/lawyers", params={"city": "Tunis", "specialty": "Droit du Travail"}, timeout=10))["lawyers"]
    assert len(lawyers) >= 2 and all(pro["is_demo"] for pro in lawyers), "Utiliser uniquement une base fictive avec deux profils."
    from uuid import uuid4

    analysis_seconds = perf_counter() - start
    saved = checked(session.post(base + "/matchmaking/request", json={
        "question": EMPLOYEE, "language": "fr", "analysis_ref": answer["analysis_ref"],
        "lawyer_id": lawyers[0]["id"], "city_preference": "Tunis",
        "request_id": str(uuid4()), "draft": {
            "statement": "Je conteste la rupture de mon CDD. Je souhaite faire vérifier la clause d’essai.",
            "facts": "Le contrat est à durée déterminée.\nL’employeur a annoncé une rupture pendant l’essai.",
            "missing_dates": "Date de notification à confirmer.", "documents": "Contrat signé et notification de la rupture.",
            "questions": "Quels éléments remettre à l’avocat ?",
        },
    }, headers=headers, timeout=115))
    assert saved["match"]["status"] == "pending"
    pdf = session.get(f"{base}/matchmaking/cases/{saved['case_id']}/export-pdf", headers=headers, timeout=20)
    pdf.raise_for_status()
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF-")
    args.pdf.parent.mkdir(parents=True, exist_ok=True)
    args.pdf.write_bytes(pdf.content)
    print(json.dumps({"phase_employee_s": round(perf_counter() - start, 2),
                      "phase_employee_analysis_and_profiles_s": round(analysis_seconds, 2),
                      "total_api_s": round(perf_counter() - jurystart, 2),
                      "employee_risk": answer["risk_level"], "employee_brief": bool(answer["case_brief"]),
                      "employee_sources": [c["article_number"] for c in answer["citations"]],
                      "pdf": str(args.pdf)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

