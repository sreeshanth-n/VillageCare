import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _headers(username, password):
    login = client.post("/api/auth/login", json={"username": username, "password": password})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_national_emergency_numbers_and_first_aid_coverage():
    emergency = client.get("/api/healthcare/emergency").json()
    assert set(emergency["numbers"]) == {"108", "102", "112", "104", "181", "1098"}
    assert emergency["ambulance"]["number"] == "108"
    assert emergency["maternal_child"]["number"] == "102"

    first_aid = client.get("/api/healthcare/first-aid").json()
    guides = {guide["id"]: guide for guide in first_aid["guides"]}
    expected = {"bleeding", "burns", "snakebite", "choking", "fainting", "seizure", "heart_attack",
                "poisoning", "fracture", "child_high_fever", "drowning"}
    assert set(guides) == expected
    assert all(len(guide["steps_en"]) >= 3 and len(guide["steps_hi"]) >= 3 for guide in guides.values())


def test_facility_admin_crud_authorization_and_distance_sorting():
    admin_headers = _headers("admin", "adminpassword123")
    patient_headers = _headers("patient1", "password123")
    suffix = uuid.uuid4().hex[:6]
    common = {"facility_type": "PHC", "district": "Test District", "locality": "Test Town",
              "open_24x7": False, "services": ["general care"], "sample_data": False}
    near = client.post("/api/healthcare/facilities", headers=admin_headers, json={
        **common, "name": f"Near PHC {suffix}", "latitude": 27.56, "longitude": 80.68
    })
    far = client.post("/api/healthcare/facilities", headers=admin_headers, json={
        **common, "name": f"Far PHC {suffix}", "latitude": 28.00, "longitude": 81.00
    })
    assert near.status_code == far.status_code == 201
    assert near.json()["phone"] is None
    assert client.post("/api/healthcare/facilities", headers=patient_headers, json={**common, "name": "Denied facility"}).status_code == 403

    listing = client.get("/api/healthcare/facilities", headers=patient_headers,
                         params={"district": "Test District", "facility_type": "PHC", "latitude": 27.56, "longitude": 80.68})
    assert listing.status_code == 200
    assert [row["id"] for row in listing.json()[:2]] == [near.json()["id"], far.json()["id"]]
    assert listing.json()[0]["distance_km"] == 0
    assert listing.json()[1]["distance_km"] > 0

    edited = client.put(f"/api/healthcare/facilities/{near.json()['id']}", headers=admin_headers,
                        json={"open_24x7": True, "services": ["general care", "maternal care"]})
    assert edited.status_code == 200 and edited.json()["open_24x7"] is True
    assert edited.json()["services"] == ["general care", "maternal care"]
    assert client.put(f"/api/healthcare/facilities/{far.json()['id']}", headers=patient_headers,
                      json={"name": "Not allowed"}).status_code == 403
    assert client.delete(f"/api/healthcare/facilities/{near.json()['id']}", headers=patient_headers).status_code == 403
    assert client.delete(f"/api/healthcare/facilities/{near.json()['id']}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/healthcare/facilities/{far.json()['id']}", headers=admin_headers).status_code == 200


def test_hyderabad_telangana_facilities_seeded_with_distances():
    with TestClient(app) as seeded_client:
        patient_headers = _headers("patient1", "password123")
        res = seeded_client.get(
            "/api/healthcare/facilities",
            headers=patient_headers,
            params={"district": "Hyderabad", "latitude": 17.3850, "longitude": 78.4867},
        )
    assert res.status_code == 200
    rows = res.json()
    names = [row["name"] for row in rows]
    assert "Osmania General Hospital" in names
    assert "Gandhi Hospital" in names
    assert "District Hospital, King Koti" in names
    osmania = next(row for row in rows if row["name"] == "Osmania General Hospital")
    assert osmania["phone"] == "040-24600146"
    assert osmania["sample_data"] is False
    assert osmania["verified"] is True
    assert osmania["distance_km"] is not None and osmania["distance_km"] < 5.0


def test_facility_search_manual_pin_radius_and_verification_badges():
    admin_headers = _headers("admin", "adminpassword123")
    patient_headers = _headers("patient1", "password123")
    suffix = uuid.uuid4().hex[:6]

    created = client.post("/api/healthcare/facilities", headers=admin_headers, json={
        "name": f"Rural Demo Clinic {suffix}",
        "facility_type": "government hospital",
        "district": "Secunderabad",
        "locality": "Trimulgherry",
        "address": "Plot 12, Trimulgherry Main Rd, 500015",
        "latitude": 17.4750,
        "longitude": 78.5000,
        "open_24x7": True,
        "services": ["emergency", "general care"],
        "phone": "040-27740000",
        "sample_data": False,
        "verified": True,
    })
    assert created.status_code == 201, created.text
    created_id = created.json()["id"]
    assert created.json()["verified"] is True
    assert created.json()["address"] == "Plot 12, Trimulgherry Main Rd, 500015"

    try:
        # Unset origin returns source='none' (no hardcoded patient location)
        no_origin = client.get("/api/healthcare/facilities/search", headers=patient_headers)
        assert no_origin.status_code == 200
        assert no_origin.json()["origin"]["source"] == "none"

        # Newly created facility appears immediately in nearby GPS search within 25km
        gps_search = client.get("/api/healthcare/facilities/search", headers=patient_headers, params={
            "latitude": 17.4740, "longitude": 78.5010, "radius_km": 25
        })
        assert gps_search.status_code == 200
        body = gps_search.json()
        assert body["origin"]["source"] == "gps"
        assert body["facilities"][0]["id"] == created_id
        assert body["facilities"][0]["distance_km"] < 1.0

        # Manual search by town / PIN code works
        manual_pin = client.get("/api/healthcare/facilities/search", headers=patient_headers, params={
            "query": "500008", "radius_km": 15
        })
        assert manual_pin.status_code == 200
        assert manual_pin.json()["origin"]["source"] == "manual"
        assert any("Golconda" in item["name"] for item in manual_pin.json()["facilities"])

        # Invalid GPS latitude/longitude rejected with 422
        invalid_gps = client.get("/api/healthcare/facilities/search", headers=patient_headers, params={
            "latitude": 95.0, "longitude": 78.0
        })
        assert invalid_gps.status_code == 422
    finally:
        assert client.delete(f"/api/healthcare/facilities/{created_id}", headers=admin_headers).status_code == 200
