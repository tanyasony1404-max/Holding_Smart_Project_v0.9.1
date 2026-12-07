from fastapi.testclient import TestClient

from app.main import app


def test_security_headers_are_present_on_dashboard_assets_and_health():
    with TestClient(app) as client:
        for path in ("/", "/static/styles.css", "/static/app.js", "/health"):
            response = client.get(path)
            assert response.status_code == 200
            assert "default-src 'self'" in response.headers["content-security-policy"]
            assert "object-src 'none'" in response.headers["content-security-policy"]
            assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
            assert "script-src 'self'" in response.headers["content-security-policy"]
            assert "script-src-attr 'none'" in response.headers["content-security-policy"]
            assert response.headers["x-content-type-options"] == "nosniff"
            assert response.headers["x-frame-options"] == "DENY"
            assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
            assert response.headers["permissions-policy"] == (
                "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
            )
            assert response.headers["cross-origin-opener-policy"] == "same-origin"
            assert response.headers["cross-origin-resource-policy"] == "same-origin"


def test_api_responses_are_not_cached():
    with TestClient(app) as client:
        response = client.get("/api/contracts?company_id=security-headers-test")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["pragma"] == "no-cache"
        assert response.headers["expires"] == "0"


def test_hsts_is_only_added_to_https_responses():
    with TestClient(app, base_url="http://testserver") as client:
        response = client.get("/health")
        assert "strict-transport-security" not in response.headers

    with TestClient(app, base_url="https://testserver") as client:
        response = client.get("/health")
        assert response.headers["strict-transport-security"] == "max-age=31536000"
