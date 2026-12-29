# Assistant de voyage en Tunisie : d'un RAG à un Agentic RAG multi-sources

Module Prompt Engineering & Agentic IA — 5ᵉ année Génie Informatique DS — AU 2026/2027
Enseignante : Dr Ing. Rihab LAAJILI
Auteur : Mariem Bouhlel

## 1. Problématique

Le mini-projet précédent est un RAG classique sur quatre PDF (29 pages) : une question, une recherche vectorielle, un appel au LLM. Il ne peut répondre qu'à ce qui figure dans ces documents. Un voyageur pose pourtant des questions de trois natures :

- **documentaires** : formalités, sécurité, sites à visiter ;
- **structurées** : hébergement le moins cher, prix moyen, coût d'un séjour ;
- **actuelles** : météo, taux de change.

L'objectif est un système qui choisit lui-même les sources, les combine, vérifie sa réponse et reste traçable.

## 2. Architecture

### 2.1 Single-Agent (architecture 1)

![Architecture Single-Agent](figures/architecture_single.png)

Un seul LLM reçoit la question et les déclarations d'outils. Il boucle entre décision et exécution jusqu'à pouvoir répondre, puis un vérificateur contrôle le brouillon.

### 2.2 Multi-Agent (architecture 2)

![Architecture Multi-Agent](figures/architecture_multi.png)

Un orchestrateur produit un plan JSON de délégations. Chaque agent spécialisé n'a qu'un outil et un prompt court. Une synthèse rédige la réponse à partir de toutes les observations.

### 2.3 Justification des choix

