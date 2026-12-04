import httpx
from conftest import API, data, expect_error, register

from backend.app.config import Settings
from backend.app.models import Ollama


def test_translate_without_a_local_model_does_not_use_cloud(client):
    register(client)
    response = client.post(f"{API}/translate",
                           json={"text": "landlord", "source_language": "en", "target_language": "hi"})
    expect_error(response, 503, "MODEL_UNAVAILABLE")


def test_translate_marks_output_uncertain(client, app):
    register(client)

    def transport(_):
        return httpx.Response(200, json={"message": {
            "content": '{"translated_text": "मकान मालिक", "uncertain": true}'}})

    app.state.runtime.local = Ollama(Settings(ollama_model="synthetic"), httpx.MockTransport(transport))
    result = data(client.post(f"{API}/translate",
                              json={"text": "landlord", "source_language": "en", "target_language": "hi"}))
    assert result["translated_text"] == "मकान मालिक"
    assert result["uncertain"] is True


def test_unhandled_route_error_returns_an_internal_error_envelope(client, app, monkeypatch):
    def fail(*_args, **_kwargs):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(app.state.runtime.rate, "check", fail)
    response = client.post(f"{API}/auth/login", json={"email": "synthetic@example.com", "password": "synthetic-only"})
    expect_error(response, 500, "INTERNAL_ERROR")
