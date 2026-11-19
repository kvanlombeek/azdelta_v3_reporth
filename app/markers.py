"""Kwalitatieve markers bij de tarificatie (stap 5): revisie, infectie (met type en toelichting), amyloidose en een algemene markering.

Bewaard in `ingrepen` zoals Retool het deed (Metabase en Retool lezen mee):
`revisie` en `infectie` zijn tekst ('true'/'false'), `amyloidose_biopsie` en `markering` boolean, de types in
`infectie_informatie` als labels met `|` gescheiden, vrije tekst in `infectie_extra_tekst` en `markering_tekst`.
"Geen van bovenstaande" wordt niet bewaard: het is enkel een controle in de frontend.
Een niet-actief veld heeft nooit een waarde: zonder infectie geen types of toelichting, zonder markering geen memo.
"""

SCHEIDING = "|"

# (label, ouder). Het label is de bewaarde waarde (Retool bewaarde de labels, niet de codes). De ouder is enkel
# een groepering in het scherm: kinderen en ouder zijn onafhankelijk te kiezen (zoals `checkStrictly` in Retool).
INFECTIE_TYPES: list[tuple[str, str | None]] = [
    ("Herhaaldelijke infectie", None),
    ("Post-operatieve infectie", None),
    ("Na prothese vroegtijdig", "Post-operatieve infectie"),
    ("Na prothese laattijdig", "Post-operatieve infectie"),
    ("Trauma", "Post-operatieve infectie"),
    ("Rug", "Post-operatieve infectie"),
    ("Andere", "Post-operatieve infectie"),
    ("Niet-postoperatief", None),
]
TOEGELATEN = [label for label, _ in INFECTIE_TYPES]

# Een nieuwe ingreep zonder markers (oudere client): alles uit, zoals v3 tot nu toe bewaarde.
LEGE = {
    "revisie": "false", "infectie": "false", "infectie_informatie": None, "infectie_extra_tekst": None,
    "amyloidose_biopsie": False, "markering": False, "markering_tekst": None,
}
KOLOMMEN = tuple(LEGE)


class MarkersFout(ValueError):
    """Ongeldige keuze; de boodschap is voor de arts bedoeld."""


def opties() -> list[dict]:
    return [{"waarde": label, "ouder": ouder} for label, ouder in INFECTIE_TYPES]


def valideer(m: dict) -> dict:
    """De kolomwaarden voor `ingrepen` uit de keuze van de arts, of MarkersFout."""
    types = m.get("infectie_types") or []
    if len(set(types)) != len(types) or not set(types) <= set(TOEGELATEN):
        raise MarkersFout("Ongeldig type infectie.")
    infectie = bool(m.get("infectie"))
    if infectie and not types:
        raise MarkersFout("Kies het type infectie.")
    markering = bool(m.get("markering"))
    infectie_tekst = (m.get("infectie_tekst") or "").strip()
    markering_tekst = (m.get("markering_tekst") or "").strip()
    return {
        "revisie": "true" if m.get("revisie") else "false",
        "infectie": "true" if infectie else "false",
        "infectie_informatie": SCHEIDING.join(t for t in TOEGELATEN if t in types) if infectie else "",
        "infectie_extra_tekst": infectie_tekst if infectie else "",
        "amyloidose_biopsie": bool(m.get("amyloidose")),
        "markering": markering,
        "markering_tekst": markering_tekst if markering else "",
    }


def uit_rij(rij: dict) -> dict:
    """De keuze zoals ze in `ingrepen` staat, in de vorm van het formulier. NULL (oude rijen) telt als niet gekozen."""
    types = [t for t in (rij.get("infectie_informatie") or "").split(SCHEIDING) if t.strip()]
    infectie = str(rij.get("infectie")).lower() == "true"
    markering = bool(rij.get("markering"))
    return {
        "revisie": str(rij.get("revisie")).lower() == "true",
        "infectie": infectie,
        "infectie_types": [t.strip() for t in types] if infectie else [],
        "infectie_tekst": (rij.get("infectie_extra_tekst") or "") if infectie else "",
        "amyloidose": bool(rij.get("amyloidose_biopsie")),
        "markering": markering,
        "markering_tekst": (rij.get("markering_tekst") or "") if markering else "",
    }
