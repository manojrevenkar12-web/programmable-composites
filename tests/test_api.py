import datetime as dt
import os

import pytest

os.environ["PCOMP_QUICK"] = "1"
os.environ.setdefault("PCOMP_ARTIFACTS", "/tmp/pcomp-test-artifacts")

from fastapi.testclient import TestClient  # noqa: E402

from pcomp.api.app import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


DESIGN = {"fibre": "carbon-hs", "matrix": "epoxy-std", "filler": "cnt", "filler_wt": 1.0, "Vf": 0.58,
          "interface": 0.9, "half_layup": [45, -45, 0, 90, 0, 0]}
PANEL = {"a": 400, "b": 250, "Nx": -30, "Ny": -5, "Nxy": 5}


def test_health_and_specs(client):
    assert client.get("/health").json()["status"] == "ok"
    names = [s["name"] for s in client.get("/specs").json()["specs"]]
    assert "wing-skin-bay" in names


def test_predict_returns_intervals_and_the_simulated_value(client):
    r = client.post("/predict", json={"d": DESIGN, "p": PANEL}).json()
    b = r["predicted"]["buckling_factor"]
    assert b["low90"] <= b["mean"] <= b["high90"]
    assert r["simulated"]["areal_mass"] == pytest.approx(r["exact"]["areal_mass"])


def test_predict_refuses_a_layup_that_breaks_design_rules(client):
    bad = dict(DESIGN, half_layup=[0, 0, 0, 0, 0, 90])
    assert client.post("/predict", json={"d": bad, "p": PANEL}).status_code == 422


def test_design_request_returns_a_verified_design_or_says_it_did_not(client):
    r = client.post("/design", json={"panel": {"a": 300, "b": 250, "Nx": -4, "Ny": -1, "Nxy": 1},
                                     "require": {"buckling_factor": {"min": 1.0}}, "budget": 16}).json()
    assert r["simulations"] <= 16
    if r["met"]:
        assert r["verified_performance"]["buckling_factor"] >= 1.0
        assert all(v >= 0 for v in r["margins"].values())
    assert client.post("/design", json={"panel": PANEL, "require": {"price": {"max": 1}}}).status_code == 422


def test_lab_recommendations(client):
    ms = [{"filler": "cnt", "filler_wt": w, "dispersion_min": 30, "processable": True,
           "log10_sigma_z": s, "ilss_mpa": i} for w, s, i in ((0.6, 0.2, 58), (1.0, 1.1, 57), (1.6, 1.8, 55),
                                                              (2.2, 2.2, 52))]
    r = client.post("/lab/recommend", json={"measurements": ms, "batch": 3}).json()
    assert len(r["recommendations"]) == 3
    assert all(0 <= x["p_meets_spec"] <= 1 for x in r["recommendations"])
    assert client.post("/lab/recommend", json={"measurements": ms[:1]}).status_code == 422


def test_data_validation_endpoint(client):
    rec = {"record_id": "R1", "specimen_id": "PC26-B001-S001", "batch_id": "B001", "test_type": "cte",
           "standard": "ASTM E831-19", "machine_id": "DIL-01", "test_date": "2026-09-02", "values": {"cte_ppm": 2.1}}
    r = client.post("/data/validate", json={"records": [rec, dict(rec, record_id="R2")],
                                            "batches": {"B001": {"cte_ppm": 2.0}},
                                            "calibration_due": {"DIL-01": str(dt.date(2027, 1, 1))}}).json()
    assert r["accepted"] == 1 and r["quarantined"] == 1
    assert "duplicate_specimen" in r["verdicts"][1]["reasons"]
