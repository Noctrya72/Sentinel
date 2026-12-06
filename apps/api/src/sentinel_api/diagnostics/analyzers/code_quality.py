from __future__ import annotations
from pathlib import Path
from sentinel_api.diagnostics.models import Finding

TEXT_EXTENSIONS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".html", ".css"}
MAX_FILE_BYTES = 1_000_000

def analyze_code_quality(root: Path, files: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    for path in files:
        if path.suffix.lower() not in TEXT_EXTENSIONS: continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES: continue
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError): continue
        rel = path.relative_to(root).as_posix()
        for number, line in enumerate(lines, 1):
            stripped = line.strip()
            if "debugger;" in stripped and not stripped.startswith(("//", "#", "*")):
                findings.append(Finding("CODE-001", "medium", "Instruction debugger détectée", "Une instruction debugger peut interrompre l'exécution lorsqu'un outil de développement est ouvert.", rel, number, stripped[:160], "Retirer cette instruction si elle ne sert plus au débogage."))
            marker = next((m for m in ("TODO", "FIXME", "XXX") if m in stripped.upper()), None)
            if marker:
                findings.append(Finding("CODE-002", "low", "Commentaire de suivi présent", f"Le fichier contient un marqueur {marker} à examiner.", rel, number, stripped[:160], "Vérifier si cette tâche reste à effectuer."))
            if len(findings) >= 500: return findings
    return findings
