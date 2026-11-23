"""Excel-export van een cohort (chat met je data). Eén rij per ingreep, rechtstreeks uit de database (niet uit het model)."""

import io
import re
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from app.chat_data import EXCEL_KOLOMMEN

ONGELDIG = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # tekens die Excel niet aanvaardt
MAX_CEL = 32000  # Excel: 32 767 tekens per cel


def _cel(waarde):
    if isinstance(waarde, str):
        return ONGELDIG.sub("", waarde)[:MAX_CEL]
    return waarde


def maak_xlsx(rijen: list[dict], filterregels: list[str], naam: str, met_brief: bool, met_patientnummer: bool, groep: str) -> bytes:
    """Het werkboek als bytes: blad 'Cohort' (de ingrepen) en blad 'Filters' (waarmee het cohort gemaakt is)."""
    kolommen = list(EXCEL_KOLOMMEN)
    if met_patientnummer:
        kolommen.insert(1, ("patient_id", "Patiëntnummer"))
    if met_brief:
        kolommen.append(("aibrief", "AI-brief"))

    wb = Workbook()
    blad = wb.active
    blad.title = "Cohort"
    blad.append([titel for _, titel in kolommen])
    for c in blad[1]:
        c.font = Font(bold=True)
    for r in rijen:
        blad.append([_cel(r.get(sleutel)) for sleutel, _ in kolommen])
    for rij in blad.iter_rows(min_row=2):
        for c in rij:
            if isinstance(c.value, str) and c.value[:1] in ("=", "+", "-", "@"):
                c.data_type = "s"  # nooit als formule uitvoeren
            elif isinstance(c.value, (date, datetime)):
                c.number_format = "dd/mm/yyyy"
    blad.freeze_panes = "A2"
    blad.auto_filter.ref = blad.dimensions
    for i, (sleutel, titel) in enumerate(kolommen, 1):
        breed = 60 if sleutel in ("procedures", "comorbiditeiten") else 80 if sleutel == "aibrief" else max(12, len(titel) + 2)
        blad.column_dimensions[get_column_letter(i)].width = min(breed, 80)

    info = wb.create_sheet("Filters")
    info.append(["Cohort", _cel(naam) or "Naamloos"])
    info.append(["Groep", groep])
    info.append(["Aangemaakt", datetime.now().strftime("%d/%m/%Y %H:%M")])
    info.append(["Aantal ingrepen", len(rijen)])
    info.append([])
    info.append(["Filters"])
    info["A6"].font = Font(bold=True)
    for regel in filterregels or ["Geen (alle ingrepen van de groep)"]:
        info.append([_cel(regel)])
    info.column_dimensions["A"].width = 24
    info.column_dimensions["B"].width = 60

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
