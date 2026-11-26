"""Maakt de embeddings van de AI-brieven (voor zoeken in de chat) die nog ontbreken of verouderd zijn.

    python scripts/indexeer_brieven.py            # alles wat te doen is
    python scripts/indexeer_brieven.py 500        # hoogstens 500

Vereist de tabel `brief_embeddings` en GEMINI_API_KEY. Schrijft enkel in `procedures_production.brief_embeddings`: maakt de ontbrekende embeddings en verwijdert die van ingrepen die niet meer bestaan. Veilig om te herhalen:
een brief die al een actuele embedding heeft, wordt overgeslagen. (Hetzelfde kan een admin doen met de knop in /chat-logboek.)
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import chat_embeddings, db  # noqa: E402


async def main(max_aantal: int) -> None:
    await db.pool.open(wait=False)
    try:
        print("Voor:", await chat_embeddings.status())
        print("Embeddings van verwijderde ingrepen opgeruimd:", await chat_embeddings.ruim_op())
        while True:
            resultaat = await chat_embeddings.indexeer(min(200, max_aantal))
            print(resultaat)
            max_aantal -= resultaat["verwerkt"]
            if resultaat["verwerkt"] == 0 or max_aantal <= 0:
                break
        print("Na:", await chat_embeddings.status())
    finally:
        await db.pool.close()


asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 10**9))
