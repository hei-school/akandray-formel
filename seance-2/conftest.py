import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

# Les tests portent sur les limites de référence (14 jours, 12 mois, 5 à 10 membres), pas sur un réglage local.
for _v in ("PREMIERE_ECHEANCE_MIN_JOURS", "PREMIERE_ECHEANCE_MAX_MOIS", "NB_MEMBRES_MIN", "NB_MEMBRES_MAX"):
    os.environ.pop(_v, None)

from hypothesis import HealthCheck, settings  # noqa: E402

settings.register_profile("ci", max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
settings.register_profile("rapide", max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))
