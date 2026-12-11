"""WP3 - every triage rule (PLAN §WP3 step 2)."""
import pytest

from app.modules.needs import NeedExtract, dedupe_key, triage


def ex(**kw) -> NeedExtract:
    return NeedExtract(**{"summary_de": "Test", **kw})


def test_medical_power_is_critical():
    urgency, reason = triage(ex(category="medical_power"), "Sauerstoffgerät ohne Strom")
    assert urgency == "critical"
    assert "Gerät braucht Strom" in reason


def test_medical_urgent_is_critical():
    assert triage(ex(category="medical_urgent"), "Sturz mit Schmerzen")[0] == "critical"


def test_medication_with_fridge_is_high():
    urgency, reason = triage(ex(category="medication"), "Insulin muss gekühlt werden")
    assert urgency == "high"
    assert "Kühlung" in reason


def test_medication_without_fridge_keyword_is_low_or_normal():
    assert triage(ex(category="medication"), "Tabletten alle")[0] in ("low", "normal")


def test_lives_alone_and_old_is_high():
    urgency, reason = triage(ex(category="other", lives_alone=True, age=84), "")
    assert urgency == "high"
    assert "lebt allein" in reason


def test_lives_alone_with_mobility_is_high():
    assert triage(ex(category="mobility", lives_alone=True, age=40), "")[0] == "high"


def test_heat_with_infant_is_high():
    assert triage(ex(category="heat"), "Familie mit Baby, Wohnung eiskalt")[0] == "high"


def test_check_on_person_is_normal():
    assert triage(ex(category="check_on_person"), "")[0] == "normal"


@pytest.mark.parametrize("category", ["food_water", "information", "child_care"])
def test_supply_categories_are_normal(category):
    assert triage(ex(category=category), "")[0] == "normal"


def test_other_without_signal_is_low():
    assert triage(ex(category="other", urgency_suggestion="low"), "Frage")[0] == "low"


def test_llm_suggestion_may_only_lift_low_to_normal():
    assert triage(ex(category="other", urgency_suggestion="high"), "")[0] == "normal"
    # and it can never produce critical
    assert triage(ex(category="other", urgency_suggestion="high"), "")[0] != "critical"


def test_highest_rule_wins():
    urgency, reason = triage(
        ex(category="medical_power", lives_alone=True, age=78), "Sauerstoffgerät"
    )
    assert urgency == "critical"
    assert "Gerät braucht Strom" in reason and "lebt allein" in reason


def test_dedupe_key_is_stable_across_spellings():
    a = dedupe_key("Goethestraße 12", "medical_power")
    b = dedupe_key("goethestr. 12, 4. OG", "medical_power")
    assert a == b
    assert dedupe_key(None, "heat") is None
