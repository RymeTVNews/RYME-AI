"""Lecture du contenu de presque tous les fichiers (texte, PDF, Office, OpenDocument, epub, zip, images…)."""
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
MEDIA_EXT = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".mp4", ".mkv", ".avi", ".mov", ".webm"}
OLD_OFFICE = {".doc", ".xls", ".ppt"}
_ZIP_LIMIT = 30_000_000


class _Html(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table"}

    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)


def html_to_text(html: str) -> str:
    p = _Html()
    try:
        p.feed(html)
    except Exception:
        pass
    return re.sub(r"\n\s*\n+", "\n\n", "".join(p.out)).strip()


def decode_text(b: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("latin-1")


def looks_text(b: bytes) -> bool:
    head = b[:4096]
    if b"\x00" in head:
        return False
    if not head:
        return True
    bad = sum(1 for c in head if c < 9 or (13 < c < 32))
    return bad / len(head) < 0.02


def _zread(z: zipfile.ZipFile, name: str) -> bytes:
    if z.getinfo(name).file_size > _ZIP_LIMIT:
        raise ValueError(f"{name} trop volumineux")
    return z.read(name)


def _docx(z):
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    root = ET.fromstring(_zread(z, "word/document.xml"))
    lines = []
    for p in root.iter(W + "p"):
        parts = []
        for el in p.iter():
            if el.tag == W + "t":
                parts.append(el.text or "")
            elif el.tag in (W + "tab",):
                parts.append("\t")
            elif el.tag in (W + "br",):
                parts.append("\n")
        lines.append("".join(parts))
    return "\n".join(lines)


def _pptx(z):
    A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    slides = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                    key=lambda n: int(re.findall(r"\d+", n)[-1]))
    out = []
    for i, n in enumerate(slides, 1):
        root = ET.fromstring(_zread(z, n))
        out.append(f"--- Diapositive {i} ---")
        for p in root.iter(A + "p"):
            t = "".join(x.text or "" for x in p.iter(A + "t"))
            if t.strip():
                out.append(t)
    return "\n".join(out)


def _xlsx(z):
    M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(_zread(z, "xl/sharedStrings.xml")).iter(M + "si"):
            shared.append("".join(t.text or "" for t in si.iter(M + "t")))
    names = []
    if "xl/workbook.xml" in z.namelist():
        names = [s.get("name") for s in ET.fromstring(_zread(z, "xl/workbook.xml")).iter(M + "sheet")]
    sheets = sorted((n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)),
                    key=lambda n: int(re.findall(r"\d+", n)[-1]))
    out = []
    for i, n in enumerate(sheets):
        out.append(f"--- Feuille : {names[i] if i < len(names) else i + 1} ---")
        for r, row in enumerate(ET.fromstring(_zread(z, n)).iter(M + "row")):
            if r >= 300:
                out.append("[... lignes suivantes omises]")
                break
            cells = []
            for c in row.iter(M + "c"):
                t, v = c.get("t"), c.find(M + "v")
                if t == "s" and v is not None and v.text and int(v.text) < len(shared):
                    cells.append(shared[int(v.text)])
                elif t == "inlineStr":
                    cells.append("".join(x.text or "" for x in c.iter(M + "t")))
                else:
                    cells.append(v.text if v is not None and v.text else "")
            out.append("\t".join(cells))
    return "\n".join(out)


def _odf(z):
    T = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    root = ET.fromstring(_zread(z, "content.xml"))
    out = []
    for el in root.iter():
        if el.tag in (T + "p", T + "h"):
            t = "".join(el.itertext())
            if t.strip():
                out.append(t)
    return "\n".join(out)


def _epub(z):
    names = sorted(n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
    return "\n\n".join(html_to_text(decode_text(_zread(z, n))) for n in names[:80])


def _pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return "(Lecture des PDF indisponible : relancez la mise à jour (ligne PowerShell) pour installer pypdf.)"
    r = PdfReader(io.BytesIO(data))
    if r.is_encrypted:
        try:
            r.decrypt("")
        except Exception:
            return "(PDF protégé par mot de passe.)"
    pages = []
    for i, p in enumerate(r.pages[:60], 1):
        t = (p.extract_text() or "").strip()
        if t:
            pages.append(f"--- Page {i} ---\n{t}")
    if not pages:
        return "(PDF sans texte extractible : probablement un scan.)"
    extra = f"\n[... {len(r.pages) - 60} pages suivantes omises]" if len(r.pages) > 60 else ""
    return "\n\n".join(pages) + extra


def extract(name: str, data: bytes, describe_image=None) -> str:
    """Renvoie le texte lisible du fichier (ou une note expliquant pourquoi ce n'est pas possible)."""
    ext = Path(name).suffix.lower()
    try:
        if ext == ".pdf":
            return _pdf(data)
        if ext in (".docx", ".docm", ".dotx", ".pptx", ".xlsx", ".xlsm", ".odt", ".ods", ".odp", ".epub", ".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if ext in (".docx", ".docm", ".dotx"):
                    return _docx(z)
                if ext == ".pptx":
                    return _pptx(z)
                if ext in (".xlsx", ".xlsm"):
                    return _xlsx(z)
                if ext in (".odt", ".ods", ".odp"):
                    return _odf(z)
                if ext == ".epub":
                    return _epub(z)
                infos = z.infolist()[:100]
                lst = "\n".join(f"{i.filename}  ({i.file_size} octets)" for i in infos)
                return f"Archive zip de {len(z.infolist())} éléments (contenu non extrait) :\n{lst}"
        if ext in IMAGE_EXT:
            if describe_image:
                return describe_image(data)
            return "(Image reçue ; aucune description automatique disponible.)"
        if ext in OLD_OFFICE:
            return "(Ancien format Office : enregistrez le fichier en .docx, .xlsx ou .pptx puis réimportez-le.)"
        if ext in MEDIA_EXT:
            return f"(Fichier audio/vidéo de {len(data)} octets : son contenu ne peut pas être lu.)"
        if ext in (".html", ".htm", ".xhtml"):
            return html_to_text(decode_text(data))
        if ext == ".rtf":
            return re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", decode_text(data)).strip()
        if looks_text(data):
            return decode_text(data)
    except Exception as e:  # fichier corrompu, format inattendu…
        return f"(Lecture impossible : {type(e).__name__} : {e})"
    head = " ".join(f"{b:02x}" for b in data[:32])
    return f"(Fichier binaire de {len(data)} octets, contenu non lisible. Début en hexadécimal : {head})"
