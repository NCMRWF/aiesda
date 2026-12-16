#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Wed Dec 16 12:18:39 2026

@author: gibies
"""

import sys
import os

CURR_PATH = os.path.dirname(os.path.abspath(__file__))
PKGHOME = os.path.dirname(CURR_PATH)
OBSLIBDIR = os.environ.get("OBSLIBDIR", os.path.join(PKGHOME, "pylib"))
OBSDICDIR = os.environ.get("OBSDICDIR", os.path.join(PKGHOME, "pydic"))
OBSNMLDIR = os.environ.get("OBSNMLDIR", os.path.join(PKGHOME, "nml"))

for path in (OBSLIBDIR, OBSDICDIR, OBSNMLDIR):
    if path not in sys.path:
        sys.path.append(path)

"""Reusable building-block functions for offline AI-Agentic modules in AIESDA."""

import datetime
import json
import pathlib
import re
import subprocess
import typing
import urllib

DATE_TOKEN_RE = re.compile(r"\b(\d{8})\b")
SLASH_ENTRY_RE = re.compile(r"^\s*(\d{8})/([^\s:\[]+)(?:\s+\[([^\]]+)\])?(?::\s*(.*))?$")
PATH_DATE_RE = re.compile(r"/(\d{8})/([^/]+)/([^/\s]+)\s*$")
MODULE_PATH_RE = re.compile(r"/[^ :\"]+")


# ---------------------------------------------------------------------------
# Date & Cycle Helpers
# ---------------------------------------------------------------------------

def extract_yyyymmdd_dates(text: str, unique: bool = False) -> typing.List[str]:
    """Extract 8-digit YYYYMMDD tokens from text in order of appearance."""
    matches = DATE_TOKEN_RE.findall(text)
    if not unique:
        return matches
    seen = set()
    ordered: typing.List[str] = []
    for token in matches:
        if token not in seen:
            seen.add(token)
            ordered.append(token)
    return ordered


def filter_valid_calendar_dates(candidates: object) -> typing.List[str]:
    """Keep only strings matching YYYYMMDD that represent real calendar dates."""
    if not isinstance(candidates, list):
        return []
    valid: typing.List[str] = []
    for item in candidates:
        if not isinstance(item, str) or not re.fullmatch(r"\d{8}", item):
            continue
        try:
            datetime.datetime.strptime(item, "%Y%m%d")
            valid.append(item)
        except ValueError:
            continue
    return valid


# ---------------------------------------------------------------------------
# Log & Bulletin Parsing Helpers
# ---------------------------------------------------------------------------

def contains_any_keyword(text: str, keywords: typing.Sequence[str]) -> bool:
    """Return True if any keyword (case-insensitive) appears in text."""
    lowered = text.lower()
    return any(kw.lower() in lowered for kw in keywords)


def parse_slash_entry(line: str) -> typing.Optional[typing.Dict[str, typing.Optional[str]]]:
    """Parse 'YYYYMMDD/name [tag]: detail' entries into structured fields."""
    match = SLASH_ENTRY_RE.match(line)
    if not match:
        return None
    date_str, name, tag, detail = match.groups()
    return {
        "date": date_str,
        "name": name,
        "tag": tag,
        "detail": (detail or "").strip(),
    }


def parse_dated_path(path_or_line: str) -> typing.Optional[typing.Dict[str, str]]:
    """Extract date, category/variable folder, and filename from a dated path."""
    match = PATH_DATE_RE.search(path_or_line)
    if not match:
        return None
    date_str, category, filename = match.groups()
    return {
        "date": date_str,
        "category": category,
        "filename": filename,
    }


# ---------------------------------------------------------------------------
# Filesystem, Batch & Environment Module Helpers
# ---------------------------------------------------------------------------

def iter_files_by_pattern(
    root_dir: pathlib.Path,
    pattern: str = "*/*.bul",
) -> typing.List[pathlib.Path]:
    """Return sorted matching files under root_dir using a relative glob pattern."""
    if not root_dir.exists() or not root_dir.is_dir():
        return []
    return sorted(p for p in root_dir.glob(pattern) if p.is_file())


def write_lines(out_path: pathlib.Path, lines: typing.Iterable[str]) -> pathlib.Path:
    """Write lines (one per line) to out_path, creating parent directories if needed."""
    items = list(lines)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = "\n".join(items) + ("\n" if items else "")
    out_path.write_text(payload, encoding="utf-8")
    return out_path


def run_with_graceful_skip(
    items: typing.Iterable[typing.Any],
    handler: typing.Callable[[typing.Any], typing.Any],
    on_error: typing.Optional[typing.Callable[[typing.Any, Exception], None]] = None,
) -> typing.Tuple[typing.List[typing.Any], typing.List[typing.Tuple[typing.Any, str]]]:
    """Execute handler over items, collecting successes and skipping handled errors."""
    results: typing.List[typing.Any] = []
    skipped: typing.List[typing.Tuple[typing.Any, str]] = []
    for item in items:
        try:
            results.append(handler(item))
        except (KeyError, ValueError, AttributeError, OSError, RuntimeError) as exc:
            skipped.append((item, str(exc)))
            if on_error is not None:
                on_error(item, exc)
    return results, skipped


def inspect_module_paths(
    modules: typing.Sequence[str],
    timeout: float = 10.0,
) -> typing.List[pathlib.Path]:
    """Run 'module show' for given modules and return existing filesystem paths referenced."""
    if not modules:
        return []
    cmd = ["module", "show", *modules]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    combined_output = f"{proc.stdout}\n{proc.stderr}"
    seen = set()
    existing_paths: typing.List[pathlib.Path] = []
    for raw_path in MODULE_PATH_RE.findall(combined_output):
        cleaned = raw_path.rstrip(",;")
        if cleaned in seen:
            continue
        seen.add(cleaned)
        candidate = pathlib.Path(cleaned)
        if candidate.exists():
            existing_paths.append(candidate)
    return existing_paths


# ---------------------------------------------------------------------------
# Offline Local LLM (Ollama) JSON Client
# ---------------------------------------------------------------------------

def query_ollama_json(
    ollama_url: str,
    model: str,
    prompt: str,
    timeout: float = 5.0,
) -> typing.Optional[typing.Dict[str, typing.Any]]:
    """Send a prompt to a local Ollama endpoint and return a parsed JSON dict or None."""
    if not ollama_url or not model:
        return None

    request_body = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        ollama_url,
        data=request_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            outer = json.loads(resp.read().decode("utf-8"))
            raw_response = outer.get("response", "{}")
            if isinstance(raw_response, dict):
                return raw_response
            parsed = json.loads(raw_response)
            return parsed if isinstance(parsed, dict) else None
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError):
        return None


