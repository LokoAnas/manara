from app import geo


def test_split_address():
    assert geo.split_address("Goethestr. 12, 4. OG") == ("Goethestr", 12)
    assert geo.split_address("Clayallee 212")[1] == 212
    assert geo.split_address("Kirchstraße")[1] is None


def test_locate_known_street():
    lat, lon, street = geo.locate("Goethestr. 12")
    assert street == "Goethestraße"
    assert 52.4 < lat < 52.5 and 13.2 < lon < 13.35


def test_locate_picks_house_number_range():
    _, _, street = geo.locate("Teltower Damm 100")
    assert street == "Teltower Damm"


def test_locate_unknown_street_returns_none():
    assert geo.locate("Fantasiestraße 1") == (None, None, None)
    assert geo.locate(None) == (None, None, None)


def test_street_names_available_for_autocomplete():
    names = geo.street_names()
    assert "Clayallee" in names and len(names) > 20
