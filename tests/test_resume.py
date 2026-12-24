"""python -m pytest tests"""
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from podcast import config as C, resume as R, scenes as S  # noqa: E402


def un_resume(*types):
    return {"essentiel": "Une <strong>phrase</strong>.", "suite": "La suite.",
            "scenes": [copy.deepcopy(S.EXEMPLES[t][1]) for t in types or ("flux", "tri")],
            "notions": [{"terme": "Token", "definition": "Un morceau.", "exemple": "« souris »."}] * 4,
            "questions": [{"question": "Pourquoi ?", "reponse": "Parce que."}] * 3,
            "pieges": [{"idee": "Faux.", "realite": "Vrai."}] * 2}


@pytest.mark.parametrize("nom", S.EXEMPLES)
def test_exemples_valides_et_dessines(nom):
    assert S.probleme(S.EXEMPLES[nom][1]) is None
    assert f"\n  {nom}(vue, d" in (R.KIT / "resume.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("nom, defaut", [
    ("flux", lambda d: d["etapes"][0].update(actif=9)),
    ("probabilites", lambda d: d["choix"][0].update(p=0.9)),
    ("attention", lambda d: d["etapes"][1]["poids"].pop()),
    ("courbe", lambda d: d["series"][0]["points"].reverse()),
    ("tri", lambda d: d["etapes"][1].update(range=[0])),
    ("population", lambda d: d["groupes"][0].update(n=5000)),
    ("matrice", lambda d: d["valeurs"][0].append(3)),
    ("echange", lambda d: d["etapes"][0].update(surligne=[3])),
    ("bruit", lambda d: d.update(etapes="non")),
])
def test_defauts_signales(nom, defaut):
    d = copy.deepcopy(S.EXEMPLES[nom][1])
    defaut(d)
    assert S.probleme(d)


def test_longueurs_tolerantes():
    d = copy.deepcopy(S.EXEMPLES["chronologie"][1])
    d["reperes"][0]["date"] = "Été 1956, à Dartmouth College"
    assert S.probleme(d) is None
    d["reperes"][0]["date"] = "Pendant tout l'été de l'année 1956, sur le campus de Dartmouth"
    assert "4 au plus" in S.probleme(d)
    f = copy.deepcopy(S.EXEMPLES["flux"][1])
    f["etapes"][0]["objet"] = "un deux trois quatre cinq six sept huit neuf"
    assert S.probleme(f) is None


def test_scene_mal_formee():
    for x in (None, [], {}, {"type": []}, {"type": "flux"}, {"type": "inconnu"}):
        assert S.probleme(x)


def test_riche():
    assert R.riche("QK<sup>T</sup> <script>x</script> a < b") == "QK<sup>T</sup> &lt;script&gt;x&lt;/script&gt; a &lt; b"
    assert R.riche("<strong>ouvert") == "ouvert"
    assert R.riche('<strong onclick="x">a') == '&lt;strong onclick="x"&gt;a'


def test_document_autonome():
    r = un_resume()
    r["scenes"][0]["titre"] = "</script><script>alert(1)</script>"
    doc = R.render_resume(r, "fr")
    assert doc.count("</script>") == 3 and "http" not in doc.replace("http://www.w3.org/2000/svg", "")


def test_traduction_garde_la_structure():
    src = S.EXEMPLES["matrice"][1]
    tr = copy.deepcopy(src)
    tr.update(titre="Four outcomes", lignes=["Real spam", "Real mail"], valeurs=[[1, 1], [1, 1]])
    tr["etapes"][2].update(texte="Two.", cellules=[[0, 0]])
    out = S.traduire(src, tr)
    assert out["titre"] == "Four outcomes" and out["lignes"][0] == "Real spam" and out["etapes"][2]["texte"] == "Two."
    assert out["valeurs"] == src["valeurs"] and out["etapes"][2]["cellules"] == [[1, 0]]


def test_traduction_phrase_libre():
    src = S.EXEMPLES["jetons"][1]
    tr = {"type": "jetons", "titre": "t", "morceaux": ["The", " cat"], "etapes": [{"vue": "texte", "texte": "a"}, {"vue": "decoupe", "texte": "b"}]}
    assert S.traduire(src, tr) == tr
    assert S.traduire(src, {**tr, "etapes": []})["morceaux"] == src["morceaux"]


def test_ecriture_reessaie_puis_relit(monkeypatch):
    bon, mauvais = un_resume(), un_resume()
    mauvais["scenes"][0]["etapes"][0]["actif"] = 42
    reponses, prompts = [mauvais, bon, bon], []
    monkeypatch.setattr(R, "ask_json", lambda p, cfg: prompts.append(p) or reponses.pop(0))
    cur = C.load_curriculum()
    r = R.write_resume(cur[1], {"title": "T", "lines": [{"speaker": "Camille", "text": "Bonjour."}]}, C.load_config(), None, cur)
    assert r == bon and len(prompts) == 3
    assert "un numéro de 0 à 3" in prompts[1] and "Deux ou trois scènes animées" in prompts[0]
    cfg = C.config_parcours(C.load_config(), "ingenieur")
    assert "softmax" in R._exigences(cfg)


def test_traduction_complete(monkeypatch):
    r = un_resume()
    monkeypatch.setattr(R, "ask_json", lambda p, cfg: {**copy.deepcopy(r), "essentiel": "A sentence."})
    assert R.translate_resume(r, {})["essentiel"] == "A sentence."


def test_publication(tmp_path):
    src, dest = tmp_path / "src", tmp_path / "dest"
    src.mkdir()
    (src / "a.fr.html").write_text("ancienne a")
    (src / "b.fr.html").write_text("ancienne b")
    (src / "a.fr.json").write_text(json.dumps(un_resume()), encoding="utf-8")
    (src / "c.fr.json").write_text("{}")
    R.publier(src, dest)
    assert "En images" in (dest / "a.fr.html").read_text(encoding="utf-8")
    assert (dest / "b.fr.html").read_text() == "ancienne b" and not (dest / "c.fr.html").exists()


def test_entites_deja_echappees():
    assert R.riche("un <code>&lt;UNK&gt;</code>") == "un <code>&lt;UNK&gt;</code>"
    assert R.riche("&lt;script&gt; a & b") == "&lt;script&gt; a &amp; b"


def test_log_a_la_racine_refuse():
    d = copy.deepcopy(S.EXEMPLES["courbe"][1])
    assert S.probleme(d) is None or S.probleme(d) == ""
    assert "racine" in S.probleme({**d, "log": True})
