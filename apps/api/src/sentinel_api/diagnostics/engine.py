from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import os
from sentinel_api.scanner import IGNORED_DIRS
from sentinel_api.diagnostics.models import Finding
from sentinel_api.diagnostics.analyzers.configuration import analyze_configuration
from sentinel_api.diagnostics.analyzers.dependencies import analyze_dependencies
from sentinel_api.diagnostics.analyzers.code_quality import analyze_code_quality
from sentinel_api.diagnostics.analyzers.links import inspect_links

MAX_FILES = 5_000
MAX_TOTAL_BYTES = 25_000_000

def _collect_files(root: Path) -> tuple[list[Path], bool]:
    collected: list[Path] = []
    total_bytes = 0
    truncated = False
    for current, dirs, names in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not (current_path / d).is_symlink()]
        for name in names:
            path = current_path / name
            try:
                if path.is_symlink() or not path.is_file(): continue
                size = path.stat().st_size
            except OSError: continue
            if len(collected) >= MAX_FILES or total_bytes + size > MAX_TOTAL_BYTES:
                truncated = True
                break
            collected.append(path); total_bytes += size
        if truncated: break
    return collected, truncated

def diagnose_project(root_value: str) -> dict:
    root = Path(root_value).expanduser().resolve(strict=True)
    if not root.is_dir(): raise ValueError("Le chemin du projet ne désigne pas un dossier.")
    files, truncated = _collect_files(root)
    findings: list[Finding] = []
    findings.extend(analyze_configuration(root, files))
    findings.extend(analyze_dependencies(root, files))
    findings.extend(analyze_code_quality(root, files))
    link_result = inspect_links(root, files)
    findings.extend(link_result["findings"])
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    findings.sort(key=lambda f: (order.get(f.severity, 9), f.file or "", f.line or 0, f.code))
    counts = {level: sum(1 for f in findings if f.severity == level) for level in order}
    return {"root": str(root), "diagnosed_at": datetime.now(timezone.utc).isoformat(), "files_inspected": len(files), "truncated": truncated, "read_only": True, "network_checks_performed": False, "external_urls_found": link_result["url_count"], "findings_count": len(findings), "severity_counts": counts, "findings": [f.to_dict() for f in findings[:500]], "notes": ["Analyse statique locale uniquement : aucune connexion réseau n'a été effectuée.", "Les versions de dépendances ne sont pas comparées aux dernières versions publiées.", "Les dossiers de dépendances et de compilation ignorés par le scanner sont également exclus ici."] + (["Analyse partielle : limite de fichiers ou de volume atteinte."] if truncated else [])}
