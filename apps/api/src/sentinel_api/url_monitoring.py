"""Read-only URL discovery for explicitly selected project files."""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import urlsplit

from sentinel_api.scanner import IGNORED_DIRS

SUPPORTED_EXTENSIONS = {
    ".css", ".htm", ".html", ".js", ".jsx", ".json", ".md", ".mjs",
    ".cjs", ".mts", ".cts", ".php", ".py", ".scss", ".svelte", ".toml",
    ".ts", ".tsx", ".txt", ".vue", ".xml", ".yaml", ".yml", ".svg",
}
MAX_FILE_BYTES = 1_000_000
MAX_FILES = 5_000
MAX_SELECTED_FILES = 1_000
MAX_URL_LENGTH = 2_048
URL_RE = re.compile(r"https?://[^\s\"'<>`]{1,2048}", re.IGNORECASE)


class MonitoringInputError(ValueError):
    """Raised when a requested monitoring path is outside the safe scope."""


def _project_root(root_value: str) -> Path:
    root = Path(root_value).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise MonitoringInputError("Le chemin du projet ne désigne pas un dossier.")
    return root


def _normalise_relative_path(value: str) -> str:
    if not value or "\x00" in value:
        raise MonitoringInputError("Chemin de fichier invalide.")
    # API paths are POSIX-style regardless of the host operating system.
    if "\\" in value or PureWindowsPath(value).drive or value.startswith("/"):
        raise MonitoringInputError("Le chemin doit être relatif au projet.")
    relative = PurePosixPath(value)
    if any(part in {"", ".", ".."} for part in relative.parts):
        raise MonitoringInputError("Le chemin contient un segment interdit.")
    normalised = relative.as_posix()
    if normalised in {"", "."}:
        raise MonitoringInputError("Chemin de fichier invalide.")
    return normalised


def _safe_file(root: Path, relative_value: str) -> tuple[Path, str, int]:
    relative = _normalise_relative_path(relative_value)
    candidate = root.joinpath(*PurePosixPath(relative).parts)

    # Reject symlinks in every component, not only the final file.
    current = root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise MonitoringInputError("Les liens symboliques ne peuvent pas être surveillés.")

    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError):
        raise MonitoringInputError(f"Fichier introuvable ou situé hors du projet : {relative}")

    if not resolved.is_file():
        raise MonitoringInputError(f"Le chemin ne désigne pas un fichier : {relative}")
    if resolved.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise MonitoringInputError(f"Type de fichier non pris en charge : {relative}")
    try:
        size_bytes = resolved.stat().st_size
    except OSError as exc:
        raise MonitoringInputError(f"Impossible de lire les informations de {relative}.") from exc
    if size_bytes > MAX_FILE_BYTES:
        raise MonitoringInputError(
            f"Fichier trop volumineux (limite : {MAX_FILE_BYTES // 1_000_000} Mo) : {relative}"
        )
    return resolved, relative, size_bytes


def get_file_fingerprint(root_value: str, relative_value: str) -> dict:
    """Return safe metadata used to detect changes without rereading file contents."""
    root = _project_root(root_value)
    path, relative, size_bytes = _safe_file(root, relative_value)
    stat = path.stat()
    return {
        "relative_path": relative,
        "modified_ns": stat.st_mtime_ns,
        "size_bytes": size_bytes,
    }


def list_monitorable_files(root_value: str, selected_paths: set[str] | None = None) -> dict:
    """List eligible text files without reading their contents."""
    root = _project_root(root_value)
    selected_paths = selected_paths or set()
    files: list[dict] = []
    truncated = False

    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        dirnames[:] = [
            dirname
            for dirname in dirnames
            if dirname not in IGNORED_DIRS and not (current_path / dirname).is_symlink()
        ]
        for filename in filenames:
            candidate = current_path / filename
            try:
                if candidate.is_symlink() or not candidate.is_file():
                    continue
                if candidate.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue
                size_bytes = candidate.stat().st_size
                if size_bytes > MAX_FILE_BYTES:
                    continue
                relative = candidate.relative_to(root).as_posix()
            except (OSError, ValueError):
                continue

            if len(files) >= MAX_FILES:
                truncated = True
                break
            files.append({
                "path": relative,
                "extension": candidate.suffix.lower(),
                "size_bytes": size_bytes,
                "selected": relative in selected_paths,
            })
        if truncated:
            break

    files.sort(key=lambda item: item["path"].lower())
    return {
        "root": str(root),
        "files": files,
        "file_count": len(files),
        "truncated": truncated,
        "supported_extensions": sorted(SUPPORTED_EXTENSIONS),
        "max_file_bytes": MAX_FILE_BYTES,
        "max_selected_files": MAX_SELECTED_FILES,
        "read_only": True,
    }


def _clean_url(value: str) -> str:
    value = value.rstrip(".,;:!?}")
    # Remove closing punctuation only when it has no matching opening bracket.
    for closing, opening in ((")", "("), ("]", "[")):
        while value.endswith(closing) and value.count(closing) > value.count(opening):
            value = value[:-1]
    return value


def _is_watchable_url(value: str) -> bool:
    if len(value) > MAX_URL_LENGTH:
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme.lower() in {"http", "https"} and bool(parsed.hostname)
    except ValueError:
        return False


def discover_urls(root_value: str, selected_paths: list[str]) -> tuple[list[dict], list[dict]]:
    """Read selected UTF-8 text files and return URL occurrences with line numbers."""
    root = _project_root(root_value)
    if len(selected_paths) > MAX_SELECTED_FILES:
        raise MonitoringInputError(f"Tu peux sélectionner au maximum {MAX_SELECTED_FILES} fichiers.")

    occurrences: list[dict] = []
    skipped: list[dict] = []
    seen: set[tuple[str, str, int]] = set()

    for requested_path in selected_paths:
        path, relative, _ = _safe_file(root, requested_path)
        try:
            content = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            skipped.append({"path": relative, "reason": "Le fichier n'est pas encodé en UTF-8."})
            continue
        except OSError:
            skipped.append({"path": relative, "reason": "Impossible de lire le fichier."})
            continue

        for match in URL_RE.finditer(content):
            url = _clean_url(match.group(0))
            if not _is_watchable_url(url):
                continue
            line_number = content.count("\n", 0, match.start()) + 1
            key = (relative, url, line_number)
            if key in seen:
                continue
            seen.add(key)
            occurrences.append({
                "file_path": relative,
                "url": url,
                "line_number": line_number,
            })

    occurrences.sort(key=lambda item: (item["file_path"].lower(), item["line_number"], item["url"].lower()))
    return occurrences, skipped
