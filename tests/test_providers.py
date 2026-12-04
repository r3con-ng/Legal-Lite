import json

import httpx
import pytest

from backend.app.config import Settings
from backend.app.models import CloudProvider

CASES = [
    ("gemini", "generativelanguage.googleapis.com", "gemini-2.5-flash"),
    ("groq", "api.groq.com", "openai/gpt-oss-20b"),
    ("openai", "api.openai.com", "gpt-4.1-mini"),
]


@pytest.mark.parametrize("provider,host,model", CASES)
def test_cloud_provider_endpoint_and_default_model(provider, host, model):
    cloud = CloudProvider(Settings(cloud_provider=provider, cloud_provider_api_key="placeholder"))
    assert cloud.endpoint == CloudProvider.ENDPOINTS[provider]
    assert httpx.URL(cloud.endpoint).host == host
    assert cloud.name == model


@pytest.mark.parametrize("provider,host,model", CASES)
def test_cloud_provider_sends_an_openai_compatible_body(provider, host, model):
    sent = {}

    def transport(request):
        sent.update(json.loads(request.content))
        assert request.url.host == host
        assert request.headers["authorization"] == "Bearer placeholder"
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    cloud = CloudProvider(Settings(cloud_provider=provider, cloud_provider_api_key="placeholder"),
                          httpx.MockTransport(transport))
    assert cloud.raw("system", {"redacted_terms": "rent"}, {"type": "object"}, None) == "{}"
    assert sent["model"] == model
    assert sent["messages"][0]["role"] == "system"
    if provider == "openai":
        assert sent["store"] is False
        assert "max_completion_tokens" in sent and "max_tokens" not in sent
    else:
        assert "max_tokens" in sent and "store" not in sent


def test_cloud_model_override_wins_over_the_provider_default():
    cloud = CloudProvider(Settings(cloud_provider="groq", cloud_model="synthetic-model",
                                   cloud_provider_api_key="placeholder"))
    assert cloud.name == "synthetic-model"
