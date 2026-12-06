"""Recherche web automatique avant de répondre (DuckDuckGo via ddgs, sans clé)."""
import re
import time
from . import config, router

_SKIP = re.compile(r"^\s*(salut|bonjour|bonsoir|coucou|hello|hey|merci|ok|d'accord|oui|non|super|parfait|ça va|ca va)\b[\s!.?,]*$", re.I)
_LOCAL = re.compile(r"(\[Fichier joint|\b[\w-]+\.(py|js|ts|html?|css|json|txt|md|csv|xlsx?|docx?|pdf|pptx?|zip|bat|ps1|sql|java|cpp|go|rs)\b"
                    r"|\b(mon|ce|le|du) (fichier|dossier|projet|code|script)\b|\b(dossier|fichier|répertoire|repertoire) de travail\b)", re.I)


def should_search(text: str) -> bool:
    t = (text or "").strip()
    if not config.AUTO_SEARCH or t.startswith("[Studio") or router.studio_request(t) or len(t) < 8 or t.startswith("/") or _SKIP.match(t):
        return False
    return not _LOCAL.search(t)


def fetch(query: str) -> list:
    """Renvoie une liste de {title, url, body}. Lève ValueError si la recherche est impossible."""
    try:
        from ddgs import DDGS
        res = DDGS(timeout=config.SEARCH_TIMEOUT).text(query[:200], region="fr-fr", max_results=config.SEARCH_RESULTS)
    except Exception as e:
        raise ValueError(str(e))
    return [{"title": (x.get("title") or "")[:120], "url": x.get("href") or "", "body": (x.get("body") or "")[:350]} for x in res]


def block(query: str, results: list) -> str:
    lines = [f"[Résultats de recherche web pour « {query[:80]} » — {time.strftime('%d/%m/%Y')}]"]
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r['title']} — {r['url']}\n   {r['body']}")
    lines.append("[Fin des résultats] Réponds en t'appuyant sur ces résultats, sans inventer. Si ils ne suffisent pas, dis-le. "
                 "Termine par « Sources : » suivi de 1 ou 2 liens utiles.")
    return "\n".join(lines)


def enrich(text: str):
    """Renvoie (texte enrichi ou inchangé, requête, erreur). Ne lève jamais d'exception."""
    if not should_search(text):
        return text, None, None
    q = re.sub(r"\s+", " ", text).strip()
    try:
        res = fetch(q)
    except ValueError as e:
        return text, q, str(e)
    if not res:
        return text, q, "aucun résultat"
    return text + "\n\n" + block(q, res), q, None
