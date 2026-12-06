"""Choix du mode : « rapide » (conversation seule, petit modèle) ou « agent » (outils)."""
import re

_TOOL = re.compile(
    r"(fichier|dossier|r[ée]pertoire|projet|\b[\w-]+\.(py|js|ts|html?|css|json|txt|md|csv|xlsx?|docx?|pdf|pptx?|zip|bat|ps1|sql|java|cpp|go|rs)\b"
    r"|enregistre|sauvegarde|supprime|renomme|modifie|corrige|\blis\b|ouvre|cherche|recherche|trouve"
    r"|\bweb\b|internet|google|\bsite\b|https?://|\blance\b|ex[ée]cute|commande|installe|\bgit\b|t[âa]che"
    r"|dessine|dessin|\bimage\b|vid[ée]o|animation|anim[ée]|\bsvg\b|logo|illustration|affiche|\bscript\b|programme|\bcode\b)", re.I)


def needs_agent(text: str) -> bool:
    return bool(_TOOL.search(text or ""))


def choose(s, text: str, has_files: bool = False, forced_agent: bool = False) -> str:
    if forced_agent or has_files or s.pending:
        return "agent"
    if s.mode in ("rapide", "agent"):
        return s.mode
    return "agent" if needs_agent(text) else "rapide"


_NOT = re.compile(r"^\s*(explique|expliquer|comment|pourquoi|qu['’]est|c['’]est quoi|quelle? est|quel est|d[ée]cris)", re.I)
_MAKE = re.compile(r"(g[ée]n[èe]re|\bcr[ée]{1,2}\b|cr[ée]er|\bfais\b|\bfaire\b|fabrique|produis|r[ée]alise|dessine|dessiner|transforme|convertis|redessine|recr[ée]e|refais|vectorise|stylise|montre|donne|veux|voudrais|\bpeux|pourrais|besoin|illustre|\bun[e]? (nouvelle? )?(image|photo|vid[ée]o|animation))", re.I)
_IMG = re.compile(r"(image|photo|dessin|illustration|logo|affiche|portrait|personnage|sc[èe]ne|paysage|avatar|ic[ôo]ne|caricature|poster|mascotte)", re.I)
_VID = re.compile(r"(vid[ée]o|animation|anim[ée]e?\b|clip|film|dessin anim[ée])", re.I)


def studio_request(text: str):
    """Demande de création d'image ou de vidéo 2D en langage naturel → ("image" | "video", description), sinon None."""
    t = (text or "").strip()
    if not t or t.startswith("/") or _NOT.match(t) or t.startswith("[Fichier joint"):
        return None
    if _VID.search(t) and (_MAKE.search(t) or _VID.match(t)):
        return "video", t
    if re.match(r"^\s*dessine", t, re.I) or (_MAKE.search(t) and _IMG.search(t)):
        return "image", t
    return None
