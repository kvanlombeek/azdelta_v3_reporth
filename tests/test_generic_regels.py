import pytest

from app.generic_regels import ParseFout, is_waar, koppel_velden, parse_conditie, veldnamen, veldnaam


def term(veld, op, waarde):
    return {"veld": veld, "op": op, "waarde": waarde}


def test_geen_voorwaarde():
    assert parse_conditie(None) is None
    assert parse_conditie("  ") is None


@pytest.mark.parametrize(
    "tekst",
    [
        "CD_LOCATION == 'other'",
        "CD_LOCATION=other",  # enkele =
        "CD_LOCATION === \"other\"",
        "if CD_LOCATION == 'other'",
        "formData.CD_LOCATION == 'other'",
        "{{CD_LOCATION.value == 'other'}}",
    ],
)
def test_gelijk_in_alle_schrijfwijzen(tekst):
    assert parse_conditie(tekst) == term("CD_LOCATION", "is", "other")


@pytest.mark.parametrize("tekst", ["CD_X != 'a'", "CD_X !== 'a'"])
def test_ongelijk(tekst):
    assert parse_conditie(tekst) == term("CD_X", "isniet", "a")


@pytest.mark.parametrize(
    "tekst",
    ["CD_X includes 'a'", "CD_X contains a", "CD_X.includes('a')", "includes(CD_X,'a')", "includes(CD_X, \"a\")"],
)
def test_bevat_in_alle_schrijfwijzen(tekst):
    assert parse_conditie(tekst) == term("CD_X", "bevat", "a")


def test_getal_zonder_aanhalingstekens():
    assert parse_conditie("CD_CEM_PRMX == 1") == term("CD_CEM_PRMX", "is", "1")


def test_and_or_en_prioriteit():
    a, b, c = term("A", "is", "1"), term("B", "is", "2"), term("C", "is", "3")
    assert parse_conditie("A == 1 AND B == 2 OR C == 3") == {"of": [{"en": [a, b]}, c]}
    assert parse_conditie("A == 1 && B == 2 || C == 3") == {"of": [{"en": [a, b]}, c]}
    assert parse_conditie("A == 1  or  B == 2") == {"of": [a, b]}


def test_haakjes():
    a, b, c = term("A", "is", "1"), term("B", "is", "2"), term("C", "is", "3")
    assert parse_conditie("A == 1 AND (B == 2 OR C == 3)") == {"en": [a, {"of": [b, c]}]}
    assert parse_conditie("(A == 1 OR (B == 2 AND C == 3))") == {"of": [a, {"en": [b, c]}]}


def test_includes_functie_met_or():
    assert parse_conditie("includes(X,'a') || includes(X,'b')") == {"of": [term("X", "bevat", "a"), term("X", "bevat", "b")]}


def test_constanten():
    assert parse_conditie("false") == {"altijd": False}
    assert parse_conditie("TRUE") == {"altijd": True}


def test_json_vormen():
    assert parse_conditie('{"CD_REGION":["hand_wrist"]}') == term("CD_REGION", "is", "hand_wrist")
    assert parse_conditie('{"CD_REGION":["hip","knee"]}') == {"of": [term("CD_REGION", "is", "hip"), term("CD_REGION", "is", "knee")]}
    assert parse_conditie('{"CD_GRAFT":true}') == term("CD_GRAFT", "is", "true")
    assert parse_conditie('{"technical_name":"CD_FIX","operator":"contains","value":"pinning"}') == term("CD_FIX", "bevat", "pinning")
    assert parse_conditie('{"field":"CD_TYPE","operator":"=","value":"other"}') == term("CD_TYPE", "is", "other")


@pytest.mark.parametrize("tekst", ["A ~ b", "A == ", "(A == 1", "A == 1)", "A == 1 AND", "AND A == 1", "A == 1 B == 2", "{niet json", '{"A": 5}', '{"A": []}', "A == 'x"])
def test_onbekende_schrijfwijze_geeft_parsefout(tekst):
    with pytest.raises(ParseFout):
        parse_conditie(tekst)


