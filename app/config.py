"""Instellingen uit omgevingsvariabelen (lokaal aangevuld vanuit .env)."""

import os
import sys
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv(os.getenv("DOTENV_PATH") or None)  # overschrijft geen variabelen die al gezet zijn; DOTENV_PATH = ander bestand (bv. .env.demo)

# TIJDELIJK: aanmeldadres (Entra) -> adres in `artsen`/`assistenten`, zolang die tabel nog het oude (persoonlijke) adres heeft.
# Weghalen zodra het adres in de database is aangepast.
EMAIL_ALIASSEN = {
    "pieter.vandenabeele@azdelta.be": "vandenabeele.pieter@hotmail.com",
    "olivier.verstraete01@azdelta.be": "verstraete.olivier@gmail.com",
    "marie-elien.vandenberg@azdelta.be": "marieelien.vandenberg@gmail.com",
    "alexander.poelmans@azdelta.be": "alexander.poelmans@hotmail.com",
    "lenka.stroobant@azdelta.be": "lenka.stroobant@ugent.be",
    "jules.rasschaert@azdelta.be":"jules.rasschaert@ugent.be",
    "lauren.vanhee@azdelta.be":"laurenvanhee@hotmail.com",
    "hanae.channa@azdelta.be":"hanae.channa@hotmail.fr",
    "ruben.marx@azdelta.be":"rubenmarx00@gmail.com",
}

# Leesbare namen voor gekende tenants. Onbekend = tenant-ID tonen.
TENANT_NAMES = {
    "de5dcc4b-b4d4-4eca-8851-2cb8bdd62c7b": "Reporth",
    "0d2411fc-02b6-455e-86db-122a475d9273": "AZ Delta",
}

# Demo-modus (demo.reporth.be): geen login, 8 fictieve patiënten, groep AZDemo. Staat enkel aan op de aparte demo-service.
DEMO_MODE = os.getenv("DEMO_MODE", "").strip().lower() == "true"

# Voorlopig vast. Later per gebruiker (in Retool: current_user.metadata.ortho_group).
ORTHO_GROUP = "AZDemo" if DEMO_MODE else "AZDelta"

# Contentful: de hoofdarts beheert daar de medische voorbeeldbrieven (content type `voorbeeldBrief`). Geen geheimen.
CONTENTFUL_SPACE_ID = "xzjr827esr4k"
CONTENTFUL_ENVIRONMENT = "master"

REQUIRED = [
    "ENTRA_CLIENT_ID",
    "ENTRA_CLIENT_SECRET",
    "ENTRA_REDIRECT_URI",
    "ENTRA_POST_LOGOUT_URI",
    "ENTRA_ALLOWED_TENANTS",
    "SESSION_SECRET",
    "DATABASE_URL",
]


# De demo heeft geen Entra-login nodig, wel een demo-arts (uit de artsen van groep AZDemo).
REQUIRED_DEMO = ["SESSION_SECRET", "DATABASE_URL", "DEMO_ARTS_EMAIL"]
# Vangnet: een demo-service mag nooit productie-instellingen dragen (echte login, admins, dev-login).
VERBODEN_IN_DEMO = ["ENTRA_CLIENT_SECRET", "ADMIN_EMAILS", "DEV_LOGIN_EMAIL"]


def _csv(name: str) -> frozenset[str]:
    raw = os.getenv(name, "")
    return frozenset(item.strip().lower() for item in raw.split(",") if item.strip())


# Sessie: afmelden na 20 min zonder activiteit; de frontend waarschuwt 2 min vooraf (SessieWaarschuwing.tsx).
SESSIE_INACTIEF_SECONDEN = 20 * 60


