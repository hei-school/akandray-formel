"""Chaque refus de l'API a une raison explicite dans l'interface, en malgache et en français."""
import re
from pathlib import Path

import pytest

from akandray.core import tontine as T
from akandray.core.messages import MODELES
from akandray.core.pseudonymes import CHAMPS_PUBLICS
from akandray.lambdas.api import limites

RACINE = Path(__file__).resolve().parents[2]
CODES = {c for f in (RACINE / "src").rglob("*.py")
         for c in re.findall(r'(?:Refus\(|ErreurHttp\(\d+, *|INTROUVABLE = \(\d+, *|"erreur": *)"([a-z_]+)"', f.read_text("utf-8"))}


def messages(langue: str) -> dict[str, str]:
    bloc = (RACINE / "web" / "i18n.js").read_text("utf-8").split("window.ERREURS = {", 1)[1]
    bloc = re.search(rf"^  {langue}: \{{\n(.*?)^  \}}", bloc, re.S | re.M).group(1)
    return dict(re.findall(r'^    (\w+): "(.*)",?$', bloc, re.M))


def test_les_codes_sont_bien_extraits():
    assert {"echeance_invalide", "introuvable", "erreur_interne", "identifiants_incorrects"} <= CODES


@pytest.mark.parametrize("langue", ["mg", "fr"])
def test_chaque_refus_a_une_raison(langue):
    assert CODES - messages(langue).keys() == set()


@pytest.mark.parametrize("langue", ["mg", "fr"])
def test_les_limites_affichees_sont_celles_du_code(langue):
    m = messages(langue)
    cles = {c: set(re.findall(r"\{(\w+)\}", texte)) for c, texte in m.items()}
    assert cles["echeance_invalide"] == {"min_jours", "au_plus_tot", "au_plus_tard"} and cles["admissions_closes"] == {"min_jours"}
    assert cles["duree_invalide"] == {"min_duree", "max_duree"}
    assert cles["nb_membres_invalide"] == {"min_membres", "max_membres"}
    for code, attendues in cles.items():
        assert attendues <= limites(code).keys()   # chaque valeur citée est bien envoyée par l'API
    for borne in (T.MONTANT_MIN_PLANCHER, T.MONTANT_MIN_PLAFOND):
        assert f"{borne:,} Ar".replace(",", " ") in m["montant_invalide"]


def test_en_malgache_on_dit_akandray_et_filoha():
    """« Tontine » se dit « akandray » ; le président est « filoha »."""
    source = (RACINE / "web" / "i18n.js").read_text("utf-8")
    blocs = re.findall(r"^  mg: \{\n(.*?)^  \}", source, re.S | re.M)
    textes = [t for b in blocs for t in re.findall(r'"([^"]*)"', b)]
    textes += [re.sub(r"\{\w+\}", "", t) for t in MODELES["mg"].values()]
    assert len(blocs) == 2 and "Filoha" in textes
    assert [t for t in textes if re.search("tontine|mpitahiry", t, re.I)] == []


def test_memes_textes_dans_les_deux_langues():
    """UI/UX U10 : aucune clé d'interface absente d'une langue, et chaque type d'événement du flux a un nom."""
    source = (RACINE / "web" / "i18n.js").read_text("utf-8").split("window.ERREURS")[0]
    cles = {g: set(re.findall(r'(\w+): "', re.search(rf"^  {g}: \{{\n(.*?)^  \}}", source, re.S | re.M).group(1)))
            for g in ("mg", "fr")}
    assert cles["mg"] == cles["fr"] and len(cles["fr"]) > 50
    assert {f"ev_{t}" for t in CHAMPS_PUBLICS} <= cles["fr"]
