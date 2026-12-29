# Assistant de voyage en Tunisie — Agentic RAG

Un assistant qui répond aux questions de voyage sur Hammamet, Nabeul, Sousse et le Cap Bon. Il choisit
lui-même où chercher : **documents PDF**, **base de données** ou **Web**, et cite ses sources.

> Les hébergements de la base de données sont **fictifs** et les tarifs **indicatifs**.

## Architecture

```mermaid
flowchart TD
  U[Question] --> UI[Interface Streamlit]
  UI --> G[Garde-fous]
  G --> A[Agent LangGraph]
  A --> D[(Documents PDF<br/>ChromaDB)]
  A --> S[(Base SQLite)]
  A --> W((Web))
  A --> B[Calcul de budget]
  D --> V[Vérification]
  S --> V
  W --> V
  B --> V
  V --> R[Réponse avec sources]
```

## Fonctionnalités principales

- Choix automatique et combinaison des sources.
- Recherche dans les PDF, requêtes SQL en lecture seule et recherche Web.
- Calcul du budget d'un séjour.
- Vérification des réponses et mémoire de la conversation.
- Garde-fous contre les demandes dangereuses ou hors sujet.
- Trois modes au choix : Single-Agent, Multi-Agent ou RAG classique.
- Serveur MCP exposant les outils.

## Technologies

Python 3.11, LangChain, LangGraph, Groq, ChromaDB, sentence-transformers, SQLite, DuckDuckGo, Streamlit, MCP.

## Aperçu

### Accueil
![Accueil](screenshots/01-home.png)

### Plusieurs sources dans une réponse
![Réponse combinant PDF et base de données](screenshots/05-multi-source-retrieval.png)

### Base de données
![Base de données](screenshots/09-database.png)

## Installation (Windows)

Prérequis : Python 3.11, Git, une connexion Internet et une [clé API Groq](https://console.groq.com/keys).

```powershell
git clone https://github.com/Marie-bouhlel/TP_RAG.git
cd TP_RAG
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Ouvrez `.env` et renseignez votre clé :

```ini
GROQ_API_KEY=votre_cle_groq
```

Préparez les données, puis lancez l'application :

```powershell
python database/build_db.py
python -m src.indexer
python -m streamlit run app.py
```

L'application s'ouvre sur <http://localhost:8501>.

## Tests

```powershell
python -m pytest
```

Les résultats détaillés et la comparaison des trois modes sont dans le
[tableau comparatif](evaluation/results/benchmark.md).