@dataclass
class Settings:
    client_id: str
    client_secret: str
    authority: str
    redirect_uri: str
    post_logout_uri: str
    allowed_tenants: frozenset[str]
    allowed_emails: frozenset[str]
    admin_emails: frozenset[str]  # zien in de historiek alle artsen van de groep (naast de actieve assistenten)
    session_secret: str
    session_https_only: bool
    database_url: str
    gemini_api_key: str  # optioneel: zonder sleutel werkt het zoeken enkel op tekst en code (geen betekenis)
    gemini_brief_model: str  # model dat de brieven schrijft
    gemini_chat_model: str  # model van de chat met je data
    contentful_token: str  # Content Delivery API (enkel lezen); zonder token geen voorbeeldbrieven en dus geen brieven
    frontend_url: str  # waar de gebruiker na het inloggen landt; productie: '/' (zelfde domein)
    dev_login_email: str  # enkel lokaal; leeg = dev-login uit
    demo_mode: bool  # demo.reporth.be: geen login, groep AZDemo
    demo_arts_email: str  # de arts waarmee elke demo-bezoeker werkt (een arts uit groep AZDemo)
    demo_campus_code: str  # campus_code voor de demo-planning (uit curated_form_fields.ziekenhuizen_campussen)

    @property
    def metadata_url(self) -> str:
        return f"https://login.microsoftonline.com/{self.authority}/v2.0/.well-known/openid-configuration"


def load_settings() -> Settings:
    missing = [name for name in (REQUIRED_DEMO if DEMO_MODE else REQUIRED) if not os.getenv(name, "").strip()]
    if missing:
        # Enkel namen tonen, nooit waarden.
        sys.exit(f"Configuratiefout: ontbrekende omgevingsvariabele(n): {', '.join(missing)}")

    if DEMO_MODE:
        aanwezig = [name for name in VERBODEN_IN_DEMO if os.getenv(name, "").strip()]
        if aanwezig:
            sys.exit(f"Configuratiefout: DEMO_MODE samen met {', '.join(aanwezig)} is niet toegelaten")

    allowed_tenants = _csv("ENTRA_ALLOWED_TENANTS")
    if not allowed_tenants and not DEMO_MODE:
        sys.exit("Configuratiefout: ENTRA_ALLOWED_TENANTS bevat geen tenant-ID's")

    dev_login_email = os.getenv("DEV_LOGIN_EMAIL", "").strip().lower()
    session_https_only = os.getenv("SESSION_HTTPS_ONLY", "true").strip().lower() != "false"
    # Vangnet: de dev-login is een achterdeur en mag nooit op Cloud Run draaien (K_SERVICE staat daar altijd).
    if dev_login_email and os.getenv("K_SERVICE"):
        sys.exit("Configuratiefout: DEV_LOGIN_EMAIL is enkel toegelaten lokaal, niet op Cloud Run")

    return Settings(
        client_id=os.getenv("ENTRA_CLIENT_ID", "").strip(),
        client_secret=os.getenv("ENTRA_CLIENT_SECRET", "").strip(),
        authority=os.getenv("ENTRA_AUTHORITY", "organizations").strip() or "organizations",
        redirect_uri=os.getenv("ENTRA_REDIRECT_URI", "").strip(),
        post_logout_uri=os.getenv("ENTRA_POST_LOGOUT_URI", "").strip(),
        allowed_tenants=allowed_tenants,
        allowed_emails=_csv("ENTRA_ALLOWED_EMAILS"),
        admin_emails=_csv("ADMIN_EMAILS"),
        session_secret=os.environ["SESSION_SECRET"].strip(),
        session_https_only=session_https_only,
        database_url=os.environ["DATABASE_URL"].strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_brief_model=os.getenv("GEMINI_BRIEF_MODEL", "gemini-3-flash-preview").strip(),
        gemini_chat_model=os.getenv("GEMINI_CHAT_MODEL", "gemini-3-flash-preview").strip(),
        contentful_token=os.getenv("CONTENTFUL_ACCESS_TOKEN", "").strip(),
        frontend_url=os.getenv("FRONTEND_URL", "/").strip() or "/",
        dev_login_email=dev_login_email,
        demo_mode=DEMO_MODE,
        demo_arts_email=os.getenv("DEMO_ARTS_EMAIL", "").strip().lower(),
        demo_campus_code=os.getenv("DEMO_CAMPUS_CODE", "").strip(),
    )


settings = load_settings()
