"""Welke detailformulieren naar Sciensano gaan (knie- en heupprothesen, rug).

Bij een nieuwe ingreep met een procedure van zo'n formulier is de comorbiditeit altijd verplicht, ook ambulant.
Later komt deze lijst mogelijk in een beheerpagina voor de hoofdarts.
"""

SCIENSANO_FORMULIEREN = frozenset({
    "_3KnieTKP", "_3KnieTKPRevisie", "_3KnieTKPRSpacer",
    "_3HeupTHP", "_3HeupTHPR", "_3HeupTHPRSpacer",
    "_3Rug",
})


def is_sciensano(formulier: str | None) -> bool:
    return formulier in SCIENSANO_FORMULIEREN
