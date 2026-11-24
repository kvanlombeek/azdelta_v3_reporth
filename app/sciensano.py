"""Welke detailformulieren naar Sciensano gaan (knie- en heupprothesen, rug).

Bij een nieuwe ingreep met een procedure van zo'n formulier is de comorbiditeit altijd verplicht, ook ambulant.
Later komt deze lijst mogelijk in een beheerpagina voor de hoofdarts.
"""

SCIENSANO_FORMULIEREN = frozenset({
    "_3KnieTKP", "_3KnieTKPRevisie", "_3KnieTKPRSpacer",
    "_3HeupTHP", "_3HeupTHPR", "_3HeupTHPRSpacer",
    "_3Rug",
})


# Formulieren die niet naar Sciensano gaan maar bij een nieuwe ingreep toch ingevuld moeten zijn (beslissing Kasper, nov 2026).
# De comorbiditeit wordt hierdoor niet verplicht: dat blijft enkel voor `SCIENSANO_FORMULIEREN`.
EXTRA_VERPLICHTE_FORMULIEREN = frozenset({
    "_3SchouderArtro", "_3SchouderTSPR", "_3SchouderTSP", "_3DuimCMC", "_3PolsArtro", "_3KnieArtro", "_3HeupArtro", "_3SchouderInstabiliteit",
})


def is_verplicht(formulier: str | None) -> bool:
    """Moet het detailformulier ingevuld zijn bij een nieuwe ingreep? Sciensano-formulieren en de extra verplichte formulieren."""
    return is_sciensano(formulier) or formulier in EXTRA_VERPLICHTE_FORMULIEREN


def is_sciensano(formulier: str | None) -> bool:
    return formulier in SCIENSANO_FORMULIEREN
