from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import HealthcareContent
from app.seed_data import seed_database
from app.services.recommendation_engine import build_recommendations


client = TestClient(app)


def _headers(username, password):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_education_categories_seeded_without_overwriting_admin_edits():
    db = SessionLocal()
    try:
        rows = db.query(HealthcareContent).filter(HealthcareContent.category.in_({"preventive", "maternal", "child", "elderly"})).all()
        titles = {row.title_en for row in rows}
        assert {"preventive", "maternal", "child", "elderly"}.issubset({row.category for row in rows})
        assert any("Antenatal" in title for title in titles)
        assert any("Vaccination" in title for title in titles)
        assert any("falls" in title.casefold() for title in titles)
        edited = next(row for row in rows if row.title_en == "Antenatal visits")
        edited.title_en = "Locally edited antenatal visits"
        db.commit()
        seed_database(db)
        db.refresh(edited)
        assert edited.title_en == "Locally edited antenatal visits"
    finally:
        db.close()


def test_vaccination_calculator_returns_estimates_and_rejects_future_birth():
    dob = (date.today() - timedelta(days=45)).isoformat()
    result = client.get("/api/healthcare/vaccinations", params={"date_of_birth": dob}).json()
    assert len(result["dates"]) >= 7
    assert result["dates"][1]["date"] == (date.fromisoformat(dob) + timedelta(days=42)).isoformat()
    assert all("vaccines" in item and "status" in item for item in result["dates"])
    assert client.get("/api/healthcare/vaccinations", params={"date_of_birth": (date.today() + timedelta(days=1)).isoformat()}).status_code == 422


def test_recommendations_have_why_and_never_exceed_three():
    keys = {"missed_dose", "follow_up", "vaccine_due", "maternal", "elderly", "medicine_safety", "symptom_followup", "child", "chronic_followup"}
    cards = build_recommendations({"missed_doses": 4, "follow_up_due": True, "child_vaccine_due": True,
                                  "pregnancy_context": True, "chronic_context": True, "age": 70,
                                  "reviewed_medicines": True, "recent_symptom": True}, keys)
    assert len(cards) == 3
    assert all(card["why_en"].strip() and card["why_hi"].strip() for card in cards)
    assert len(build_recommendations({"missed_doses": 1}, set())) == 0


def test_recommendation_scope_patient_worker_and_admin_rules():
    patient_headers = _headers("patient1", "password123")
    worker_headers = _headers("worker1", "password123")
    admin_headers = _headers("admin", "adminpassword123")
    patient = client.get("/api/patient/profile", headers=patient_headers).json()
    patient_result = client.get("/api/healthcare/recommendations", headers=patient_headers)
    worker_result = client.get("/api/healthcare/recommendations", headers=worker_headers,
                               params={"patient_id": patient["id"]})
    assert patient_result.status_code == worker_result.status_code == 200
    assert patient_result.json()["recommendations"] == worker_result.json()["recommendations"]
    assert client.get("/api/healthcare/recommendations", headers=worker_headers, params={"patient_id": 999999}).status_code == 403
    assert client.get("/api/healthcare/recommendations", headers=admin_headers).status_code == 403

    rules = client.get("/api/healthcare/recommendation-rules", headers=admin_headers)
    assert rules.status_code == 200 and "missed_dose" in rules.json()
    changed = dict(rules.json())
    changed["child"] = not changed["child"]
    saved = client.put("/api/healthcare/recommendation-rules", headers=admin_headers, json={"rules": changed})
    assert saved.status_code == 200 and saved.json()["child"] == changed["child"]
    client.put("/api/healthcare/recommendation-rules", headers=admin_headers, json={"rules": rules.json()})
    assert client.put("/api/healthcare/recommendation-rules", headers=patient_headers, json={"rules": changed}).status_code == 403
