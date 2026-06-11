import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from skills import CreditScoringSkill, SkillResult


def _make_borrower(dscr=1.3, icr=4.0, leverage=3.0, stress_arc="stable", oem_dep=20):
    return {
        "current_dscr": dscr, "current_icr": icr, "current_leverage": leverage,
        "stress_arc": stress_arc, "oem_dependency_pct": oem_dep,
        "financials": [{"ebitda_margin": 0.18, "dscr": dscr}] * 8,
    }


def test_high_dscr_yields_good_score():
    result = CreditScoringSkill().score(_make_borrower(dscr=1.8, icr=6.0, leverage=1.5))
    assert isinstance(result, SkillResult)
    assert 0 <= result.output["score"] <= 100
    assert result.output["score"] >= 60


def test_low_dscr_yields_poor_score():
    result = CreditScoringSkill().score(
        _make_borrower(dscr=0.5, icr=1.0, leverage=8.0, stress_arc="accelerated_stress"))
    assert result.output["score"] < 50


def test_returns_valid_rating():
    result = CreditScoringSkill().score(_make_borrower())
    assert result.output["rating"] in ("AAA", "AA", "A", "BBB", "BB", "B", "CCC", "D")


def test_confidence_in_range():
    result = CreditScoringSkill().score(_make_borrower())
    assert 0.0 <= result.confidence <= 1.0
