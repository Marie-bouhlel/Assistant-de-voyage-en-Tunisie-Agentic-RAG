# Résultats du benchmark

Modèle : `openai/gpt-oss-20b` · Top-k : 6 · juge : `openai/gpt-oss-120b`. Latence hors attentes imposées par le quota.

## A. Sources identiques (documents uniquement)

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

## A bis. Sources identiques, jeu documentaire complet (`openai/gpt-oss-120b`)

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

## B. Valeur ajoutée des sources SQL et Web (toutes les questions)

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

## C. Questions complexes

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

## D. Single-Agent vs Multi-Agent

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
