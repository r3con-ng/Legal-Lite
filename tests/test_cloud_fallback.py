from backend.app.config import Settings
from backend.app.extraction import Page
from backend.app.intelligence import analyze_pages
from backend.app.models import ModelUnavailable
from backend.app.schemas import AnalyzeRequest


class BrokenCloud:
    name = "fake-cloud"

    def raw(self, system, payload, schema, timeout):
        raise ModelUnavailable


def sample_page():
    return Page(
        page_number=1,
        text="The tenant shall pay rent monthly within 5 days.",
        extraction_method="native_pdf",
        quality="good",
    )


def test_cloud_route_without_configured_provider_uses_rules():
    options = AnalyzeRequest(
        languages=["en"],
        inference={"provider": "cloud", "cloud_consent": True},
    )
    result = analyze_pages([sample_page()], options, None, lambda _: [], Settings())
    assert result.model_provider == "fallback"
    assert result.used_fallback is True


def test_cloud_provider_outage_uses_rules_without_switching_provider():
    options = AnalyzeRequest(
        languages=["en"],
        inference={"provider": "cloud", "cloud_consent": True},
    )
    result = analyze_pages([sample_page()], options, BrokenCloud(), lambda _: [], Settings())
    assert result.model_provider == "fallback"
    assert result.used_fallback is True


def test_cloud_route_still_requires_explicit_consent():
    options = AnalyzeRequest(
        languages=["en"],
        inference={"provider": "cloud", "cloud_consent": False},
    )
    try:
        analyze_pages([sample_page()], options, None, lambda _: [], Settings())
    except ModelUnavailable:
        pass
    else:
        raise AssertionError("Cloud inference must require explicit user consent")
