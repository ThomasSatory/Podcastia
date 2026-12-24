"""python -m pytest tests"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from podcast import __main__ as M, actus as A, config as C, feed as F, resume as R, script as S  # noqa: E402
from podcast.fetch import Paper  # noqa: E402

LISTE = """1. Une loi sur l'IA · majeur
   Source : https://exemple.org/loi
   Fellow : https://www.fellow.news/article/exemple.org-loi
2. Un modèle (https://exemple.org/modele)."""


def une(url="https://exemple.org/loi", **k):
    return {"url": url, "fellow": "https://www.fellow.news/article/exemple.org-loi", "source": "Exemple",
            "titre": {"fr": "Une loi", "en": "A law"}, "raison": "Important.", **k}


@pytest.fixture
def cfg():
    return C.load_config()


class Reponse:
    def __init__(self, corps, type_="application/json"):
        self.content, self.headers = corps.encode(), {"Content-Type": type_}

    def raise_for_status(self):
        pass


@pytest.mark.parametrize("sse", [False, True])
def test_appel_mcp(monkeypatch, cfg, sse):
    m = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "L'été"}]}}, ensure_ascii=False)
    rep = Reponse(f"event: message\ndata: {m}\n\n", "text/event-stream") if sse else Reponse(m)
    monkeypatch.setattr(A.requests, "post", lambda *a, **k: rep)
    assert A.appeler("fellow_a_la_une", {}, cfg) == "L'été"


def test_erreur_mcp(monkeypatch, cfg):
    rep = Reponse(json.dumps({"result": {"isError": True, "content": [{"type": "text", "text": "non"}]}}))
    monkeypatch.setattr(A.requests, "post", lambda *a, **k: rep)
    with pytest.raises(A.FellowError):
        A.appeler("fellow_a_la_une", {}, cfg)


def test_choix_garde_les_vrais_liens(monkeypatch, cfg):
    monkeypatch.setattr(A, "ask_json", lambda p, c: [
        une(), une(), une("https://invente.org/x"), une("https://exemple.org/modele", fellow="https://www.fellow.news/faux")])
    r = A.choisir(LISTE, "du 1 au 7", set(), [], cfg)
    assert [(a["url"], a["fellow"]) for a in r] == [
        ("https://exemple.org/loi", "https://www.fellow.news/article/exemple.org-loi"), ("https://exemple.org/modele", None)]
    assert A.choisir(LISTE, "du 1 au 7", {"https://exemple.org/loi", "https://exemple.org/modele"}, [], cfg) == []


def test_fellow_indisponible(monkeypatch, cfg):
    def panne(*a):
        raise A.requests.ConnectionError("panne")
    monkeypatch.setattr(A, "appeler", panne)
    auj = date.today()
    assert A.actus_semaine(auj, auj, "", set(), [], cfg) == []
    monkeypatch.setattr(A, "appeler", lambda *a: pytest.fail("semaine trop ancienne : pas d'appel"))
    assert A.actus_semaine(auj - timedelta(days=60), auj, "", set(), [], cfg) == []


@pytest.fixture
def bac(monkeypatch, tmp_path, cfg):
    """Fabrication complète dans un dossier temporaire, sans réseau, ni Claude, ni voix. Renvoie les demandes à Claude."""
    for nom, d in {"STATE_DIR": "state", "SCRIPTS_DIR": "scripts", "PUBLIC_DIR": "public", "EPISODES_DIR": "public/episodes",
                   "TRANSCRIPTS_DIR": "public/transcripts", "REVISION_DIR": "public/revision"}.items():
        monkeypatch.setattr(C, nom, tmp_path / d)
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    for nom in ("concepts", "covered", "episodes"):
        monkeypatch.setattr(C, f"{nom.upper()}_FILE", tmp_path / "state" / f"{nom}.json")
    demandes = []

    def claude(prompt, _cfg):
        demandes.append(prompt)
        if "« L'essentiel »" in prompt or '"idee"' in prompt:
            return {"intro": {"fr": "I", "en": "I"}, "actus": [{"url": "https://exemple.org/loi", "texte": {"fr": "Votée.", "en": "Passed."}}],
                    "papiers": []}
        return {"title": "T", "description": "D", "lines": [{"i": 0, "speaker": "Camille", "text": "Bonjour."}]}
    monkeypatch.setattr(S, "ask_json", claude)
    monkeypatch.setattr(R, "ask_json", claude)
    monkeypatch.setattr(M, "_plan", lambda *a, **k: None)
    monkeypatch.setattr(M, "fetch_candidates", lambda *a: [])
    monkeypatch.setattr(M, "synthesize", lambda s, c, mp3, l: mp3.write_bytes(b"x") and [0.0])
    monkeypatch.setattr(M, "duration_seconds", lambda f: 1)
    return SimpleNamespace(cfg=cfg, demandes=demandes, public=tmp_path / "public")


ARGS = dict(date=None, force=False, script_only=False, audio_only=False, lang="all")


@pytest.mark.parametrize("avec_papier", [True, False])
def test_episode_de_la_semaine(monkeypatch, bac, avec_papier):
    p = Paper("2612.1", "Un papier", "Résumé")
    monkeypatch.setattr(M, "decide", lambda *a: ([(p, {"score": 8}, "texte du papier")] if avec_papier else [], []))
    monkeypatch.setattr(M, "actus_semaine", lambda *a: [une(texte="La loi est votée.")])
    # Un essai précédent de la même semaine : son « essentiel » ne doit pas être repris.
    lundi = date.today() - timedelta(days=date.today().weekday())
    C.write_json(C.SCRIPTS_DIR / f"{lundi}-semaine.essentiel.json", {"actus": [], "papiers": []})
    assert M.cmd_weekly(SimpleNamespace(**ARGS), bac.cfg) == 0
    script = bac.demandes[0]
    assert "La loi est votée." in script and "Fellow News" in script
    assert ("texte du papier" in script) == avec_papier == ("Pour chaque papier" in script)
    ep = json.loads((bac.public / "catalogue.json").read_text())[0]
    assert ep["actus"] == [{"title": {"fr": "Une loi", "en": "A law"}, "source": "Exemple", "url": "https://exemple.org/loi",
                            "fellow": "https://www.fellow.news/article/exemple.org-loi"}]
    assert len(ep["papers"]) == avec_papier
    page = (bac.public / "revision" / f"{ep['id']}.en.html").read_text()
    assert "A law" in page and "Passed." in page and "https://exemple.org/loi" in page
    assert M._actus_racontees("autre") == {"https://exemple.org/loi"} and M._actus_racontees(ep["id"]) == set()
    # Audio seul : les sources sont relues du journal.
    assert M.cmd_weekly(SimpleNamespace(**{**ARGS, "audio_only": True}), bac.cfg) == 0
    assert F.load_episodes()[0]["actus"] == ep["actus"]


def test_papiers_seuls_ou_rien(monkeypatch, bac):
    monkeypatch.setattr(M, "decide", lambda *a: ([], []))
    monkeypatch.setattr(M, "actus_semaine", lambda *a: [])
    assert M.cmd_weekly(SimpleNamespace(**ARGS), bac.cfg) == 0
    assert not bac.demandes and not F.load_episodes()
    s = S.write_daily([(Paper("1", "Un papier", ""), "texte", {})], [], bac.cfg, semaine="du 1 au 7")
    assert s["lines"] and "Fellow" not in bac.demandes[0] and "NOUVELLE" not in bac.demandes[0]
