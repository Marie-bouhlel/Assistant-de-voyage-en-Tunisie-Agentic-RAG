"""Calcul exact d'un budget de séjour (outil de l'agent Planificateur)."""

from __future__ import annotations

import math


def calculate_budget(
    nuits: int,
    personnes: int,
    prix_nuit_tnd: float,
    activites_tnd_par_personne: list[float] | None = None,
    repas_tnd_par_personne_par_jour: float = 40.0,
    transport_tnd_total: float = 0.0,
) -> dict:
    """Détail d'un budget en dinars. Une chambre pour deux personnes."""
    activities = list(activites_tnd_par_personne or [])
    values = [nuits, personnes, prix_nuit_tnd, repas_tnd_par_personne_par_jour,
              transport_tnd_total, *activities]
    if any(not math.isfinite(float(v)) or float(v) < 0 for v in values):
        raise ValueError("Les montants et quantités doivent être positifs.")
    if not 1 <= int(nuits) <= 60 or not 1 <= int(personnes) <= 20:
        raise ValueError("Séjour limité à 60 nuits et 20 personnes.")

    nuits, personnes = int(nuits), int(personnes)
    chambres = math.ceil(personnes / 2)
    hebergement = nuits * chambres * float(prix_nuit_tnd)
    activites = personnes * sum(float(a) for a in activities)
    repas = nuits * personnes * float(repas_tnd_par_personne_par_jour)
    total = hebergement + activites + repas + float(transport_tnd_total)
    return {
        "nuits": nuits, "personnes": personnes, "chambres": chambres,
        "hebergement_tnd": round(hebergement, 2), "activites_tnd": round(activites, 2),
        "repas_tnd": round(repas, 2), "transport_tnd": round(float(transport_tnd_total), 2),
        "total_tnd": round(total, 2), "total_par_personne_tnd": round(total / personnes, 2),
    }
