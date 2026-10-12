from fastapi.testclient import TestClient

from app.main import app
from app.services.devices import Trust, devices


def test_tablet_trust_equals_phone():
    assert devices.get("tablet").trust == devices.get("phone").trust == Trust.PHONE
    assert devices.get("notebook").trust > devices.get("tablet").trust


def test_tablet_page_and_manifest_are_served():
    client = TestClient(app)
    page = client.get("/tablet")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert "getContext(\"webgl\"" in page.text and "/voice/speak" in page.text
    manifest = client.get("/tablet.webmanifest").json()
    assert manifest["start_url"] == "/tablet" and manifest["display"] == "fullscreen"
