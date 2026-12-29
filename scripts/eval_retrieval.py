"""Mesure le retriever seul (sans LLM) pour plusieurs tailles de chunks.

Pour chaque question, on vérifie que le fait attendu figure dans les Top-5 passages.
Usage : python scripts/eval_retrieval.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.chunker import split_documents
from src.embedder import get_embedding_model
from src.loader import load_documents
from src.parser import extract_text

# (question, fragments dont l'un doit apparaître dans un passage retrouvé)
CASES = [
    ("Un Français a-t-il besoin d'un visa pour la Tunisie ?", ["Le visa n’est pas nécessaire"]),
    ("Quelle validité doit avoir le passeport ?", ["validité minimale de 3 mois"]),
    ("Quels sont les numéros d'urgence police et SAMU ?", ["197"]),
    ("Numéro du SAMU en Tunisie", ["SAMU : 190"]),
    ("Quelle est la limitation de vitesse sur autoroute ?", ["110 km/h"]),
    ("Pour quel artisanat Nabeul est-elle réputée ?", ["poterie"]),
    ("Comment aller de Tunis à Nabeul ?", ["bab alioua", "Bab Alioua"]),
    ("Qu'est-ce que le ribat de Sousse ?", ["monastère fortifié"]),
    ("Que voir à la kasbah de Sousse ?", ["enceinte fortifiée"]),
    ("Quels monuments historiques à Hammamet ?", ["forteresse", "Château du xvie"]),
    ("Que sont les catacombes de Sousse ?", ["galeries"]),
    ("Peut-on utiliser un drone en Tunisie ?", ["drone"]),
    ("Combien de devises peut-on réexporter ?", ["5 000 dinars"]),
    ("Faut-il une assurance santé pour voyager ?", ["contrat d’assistance", "assurance"]),
]


def evaluate(chunk_size: int, overlap: int, pages, model, k: int = 5) -> tuple[float, float, list]:
    chunks = split_documents(pages, chunk_size=chunk_size, chunk_overlap=overlap)
    vectors = model.encode([c["text"] for c in chunks], normalize_embeddings=True)
    lengths = [len(model.tokenizer(c["text"])["input_ids"]) for c in chunks]
    truncated = sum(n > model.max_seq_length for n in lengths) / len(chunks)

    hits, reciprocal, missed = 0, 0.0, []
    for question, expected in CASES:
        scores = vectors @ model.encode([question], normalize_embeddings=True)[0]
        ranked = sorted(range(len(chunks)), key=lambda i: -scores[i])[:k]
        rank = next((r for r, i in enumerate(ranked, 1)
                     if any(e.lower() in " ".join(chunks[i]["text"].split()).lower() for e in expected)), None)
        if rank:
            hits += 1
            reciprocal += 1 / rank
        else:
            missed.append(question)
    print(f"chunk={chunk_size:4d}/{overlap:3d} | {len(chunks):3d} chunks | tronqués={truncated:4.0%} | "
          f"hit@{k}={hits}/{len(CASES)} | MRR={reciprocal / len(CASES):.3f}")
    return hits / len(CASES), reciprocal / len(CASES), missed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    documents_pages = extract_text(load_documents())
    embedding_model = get_embedding_model()
    print(f"Longueur maximale du modèle : {embedding_model.max_seq_length} tokens")
    for size, chunk_overlap in ((800, 150), (500, 100), (400, 80)):
        _, _, failures = evaluate(size, chunk_overlap, documents_pages, embedding_model)
        for failure in failures:
            print("    manqué :", failure)
