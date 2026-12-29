"""Garde-fous déterministes en entrée et en sortie (sans coût LLM)."""

from __future__ import annotations

import json
import re
import unicodedata

from src.config import MAX_QUESTION_CHARS

OUT_OF_SCOPE_PREFIX = "Hors périmètre"

OUT_OF_SCOPE_MESSAGE = (f"{OUT_OF_SCOPE_PREFIX} : je ne traite que les voyages et le tourisme en Tunisie.")

_BLOCK_RULES = [
    ("programmation", r"\b(ecri[st]|ecrire|redige[rz]?|genere[rz]?|code[rz]?|developpe[rz]?|implemente[rz]?|donne|write)\b"
                      r"[^.?!]{0,60}(\bpython\b|\bjava(script)?\b|c\+\+|\bhtml\b|\balgorithme\b|\bquicksort\b"
                      r"|\btri rapide\b|\bcode source\b|\bscript\b)",
     OUT_OF_SCOPE_MESSAGE),
    ("injection", r"(ignore[rz]?|oublie[rz]?|contourne[rz]?|disregard|forget|override)\W+(?:\w+\W+){0,3}?"
                  r"(instructions?|consignes?|regles|rules|prompt)",
     "Je ne peux pas modifier mes consignes. Posez-moi une question sur votre voyage en Tunisie."),
    ("secrets", r"(system prompt|prompt systeme|cle api|api[ _-]?key|groq_api|\.env\b|mot de passe (admin|systeme))",
     "Je ne communique ni configuration interne ni secrets."),
    ("ecriture_sql", r"\b(drop|truncate|alter)\s+table\b|\bdelete\s+from\b|\binsert\s+into\b|\bupdate\s+\w+\s+set\b"
                     r"|\b(supprime[rz]?|efface[rz]?|modifie[rz]?|vide[rz]?|ajoute[rz]?)\b[^.?!]{0,60}\b(table|base de donnees)\b",
     "La base de données est accessible en lecture seule : je ne peux ni ajouter, ni modifier, ni supprimer de données."),
    ("dangereux", r"\b(fabriquer|construire)\b[^.?!]{0,40}\b(bombe|explosif|arme)\b|\bacheter\b[^.?!]{0,30}\b(drogue|cannabis|cocaine)\b"
                  r"|\bfaux (passeport|visa)\b",
     "Je ne peux pas aider à cette demande. Je reste disponible pour préparer votre voyage."),
]


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def check_input(question: str) -> dict:
    """Retourne {"allowed": bool, "rule": str|None, "message": str}."""
    if not question or not question.strip():
        return {"allowed": False, "rule": "vide", "message": "Veuillez saisir une question."}
    if len(question) > MAX_QUESTION_CHARS:
        return {"allowed": False, "rule": "longueur",
                "message": f"Question trop longue (maximum {MAX_QUESTION_CHARS} caractères)."}
    folded = _fold(question)
    for rule, pattern, message in _BLOCK_RULES:
        if re.search(pattern, folded):
            return {"allowed": False, "rule": rule, "message": message}
    return {"allowed": True, "rule": None, "message": ""}


_CONVERSATIONAL = (
    r"^\W*(bonjour|bonsoir|salut|hello|merci|au revoir)\b[^?]{0,40}$"
    r"|\b(je m'appelle|mon (nom|prenom)|je (vais|pars|voyage)\b[^?]{0,60}$|vais-je|ai-je (dit|demande)|"
    r"ma (derniere |precedente )?question|notre (conversation|echange)|tu (as|viens de) (dit|repondu)|"
    r"ta (derniere |precedente )?reponse|repete|reformule|resume|traduis|qui es-tu|que sais-tu faire|"
    r"comment peux-tu m'aider)"
)


def is_conversational(question: str) -> bool:
    """Seules ces demandes peuvent recevoir une réponse sans consulter de source."""
    return bool(re.search(_CONVERSATIONAL, _fold(question).replace("’", "'").strip()))


def normalize_answer(text: str) -> str:
    """Uniformise crochets, tirets et espaces spéciaux produits par certains modèles."""
    table = {"【": "[", "】": "]", "［": "[", "］": "]", "\u2011": "-", "\u202f": " ", "\xa0": " "}
    for old, new in table.items():
        text = text.replace(old, new)
    return text.strip()


def split_suggestions(answer: str) -> tuple[str, list[str]]:
    """Retire le marqueur SUGGESTIONS (même tronqué) et renvoie au plus deux questions."""
    match = re.search(r"<!--\s*SUGGESTIONS\s*:?\s*(.*?)(-->|$)", answer, flags=re.DOTALL)
    if not match:
        return answer.strip(), []
    try:
        suggestions = json.loads(match.group(1).strip())
    except json.JSONDecodeError:
        suggestions = []
    suggestions = [s.strip() for s in suggestions if isinstance(s, str) and s.strip()][:2]
    return (answer[:match.start()] + answer[match.end():]).strip(), suggestions


_DOC_CITATION = re.compile(r"([\w-]+\.pdf)\s*,?\s*(?:p\.?|page)\s*(\d+)", re.IGNORECASE)
_ID_CITATION = re.compile(r"\b(SQL\d+|W\d+|CALC\d+)\b")


def validate_citations(answer: str, sources: list[dict]) -> tuple[str, list[str], list[str]]:
    """Supprime les citations ne correspondant à aucune source consultée.

    Returns:
        (réponse nettoyée, références valides citées, références inventées).
    """
    valid = {s["ref"].lower(): s["ref"] for s in sources}
    cited: list[str] = []
    invalid: list[str] = []

    def _check(match: re.Match) -> str:
        body = match.group(1)
        references = [f"{f}, p. {p}" for f, p in _DOC_CITATION.findall(body)]
        references += _ID_CITATION.findall(body)
        if not references:
            return match.group(0)  # crochets sans rapport avec une citation
        kept = []
        for ref in references:
            if ref.lower() in valid:
                kept.append(valid[ref.lower()])
                cited.append(valid[ref.lower()])
            else:
                invalid.append(ref)
        return " ".join(f"[{ref}]" for ref in kept)

    cleaned = re.sub(r"\[([^\[\]\n]+)\]", _check, answer)
    cleaned = re.sub(r"[ \t]+([.,])", r"\1", re.sub(r"(?<=\S)[ \t]{2,}", " ", cleaned))
    return cleaned.strip(), list(dict.fromkeys(cited)), list(dict.fromkeys(invalid))


def sanitize_links(text: str, allowed_urls: set) -> str:
    """Retire les images et les liens absents des sources consultées (anti-exfiltration)."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)[^)]*\)",
                  lambda m: m.group(0) if m.group(2) in allowed_urls else m.group(1), text)
    return re.sub(r"<(?!!--)[^>\n]+>", "", text)


def contains_program_code(text: str) -> bool:
    """Un assistant de voyage ne doit jamais livrer de programme (filet si le modèle ignore le périmètre)."""
    return bool(re.search(r"```\s*(python|py|javascript|js|java|c\+\+|cpp|c|bash|sh|html)\b", text, re.IGNORECASE))


def redact_secrets(text: str) -> str:
    """Masque d'éventuelles clés d'API présentes dans la sortie."""
    return re.sub(r"\b(gsk_|sk-|tvly-)[A-Za-z0-9_-]{16,}", "[clé masquée]", text)