def test_veldnaam_verwijdert_enkel_verouderd_voorvoegsel():
    assert veldnaam("_3HeupTHPR_CD_X") == "CD_X"
    assert veldnaam("_3KnieTKP_CD_X") == "CD_X"
    assert veldnaam("CD_X") == "CD_X"
    assert veldnaam("CD_3A_X") == "CD_3A_X"


def test_veldnamen():
    assert veldnamen(parse_conditie("A == 1 AND (B includes 'x' OR _3HeupTHPR_C == 2)")) == {"A", "B", "_3HeupTHPR_C"}
    assert veldnamen(None) == set() and veldnamen({"altijd": False}) == set()


def test_is_waar_gelijk_en_lijst():
    gelijk = parse_conditie("CD_X == 'a'")
    assert is_waar(gelijk, {"CD_X": "a"}) and is_waar(gelijk, {"CD_X": " a "})
    assert is_waar(gelijk, {"CD_X": ["a", "b"]})  # checkboxgroep: bevat
    assert not is_waar(gelijk, {"CD_X": "b"}) and not is_waar(gelijk, {})


def test_is_waar_ongelijk_en_bevat():
    assert is_waar(parse_conditie("CD_X != 'a'"), {})  # leeg is niet 'a'
    assert not is_waar(parse_conditie("CD_X != 'a'"), {"CD_X": ["a"]})
    assert is_waar(parse_conditie("CD_X includes 'a'"), {"CD_X": "b, a"})  # tekst met komma's
    assert not is_waar(parse_conditie("CD_X includes 'a'"), {"CD_X": "ab"})


def test_is_waar_boolean_en_getal():
    assert is_waar(parse_conditie('{"CD_GRAFT":true}'), {"CD_GRAFT": True})
    assert not is_waar(parse_conditie('{"CD_GRAFT":true}'), {"CD_GRAFT": False})
    assert is_waar(parse_conditie("CD_N == 1"), {"CD_N": 1})


def test_is_waar_combinaties_en_constanten():
    v = parse_conditie("A == 1 AND (B == 2 OR C == 3)")
    assert is_waar(v, {"A": "1", "C": "3"})
    assert not is_waar(v, {"A": "1", "B": "9"})
    assert not is_waar(v, {"B": "2"})
    assert not is_waar({"altijd": False}, {}) and is_waar({"altijd": True}, {})


def test_is_waar_zonder_voorwaarde_gebruikt_standaard():
    assert is_waar(None, {}) is True
    assert is_waar(None, {}, standaard=False) is False


def test_koppel_velden_exacte_naam_wint():
    v = parse_conditie("_3HeupTHPR_CD_X == '1' AND CD_Y == '2'")
    assert koppel_velden(v, {"_3HeupTHPR_CD_X", "CD_Y", "CD_X"}) == v


def test_koppel_velden_zonder_en_met_voorvoegsel():
    assert koppel_velden(parse_conditie("CD_USE_ROBOT includes 'a'"), {"_3HeupTHPR_CD_USE_ROBOT"}) == term("_3HeupTHPR_CD_USE_ROBOT", "bevat", "a")
    assert koppel_velden(parse_conditie("_3HeupTHPR_CD_X == '1'"), {"CD_X"}) == term("CD_X", "is", "1")


def test_koppel_velden_onbekend_of_dubbelzinnig_blijft_staan():
    assert koppel_velden(parse_conditie("CD_Z == '1'"), {"CD_X"}) == term("CD_Z", "is", "1")
    assert koppel_velden(parse_conditie("CD_X == '1'"), {"_3A_CD_X", "_3B_CD_X"}) == term("CD_X", "is", "1")


def test_koppel_velden_in_groepen_en_constanten():
    v = parse_conditie("CD_A == '1' AND (CD_B == '2' OR CD_C == '3')")
    gekoppeld = koppel_velden(v, {"_3X_CD_A", "_3X_CD_B", "_3X_CD_C"})
    assert veldnamen(gekoppeld) == {"_3X_CD_A", "_3X_CD_B", "_3X_CD_C"}
    assert koppel_velden({"altijd": False}, set()) == {"altijd": False} and koppel_velden(None, set()) is None
