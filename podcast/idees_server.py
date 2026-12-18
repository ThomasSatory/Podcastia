"""Boîte à idées du site : les auditeurs proposent des sujets d'épisodes et votent.

Serveur HTTP minimal (bibliothèque standard seulement), servi derrière Traefik sur /api.
  GET  /api/idees              liste publique (sujet, précisions, prénom facultatif, votes, statut)
  POST /api/idees              {"sujet", "details"?, "prenom"?}  -> nouvelle idée « proposée »
  POST /api/idees/<id>/vote    +1 (un vote par adresse et par idée)

Les idées sont dans state/idees.json. Le tri se fait avec `python -m podcast idees`.
Anti-spam : champ piège "site" (rempli = robot), 5 propositions par heure et par adresse,
longueurs limitées. Les adresses IP ne sont gardées qu'en mémoire, jamais écrites.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

FICHIER = Path(os.getenv("IDEES_FICHIER", "state/idees.json"))
LIMITE_PAR_HEURE = 5
STATUTS = ("proposée", "retenue", "publiée", "écartée")

envois: dict[str, list[float]] = {}
votes: set[tuple[str, int]] = set()


def lire() -> list[dict]:
    try:
        return json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def ecrire(idees: list[dict]) -> None:
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    tmp = FICHIER.with_suffix(".tmp")
    tmp.write_text(json.dumps(idees, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(FICHIER)


def propre(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


class Handler(BaseHTTPRequestHandler):
    server_version = "idees/1"

    def _ip(self) -> str:
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

    def _json(self, code: int, data) -> None:
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # pas de journal des adresses
        pass

    def do_GET(self) -> None:
        if self.path.rstrip("/") != "/api/idees":
            return self._json(404, {"erreur": "introuvable"})
        publiques = [{k: i.get(k) for k in ("id", "sujet", "details", "prenom", "votes", "statut", "date")}
                     for i in lire() if i.get("statut") != "écartée"]
        publiques.sort(key=lambda i: (STATUTS.index(i["statut"]) if i["statut"] in STATUTS else 9, -i.get("votes", 0)))
        self._json(200, publiques)

    def do_POST(self) -> None:
        try:
            taille = min(int(self.headers.get("Content-Length") or 0), 4000)
            data = json.loads(self.rfile.read(taille) or b"{}") if taille else {}
        except ValueError:
            return self._json(400, {"erreur": "requête illisible"})
        parts = self.path.rstrip("/").split("/")
        ip = self._ip()
        if parts == ["", "api", "idees"]:
            if data.get("site"):  # champ piège rempli : robot
                return self._json(200, {"ok": True})
            sujet = propre(data.get("sujet"), 120)
            if len(sujet) < 3:
                return self._json(400, {"erreur": "Le sujet est trop court."})
            maintenant = time.time()
            recents = [t for t in envois.get(ip, []) if maintenant - t < 3600]
            if len(recents) >= LIMITE_PAR_HEURE:
                return self._json(429, {"erreur": "Trop de propositions d'un coup, réessaie dans une heure."})
            envois[ip] = recents + [maintenant]
            idees = lire()
            idee = {"id": max([i["id"] for i in idees], default=0) + 1, "sujet": sujet,
                    "details": propre(data.get("details"), 500), "prenom": propre(data.get("prenom"), 40),
                    "votes": 1, "statut": "proposée", "date": datetime.now(timezone.utc).date().isoformat()}
            ecrire(idees + [idee])
            votes.add((ip, idee["id"]))
            return self._json(201, idee)
        if len(parts) == 5 and parts[:3] == ["", "api", "idees"] and parts[4] == "vote" and parts[3].isdigit():
            n = int(parts[3])
            idees = lire()
            idee = next((i for i in idees if i["id"] == n), None)
            if not idee:
                return self._json(404, {"erreur": "idée introuvable"})
            if (ip, n) not in votes:
                votes.add((ip, n))
                idee["votes"] = idee.get("votes", 0) + 1
                ecrire(idees)
            return self._json(200, {"id": n, "votes": idee["votes"]})
        self._json(404, {"erreur": "introuvable"})


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler).serve_forever()
