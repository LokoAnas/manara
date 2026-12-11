"""WP3 - end-to-end need creation against the mock extractor."""
from app import db
from app.modules import needs as needs_mod

WEBER = "Frau Weber, Goethestr. 12, 4. OG, Sauerstoffgerät, Akku fast leer, lebt allein, 78 Jahre"


async def test_weber_case_is_critical_and_geolocated():
    need = await needs_mod.create_need(needs_mod.NeedIn(text=WEBER, lang="de"))
    assert need["category"] == "medical_power"
    assert need["urgency"] == "critical"
    assert "Gerät braucht Strom" in need["urgency_reason"]
    assert "lebt allein" in need["urgency_reason"]
    assert need["lat"] is not None and need["lon"] is not None
    assert need["floor"] == "4. OG"
    assert need["public_code"].startswith("N-")


async def test_second_report_is_marked_duplicate():
    first = await needs_mod.create_need(needs_mod.NeedIn(text=WEBER, lang="de"))
    second = await needs_mod.create_need(
        needs_mod.NeedIn(text="Goethestraße 12, Sauerstoffgerät ohne Strom", lang="de")
    )
    assert second["duplicate_of"] == first["id"]
    assert len(needs_mod.list_needs()) == 1  # duplicates are hidden from the list


async def test_staff_override_wins():
    need = await needs_mod.create_need(needs_mod.NeedIn(text="Decken gebraucht", lang="de"))
    updated = await needs_mod.update_need(need["id"], {"urgency": "critical"})
    assert updated["urgency"] == "critical"
    assert "manuell" in updated["urgency_reason"]


async def test_form_fields_beat_extraction():
    need = await needs_mod.create_need(
        needs_mod.NeedIn(
            text="Es ist kalt bei uns", lang="tr", address="Clayallee 212",
            floor="3. OG", category="heat", person_lang="tr", lives_alone=False,
        )
    )
    assert need["category"] == "heat"
    assert need["address"].startswith("Clayallee")
    assert need["person_lang"] == "tr"


async def test_list_needs_sorted_by_urgency():
    await needs_mod.create_need(needs_mod.NeedIn(text="Decken gebraucht, Lindenstraße 8", lang="de"))
    await needs_mod.create_need(needs_mod.NeedIn(text=WEBER, lang="de"))
    rows = needs_mod.list_needs()
    assert rows[0]["urgency"] == "critical"
