"""WP5 - the deterministic number guard and the report's number grounding."""
from app.modules import report
from app.util import digit_runs, number_guard


def test_digits_must_survive_translation():
    original = "Warme Mahlzeiten ab 20:00 Uhr. Bitte eigenen Becher mitbringen."
    assert number_guard(original, "[ar] Warme Mahlzeiten ab 20:00 Uhr.")[0] is True
    ok, missing = number_guard(original, "[ar] Warme Mahlzeiten ab 8 Uhr.")
    assert ok is False and "20" in missing


def test_text_without_digits_always_passes():
    assert number_guard("Bitte warm anziehen.", "[en] Please dress warmly.")[0] is True


def test_digit_runs():
    assert digit_runs("Aushang Nr. 4 um 20:00") == ["4", "20", "00"]


def test_report_rejects_invented_numbers():
    stats = {"needs_open": 7, "needs_critical": 2, "time": "19:31"}
    assert report.numbers_are_grounded("7 Faelle, davon 2 kritisch, 19:31 Uhr.", stats)[0] is True
    ok, invented = report.numbers_are_grounded("42 Faelle offen.", stats)
    assert ok is False and invented == ["42"]
