from __future__ import annotations
import re
from pathlib import Path
from sentinel_api.diagnostics.models import Finding

UNSAFE_SPEC = re.compile(r"(?:^|[=<>!~ ])(?:\*|latest)(?:$|[ ,;])", re.IGNORECASE)
GIT_SPEC = re.compile(r"(?:git\+https?://|https?://[^ ]+\.git)", re.IGNORECASE)

def analyze_dependencies(root: Path, files: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    for path in files:
        name = path.name.lower()
        if name == "package.json":
            try:
                import json
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError):
                continue  # JSON syntax is reported by configuration analyzer.
            for section in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
                deps = data.get(section, {})
                if not isinstance(deps, dict):
                    continue
                for package, version in deps.items():
                    spec = str(version)
                    if spec.strip() in ("*", "latest"):
                        findings.append(Finding("DEP-001", "medium", "Dépendance sans version maîtrisée", f"{package} utilise la spécification « {spec} ».", path.relative_to(root).as_posix(), evidence=f"{package}: {spec}", recommendation="Fixer une plage de versions explicite et vérifier la compatibilité."))
                    elif GIT_SPEC.search(spec):
                        findings.append(Finding("DEP-002", "low", "Dépendance installée depuis Git", f"{package} est référencée par une URL Git.", path.relative_to(root).as_posix(), evidence=f"{package}: {spec[:120]}", recommendation="Préférer une version publiée ou épingler un commit précis."))
        elif name == "requirements.txt":
            try: lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeError): continue
            for number, raw in enumerate(lines, 1):
                line = raw.strip()
                if not line or line.startswith(("#", "-")): continue
                if line == "*" or line.lower().endswith("==latest"):
                    findings.append(Finding("DEP-001", "medium", "Dépendance sans version maîtrisée", "Une dépendance utilise une spécification non reproductible.", path.relative_to(root).as_posix(), number, line[:120], "Fixer une version ou une plage de versions explicite."))
                elif GIT_SPEC.search(line):
                    findings.append(Finding("DEP-002", "low", "Dépendance installée depuis Git", "Une dépendance est référencée par une URL Git.", path.relative_to(root).as_posix(), number, line[:120], "Épingler un commit précis ou préférer une version publiée."))
    return findings
