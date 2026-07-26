import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LEDGER = json.loads(
    (ROOT / "research/claim_ledger.json").read_text(encoding="utf-8")
)


def test_claim_ledger_categories_and_required_fields():
    assert set(LEDGER["allowed_categories"]) == {
        "verified_implemented",
        "prototype_only",
        "planned",
        "hypothesis",
        "unverified",
        "limitation",
        "result",
    }

    required = {
        "claim_id",
        "claim_text",
        "category",
        "source_locations",
        "implementation_evidence",
        "result_evidence",
        "allowed_public_wording",
        "prohibited_wording",
        "status",
        "next_action",
    }
    assert LEDGER["claims"]
    assert all(set(claim) == required for claim in LEDGER["claims"])
    assert len({claim["claim_id"] for claim in LEDGER["claims"]}) == len(
        LEDGER["claims"]
    )


def test_no_result_claim_lacks_result_evidence():
    result_claims = [
        claim for claim in LEDGER["claims"] if claim["category"] == "result"
    ]

    assert all(claim["result_evidence"] for claim in result_claims)


def test_verified_implementation_claims_have_non_marketing_evidence():
    verified = [
        claim
        for claim in LEDGER["claims"]
        if claim["category"] == "verified_implemented"
    ]

    assert verified
    for claim in verified:
        assert claim["implementation_evidence"]
        assert any(
            location.endswith(".py") or location.endswith(".json")
            for location in claim["implementation_evidence"]
        )


def test_global_prohibited_wording_is_never_approved():
    prohibited = {
        phrase.casefold()
        for phrase in LEDGER["claim_policy"]["global_prohibited_public_wording"]
    }

    assert prohibited == {
        "fully autonomous",
        "guaranteed accuracy",
        "quality verified",
        "production secure",
        "privacy safe",
        "state-of-the-art",
        "award-winning",
        "proven superior",
        "zero hallucination",
    }
    for claim in LEDGER["claims"]:
        allowed = claim["allowed_public_wording"].casefold()
        assert not any(phrase in allowed for phrase in prohibited)


def test_material_claim_topics_and_limitations_are_covered():
    combined = " ".join(
        claim["claim_text"] + " " + claim["prohibited_wording"]
        for claim in LEDGER["claims"]
    ).casefold()

    for topic in (
        "security",
        "privacy",
        "autonomous",
        "verification",
        "provider",
        "routing",
        "production",
        "research",
        "financial accuracy",
        "reproduc",
        "novelty",
    ):
        assert topic in combined


def test_recorded_source_and_implementation_paths_exist():
    for claim in LEDGER["claims"]:
        for location in (
            claim["source_locations"] + claim["implementation_evidence"]
        ):
            path_text = location.split(":", 1)[0]
            assert (ROOT / path_text).exists(), (
                f"{claim['claim_id']} references missing path {path_text}"
            )


def test_no_claim_is_presented_as_a_completed_research_result():
    assert all(claim["category"] != "result" for claim in LEDGER["claims"])
    assert all(claim["status"] != "demonstrated" for claim in LEDGER["claims"])
