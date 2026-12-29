"""Schémas des deux architectures (PNG) pour le rapport."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parent / "figures"
INK, BLUE, GREY = "#191919", "#257de0", "#f2f2f2"


def box(ax, x, y, text, width=2.3, fill=GREY):
    ax.add_patch(FancyBboxPatch((x - width / 2, y - 0.32), width, 0.64, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fill, ec="#999999", lw=1))
    ax.text(x, y, text, ha="center", va="center", fontsize=8.5, color=INK)


def arrow(ax, start, end, label="", dashed=False, curve=0.0):
    ax.annotate("", xy=end, xytext=start, arrowprops=dict(
        arrowstyle="->", color=BLUE if dashed else "#555555", lw=1.1, linestyle="--" if dashed else "-",
        connectionstyle=f"arc3,rad={curve}"))
    if label:
        ax.text((start[0] + end[0]) / 2 + 0.15, (start[1] + end[1]) / 2, label, fontsize=7, color="#666666")


def canvas(height):
    fig, ax = plt.subplots(figsize=(8, height), dpi=170)
    ax.set_xlim(0, 10)
    ax.axis("off")
    return fig, ax


def save(fig, name):
    OUT.mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT / name)
    plt.close(fig)


def single_agent():
    fig, ax = canvas(5.2)
    ax.set_ylim(0, 7)
    box(ax, 5, 6.5, "Question + mémoire")
    box(ax, 5, 5.4, "Garde-fou d'entrée")
    box(ax, 5, 4.2, "Agent unique (LLM)", fill="#dcebfa")
    for x, text in zip((1.3, 3.75, 6.25, 8.7), ("Documents\n(ChromaDB)", "SQL\n(lecture seule)", "Web", "Budget")):
        box(ax, x, 2.8, text, width=2.0)
        arrow(ax, (5, 3.86), (x, 3.14))
    box(ax, 5, 1.6, "Reflection (vérificateur)", fill="#dcebfa")
    box(ax, 5, 0.5, "Garde-fou de sortie → réponse sourcée", width=3.6)
    arrow(ax, (5, 6.16), (5, 5.74))
    arrow(ax, (5, 5.06), (5, 4.54))
    arrow(ax, (6.2, 4.2), (6.2, 1.94), dashed=False, curve=-1.1)
    arrow(ax, (3.85, 1.6), (3.85, 4.2), dashed=True, curve=-1.1)
    ax.text(0.3, 1.6, "recherche\nmanquante", fontsize=7, color=BLUE)
    arrow(ax, (5, 1.26), (5, 0.84))
    save(fig, "architecture_single.png")


def multi_agent():
    fig, ax = canvas(5.6)
    ax.set_ylim(-0.15, 7.6)
    box(ax, 5, 7.1, "Question + mémoire")
    box(ax, 5, 6.0, "Garde-fou d'entrée")
    box(ax, 5, 4.8, "Orchestrateur (plan JSON)", width=2.8, fill="#dcebfa")
    for x, text in zip((1.3, 3.75, 6.25, 8.7), ("Agent\nDocuments", "Agent SQL", "Agent Web", "Agent Budget")):
        box(ax, x, 3.4, text, width=2.0, fill="#dcebfa")
        arrow(ax, (5, 4.46), (x, 3.74))
        arrow(ax, (x, 3.06), (5, 2.54))
    box(ax, 5, 2.2, "Synthèse", fill="#dcebfa")
    box(ax, 5, 1.2, "Reflection (vérificateur)", fill="#dcebfa")
    box(ax, 5, 0.3, "Garde-fou de sortie → réponse sourcée", width=3.6)
    arrow(ax, (5, 6.76), (5, 6.34))
    arrow(ax, (5, 5.66), (5, 5.14))
    arrow(ax, (5, 1.86), (5, 1.54))
    arrow(ax, (5, 0.86), (5, 0.64))
    arrow(ax, (6.2, 1.2), (6.45, 4.8), dashed=True, curve=1.15)
    ax.text(9.0, 1.6, "recherche\nmanquante", fontsize=7, color=BLUE)
    save(fig, "architecture_multi.png")


if __name__ == "__main__":
    single_agent()
    multi_agent()
    print("Schémas écrits dans", OUT)
