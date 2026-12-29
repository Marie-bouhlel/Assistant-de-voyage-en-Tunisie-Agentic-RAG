"""Configuration centralisée du projet (RAG classique et Agentic RAG)."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Chemins du projet
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
CHROMA_DIR = BASE_DIR / "chroma_db"
SQL_DIR = BASE_DIR / "database"
SQL_DB_PATH = SQL_DIR / "tourisme.db"
LOG_DIR = BASE_DIR / "logs"

# Paramètres de découpage (chunking)
CHUNK_SIZE = 500       # 800 tronquait 88 % des chunks (modèle limité à 128 tokens), voir scripts/eval_retrieval.py
CHUNK_OVERLAP = 100    # Chevauchement entre deux chunks consécutifs en caractères

# Paramètres d'embedding et d'indexation ChromaDB
EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
COLLECTION_NAME = "tunisie_tourisme"
DISTANCE_METRIC = "cosine"

# Paramètres de récupération (retrieval)
DEFAULT_TOP_K = 8
# Seuil minimal de similarité cosinus (entre 0 et 1) pour considérer un passage pertinent.
# Ajusté après tests réels sur questions dans le corpus vs hors corpus.
SCORE_THRESHOLD = 0.32
# Nombre de passages renvoyés à l'agent par recherche documentaire (quota de tokens limité).
AGENT_TOP_K = 6

# Paramètres du LLM (Groq). LLM_MODEL peut être surchargé dans .env.
LLM_MODEL_NAME = os.getenv("LLM_MODEL", "").strip() or "openai/gpt-oss-20b"
LLM_TEMPERATURE = 0.1
# Les modèles « gpt-oss » consomment une partie de ce budget en raisonnement :
# 1024 tokens tronquaient les réponses du RAG classique.
LLM_MAX_TOKENS = 2048
LLM_MAX_RETRY_WAIT = 90  # au-delà (quota journalier), on échoue explicitement

# Limites des agents
MAX_TOOL_ITERATIONS = 5     # tours de décision de l'agent avant réponse forcée
MAX_TOOL_CALLS = 6          # appels d'outils par question
MAX_REVISIONS = 1           # boucles de Reflection
MAX_DELEGATIONS = 4         # délégations par plan de l'orchestrateur
MEMORY_WINDOW = 8           # messages d'historique injectés dans les prompts
MAX_QUESTION_CHARS = 1000

# Réponse standard lorsque le corpus ne contient pas l'information
INSUFFICIENT_INFO_MSG = "Information insuffisante dans le corpus"
