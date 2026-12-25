"""Leva as favoritas do desktop (library.db local) p/ a nuvem do celular.

Os ids da nuvem são regenerados → casa por título + artista normalizados
(sem acento, minúsculo). Idempotente: marcar de novo não duplica.

    uv run python scripts/sync_favorites_cloud.py            # simula
    uv run python scripts/sync_favorites_cloud.py --apply    # grava
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path

from kk_shared.platform.text import normalize

CLOUD = "https://videoke-cloud-api-89pf.onrender.com"
DB = Path.home() / "Library/Application Support/KaraokePlatform/library.db"


def _get(path: str) -> dict:
    with urllib.request.urlopen(CLOUD + path, timeout=90) as r:
        return json.load(r)


def _post(path: str, body: dict) -> dict:
    req = urllib.request.Request(CLOUD + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def local_favorites(db: Path) -> list[tuple[str, str]]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("""
        SELECT s.title, COALESCE(GROUP_CONCAT(a.name, ', '), '')
          FROM favorites f JOIN songs s ON s.id = f.song_id
          LEFT JOIN song_artists sa ON sa.song_id = s.id
          LEFT JOIN artists a ON a.id = sa.artist_id
         GROUP BY f.id ORDER BY f.created_at""").fetchall()
    con.close()
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--db", type=Path, default=DB)
    args = ap.parse_args()
    ok = miss = 0
    for title, artist in local_favorites(args.db):
        items = _get("/poc/search?q=" + urllib.parse.quote(title)).get("items", [])
        nt, na = normalize(title), normalize(artist)
        hit = next((i for i in items if normalize(i["title"]) == nt
                    and (not na or normalize(i["artist"]) == na)), None)
        hit = hit or next((i for i in items if normalize(i["title"]) == nt), None)
        if not hit:
            miss += 1
            print(f"  ✗ não achei na nuvem: {title} — {artist}")
            continue
        ok += 1
        res = _post("/poc/fav", {"id": hit["id"], "on": True}) if args.apply else {"ok": "simulado"}
        print(f"  ★ {title} — {artist}  →  {hit['id']}  {res.get('ok')}")
    print(f"{ok} casadas, {miss} sem par{'' if args.apply else ' (simulação; use --apply)'}")


if __name__ == "__main__":
    main()
