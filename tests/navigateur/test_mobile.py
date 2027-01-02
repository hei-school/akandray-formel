"""UI/UX (docs/01-specification.md) : chaque page est OUVERTE dans Chrome, aux largeurs des téléphones courants.

Données d'exemple volontairement longues. Aucun serveur Akandray nécessaire ; sauté si Chrome est absent.
"""
import http.server
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import pytest

from akandray.core.pseudonymes import CHAMPS_PUBLICS

WEB = Path(__file__).resolve().parents[2] / "web"
CHROME = next((c for c in (os.environ.get("CHROME"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                           shutil.which("google-chrome"), shutil.which("chromium")) if c and os.path.exists(c)), None)
LARGEURS, DOIGT, POIDS_MAX = (320, 360, 412), 44, 45 * 1024

NOM = "Andrianampoinimerina Razafindrakotoarivelo"
TONTINE = {
    "id": "x", "nom": "Akandray ny mpiara-miasa amin'ny tsenan'Analakely", "montant_min": 10_000_000, "nb_membres": 3,
    "statut": "active", "frais_pourcentage": 3, "president": NOM, "duree_echeance": "mois",
    "membres": [{"id": i, "nom": f"{NOM} {i}"} for i in range(3)], "cagnotte_en_cours": 1_234_567_890,
    "echeances": ["2027-01-22", "2027-02-22", "2027-03-22"], "tirages": [{"beneficiaire": f"{NOM} {i}"} for i in range(3)],
    "cotisations": [{"date": "2027-01-20", "membre": NOM, "tour": 1, "montant": 100_000_000}],
    "versements": [{"tour": 1, "beneficiaire": NOM, "brut": 100_000_000, "frais": 3_000_000, "net": 97_000_000,
                    "pour_moi": True, "reference_orange": "MP1", "confirme": False}],
    "mes_paiements": [{"reference": "MP270102.1234.A12345ABCDEFGHIJKLMNOPQRST", "statut": "en_attente"}],
    "mes_retards": [{"tour": 1, "manque": 10_000_000}], "chaine": {"seq": 1, "tete": "a" * 64, "ancre": None}}
MOI = {"moi": {"nom": NOM}, "tontines": [{"id": "x", "nom": TONTINE["nom"], "statut": "active", "president": True,
                                          "membres": 3, "nb_membres": 3}],
       "invitations": [{"invitation_id": "i", "tontine": TONTINE["nom"], "montant_min": 10_000_000, "nb_membres": 10,
                        "duree_echeance": 30, "places_restantes": 9, "ma_reponse": None}],
       "a_admettre": [{"nom": NOM, "tontine": TONTINE["nom"], "invitation_id": "j"}]}
FLUX = {"evenements": [{"type": t, "date": "2027-01-20", "tontine": "Akandray Tendrombohitra volomparasy 99",
                        "membre": "Tendrombohitra 99", "montant": 100_000_000} for t in CHAMPS_PUBLICS]}
ADMIN = {"ordres": [{"type": "versement", "tontine_id": "00000000-0000-0000-0000-000000000000", "tour": 1,
                     "montant": 97_000_000, "telephone": "+261320000001"}]}
VUES = {"connexion": {}, "inscription": {}, "accueil": MOI, "creer": {}, "tontine": TONTINE, "flux": FLUX, "admin": ADMIN}

BANC = """<!doctype html><meta charset=utf-8><body><script>
const VUES = %s, LARGEURS = %s;
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const sortie = [];
  try {
    for (const largeur of LARGEURS) {
      const f = document.createElement("iframe");
      f.style.cssText = `width:${largeur}px;height:640px;border:0`;
      const pret = new Promise((r) => (f.onload = r));
      sessionStorage.clear();      // partagée entre les cadres : sinon la page appellerait un vrai serveur
      f.src = "index.html"; document.body.append(f); await pret; await attendre(100);
      const w = f.contentWindow, d = w.document;
      for (const langue of ["mg", "fr"]) for (const [vue, donnees] of Object.entries(VUES)) {
        w.appel = async () => donnees;
        w.eval(`langue = "${langue}"; sessionStorage.jeton = "x"; traduireStatique()`);
        await w.eval(`vues["${vue}"]("x")`);
        const boite = (e) => { const b = e.getBoundingClientRect(); return [e.tagName + ":" + (e.id || e.textContent.slice(0, 30)), b.width, b.height, b.right]; };
        sortie.push({ largeur, langue, vue, defile: d.documentElement.scrollWidth, texte: d.body.innerText,
          reperes: [...d.querySelectorAll("main a, main input, main textarea")].map((e) => e.id || e.getAttribute("href")),
          rangees: d.querySelectorAll(".rangee").length,
          cibles: [...d.querySelectorAll("a,button,input,select,textarea")].map(boite),
          polices: [...d.querySelectorAll("input,select,textarea")].map((e) => parseFloat(w.getComputedStyle(e).fontSize)),
          fond: w.getComputedStyle(d.body).backgroundColor });
      }
      f.remove();
    }
  } catch (e) { sortie.push({ erreur: String(e && e.stack || e) }); }
  await fetch("/resultat", { method: "POST", body: JSON.stringify(sortie) });
})();
</script>"""


@pytest.fixture(scope="module")
def pages():
    if not CHROME:
        pytest.skip("Chrome absent : affichage NON vérifié (variable CHROME pour indiquer son chemin)")
    recu, resultat = threading.Event(), []
    fichiers = {"/banc.html": (BANC % (json.dumps(VUES), json.dumps(LARGEURS))).encode(),
                "/config.js": b'window.AKANDRAY_API="";window.AKANDRAY_LIMITES={min_jours:14,min_membres:3,max_membres:10};'}

    class Serveur(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            p = self.path.split("?")[0]
            f = WEB / p[1:]
            corps = fichiers.get(p) or (f.read_bytes() if f.parent == WEB and f.is_file() else None)
            self.send_response(200 if corps else 404)
            self.send_header("Content-Type", {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
                             .get(Path(p).suffix, "text/plain") + "; charset=utf-8")
            self.end_headers()
            self.wfile.write(corps or b"")

        def do_POST(self):
            resultat.extend(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()
            recu.set()

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Serveur)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profil:
        c = subprocess.Popen([CHROME, "--headless", "--disable-gpu", "--no-first-run", f"--user-data-dir={profil}",
                              f"http://127.0.0.1:{s.server_port}/banc.html"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            assert recu.wait(60), "Chrome n'a rien renvoyé en 60 s"
        finally:
            c.terminate()
            try:
                c.wait(10)
            except subprocess.TimeoutExpired:
                c.kill()
            s.shutdown()
    assert not [p for p in resultat if "erreur" in p], resultat[-1]
    assert len(resultat) == len(LARGEURS) * 2 * len(VUES)
    return resultat


# Un repère propre à chaque page : sans lui, une page d'erreur passerait les autres tests.
REPERES = {"connexion": "#/inscription", "inscription": "telephone", "accueil": "#/creer", "creer": "invites",
           "tontine": "reference", "flux": None, "admin": "ref1"}


def ou(p):
    return f"{p['vue']} / {p['langue']} / {p['largeur']} px"


def test_la_bonne_page_est_affichee(pages):
    for p in pages:
        assert REPERES[p["vue"]] is None or REPERES[p["vue"]] in p["reperes"], (ou(p), p["texte"])
        assert p["rangees"] == {"flux": len(CHAMPS_PUBLICS), "tontine": 6}.get(p["vue"], 0), ou(p)


def test_U1_rien_ne_deborde(pages):
    assert [(ou(p), p["defile"]) for p in pages if p["defile"] > p["largeur"]] == []
    assert [(ou(p), c) for p in pages for c in p["cibles"] if c[3] > p["largeur"] + 0.5] == []


def test_U2_cibles_assez_grandes_pour_le_doigt(pages):
    assert [(ou(p), c) for p in pages for c in p["cibles"] if min(c[1], c[2]) < DOIGT] == []


def test_U3_champs_lisibles_sans_zoom(pages):
    assert [ou(p) for p in pages if any(t < 16 for t in p["polices"])] == []


def test_U5_toujours_clair(pages):
    assert {p["fond"] for p in pages} == {"rgb(251, 248, 243)"}
    assert "prefers-color-scheme" not in (WEB / "style.css").read_text("utf-8")


def test_U7_aucun_texte_technique(pages):
    mauvais = re.compile(r"\[object|undefined|\bnull\b|\bNaN\b|[{}]|\b[a-z]+_[a-z_]+\b")
    assert [(ou(p), mauvais.search(p["texte"]).group()) for p in pages if mauvais.search(p["texte"])] == []


def test_U4_page_legere():
    assert sum(f.stat().st_size for f in WEB.iterdir() if f.is_file()) <= POIDS_MAX


def test_U6_contrastes():
    """WCAG AA : au moins 4,5 entre chaque texte et chacun de ses fonds."""
    v = dict(re.findall(r"--(\w+):(#[0-9a-f]{3,6})", (WEB / "style.css").read_text("utf-8")))

    def lum(c):
        c = c[1:] if len(c) == 7 else "".join(x * 2 for x in c[1:])
        r = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        return sum(k * (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for k, x in zip((0.2126, 0.7152, 0.0722), r))

    def contraste(a, b):
        x, y = sorted((lum(a), lum(b)), reverse=True)
        return (x + 0.05) / (y + 0.05)

    for texte in ("texte", "doux", "accent", "alerte"):
        for fond in ("fond", "champ", "accent2"):
            assert contraste(v[texte], v[fond]) >= 4.5, (texte, fond, contraste(v[texte], v[fond]))
    assert contraste("#fff", v["accent"]) >= 4.5
