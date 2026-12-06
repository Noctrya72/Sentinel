from __future__ import annotations
import json
from pathlib import Path
from sentinel_api.diagnostics.models import Finding

JSON_CONFIGS = {"package.json", "tsconfig.json", "wrangler.json", "wrangler.jsonc", "manifest.json"}

def analyze_configuration(root: Path, files: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    for path in files:
        if path.name.lower() not in JSON_CONFIGS or path.suffix.lower() == ".jsonc":
            continue
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            findings.append(Finding("CFG-001", "high", "Fichier JSON invalide", f"Le fichier ne peut pas être interprété comme du JSON : {exc.msg}.", path.relative_to(root).as_posix(), exc.lineno, recommendation="Corriger la syntaxe JSON à la ligne indiquée."))
        except (OSError, UnicodeError) as exc:
            findings.append(Finding("CFG-002", "medium", "Fichier de configuration illisible", f"Sentinel n'a pas pu lire ce fichier ({type(exc).__name__}).", path.relative_to(root).as_posix(), recommendation="Vérifier les permissions et l'encodage du fichier."))
    return findings
