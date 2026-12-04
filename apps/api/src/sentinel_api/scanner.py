"""Read-only project structure scanner. Never follows symlinks or reads source contents."""
from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

IGNORED_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next",
    ".nuxt", "dist", "build", "coverage", ".turbo", ".idea", ".vscode",
}
MAX_FILES = 20_000
MAX_LISTED_FILES = 500

MARKERS: dict[str, tuple[str, ...]] = {
    "React": ("package.json",),
    "Vite": ("vite.config.js", "vite.config.ts", "vite.config.mjs"),
    "TypeScript": ("tsconfig.json",),
    "Python": ("pyproject.toml", "requirements.txt", "setup.py", "Pipfile"),
    "FastAPI": ("pyproject.toml", "requirements.txt"),
    "Docker": ("Dockerfile", "docker-compose.yml", "compose.yml"),
    "GitHub Actions": (".github/workflows",),
    "Supabase": ("supabase",),
    "Cloudflare Workers": ("wrangler.toml", "wrangler.json", "wrangler.jsonc"),
    "Playwright": ("playwright.config.ts", "playwright.config.js"),
}


def scan_project(root_value: str) -> dict:
    root = Path(root_value).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Le chemin du projet ne désigne pas un dossier.")

    files: list[str] = []
    directories = 0
    extensions: Counter[str] = Counter()
    marker_paths: set[str] = set()
    truncated = False

    # os.walk with followlinks=False; prune ignored folders and symlinked dirs.
    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        kept_dirs = []
        for dirname in dirnames:
            candidate = current_path / dirname
            if dirname not in IGNORED_DIRS and not candidate.is_symlink():
                kept_dirs.append(dirname)
        dirnames[:] = kept_dirs
        directories += len(dirnames)

        for filename in filenames:
            candidate = current_path / filename
            try:
                if candidate.is_symlink() or not candidate.is_file():
                    continue
                relative = candidate.relative_to(root).as_posix()
            except (OSError, ValueError):
                continue
            if len(files) < MAX_FILES:
                files.append(relative)
                suffix = candidate.suffix.lower() or "[sans extension]"
                extensions[suffix] += 1
                marker_paths.add(relative)
            else:
                truncated = True
                break
        if truncated:
            break

    technologies = []
    for tech, markers in MARKERS.items():
        found = any(
            any(path == marker or path.endswith("/" + marker) or path.startswith(marker + "/") for path in marker_paths)
            for marker in markers
        )
        if tech == "React" and "package.json" in marker_paths:
            # A package manifest alone doesn't prove React; parse dependency names safely.
            try:
                import json
                data = json.loads((root / "package.json").read_text(encoding="utf-8"))
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                found = "react" in deps
            except (OSError, ValueError, TypeError):
                found = False
        if tech == "FastAPI":
            # Avoid reading files other than known dependency manifests.
            found = False
            for manifest in ("pyproject.toml", "requirements.txt"):
                path = root / manifest
                if path.is_file() and not path.is_symlink():
                    try:
                        if "fastapi" in path.read_text(encoding="utf-8", errors="ignore").lower():
                            found = True
                            break
                    except OSError:
                        pass
        if found:
            technologies.append(tech)

    files.sort(key=str.lower)
    return {
        "root": str(root),
        "scanned_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "file_count": len(files),
        "directory_count": directories,
        "extension_counts": dict(extensions.most_common(15)),
        "technologies": technologies,
        "files": files[:MAX_LISTED_FILES],
        "listed_file_count": min(len(files), MAX_LISTED_FILES),
        "truncated": truncated or len(files) > MAX_LISTED_FILES,
        "read_only": True,
        "excluded_directories": sorted(IGNORED_DIRS),
    }