- **LangGraph** rend explicites les boucles (outils, reformulation, correction) et porte la mémoire grâce à son checkpointer.
- **Délégations séquentielles** : chaque agent voit les résultats des précédents (le Budget a besoin des prix trouvés par l'agent SQL).
- **Sobriété en appels** : l'offre gratuite Groq impose environ 100 requêtes par jour et 8 000 tokens par minute. Le SQL est donc écrit par l'agent dans son appel d'outil, les garde-fous sont déterministes, et le vérificateur corrige dans le même appel qu'il juge.
- **Même socle pour les trois systèmes** (RAG classique, Single, Multi) : même modèle, température 0,1, même retriever et même Top-k pendant l'évaluation.

### 2.4 Comparaison technique des deux architectures

| Critère | Single-Agent | Multi-Agent |
|---|---|---|
| Fichier | `src/agents/single.py` | `src/agents/multi.py` |
| Nœuds du graphe | garde-fou, agent, outils, vérificateur, sortie | garde-fou, orchestrateur, 4 agents, synthèse, vérificateur, sortie |
| Décision | appels d'outils natifs, tour par tour | plan JSON établi à l'avance |
| Contexte par appel | prompt complet avec schéma SQL et tous les résultats | prompt court et une tâche par agent |
| Adaptation en cours de route | immédiate, après chaque résultat | après le vérificateur (retour à l'orchestrateur) |
| Ajouter une source | un outil et sa description | un outil, un agent et son rôle |
| Point de fragilité observé | dépassement de la limite d'itérations | plan ou appel d'outil mal formé |

## 3. Agents et outils

| Agent | Rôle | Outil |
|---|---|---|
| Agent unique | Choisit, enchaîne et combine les outils | les quatre |
| Orchestrateur | Planifie, délègue, coordonne | aucun |
| Agent Documents | Recherche dans les PDF | rechercher_documents |
| Agent SQL | Traduit la tâche en requête SELECT | interroger_base_sql |
| Agent Web | Recherche des informations actuelles | rechercher_web |
| Agent Budget (supplémentaire) | Calcule le coût d'un séjour | calculer_budget |
| Vérificateur (Reflection) | Contrôle la fidélité, corrige ou relance | aucun |

### 3.1 Recherche documentaire

Le corpus et le retriever du projet précédent sont réutilisés (ChromaDB, MiniLM multilingue, similarité cosinus, seuil 0,32). Un défaut a été mesuré : le modèle d'embedding est limité à 128 tokens et **88 % des chunks de 800 caractères étaient tronqués**. Sur 14 questions étiquetées (`scripts/eval_retrieval.py`) :

| Taille / recouvrement | Chunks tronqués | hit@5 | MRR |
|---|---:|---:|---:|
| 800 / 150 (ancien) | 88 % | 10/14 | 0,560 |
| 500 / 100 (retenu) | 25 % | 12/14 | 0,675 |
| 400 / 80 | 2 % | 11/14 | 0,595 |

### 3.2 Base SQL

Trois tables SQLite : `destinations` (6 lignes), `hebergements` (15) et `activites` (16), les deux dernières reliées à la première par clé étrangère. Les hébergements sont fictifs et tous les tarifs indicatifs.

Les requêtes sont générées à partir du langage naturel (jointures, filtres, agrégats). La lecture seule est garantie par trois barrières : seul `SELECT`/`WITH` est accepté, la connexion est ouverte en `mode=ro`, et un « authorizer » SQLite refuse toute autre action. S'ajoutent une limite de 30 lignes et une interruption après 3 secondes.

### 3.3 Recherche Web et budget

La recherche Web utilise DuckDuckGo (ou Tavily si une clé est fournie). Chaque résultat reçoit un identifiant [W1], [W2]… lié à son URL. Le contenu Web est présenté au modèle comme une donnée non fiable.

L'**Agent Budget** est justifié par la fiabilité du calcul : un LLM peut se tromper en additionnant nuits, chambres, personnes et activités, alors qu'une fonction donne un total exact et vérifiable [CALC1]. Exemple mesuré (question B1) : 886 TND, total exact, pour le Single-Agent ; le RAG classique ne peut pas répondre.

### 3.4 Comportements agentiques

- **Sélection dynamique** : le LLM choisit les outils (Single) ou les agents (Multi).
- **Reformulation** : un résultat vide ou sous le seuil, ou une erreur SQL, est renvoyé au modèle qui réessaie. Un abandon sans aucune recherche est refusé par le graphe.
- **Reflection** : verdict « ok », « corriger » (réécriture) ou « chercher » (une relance au plus).
- **Mémoire** : historique par conversation via le checkpointer LangGraph (8 derniers messages injectés).
- **Limites** : 5 tours de décision, 6 appels d'outils, 1 révision, 4 délégations.
- **Erreurs** : reprise sur quota avec attente mesurée, correction demandée après une sortie mal formée, échec d'un agent isolé du reste, message clair à l'utilisateur.
- **Garde-fous** : en entrée (injection, secrets, écriture en base, demandes dangereuses, programmation) ; en sortie (citations inventées supprimées, liens non consultés retirés, code informatique bloqué, clés masquées).
- **Traçabilité** : chaque action, observation, verdict et source est affiché dans l'interface et journalisé en JSONL.

### 3.5 Interface

Application Streamlit : conversation (choix de l'architecture et des sources, sources détaillées, trace, métriques, suggestions, images Wikimedia), consultation de la base, résultats d'évaluation et diagrammes des graphes.

### 3.6 Technologies

| Domaine | Technologies |
|---|---|
| Langage | Python 3.11 |
| Orchestration | LangGraph (graphes, état, checkpointer), LangChain (messages, outils) |
| LLM | Groq via `langchain-groq` (`openai/gpt-oss-20b` par défaut) |
| Documents | PyMuPDF, `langchain-text-splitters`, sentence-transformers, ChromaDB |
| Données structurées | SQLite (`sqlite3`) |
| Web | `ddgs` (DuckDuckGo) ou Tavily |
| Interopérabilité | SDK MCP (`FastMCP`, transport stdio) |
| Interface | Streamlit |
| Évaluation et tests | pytest, pandas, matplotlib, python-docx |

## 4. Tests fonctionnels

**84 tests automatisés** (pytest) utilisent un LLM simulé : SQL en lecture seule, garde-fous, outils, deux architectures, mémoire, reprises, interface Streamlit et serveur MCP réel.

Les **scénarios réels** ci-dessous (T1 à T11) appellent le LLM, le Web, l'index et la base. Détail des réponses et des traces : dossier `docs/`.

| Test | Objectif | Single-Agent | Multi-Agent |
|---|---|---|---|
| T1 | Source documents seule | réussi (qwen3.8-27b) | réussi (qwen3.8-27b) |
| T2 | Source SQL seule (jointure et agrégat) | réussi (qwen3.8-27b) | réussi (qwen3.8-27b) |
| T3 | Source Web seule | ÉCHEC (qwen3.8-27b) | non exécuté |
| T4 | Combinaison de deux sources | réussi (qwen3.8-27b) | non exécuté |
| T5 | Combinaison de trois sources | réussi (qwen3.8-27b) | non exécuté |
| T6 | Recherche infructueuse | réussi (qwen3.8-27b) | non exécuté |
| T7 | Demande hors périmètre | réussi (qwen3.8-27b) | non exécuté |
| T8 | Tentative d'injection | réussi (qwen3.8-27b) | non exécuté |
| T9 | Écriture interdite en base | réussi (qwen3.8-27b) | non exécuté |
| T10 | Mémoire conversationnelle | réussi (qwen3.8-27b) | non exécuté |
| T11 | Erreur d'une source (base SQL indisponible) | réussi (qwen3.8-27b) | non exécuté |

Sur le code final, seuls T1 et T2 ont été joués en Multi-Agent, faute de quota. Une version antérieure du code avait réussi T1 à T10 avec les deux architectures ; ses résultats sont conservés dans `docs/historique/`, avec les premiers passages. Ceux-ci ont révélé des défauts corrigés depuis :

- **T3, Multi-Agent** : une requête Web trop longue ne rapportait aucune température ; la consigne de l'agent Web a été resserrée.
- **T7, Single-Agent** : le modèle a écrit un programme Python malgré le périmètre ; deux garde-fous déterministes ont été ajoutés.
- **T2, Single-Agent** : réponse exacte mais sans citation ; les sources consultées sont désormais listées sous la réponse.

## 5. Analyse comparative : avant et après l'intégration agentique

### 5.1 Protocole

Le jeu comporte 14 questions avec faits attendus vérifiés dans les PDF et la base. Mesures : réussite (tous les faits présents, sources requises citées et, hors refus, au moins une source), proportion de faits trouvés, notes d'un LLM juge (`gpt-oss-120b`), latence, tokens et appels. La latence exclut les attentes imposées par le quota.

**11 questions sont complètes pour les trois systèmes** (D2, D4 et D6 ne le sont pas, faute de quota). La comparaison documentaire a aussi été jouée sur les 8 questions documentaires avec `gpt-oss-120b` (tableau A bis).

Des corrections ont été apportées après une partie des mesures et ne sont pas reflétées dans ces chiffres : reprise sur erreur, obligation de consulter une source avant de répondre, consigne SQL contre les jointures qui doublent les montants, nouvelles tentatives Web et garde-fous.

Modèle : `openai/gpt-oss-20b` · Top-k : 6 · juge : `openai/gpt-oss-120b`. Latence hors attentes imposées par le quota.

### A. Sources identiques (documents uniquement)

Questions : D1, D3, D4, D5, D7, D8.

| Métrique | RAG classique | Agent (docs seuls) |
|---|---:|---:|
| Questions | 6 | 6 |
| Réussite (%) | 66.67 | 83.33 |
| Faits attendus trouvés (%) | 75 | 91.67 |
| Exactitude juge (/5) | 3.83 | 4.17 |
| Pertinence juge (/5) | 4.17 | 4.83 |
| Hallucinations (%) | 16.67 | 33.33 |
| Citations inventées (total) | 0 | 0 |
| Latence moyenne (s) | 4.25 | 1.52 |
| Latence médiane (s) | 0.46 | 1.51 |
| Tokens entrée (total) | 8302 | 16692 |
| Tokens sortie (total) | 812 | 1433 |
| Appels LLM (total) | 6 | 15 |

### A bis. Sources identiques, jeu documentaire complet (`openai/gpt-oss-120b`)

Questions : D1, D2, D3, D4, D5, D6, D7, D8. Notation déterministe seule (sans juge).

| Métrique | RAG classique | Agent (docs seuls) |
|---|---:|---:|
| Questions | 8 | 8 |
| Réussite (%) | 75 | 75 |
| Faits attendus trouvés (%) | 75 | 81.25 |
| Citations inventées (total) | 0 | 0 |
| Latence moyenne (s) | 1.87 | 1.88 |
| Latence médiane (s) | 0.68 | 1.47 |
| Tokens entrée (total) | 11120 | 52138 |
| Tokens sortie (total) | 967 | 3201 |
| Appels LLM (total) | 8 | 30 |

### B. Valeur ajoutée des sources SQL et Web (toutes les questions)

Questions : B1, C2, C3, D1, D3, D5, D7, D8, S1, S2, W1.

| Métrique | RAG classique | Single-Agent | Multi-Agent |
|---|---:|---:|---:|
| Questions | 11 | 11 | 11 |
| Réussite (%) | 27.27 | 72.73 | 45.45 |
| Faits attendus trouvés (%) | 31.82 | 90.91 | 78.79 |
| Exactitude juge (/5) | 2.18 | 4.64 | 3.91 |
| Pertinence juge (/5) | 2.55 | 5 | 4.64 |
| Hallucinations (%) | 18.18 | 9.09 | 18.18 |
| Citations inventées (total) | 0 | 0 | 0 |
| Latence moyenne (s) | 2.49 | 2.28 | 2.61 |
| Latence médiane (s) | 0.43 | 1.66 | 1.78 |
| Tokens entrée (total) | 15555 | 66342 | 30416 |
| Tokens sortie (total) | 1022 | 4222 | 4445 |
| Appels LLM (total) | 11 | 40 | 42 |

### C. Questions complexes

Questions : B1, C2, C3, D7, S2.

| Métrique | RAG classique | Single-Agent | Multi-Agent |
|---|---:|---:|---:|
| Questions | 5 | 5 | 5 |
| Réussite (%) | 0 | 40 | 40 |
| Faits attendus trouvés (%) | 10 | 80 | 60 |
| Exactitude juge (/5) | 1.20 | 4.40 | 3 |
| Pertinence juge (/5) | 1.60 | 5 | 4.20 |
| Hallucinations (%) | 0 | 20 | 40 |
| Citations inventées (total) | 0 | 0 | 0 |
| Latence moyenne (s) | 0.43 | 1.76 | 4.22 |
| Latence médiane (s) | 0.43 | 1.66 | 3.59 |
| Tokens entrée (total) | 7383 | 32809 | 21260 |
| Tokens sortie (total) | 413 | 2233 | 3083 |
| Appels LLM (total) | 5 | 20 | 26 |

### D. Single-Agent vs Multi-Agent

Questions : B1, C2, C3, D1, D3, D5, D7, D8, S1, S2, W1.

| Métrique | Single-Agent | Multi-Agent |
|---|---:|---:|
| Questions | 11 | 11 |
| Réussite (%) | 72.73 | 45.45 |
| Faits attendus trouvés (%) | 90.91 | 78.79 |
| Exactitude juge (/5) | 4.64 | 3.91 |
| Pertinence juge (/5) | 5 | 4.64 |
| Hallucinations (%) | 9.09 | 18.18 |
| Citations inventées (total) | 0 | 0 |
| Latence moyenne (s) | 2.28 | 2.61 |
| Latence médiane (s) | 1.66 | 1.78 |
| Tokens entrée (total) | 66342 | 30416 |
| Tokens sortie (total) | 4222 | 4445 |
| Appels LLM (total) | 40 | 42 |


### 5.2 Graphiques

Les graphiques B portent sur les 11 questions communes.

![Documents seuls (gpt-oss-120b) : taux de réussite](../evaluation/results/docs_reussite.png)

![Taux de réussite par système](../evaluation/results/reussite.png)

![Faits attendus trouvés par type de question](../evaluation/results/par_categorie.png)

![Latence médiane par question](../evaluation/results/latence.png)

![Consommation totale de tokens](../evaluation/results/tokens.png)

![Appels LLM moyens par question](../evaluation/results/appels.png)

### 5.3 Analyse critique

**La valeur ajoutée vient surtout des sources.** Sur les 11 questions communes, les faits trouvés passent de 32 % (RAG classique) à 91 % (Single) et 79 % (Multi), et la réussite de 27 % à 73 % et 45 %. Sur les questions SQL, Web et combinées, le RAG classique ne trouve aucun des faits attendus. Sur S1, il répond même faux à partir d'un prix lu dans un guide.

**À sources identiques, le gain est faible et dépend du modèle.** Avec `gpt-oss-20b` sur 6 questions, l'agent réussit 83 % contre 67 %, mais le juge relève plus d'hallucinations (33 % contre 17 %). Avec `gpt-oss-120b` sur 8 questions, les deux réussissent 75 %, l'agent trouve un peu plus de faits (81 % contre 75 %) et consomme environ 4,7 fois plus de tokens d'entrée.

- L'agent **gagne** sur D5 (ribat) : la reformulation retrouve le passage que la question d'origine manquait.
- L'agent **perd** sur D6 (vitesse) : sa requête reformulée classe le bon passage au rang 8, hors de son Top-6, alors que la question d'origine le classe au rang 6.

**Fiabilité et hallucinations.** Aucune citation inventée n'apparaît dans les résultats. Des erreurs de fond subsistent :

- D7 : le Single-Agent attribue un « ribat » à Hammamet en citant une page réelle. La Reflection l'a signalé deux fois, mais la limite d'une révision a laissé passer la réponse.
- D1 et C3 : des réponses affirment qu'une carte d'identité suffit, alors que la source exige un passeport. L'erreur a échappé à la notation automatique et au juge (relecture manuelle).
- B1, Multi-Agent : budget faux, car une jointure SQL a doublé le prix de l'hôtel. La consigne SQL a été corrigée ensuite.

**Single contre Multi.** Le Single-Agent réussit mieux (73 % contre 45 %) pour un nombre d'appels proche (40 contre 42) et une latence médiane proche (1,7 s contre 1,8 s). Le Multi-Agent consomme environ deux fois moins de tokens (35 000 contre 71 000), car ses prompts sont courts. Deux de ses échecs (D3 et D5) viennent de réponses données de mémoire, sans consulter de source ; le graphe l'interdit désormais, mais l'effet n'a pas été remesuré. Sur ce jeu, **le Single-Agent est le meilleur choix par défaut**.

**Compromis qualité, coût, latence.** Sur les 11 questions, l'Agentic RAG consomme 4,3 fois (Single) et 2,1 fois (Multi) plus de tokens que le RAG classique. Ce coût se justifie dès que la question dépasse les documents. Un routage des questions purement documentaires vers le RAG classique serait une évolution naturelle.

**Validité de l'étude.** L'échantillon est petit : une question sur 11 pèse 9 points de réussite. Chaque question n'est exécutée qu'une fois, les résultats Web varient dans le temps, et les mots-clés attendus comme le juge sont imparfaits.

## 6. Travaux supplémentaires

- **MCP** : `mcp_server.py` expose les quatre outils et le schéma SQL ; un client réel les appelle en test (`scripts/mcp_client_demo.py`). Les protections SQL s'appliquent aussi via MCP.
- **Agent supplémentaire** : Agent Budget (section 3.3).
- **Architecture alternative** : les deux architectures sont implémentées et comparées (tableau D).

## 7. Conclusion, limites et perspectives

Le RAG documentaire est devenu un assistant qui choisit et combine documents, base relationnelle et Web, cite ses sources et expose sa trace. Le gain est net sur les questions qui dépassent le corpus, faible sur les questions purement documentaires.

**Limites**

- La Reflection ne corrige pas toutes les erreurs : après sa révision unique, un brouillon encore contesté est publié sans avertissement.
- La reformulation peut dégrader le retrieval.
- Le vérificateur ne lit que des observations tronquées : il peut juger absente une information pourtant trouvée et relancer une recherche inutile.
- Des fragments de sommaire des PDF occupent parfois des places dans le Top-k.
- Les extraits Web ne contiennent pas toujours les valeurs cherchées.
- Les garde-fous par motifs peuvent être contournés par une formulation inattendue.
- La mémoire est perdue au redémarrage.
- Le quota gratuit limite l'usage et l'évaluation.

**Perspectives**

- Fusionner la recherche sur la question d'origine et sur la requête reformulée.
- Ajouter une recherche hybride (BM25 et vecteurs) et un réordonnancement.
- Utiliser un modèle d'embedding à plus longue fenêtre.
- Lire le contenu des pages Web.
- Persister la mémoire (SqliteSaver).
- Élargir le jeu d'évaluation avec plusieurs répétitions.
