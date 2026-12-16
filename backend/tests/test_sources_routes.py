"""GET /v1/sources and the public source list behind it."""

from fastapi.testclient import TestClient

from meinimpact import places as covered
from meinimpact.core.config import Settings
from meinimpact.infrastructure.listings.catalog import public_sources
from meinimpact.main import create_app


def test_sources_need_no_session_and_list_only_live_places() -> None:
    client = TestClient(create_app(Settings(jwt_secret="test-secret")))

    response = client.get("/v1/sources")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=3600"
    body = response.json()
    live = {place.key for place in covered.LIVE}
    assert {place["key"] for place in body["places"]} == live
    assert {source["place"] for source in body["sources"]} <= live
    assert all(source["url"].startswith("https://") for source in body["sources"])


def test_public_sources_link_each_registry_most_local_first() -> None:
    dresden = covered.by_key("dresden")
    sachsen = covered.by_key("sachsen")
    bund = covered.by_key("bund")
    eu = covered.by_key("eu")
    assert dresden and sachsen and bund and eu

    found = public_sources([eu, bund, sachsen, dresden])

    assert [(s.place, s.name, s.kind) for s in found] == [
        ("dresden", "Ratsinformationssystem Dresden", "rat"),
        ("dresden", "openPetition", "petition"),
        ("sachsen", "Beteiligungsportal Sachsen", "beteiligung"),
        ("sachsen", "openPetition", "petition"),
        ("bund", "openPetition", "petition"),
        ("bund", "WeAct", "petition"),
        ("eu", "EU-Kommission: Ihre Meinung zählt", "konsultation"),
    ]
    assert found[0].url == "https://ratsinfo.dresden.de/"
    assert found[1].url == "https://www.openpetition.de/region/petition/Dresden"
    assert found[2].url == (
        "https://buergerbeteiligung.sachsen.de/portal/sachsen/beteiligung/themen"
    )


def test_draft_places_stay_off_the_public_list() -> None:
    drafts = {p.key for p in covered.ALL if not p.is_live}
    assert drafts, "needs at least one draft place to mean anything"

    assert not {s.place for s in public_sources()} & drafts
