"""SQL Retrieval : exécution de requêtes générées par le LLM, en lecture seule."""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

from src.config import SQL_DB_PATH

MAX_ROWS = 30
TIMEOUT_SECONDS = 3.0

_ALLOWED_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
                    getattr(sqlite3, "SQLITE_RECURSIVE", 33)}

SCHEMA_DESCRIPTION = """Tables SQLite (catalogue de démonstration, prix en dinars tunisiens) :
destinations(id PK, nom, gouvernorat, zone ['Cap Bon'|'Sahel'], description)
hebergements(id PK, destination_id FK->destinations.id, nom, type ['hotel'|'maison_hotes'|'auberge'], etoiles (NULL hors hôtels), prix_nuit_tnd (par chambre double), note_sur_10, piscine 0/1, bord_de_mer 0/1)
activites(id PK, destination_id FK->destinations.id, nom, categorie ['culture'|'nautique'|'nature'|'artisanat'|'detente'], prix_tnd (par personne), duree_heures, saison ['toute_annee'|'ete'|'printemps'])
Valeurs de destinations.nom : 'Hammamet', 'Nabeul', 'Sousse', 'Port El Kantaoui', 'Kélibia', 'El Haouaria'.
Pour chercher un nom d'activité ou d'hébergement, utilise LIKE sur un mot-clé, jamais l'égalité :
les noms sont longs (ex. a.nom LIKE '%kasbah%' ou a.nom LIKE '%bateau%'). Joins destinations pour filtrer par ville.
Ne fais jamais SUM ou AVG après avoir joint hebergements ET activites (lignes dupliquées) : interroge-les séparément."""


class SQLSecurityError(ValueError):
    """Requête refusée car non strictement en lecture."""


def _authorizer(action, arg1, arg2, _db, _trigger):
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() == "load_extension":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def validate_query(query: str) -> str:
    """Première barrière : une seule instruction SELECT (ou WITH ... SELECT)."""
    cleaned = re.sub(r"--[^\n]*|/\*.*?\*/", " ", query or "", flags=re.DOTALL).strip().rstrip(";").strip()
    if not cleaned:
        raise SQLSecurityError("Requête vide.")
    if not re.match(r"(?is)^(select|with)\b", cleaned):
        raise SQLSecurityError("Seules les requêtes SELECT sont autorisées (accès en lecture seule).")
    return cleaned


def run_query(query: str, db_path: str | Path = SQL_DB_PATH) -> dict:
    """Exécute une requête en lecture seule.

    Trois protections : validation du texte, connexion SQLite `mode=ro`
    et « authorizer » qui refuse toute action autre que la lecture.
    """
    cleaned = validate_query(query)
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError("Base SQL absente. Exécutez : python database/build_db.py")

    connection = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        connection.set_authorizer(_authorizer)
        deadline = time.monotonic() + TIMEOUT_SECONDS
        connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
        try:
            cursor = connection.execute(cleaned)
            rows = cursor.fetchmany(MAX_ROWS + 1)
        except sqlite3.DatabaseError as exc:
            if "not authorized" in str(exc) or "prohibited" in str(exc):
                raise SQLSecurityError("Accès refusé : lecture seule.") from exc
            raise
        columns = [column[0] for column in cursor.description or []]
    finally:
        connection.close()
    return {"query": cleaned, "columns": columns, "rows": [list(r) for r in rows[:MAX_ROWS]],
            "truncated": len(rows) > MAX_ROWS}


def table_preview(table: str, db_path: str | Path = SQL_DB_PATH) -> dict:
    """Contenu d'une table connue (affichage dans l'interface)."""
    if table not in ("destinations", "hebergements", "activites"):
        raise SQLSecurityError("Table inconnue.")
    return run_query(f"SELECT * FROM {table}", db_path)
