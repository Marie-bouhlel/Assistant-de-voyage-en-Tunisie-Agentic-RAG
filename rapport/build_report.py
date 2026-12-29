"""Assemble le rapport (Markdown et Word) à partir de rapport_modele.md et des résultats réels.

Usage : python rapport/build_report.py
"""

import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.shared import Cm, Pt

REPORT_DIR = Path(__file__).resolve().parent
ROOT = REPORT_DIR.parent
sys.path.insert(0, str(ROOT))

from evaluation import report as benchmark  # noqa: E402


def functional_table() -> str:
    results = {}
    for name in ("single", "multi"):
        path = ROOT / "docs" / f"tests_fonctionnels_{name}.json"
        results[name] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    goals = {k: v["goal"] for data in results.values() for k, v in data.items()}

    def cell(name, key):
        run = results[name].get(key)
        if not run:
            return "non exécuté"
        return f"{'réussi' if run['passed'] else 'ÉCHEC'} ({run['model'].split('/')[-1]})"

    lines = ["| Test | Objectif | Single-Agent | Multi-Agent |", "|---|---|---|---|"]
    for key in sorted(goals, key=lambda k: int(k[1:])):
        lines.append(f"| {key} | {goals[key]} | {cell('single', key)} | {cell('multi', key)} |")
    return "\n".join(lines)


def benchmark_sections() -> str:
    """Reprend les sections du benchmark en descendant d'un niveau de titre."""
    text = benchmark.build_report()
    body = text[text.index("## "):]
    header = text[:text.index("## ")].split("\n", 2)[2].strip()
    return header + "\n\n" + body.replace("\n## ", "\n### ").replace("## ", "### ", 1)


def to_docx(markdown: str, target: Path) -> None:
    """Conversion du sous-ensemble Markdown utilisé par le rapport."""
    document = Document()
    for section in document.sections:
        section.left_margin = section.right_margin = Cm(2)
    document.styles["Normal"].font.size = Pt(10.5)

    def rich(paragraph, text):
        for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
            if part.startswith("**"):
                paragraph.add_run(part[2:-2]).bold = True
            elif part.startswith("`"):
                paragraph.add_run(part[1:-1]).font.name = "Consolas"
            elif part:
                paragraph.add_run(part)

    lines = markdown.split("\n")
    index = 0
    while index < len(lines):
        line = lines[index]
        image = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", line)
        if line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                if not re.fullmatch(r"[|\s:-]+", lines[index]):
                    rows.append([c.strip() for c in lines[index].strip("|").split("|")])
                index += 1
            table = document.add_table(rows=len(rows), cols=len(rows[0]), style="Light Grid Accent 1")
            for r, row in enumerate(rows):
                for c, value in enumerate(row):
                    cell = table.cell(r, c)
                    cell.text = ""
                    rich(cell.paragraphs[0], value)
                    for run in cell.paragraphs[0].runs:
                        run.font.size = Pt(9)
            document.add_paragraph()
            continue
        if image:
            document.add_picture(str((REPORT_DIR / image.group(2)).resolve()), width=Cm(15.5))
            document.add_paragraph(image.group(1)).runs[0].italic = True
        elif line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            document.add_heading(line.lstrip("# ").replace("`", ""), level=level - 1)
        elif line.startswith("- "):
            rich(document.add_paragraph(style="List Bullet"), line[2:])
        elif re.match(r"\d+\. ", line):
            rich(document.add_paragraph(style="List Number"), line.split(". ", 1)[1])
        elif line.strip():
            rich(document.add_paragraph(), line)
        index += 1
    document.save(target)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    template = (REPORT_DIR / "rapport_modele.md").read_text(encoding="utf-8")
    charts = "\n\n".join(
        f"![{caption}](../evaluation/results/{name}.png)" for name, caption in [
            ("docs_reussite", "Documents seuls (gpt-oss-120b) : taux de réussite"),
            ("reussite", "Taux de réussite par système"),
            ("par_categorie", "Faits attendus trouvés par type de question"),
            ("latence", "Latence médiane par question"),
            ("tokens", "Consommation totale de tokens"),
            ("appels", "Appels LLM moyens par question"),
        ] if (ROOT / "evaluation" / "results" / f"{name}.png").exists() or name != "docs_reussite")
    sections = benchmark_sections()  # génère aussi les graphiques
    markdown = (template.replace("{{tests_fonctionnels}}", functional_table())
                .replace("{{benchmark}}", sections).replace("{{graphiques}}", charts))
    (REPORT_DIR / "rapport.md").write_text(markdown, encoding="utf-8")
    to_docx(markdown, REPORT_DIR / "Rapport_Agentic_RAG.docx")
    print("Rapport généré : rapport/rapport.md et rapport/Rapport_Agentic_RAG.docx")


if __name__ == "__main__":
    main()
