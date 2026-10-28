"""Voorwaarden van het generieke detailformulier (`curated_form_fields.generic_proc`: `visible_if` en `required_if`).

De tabel bevat een kleine, door mensen onderhouden taal in meerdere schrijfwijzen. Hier wordt ze vertaald naar één
gestructureerde boom; de frontend evalueert die zonder `eval`. Zuivere functies, geen database.

Vorm van een voorwaarde (`None` = geen voorwaarde):
- term:      `{"veld", "op", "waarde"}` met `op` = `is` (gelijk aan; bij een lijstwaarde: bevat), `isniet` of `bevat`
- groep:     `{"en": [voorwaarde, …]}` of `{"of": [voorwaarde, …]}`
- constante: `{"altijd": true}` of `{"altijd": false}` (de tekst `true` en `false`)

Ondersteund: `==`, `=`, `===`, `!=`, `!==`, `includes`, `contains`, `.includes('x')`, `includes(VELD,'x')`, `AND`/`&&`,
`OR`/`||` (OR bindt losser dan AND), haakjes, een voorafgaand `if`, `formData.`, een `{{ … }}`-omhulsel, `.value` na de
veldnaam. Daarnaast drie JSON-vormen:
`{"VELD": ["a", "b"]}` (VELD is een van die waarden), `{"VELD": true}` en `{"field"|"technical_name": …, "operator": …, "value": …}`.
Al het andere geeft `ParseFout`.

Veldnamen blijven zoals geschreven; `koppel_velden` zoekt daarna het veld van de procedure dat ermee bedoeld wordt (sommige
velden heten zelf `_3HeupTHPR_CD_X`, andere voorwaarden verwijzen naar `CD_X` terwijl het veld `_3HeupTHPR_CD_X` heet).
"""

import json
import re

Voorwaarde = dict


class ParseFout(ValueError):
    """De voorwaarde heeft een schrijfwijze die we niet kennen."""


_VEER = r"[A-Za-z0-9_]+"
_WAARDE = r"""'[^']*'|"[^"]*"|[^\s()&|'"=!][^\s()&|'"]*"""
_TOKENS = re.compile(
    rf"""\s*(?:
      (?P<open>\()
    | (?P<sluit>\))
    | (?P<en>&&|\bAND\b)
    | (?P<of>\|\||\bOR\b)
    | includes\(\s*(?P<fveld>{_VEER})\s*,\s*(?P<fwaarde>{_WAARDE})\s*\)
    | (?P<veld>{_VEER})(?:\.value)?(?:
          \s*(?P<op>!==?|={{1,3}})\s*(?P<w1>{_WAARDE})
        | \s+(?P<woord>includes|contains)\s+(?P<w2>{_WAARDE})
        | \.includes\(\s*(?P<w3>{_WAARDE})\s*\)
      )
    )""",
    re.IGNORECASE | re.VERBOSE,
)
_OUD_VOORVOEGSEL = re.compile(r"^_3[A-Za-z]+_(?=[A-Za-z])")
_JSON_OPERATOREN = {"=": "is", "==": "is", "===": "is", "!=": "isniet", "!==": "isniet", "contains": "bevat", "includes": "bevat"}


def veldnaam(naam: str) -> str:
    """Zonder verouderd voorvoegsel (`_3HeupTHPR_CD_X` wordt `CD_X`)."""
    return _OUD_VOORVOEGSEL.sub("", naam)


def koppel_naam(naam: str, sleutels) -> str:
    """De sleutel van het veld dat met `naam` bedoeld wordt: de exacte naam, anders het enige veld dat enkel in het verouderde
    voorvoegsel verschilt. Een onbekende of dubbelzinnige naam blijft staan."""
    if naam in sleutels:
        return naam
    gelijk = [s for s in sleutels if veldnaam(s) == veldnaam(naam)]
    return gelijk[0] if len(gelijk) == 1 else naam


def koppel_velden(voorwaarde: Voorwaarde | None, sleutels) -> Voorwaarde | None:
    """Vervangt de veldnamen in een voorwaarde door de sleutel van het veld dat ermee bedoeld wordt (zie `koppel_naam`).
    Onbekende namen blijven staan; de voorwaarde is dan nooit waar."""
    if voorwaarde is None or "altijd" in voorwaarde:
        return voorwaarde
    if "veld" in voorwaarde:
        return {**voorwaarde, "veld": koppel_naam(voorwaarde["veld"], sleutels)}
    groep = "en" if "en" in voorwaarde else "of"
    return {groep: [koppel_velden(v, sleutels) for v in voorwaarde[groep]]}


def _waarde(tekst: str) -> str:
    w = tekst.strip()
    if len(w) >= 2 and w[0] == w[-1] and w[0] in "'\"":
        return w[1:-1]
    return w


def _term(veld: str, op: str, waarde: str) -> Voorwaarde:
    return {"veld": veld, "op": op, "waarde": _waarde(waarde)}


def _tokens(tekst: str) -> list[tuple[str, tuple]]:
    uit: list[tuple[str, tuple]] = []
    positie = 0
    while positie < len(tekst):
        m = _TOKENS.match(tekst, positie)
        if not m or m.end() == positie:
            if tekst[positie:].strip() == "":
                break
            raise ParseFout("onbekend deel")
        positie = m.end()
        if m["open"]:
            uit.append(("open", ()))
        elif m["sluit"]:
            uit.append(("sluit", ()))
        elif m["en"]:
            uit.append(("en", ()))
        elif m["of"]:
            uit.append(("of", ()))
        elif m["fveld"]:
            uit.append(("term", (m["fveld"], "bevat", m["fwaarde"])))
        else:
            op = m["op"]
            soort = "isniet" if op and op.startswith("!") else "is" if op else "bevat"
            uit.append(("term", (m["veld"], soort, m["w1"] or m["w2"] or m["w3"])))
    return uit


