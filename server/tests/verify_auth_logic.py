from fastapi.testclient import TestClient
from src.main import app
import os

client = TestClient(app)

def test_auth():
    print("Testing Auth...")
    
    # 1. No Header
    res = client.post("/api/v1/ingest", json={})
    print(f"No Header: {res.status_code}")
    assert res.status_code == 401, f"Expected 401, got {res.status_code}"
    
    # 2. Wrong Header
    res = client.post("/api/v1/ingest", headers={"x-api-key": "wrong"}, json={})
    print(f"Wrong Header: {res.status_code}")
    assert res.status_code == 401, f"Expected 401, got {res.status_code}"
    
    # 3. Correct Header (Simulate Dev Secret)
    # Note: depends on what env var is set to. By default logic it falls back to 'dev-secret' if unset.
    res = client.post("/api/v1/ingest", headers={"x-api-key": "dev-secret"}, json={})
    print(f"Correct Header: {res.status_code}")
    # We expect 422 because body is invalid (missing fields), BUT NOT 401.
    assert res.status_code == 422, f"Expected 422 (Auth passed), got {res.status_code}"
    
    print("SUCCESS: Auth Middleware is working.")

if __name__ == "__main__":
    test_auth()
