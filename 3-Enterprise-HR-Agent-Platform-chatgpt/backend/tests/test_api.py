from fastapi.testclient import TestClient
from app.main import app
client=TestClient(app)

def test_health(): assert client.get("/health").json()["status"] == "ok"
def test_chat():
    response=client.post("/api/v1/chat",json={"message":"请解释年假政策"})
    assert response.status_code == 200
    assert response.json()["answer"]
def test_dashboard(): assert client.get("/api/v1/dashboard").status_code == 200