class _Lezer:
    """Recursive descent: of := en (OR en)*, en := atoom (AND atoom)*, atoom := '(' of ')' | term."""

    def __init__(self, tokens):
        self.tokens, self.i = tokens, 0

    def _kijk(self):
        return self.tokens[self.i][0] if self.i < len(self.tokens) else None

    def _groep(self, soort: str, kinderen: list[Voorwaarde]) -> Voorwaarde:
        return kinderen[0] if len(kinderen) == 1 else {soort: kinderen}

    def of(self) -> Voorwaarde:
        delen = [self.en()]
        while self._kijk() == "of":
            self.i += 1
            delen.append(self.en())
        return self._groep("of", delen)

    def en(self) -> Voorwaarde:
        delen = [self.atoom()]
        while self._kijk() == "en":
            self.i += 1
            delen.append(self.atoom())
        return self._groep("en", delen)

    def atoom(self) -> Voorwaarde:
        soort = self._kijk()
        if soort == "open":
            self.i += 1
            inhoud = self.of()
            if self._kijk() != "sluit":
                raise ParseFout("haakje niet gesloten")
            self.i += 1
            return inhoud
        if soort == "term":
            _, params = self.tokens[self.i]
            self.i += 1
            return _term(*params)
        raise ParseFout("term verwacht")

    def klaar(self) -> bool:
        return self.i == len(self.tokens)


def _json_voorwaarde(tekst: str) -> Voorwaarde:
    try:
        d = json.loads(tekst)
    except ValueError:
        raise ParseFout("json") from None
    if not isinstance(d, dict) or not d:
        raise ParseFout("json")
    veld = d.get("field") or d.get("technical_name")
    if veld:
        op = _JSON_OPERATOREN.get(str(d.get("operator", "")).lower())
        if not op or not isinstance(d.get("value"), (str, int, float)):
            raise ParseFout("json")
        return _term(veld, op, str(d["value"]))
    delen = []
    for sleutel, waarde in d.items():
        if isinstance(waarde, bool):
            delen.append(_term(sleutel, "is", str(waarde).lower()))
        elif isinstance(waarde, list) and waarde and all(isinstance(w, str) for w in waarde):
            opties = [_term(sleutel, "is", w) for w in waarde]
            delen.append(opties[0] if len(opties) == 1 else {"of": opties})
        elif isinstance(waarde, str):
            delen.append(_term(sleutel, "is", waarde))
        else:
            raise ParseFout("json")
    return delen[0] if len(delen) == 1 else {"en": delen}


def parse_conditie(tekst: str | None) -> Voorwaarde | None:
    """De voorwaarde als boom, `None` bij geen voorwaarde. `ParseFout` bij een onbekende schrijfwijze."""
    t = (tekst or "").strip()
    if not t:
        return None
    t = re.sub(r"^if\s+", "", t, flags=re.IGNORECASE)
    if t.startswith("{") and not t.startswith("{{"):
        return _json_voorwaarde(t)
    m = re.fullmatch(r"\{\{(.*)\}\}", t, flags=re.DOTALL)
    if m:
        t = m.group(1).strip()
    t = re.sub(r"\bformData\.", "", t, flags=re.IGNORECASE)
    if t.lower() in ("true", "false"):
        return {"altijd": t.lower() == "true"}
    lezer = _Lezer(_tokens(t))
    voorwaarde = lezer.of()
    if not lezer.klaar():
        raise ParseFout("rest")
    return voorwaarde


def veldnamen(voorwaarde: Voorwaarde | None) -> set[str]:
    """De velden waarvan een voorwaarde afhangt."""
    if not voorwaarde or "altijd" in voorwaarde:
        return set()
    if "veld" in voorwaarde:
        return {voorwaarde["veld"]}
    return {v for kind in voorwaarde.get("en", voorwaarde.get("of", [])) for v in veldnamen(kind)}


def _tekst(waarde) -> str:
    if isinstance(waarde, bool):
        return str(waarde).lower()
    return str(waarde).strip() if waarde is not None else ""


def _term_waar(term: Voorwaarde, details: dict) -> bool:
    huidig = details.get(term["veld"])
    verwacht = term["waarde"]
    if isinstance(huidig, list):
        aanwezig = verwacht in [_tekst(w) for w in huidig]
    elif term["op"] == "bevat":
        aanwezig = verwacht in [d.strip() for d in _tekst(huidig).split(",")]
    else:
        aanwezig = _tekst(huidig) == verwacht
    return not aanwezig if term["op"] == "isniet" else aanwezig


def is_waar(voorwaarde: Voorwaarde | None, details: dict, standaard: bool = True) -> bool:
    """Is de voorwaarde waar voor deze waarden? Zonder voorwaarde geeft het `standaard`.

    Zelfde regels als de frontend: een lijstwaarde (checkboxgroep) bevat de verwachte waarde, een tekst wordt vergeleken
    na `strip`, een boolean als `true`/`false` en een ontbrekende waarde telt als leeg.
    """
    if voorwaarde is None:
        return standaard
    if "altijd" in voorwaarde:
        return voorwaarde["altijd"]
    if "veld" in voorwaarde:
        return _term_waar(voorwaarde, details)
    if "en" in voorwaarde:
        return all(is_waar(v, details) for v in voorwaarde["en"])
    return any(is_waar(v, details) for v in voorwaarde["of"])
