from fastapi.testclient import TestClient
from main import app
import json
from pathlib import Path

with TestClient(app) as client:
    assert client.get("/health").json()["status"] == "ok"
    schema = client.get("/openapi.json").json()
    for route in json.loads(Path("ua-service.yaml").read_text())["routes"]:
        assert route in schema["paths"]
        r = client.get(route.replace("{student_id}", "demo-001"))
        assert r.status_code == 200 and r.json()["synthetic"] and r.headers["x-request-id"]
        assert client.get(route.replace("{student_id}", "other")).status_code == 404
        print("PASS GET", route, r.json())
    print("PASS health, OpenAPI, trazabilidad y aislamiento de datos demo")
