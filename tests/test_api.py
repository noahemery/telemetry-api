import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.db.database import Base, get_db
from import_darab import parse_darab_file

# Tests use their own SQLite file, never telemetry.db
TEST_DATABASE_URL = "sqlite:///./test_telemetry.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
Base.metadata.create_all(bind=engine)
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


# ── Session Tests ────────────────────────────────────────────────────────────

def test_create_session():
    res = client.post("/sessions/", json={
        "session_name": "run_01", "vehicle_id": "car_42",
        "driver": "Noah", "track": "Lexington Circuit"
    })
    assert res.status_code == 201
    assert res.json()["session_name"] == "run_01"


def test_duplicate_session_rejected():
    payload = {"session_name": "run_dup", "vehicle_id": "car_42", "driver": "Noah", "track": "Track A"}
    client.post("/sessions/", json=payload)
    res = client.post("/sessions/", json=payload)
    assert res.status_code == 409


def test_list_sessions():
    client.post("/sessions/", json={"session_name": "s1", "vehicle_id": "v1", "driver": "D", "track": "T"})
    res = client.get("/sessions/")
    assert res.status_code == 200
    assert len(res.json()) == 1


# ── Telemetry Tests ──────────────────────────────────────────────────────────

def _create_session(name="test_session"):
    res = client.post("/sessions/", json={
        "session_name": name, "vehicle_id": "car_01", "driver": "Noah", "track": "Track A"
    })
    return res.json()["id"]


VALID_RECORD = {
    "xtime": 1.0, "xdist": 12.5, "az": 0.99, "coolant_temp_c": 88.0,
    "engine_speed_rpm": 6500.0, "fuel_pressure_kpa": 345.0, "gps_speed_kmh": 45.5,
    "lapdist_m": 12.5, "laptime_s": 1.0, "str_whl_angle_deg": 197.5,
    "throttle_pct": 80.0, "lap_number": 1,
}


def test_ingest_telemetry_record():
    sid = _create_session()
    res = client.post(f"/sessions/{sid}/telemetry/", json=VALID_RECORD)
    assert res.status_code == 201
    assert res.json()["gps_speed_kmh"] == 45.5


def test_bulk_ingest():
    sid = _create_session()
    records = [{**VALID_RECORD, "xtime": float(i)} for i in range(10)]
    res = client.post(f"/sessions/{sid}/telemetry/bulk", json=records)
    assert res.status_code == 201
    assert res.json()["inserted"] == 10


@pytest.mark.parametrize("field, value", [
    ("gps_speed_kmh", -1.0),
    ("engine_speed_rpm", 99999.0),
    ("engine_speed_rpm", -1.0),
    ("throttle_pct", 101.0),
    ("coolant_temp_c", 500.0),
])
def test_impossible_reading_rejected(field, value):
    sid = _create_session()
    res = client.post(f"/sessions/{sid}/telemetry/", json={**VALID_RECORD, field: value})
    assert res.status_code == 422
    # The rejection has to be about this field, not about some other missing one.
    assert [error["loc"][-1] for error in res.json()["detail"]] == [field]


def test_one_bad_reading_rejects_the_whole_batch():
    sid = _create_session()
    records = [VALID_RECORD, {**VALID_RECORD, "engine_speed_rpm": 99999.0}]
    assert client.post(f"/sessions/{sid}/telemetry/bulk", json=records).status_code == 422
    assert client.get(f"/sessions/{sid}/telemetry/").json() == []


def test_filter_by_lap():
    sid = _create_session()
    records = [{**VALID_RECORD, "xtime": float(i), "lap_number": 1 + i % 2} for i in range(6)]
    client.post(f"/sessions/{sid}/telemetry/bulk", json=records)
    laps = [r["lap_number"] for r in client.get(f"/sessions/{sid}/telemetry/?lap=2").json()]
    assert laps == [2, 2, 2]


def test_session_metrics():
    sid = _create_session()
    records = [{**VALID_RECORD, "xtime": float(i), "gps_speed_kmh": float(20 + i)} for i in range(5)]
    client.post(f"/sessions/{sid}/telemetry/bulk", json=records)
    res = client.get(f"/sessions/{sid}/telemetry/metrics")
    assert res.status_code == 200
    data = res.json()
    assert data["total_records"] == 5
    assert data["duration_s"] == 4.0
    assert data["avg_speed_kmh"] == 22.0
    assert data["max_speed_kmh"] == 24.0


# ── Importer Tests ───────────────────────────────────────────────────────────

def test_importer_splits_laps_and_skips_bad_rows(tmp_path):
    def row(xtime, laptime):
        return "\t".join(str(v) for v in [xtime, 0, 0.99, 88, 6500, 345, 40, 0, laptime, 197, 80])

    export = tmp_path / "export.txt"
    export.write_text("\n".join([
        "# BOSCH-DARAB extract file",
        "xtime [s]\txdist [m]",
        row(0.0, 0.0), row(6.0, 6.0),
        "this row is damaged",
        row(6.1, 0.0), row(6.2, 0.1),
    ]))
    meta, rows = parse_darab_file(str(export))
    assert meta["laps_detected"] == 2
    assert [r["lap_number"] for r in rows] == [1, 1, 2, 2]
