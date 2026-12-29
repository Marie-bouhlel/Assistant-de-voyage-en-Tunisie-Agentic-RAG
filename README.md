# Assistant de voyage en Tunisie — Agentic RAG multi-sources

Un assistant qui répond aux questions de voyage sur Hammamet, Nabeul, Sousse et le Cap Bon en choisissant
lui-même ses sources : **documents PDF**, **base SQL** et **Web**. Il est construit avec LangChain et
LangGraph, à partir d'un premier pipeline RAG documentaire, et propose deux architectures comparables :
Single-Agent et Multi-Agent.

> **Données de démonstration.** Les hébergements de la base SQL sont **fictifs** et tous les tarifs sont
> **indicatifs**. Ils ne doivent pas servir à préparer un vrai voyage.

## Table des matières

- [Problématique et objectifs](#problématique-et-objectifs)
- [Fonctionnalités](#fonctionnalités)
- [Architecture](#architecture)
- [Agents et responsabilités](#agents-et-responsabilités)
- [Les trois sources de données](#les-trois-sources-de-données)
- [RAG classique et Agentic RAG](#rag-classique-et-agentic-rag)
- [Technologies](#technologies)
- [Structure du projet](#structure-du-projet)
- [Installation](#installation)
- [Configuration](#configuration)
- [Préparation des données](#préparation-des-données)
- [Lancement](#lancement)
- [Tests](#tests)
- [Résultats comparatifs](#résultats-comparatifs)
- [Bonus réalisés](#bonus-réalisés)
- [Captures d'écran](#captures-décran)
- [Limites et perspectives](#limites-et-perspectives)

## Problématique et objectifs

Le pipeline de départ est un RAG classique sur quatre PDF : une question, une recherche vectorielle, un appel
au LLM. Il ne peut répondre qu'à ce qui figure dans ces documents. Or un voyageur pose aussi des questions
**structurées** (hébergement le moins cher, coût d'un séjour) et **actuelles** (météo).

Objectifs : choisir les sources selon la question, les combiner, vérifier la réponse, citer ses sources et
garder une trace de chaque étape.

## Fonctionnalités

- Sélection automatique des outils ou des agents, et combinaison de plusieurs sources.
- Requêtes SQL générées depuis le langage naturel (jointures, filtres, agrégats), en lecture seule.
- Recherche Web avec URL citées (DuckDuckGo sans clé, ou Tavily).
- Reformulation des recherches infructueuses et vérification des réponses (Reflection).
- Mémoire conversationnelle, limites d'itérations, gestion des erreurs et des quotas.
- Garde-fous : injection de consignes, secrets, écriture en base, hors périmètre, citations inventées, liens
  non consultés, code informatique.
- Sources détaillées : document et page, requête SQL et lignes obtenues, ou URL.
- Trace des actions, observations et verdicts, affichée et journalisée dans `logs/`.
- Interface Streamlit : conversation, consultation de la base, résultats d'évaluation, diagrammes, mode
  diagnostic, questions de suivi et images Wikimedia Commons avec attribution.
- Serveur MCP exposant les quatre outils.

## Architecture

### Vue d'ensemble

```mermaid
flowchart LR
  U[Utilisateur] --> UI[Interface Streamlit] --> AS[Assistant]
  AS --> C[RAG classique]
  AS --> S[Single-Agent]
  AS --> M[Multi-Agent]
  C --> DOC[(Index ChromaDB<br/>4 PDF)]
  S --> TOOLS[Outils]
  M --> TOOLS
  MCP[Client MCP] --> SRV[Serveur MCP] --> TOOLS
  TOOLS --> DOC
  TOOLS --> DB[(SQLite)]
  TOOLS --> WEB((Web))
  TOOLS --> CALC[Calcul de budget]
```

### Single-Agent

Un seul agent reçoit les quatre outils et boucle entre décision et exécution.

```mermaid
flowchart TD
  Q[Question] --> G[Garde-fou d'entrée]
  G -->|refusée| F[Garde-fou de sortie]
  G --> A[Agent]
  A <--> T[Outils : Documents, SQL, Web, Budget]
  A --> R[Vérificateur]
  R -->|recherche manquante, une fois| A
  R -->|validée ou corrigée| F
```

### Multi-Agent

Un orchestrateur planifie ; des agents spécialisés, chacun avec un seul outil, exécutent le plan les uns
après les autres, de sorte que chacun voit les résultats des précédents.

```mermaid
flowchart TD
  Q[Question] --> G[Garde-fou d'entrée]
  G -->|refusée| F[Garde-fou de sortie]
  G --> O[Orchestrateur]
  O --> D[Agent Documents]
  O --> SQ[Agent SQL]
  O --> W[Agent Web]
  O --> B[Agent Budget]
  D --> S[Synthèse]
  SQ --> S
  W --> S
  B --> S
  S --> R[Vérificateur]
  R -->|recherche manquante, une fois| O
  R -->|validée ou corrigée| F
```

### Comparaison technique

| Critère | Single-Agent | Multi-Agent |
|---|---|---|
| Fichier | [src/agents/single.py](src/agents/single.py) | [src/agents/multi.py](src/agents/multi.py) |
| Décision | appels d'outils natifs, tour par tour | plan JSON établi à l'avance |
| Contexte par appel | prompt complet et tous les résultats | prompt court, une tâche par agent |
| Adaptation | après chaque résultat | après le vérificateur |
| Ajouter une source | un outil et sa description | un outil, un agent et son rôle |
| Fragilité observée | limite d'itérations atteinte | plan ou appel d'outil mal formé |

## Agents et responsabilités

| Agent | Responsabilité | Outil |
|---|---|---|
| Agent unique | Choisir, enchaîner et combiner les outils | les quatre |
| Orchestrateur | Planifier et déléguer | aucun |
| Agent Documents | Chercher dans les PDF | `rechercher_documents` |
| Agent SQL | Traduire la tâche en requête `SELECT` | `interroger_base_sql` |
| Agent Web | Chercher des informations actuelles | `rechercher_web` |
| Agent Budget | Calculer le coût d'un séjour | `calculer_budget` |
| Vérificateur | Contrôler la fidélité, corriger ou relancer | aucun |

Limites par question : 5 tours de décision, 6 appels d'outils, 1 révision, 4 délégations.

## Les trois sources de données

### 1. Documents PDF

Quatre documents en français, 29 pages ([origine et licences](data/SOURCES.md)) :

| Document | Contenu | Pages |
|---|---|---:|
| `France_Diplomatie_Tunisie.pdf` | formalités, sécurité, transports | 16 |
| `Wikivoyage_Hammamet.pdf` | guide de Hammamet | 3 |
| `Wikivoyage_Nabeul.pdf` | guide de Nabeul et du Cap Bon | 4 |
| `Wikivoyage_Sousse.pdf` | guide de Sousse | 6 |

Index ChromaDB, embeddings `paraphrase-multilingual-MiniLM-L12-v2`, similarité cosinus, seuil 0,32. La taille
des fragments a été choisie par mesure sur 14 questions (`scripts/eval_retrieval.py`), le modèle d'embedding
étant limité à 128 tokens :

| Taille / recouvrement | Fragments tronqués | hit@5 | MRR |
|---|---:|---:|---:|
| 800 / 150 | 88 % | 10/14 | 0,560 |
| **500 / 100** (retenu) | 25 % | 12/14 | 0,675 |
| 400 / 80 | 2 % | 11/14 | 0,595 |

### 2. Base SQL

SQLite, trois tables : `destinations` (6 lignes), `hebergements` (15) et `activites` (16), reliées par clés
étrangères. La lecture seule repose sur trois barrières : seules les requêtes `SELECT`/`WITH` sont acceptées,
la connexion est ouverte en `mode=ro` et un « authorizer » SQLite refuse toute autre action. S'ajoutent une
limite de 30 lignes et une interruption après 3 secondes.

### 3. Web

DuckDuckGo par défaut, Tavily si `TAVILY_API_KEY` est renseignée. Chaque résultat reçoit un identifiant
(`[W1]`, `[W2]`…) lié à son URL. Le contenu Web est traité comme une donnée non fiable.

## RAG classique et Agentic RAG

| | RAG classique | Agentic RAG |
|---|---|---|
| Sources | PDF | PDF, SQL, Web, calcul |
| Déroulement | une recherche, puis une génération | décision, outils, observation, vérification |
| Recherche ratée | pas de nouvel essai | reformulation |
| Contrôle | citations et garde-fous | citations, garde-fous et Reflection |
| Coût | 1 appel LLM par question | plusieurs appels |

## Technologies

| Domaine | Technologies |
|---|---|
| Langage | Python 3.11 |
| Orchestration | LangGraph, LangChain |
| LLM | Groq via `langchain-groq` (`openai/gpt-oss-20b` par défaut) |
| Documents | PyMuPDF, `langchain-text-splitters`, sentence-transformers, ChromaDB |
| Données structurées | SQLite |
| Web | `ddgs` (DuckDuckGo) ou Tavily |
| Interopérabilité | MCP (`FastMCP`, transport stdio) |
| Interface | Streamlit |
| Tests et évaluation | pytest, pandas, matplotlib, python-docx |

## Structure du projet

```text
.
├── app.py                    Interface Streamlit
├── mcp_server.py             Serveur MCP
├── requirements.txt
├── pytest.ini
├── .env.example
├── .streamlit/config.toml    Thème de l'interface
├── data/                     4 PDF et SOURCES.md
├── database/                 schema.sql, seed.sql, build_db.py, tourisme.db
├── src/
│   ├── loader.py, parser.py, chunker.py, embedder.py, indexer.py
│   ├── retriever.py, prompt_builder.py, generator.py      RAG classique
│   ├── agents/               single.py, multi.py, common.py, prompts.py
│   ├── tools.py, sql_db.py, web_search.py, budget.py      Outils
│   ├── guardrails.py, tracing.py, llm.py, assistant.py
│   ├── config.py
│   └── image_search.py
├── tests/                    Tests automatisés
├── scripts/                  Démonstrations et tests en conditions réelles
├── evaluation/               Questions, benchmark, résultats et graphiques
├── docs/                     Résultats des tests fonctionnels
├── rapport/                  Rapport technique et son générateur
├── screenshots/              Captures de l'application
└── tests_results.md          Essais du pipeline d'origine
```

## Installation

Prérequis : Python 3.11, Git, une connexion Internet (téléchargement du modèle d'embedding au premier usage)
et une clé API Groq gratuite. Commandes PowerShell :

```powershell
git clone https://github.com/Marie-bouhlel/TP_RAG.git
cd TP_RAG
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Configuration

```powershell
Copy-Item .env.example .env
```

Contenu de `.env` :

```ini
# Obligatoire : https://console.groq.com/keys
GROQ_API_KEY=votre_cle_groq

# Optionnel : autre modèle Groq (défaut : openai/gpt-oss-20b)
# LLM_MODEL=openai/gpt-oss-120b

# Optionnel : Tavily au lieu de DuckDuckGo
# TAVILY_API_KEY=
```

Le fichier `.env` est ignoré par Git : ne le publiez pas.

## Préparation des données

```powershell
python database/build_db.py    # crée database/tourisme.db depuis schema.sql et seed.sql
python -m src.indexer          # crée l'index ChromaDB depuis les PDF
```

## Lancement

```powershell
python -m streamlit run app.py
```

L'architecture (Single-Agent, Multi-Agent ou RAG classique) et les sources autorisées se choisissent dans la
barre latérale.

Serveur MCP :

```powershell
python scripts/mcp_client_demo.py   # démarre le serveur et appelle ses outils
```

Déclaration dans un client MCP, avec des chemins absolus :

```json
{"mcpServers": {"voyage-tunisie": {"command": "C:/chemin/.venv/Scripts/python.exe",
                                   "args": ["C:/chemin/mcp_server.py"]}}}
```

## Tests

```powershell
python -m pytest                                  # 84 tests, LLM simulé, aucun quota consommé
python scripts/run_functional_tests.py single     # scénarios réels (single, multi ou all)
python scripts/eval_retrieval.py                  # qualité du retrieval
python evaluation/run_benchmark.py --judge        # RAG classique contre Agentic RAG (reprenable)
python evaluation/report.py                       # tableaux et graphiques
python rapport/build_report.py                    # rapport Markdown et Word
```

L'offre gratuite de Groq limite fortement le nombre de requêtes. Les scripts enregistrent leur progression :
relancez-les après une interruption.

### Scénarios réels (modèle `qwen/qwen3.8-27b`)

| Test | Objectif | Single-Agent | Multi-Agent |
|---|---|---|---|
| T1 | Documents seuls | réussi | réussi |
| T2 | SQL seul | réussi | réussi |
| T3 | Web seul | **échec** : aucun résultat Web | non exécuté |
| T4 | Deux sources | réussi | non exécuté |
| T5 | Trois sources | réussi | non exécuté |
| T6 | Recherche infructueuse | réussi | non exécuté |
| T7 | Hors périmètre | réussi | non exécuté |
| T8 | Injection de consignes | réussi | non exécuté |
| T9 | Écriture en base | réussi | non exécuté |
| T10 | Mémoire | réussi | non exécuté |
| T11 | Base SQL indisponible | réussi | non exécuté |

Sur le code final, le Multi-Agent n'a été rejoué que sur T1 et T2, faute de quota. Une version antérieure avait
réussi T1 à T10 avec les deux architectures (`docs/historique/`). Détail des réponses : [docs/](docs/).

## Résultats comparatifs

Modèle `openai/gpt-oss-20b`, Top-k 6, juge `openai/gpt-oss-120b`. **11 questions** complètes pour les trois
systèmes, chacune exécutée une fois. La latence exclut les attentes imposées par le quota. Tableaux complets :
[evaluation/results/benchmark.md](evaluation/results/benchmark.md).

| Métrique | RAG classique | Single-Agent | Multi-Agent |
|---|---:|---:|---:|
| Réussite | 27 % | **73 %** | 45 % |
| Faits attendus trouvés | 32 % | **91 %** | 79 % |
| Exactitude selon le juge (/5) | 2,18 | **4,64** | 3,91 |
| Pertinence selon le juge (/5) | 2,55 | **5,00** | 4,64 |
| Réponses avec hallucination | 18 % | **9 %** | 18 % |
| Latence médiane | **0,4 s** | 1,7 s | 1,8 s |
| Tokens (entrée + sortie) | **16 577** | 70 564 | 34 861 |
| Appels LLM | **11** | 40 | 42 |

![Taux de réussite](evaluation/results/reussite.png)
![Résultats par catégorie de question](evaluation/results/par_categorie.png)
![Latence médiane](evaluation/results/latence.png)
![Consommation de tokens](evaluation/results/tokens.png)

### À sources identiques (documents seuls)

| Modèle et questions | Métrique | RAG classique | Agent |
|---|---|---:|---:|
| `gpt-oss-20b`, 6 questions | Réussite | 67 % | 83 % |
| | Hallucinations | 17 % | 33 % |
| `gpt-oss-120b`, 8 questions | Réussite | 75 % | 75 % |
| | Faits trouvés | 75 % | 81 % |
| | Tokens d'entrée | 11 120 | 52 138 |

### Lecture des résultats

- Le gain vient surtout des **sources ajoutées** : sur les questions SQL, Web et combinées, le RAG classique ne
  trouve aucun fait attendu.
- Sur les seuls documents, le gain est faible et coûte beaucoup plus de tokens.
- Le **Single-Agent** est le meilleur choix par défaut sur ce jeu. Le Multi-Agent consomme environ deux fois
  moins de tokens, mais réussit moins bien.
- Erreurs constatées : attribution d'un « ribat » à Hammamet (D7), carte d'identité annoncée comme suffisante
  alors que la source exige un passeport (D1, C3), budget faux en Multi-Agent (B1, jointure SQL qui doublait un
  prix).
- **Prudence** : l'échantillon est petit (une question pèse 9 points) et des corrections apportées ensuite
  (obligation de consulter une source, consigne SQL, reprises, garde-fous) n'ont pas été remesurées.

## Bonus réalisés

| Bonus | Réalisation | Vérification |
|---|---|---|
| Intégration MCP | [mcp_server.py](mcp_server.py) expose les quatre outils et le schéma SQL | [tests/test_mcp.py](tests/test_mcp.py), [scripts/mcp_client_demo.py](scripts/mcp_client_demo.py) |
| Agent supplémentaire | Agent Budget : un calcul exact plutôt qu'une addition faite par le LLM | tests automatisés |
| Single-Agent et Multi-Agent, avec comparaison | les deux sont sélectionnables dans l'interface | résultats ci-dessus |

## Captures d'écran

Toutes proviennent de l'application en fonctionnement.

### Accueil
![Accueil](screenshots/01-home.png)
Questions d'exemple, choix de l'architecture et des sources autorisées.

### Recherche documentaire
![Recherche documentaire](screenshots/02-document-retrieval.png)
Réponse citant le document et la page. La mention d'une carte d'identité est une erreur du modèle : la source
exige un passeport.

### Recherche SQL
![Recherche SQL](screenshots/03-sql-retrieval.png)
Prix moyen par destination, avec la requête exécutée et ses lignes.

### Recherche Web
![Recherche Web](screenshots/04-web-search.png)
Météo à Hammamet avec l'URL consultée.

### Combinaison de plusieurs sources
![Plusieurs sources](screenshots/05-multi-source-retrieval.png)
Un guide PDF et le catalogue SQL dans la même réponse.

### Trace d'exécution
![Trace de l'agent](screenshots/06-agent-execution.png)
Outils choisis, observations et verdicts du vérificateur. On y voit aussi une limite : le vérificateur relance
des recherches et la limite d'itérations est atteinte.

### RAG classique contre Agentic RAG
![Tableaux comparatifs](screenshots/07-comparison.png)
![Graphiques comparatifs](screenshots/07b-comparison-charts.png)
Page « Évaluation » de l'application.

### Base de données
![Base de données](screenshots/09-database.png)
Schéma et contenu du catalogue de démonstration.

### Architectures
![Architectures](screenshots/10-architecture.png)
Graphes LangGraph générés depuis le code exécuté.

## Limites et perspectives

**Limites**

- La Reflection ne corrige pas toutes les erreurs et ne lit que des observations tronquées.
- Une citation existante ne prouve pas que la phrase est soutenue par la source.
- La reformulation peut dégrader la recherche documentaire ; des fragments de sommaire occupent parfois le Top-k.
- DuckDuckGo renvoie parfois des résultats vides ou sans la valeur cherchée.
- Les garde-fous par motifs peuvent être contournés.
- La mémoire est perdue au redémarrage.
- Le quota gratuit limite l'usage et a empêché de terminer l'évaluation (3 questions sur 14).

**Perspectives** : combiner la question d'origine et sa reformulation, ajouter une recherche hybride et un
réordonnancement, utiliser un modèle d'embedding à fenêtre plus longue, lire les pages Web, persister la
mémoire, élargir et répéter l'évaluation.

Le rapport technique complet est dans [rapport/](rapport/).
