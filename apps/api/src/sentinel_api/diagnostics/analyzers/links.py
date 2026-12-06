from __future__ import annotations
import re
from pathlib import Path
from urllib.parse import urlparse
from sentinel_api.diagnostics.models import Finding

URL_RE = re.compile(r"https?://[^\s\"'<>)]{1,500}", re.IGNORECASE)
TEXT_EXTENSIONS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".html", ".md", ".json", ".yml", ".yaml"}

def inspect_links(root: Path, files: list[Path]) -> dict:
    count = 0
    malformed = []
    for path in files:
        if path.suffix.lower() not in TEXT_EXTENSIONS: continue
        try:
            if path.stat().st_size > 1_000_000: continue
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError): continue
        for match in URL_RE.finditer(content):
            value = match.group(0).rstrip(".,;:")
            count += 1
            parsed = urlparse(value)
            if not parsed.scheme or not parsed.netloc:
                malformed.append((path.relative_to(root).as_posix(), content.count("\n", 0, match.start()) + 1, value[:120]))
    findings = [Finding("LINK-001", "medium", "URL potentiellement mal formée", "Cette chaîne ressemble à une URL HTTP(S), mais son hôte est absent.", file, line, evidence, "Vérifier et corriger cette URL.") for file, line, evidence in malformed[:100]]
    return {"url_count": count, "findings": findings}
