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

import argparse
import chatagent
import datetime
import getpass
import json
import pathlib
import re
import subprocess
import typing
import urllib
import urllib.error
import urllib.request

DATE_TOKEN_RE = re.compile(r"\b(\d{8})\b")
SLASH_ENTRY_RE = re.compile(r"^\s*(\d{8})/([^\s:\[]+)(?:\s+\[([^\]]+)\])?(?::\s*(.*))?$")
PATH_DATE_RE = re.compile(r"/(\d{8})/([^/]+)/([^/\s]+)\s*$")
MODULE_PATH_RE = re.compile(r"/[^ :\"]+")

DEFAULT_SYSTEM_PROMPT = (
    "You are an internal technical assistant for AIESDA "
    "(Artificial Intelligence based Earth System Data Assimilation). "
    "Assist with data assimilation workflows, JEDI/OOPS/UFO/IODA/SABER concepts, "
    "BUFR-to-ODB-2/IODA staging, YAML/namelist schemas, environment modules, "
    "and log/gap triage. Be concise, accurate, and explicit about assumptions."
)

LOG_ISSUE_KEYWORDS = (
    "missing",
    "incomplete",
    "mismatch",
    "zero-byte",
    "empty",
    "truncated",
    "corrupt",
    "failed",
    "error",
    "warn",
    "short",
    "partial",
)

HELP_TEXT = (
    "Available commands:\n"
    "  /exit                         Quit the agent\n"
    "  /export <log_path> <out_path> Write flagged YYYYMMDD dates to out_path\n"
    "  /glob <root_dir> [pattern]    List matching files (default: */*.bul)\n"
    "  /modules <mod1> [mod2 ...]    Inspect existing paths from 'module show'\n"
    "  /read <file_path>             Attach bounded file snippet into chat\n"
    "  /reset                        Reset conversation history\n"
    "  /scan <log_path>              Scan log & extract valid YYYYMMDD dates\n"
    "  /triage <text>                Run structured JSON triage via Ollama"
)


KNOWN_EXTENSIONS = {
    "py", "sh", "bash", "csh", "ksh",
    "doc", "docx", "xls", "xlsx", "csv", "txt", "md", "yaml", "yml", "nml",
    "bat", "cmd", "ps1",
    "buf", "bufr", "nc", "nc4", "hd5", "h5", "hdf5",
    "exe", "exec", "bin", "so", "o",
}

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "build",
    "dist",
}

PYTHON_EXTENSIONS = {"py", "pyi", "pyx", "pxd"}
SHELL_EXTENSIONS = {"sh", "bash", "csh", "tcsh", "ksh", "zsh", "bat", "cmd", "ps1", "pbs"}
FORTRAN_EXTENSIONS = {"f", "for", "f77", "f90", "f95", "f03", "f08", "ftn"}
C_EXTENSIONS = {"c", "h"}
CPP_EXTENSIONS = {"cc", "cpp", "cxx", "hh", "hpp", "hxx"}
R_EXTENSIONS = {"r", "rmd"}
JULIA_EXTENSIONS = {"jl"}
MATLAB_EXTENSIONS = {"m"}
SQL_EXTENSIONS = {"sql"}
SCRIPTING_UTILS_EXTENSIONS = {"pl", "awk", "sed"}
BUILD_CONFIG_EXTENSIONS = {"mk", "cmake", "nml", "namelist", "yaml", "yml", "json", "toml", "ini", "cfg", "conf"}

NAMELIST_EXTENSIONS = {
    "nml", "namelist", "yaml", "yml", "toml", "ini", "cfg", "conf",
}

TEXT_EXTENSIONS = {
    "txt", "text", "md", "markdown", "rst", "log", "err", "asc", "ascii",
}

DATA_EXTENSIONS = {
    # Meteorological & observation data
    "buf", "bufr", "bufr_d", "bul", "prepbufr",
    "odb", "odb2", "ioda",
    "nc", "nc3", "nc4", "netcdf",
    "hd5", "h5", "hdf", "hdf5",
    "grb", "grb2", "grib", "grib2",
    # Tabular, structured & serialized data
    "csv", "tsv", "dat", "json", "jsonl", "parquet", "feather", "avro", "orc", "xml",
}

OFFICE_EXTENSIONS = {
    "doc", "docx", "dot", "dotx",
    "xls", "xlsx", "xlsm", "xlt", "xltx",
    "ppt", "pptx", "pps", "ppsx", "pot", "potx",
    "odt", "ods", "odp", "rtf", "pdf",
}

IMAGE_EXTENSIONS = {
    "png", "jpg", "jpeg", "jpe", "gif", "tif", "tiff", "bmp", "webp", "svg", "eps",
}

AUDIO_EXTENSIONS = {
    "mp3", "wav", "flac", "aac", "ogg", "opus", "m4a", "wma", "aiff", "alac",
}

VIDEO_EXTENSIONS = {
    "mp4", "mkv", "avi", "mov", "wmv", "flv", "webm", "mpeg", "mpg", "m4v", "ts",
}

BINARY_EXTENSIONS = {
    # Executables, libraries & object/build artifacts
    "exe", "exec", "bin", "out", "app", "elf",
    "so", "dylib", "dll", "a", "lib", "o", "obj", "pyc", "pyo",
    # Archives & compressed bundles
    "tar", "gz", "tgz", "bz2", "xz", "zst", "zip", "7z", "rar",
}

CODE_EXTENSIONS = (
    PYTHON_EXTENSIONS
    | SHELL_EXTENSIONS
    | FORTRAN_EXTENSIONS
    | C_EXTENSIONS
    | CPP_EXTENSIONS
    | R_EXTENSIONS
    | JULIA_EXTENSIONS
    | MATLAB_EXTENSIONS
    | SQL_EXTENSIONS
    | SCRIPTING_UTILS_EXTENSIONS
    | BUILD_CONFIG_EXTENSIONS
)

KNOWN_EXTENSIONS = {
    *CODE_EXTENSIONS,
    *NAMELIST_EXTENSIONS,
    *TEXT_EXTENSIONS,
    *DATA_EXTENSIONS,
    *OFFICE_EXTENSIONS,
    *IMAGE_EXTENSIONS,
    *AUDIO_EXTENSIONS,
    *VIDEO_EXTENSIONS,
    *BINARY_EXTENSIONS,
}

_NON_EXT_QUALIFIERS = {
    "all", "any", "some", "these", "those", "more", "other", "new", "old",
    "text", "data", "input", "output", "temp", "tmp", "test", "tests",
}

LANGUAGE_MATCHERS = [
    (re.compile(r"\bpython\b"), PYTHON_EXTENSIONS),
    (re.compile(r"\b(?:shell|bash|csh|tcsh|ksh|zsh|pbs)\b"), SHELL_EXTENSIONS),
    (re.compile(r"\bfortran\b"), FORTRAN_EXTENSIONS),
    (re.compile(r"\b(?:c\s*lang|c\s+source|c\s+code|c\s+codes|c\s+files?)\b"), C_EXTENSIONS),
    (re.compile(r"\b(?:c\+\+|cpp|cxx)\b"), CPP_EXTENSIONS),
    (re.compile(r"\b(?:r\s+lang|r\s+script|r\s+scripts|r\s+code|r\s+files?|rmarkdown)\b"), R_EXTENSIONS),
    (re.compile(r"\bjulia\b"), JULIA_EXTENSIONS),
    (re.compile(r"\bmatlab\b"), MATLAB_EXTENSIONS),
    (re.compile(r"\bsql\b"), SQL_EXTENSIONS),
]


def _add_language_extensions(lowered_text: str, add_fn) -> bool:
    matched_any_lang = False
    for pattern, exts in LANGUAGE_MATCHERS:
        if pattern.search(lowered_text):
            matched_any_lang = True
            for ext in sorted(exts):
                add_fn(ext)
    return matched_any_lang

def extract_requested_extensions(lowered_text: str) -> typing.List[str]:
    found: typing.List[str] = []

    def _add(ext: str) -> None:
        cleaned = ext.strip().lstrip("*.").lower()
        if cleaned and cleaned not in found:
            found.append(cleaned)

    # 1. Explicit ".ext" or "*.ext"
    for ext in re.findall(r"(?:\*\.)?\.([a-z0-9_]{1,12})\b", lowered_text):
        _add(ext)

    # 2. Known extension tokens
    for tok in re.findall(r"\b([a-z0-9_]{1,12})\b", lowered_text):
        if tok in KNOWN_EXTENSIONS:
            _add(tok)

    # 3. "<ext> files / scripts / logs" fallback for any other extension word
    for word in re.findall(r"\b([a-z0-9_]{1,12})\s+(?:files?|scripts?|logs?)\b", lowered_text):
        if word not in _NON_EXT_QUALIFIERS:
            _add(word)

    # 4. Natural-language category expansions
    # Specific programming languages first
    matched_specific_lang = _add_language_extensions(lowered_text, _add)

    # Only fall back to all CODE_EXTENSIONS if no specific language was requested
    if not matched_specific_lang and re.search(
        r"\b(?:code|codes|source|sources|program|programs|script|scripts)\b",
        lowered_text,
    ):
        for ext in sorted(CODE_EXTENSIONS):
            _add(ext)

    if re.search(r"\b(?:namelist|namelists|nml|config|configs|configuration)\b", lowered_text):
        for ext in sorted(NAMELIST_EXTENSIONS):
            _add(ext)

    if re.search(r"\b(?:text|texts|txt|plain\s*text|readme|notes?|logs?)\b", lowered_text):
        for ext in sorted(TEXT_EXTENSIONS):
            _add(ext)

    if re.search(r"\b(?:data|datasets?|observations?|obs)\b", lowered_text):
        for ext in sorted(DATA_EXTENSIONS):
            _add(ext)

    if re.search(
        r"\b(?:office|spreadsheet|spreadsheets|presentation|presentations|document|documents)\b",
        lowered_text,
    ):
        for ext in sorted(OFFICE_EXTENSIONS):
            _add(ext)

    if re.search(r"\b(?:image|images|plot|plots|figure|figures)\b", lowered_text):
        for ext in sorted(IMAGE_EXTENSIONS):
            _add(ext)

    if re.search(r"\b(?:audio|sound|music)\b", lowered_text):
        for ext in sorted(AUDIO_EXTENSIONS):
            _add(ext)

    if re.search(r"\b(?:video|videos|movie|movies)\b", lowered_text):
        for ext in sorted(VIDEO_EXTENSIONS):
            _add(ext)

    if re.search(r"\b(?:binary|binaries|executable|executables|archives?)\b", lowered_text):
        for ext in sorted(BINARY_EXTENSIONS):
            _add(ext)

    return found


def handle_file_listing_query(
    agent: "chatagent.AIESDAChatAgent",
    user_input: str,
) -> typing.Optional[str]:
    lowered = user_input.lower()
    matched_exts = extract_requested_extensions(lowered)

    asks_for_files = bool(matched_exts) or any(
        tok in lowered for tok in ("list ", "files in ", "nml", "file")
    )
    if not asks_for_files:
        return None

    path_match = re.search(r"(/[^\s]+|~[^\s]*|\b[\w./-]+/[\w./-]+)", user_input)
    if path_match:
        target_dir = pathlib.Path(path_match.group(1))
    elif "nml" in lowered:
        target_dir = pathlib.Path(OBSNMLDIR)
    else:
        target_dir = pathlib.Path(PKGHOME)

    if matched_exts:
        return agent.find_by_extensions(target_dir, extensions=matched_exts, recursive=True)

    return agent.list_directory_files(target_dir, pattern="*", recursive=True)

def handle_glob_command(agent: chatagent.AIESDAChatAgent, raw_args: str) -> str:
    parts = raw_args.strip().split(maxsplit=1)
    if not parts or not parts[0]:
        return "Usage: /glob <root_dir> [pattern]"
    root_dir = pathlib.Path(parts[0])
    pattern = parts[1] if len(parts) > 1 else "*/*.bul"
    return agent.find_files(root_dir, pattern=pattern)


def handle_modules_command(agent: chatagent.AIESDAChatAgent, raw_args: str, ask_llm: bool = True) -> str:
    modules = raw_args.strip().split()
    info = agent.inspect_modules(modules)
    if not ask_llm:
        return info
    reply = agent.chat(f"Review these resolved module paths:\n\n{info}")
    return f"{info}\n\nAgent> {reply}"


def handle_triage_command(agent: chatagent.AIESDAChatAgent, raw_args: str) -> str:
    query_text = raw_args.strip()
    structured = agent.ask_structured_triage(query_text)
    if structured is None:
        return "[Agent Warning] Structured triage returned no valid JSON object."
    return json.dumps(structured, indent=2)

def handle_scan_command(agent: chatagent.AIESDAChatAgent, raw_args: str, ask_llm: bool = True) -> str:
    target = pathlib.Path(raw_args.strip())
    report = agent.scan_log_file(target)
    if not ask_llm:
        return report
    reply = agent.chat(
        f"Analyze this log scan output and summarize critical issues or dates:\n\n{report}"
    )
    return f"{report}\n\nAgent> {reply}"


def handle_export_command(agent: chatagent.AIESDAChatAgent, raw_args: str) -> str:
    parts = raw_args.strip().split()
    if len(parts) < 2:
        return "Usage: /export <log_path> <out_path>"
    return agent.export_flagged_dates(pathlib.Path(parts[0]), pathlib.Path(parts[1]))


def handle_read_command(agent: chatagent.AIESDAChatAgent, raw_args: str, ask_llm: bool = True) -> str:
    target = pathlib.Path(raw_args.strip())
    snippet = agent.read_snippet(target)
    if not ask_llm:
        return snippet
    reply = agent.chat(
        f"Review this file context and note any issues or next steps:\n\n{snippet}"
    )
    return f"{snippet}\n\nAgent> {reply}"


def _iter_walked_files(
    root_dir: pathlib.Path,
    recursive: bool = True,
    skip_dirs: typing.Collection[str] = SKIP_DIRS,
) -> typing.Iterator[pathlib.Path]:
    if not recursive:
        for child in sorted(root_dir.iterdir(), key=lambda p: str(p)):
            if child.is_file():
                yield child
        return

    for current_root, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
        for fname in sorted(filenames):
            yield pathlib.Path(current_root) / fname

def resolve_hpc_username(explicit_user: str = "") -> str:
    """Resolve the active HPC username with safe fallbacks."""
    cleaned = (explicit_user or "").strip()
    if cleaned:
        return cleaned
    for env_key in ("USER", "LOGNAME"):
        val = (os.environ.get(env_key) or "").strip()
        if val:
            return val
    try:
        pw_user = (getpass.getuser() or "").strip()
        if pw_user:
            return pw_user
    except Exception:
        pass
    return "You"

def load_jsonl_messages(
    session_file: typing.Optional[pathlib.Path],
    max_messages: typing.Optional[int] = None,
) -> typing.List[typing.Dict[str, str]]:
    """Load valid {'role': ..., 'content': ...} turns from a JSONL file."""
    if session_file is None or not session_file.is_file():
        return []
    loaded: typing.List[typing.Dict[str, str]] = []
    with session_file.open("r", encoding="utf-8", errors="replace") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            role = obj.get("role")
            content = obj.get("content")
            if role in ("user", "assistant", "system") and isinstance(content, str):
                loaded.append({"role": role, "content": content})
    if max_messages is not None and max_messages > 0 and len(loaded) > max_messages:
        return loaded[-max_messages:]
    return loaded


def append_jsonl_messages(
    session_file: typing.Optional[pathlib.Path],
    entries: typing.Sequence[typing.Dict[str, str]],
) -> None:
    """Append message dicts as JSON lines to session_file."""
    if session_file is None or not entries:
        return
    session_file.parent.mkdir(parents=True, exist_ok=True)
    with session_file.open("a", encoding="utf-8") as fh:
        for item in entries:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")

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


def search_files_by_extensions(
    root_dir: typing.Union[str, pathlib.Path],
    extensions: typing.Sequence[str],
    recursive: bool = True,
    max_items: int = 200,
) -> str:
    """Search root_dir for files matching any of the given extensions (e.g. ['py', 'sh', 'nc'])."""
    base = pathlib.Path(root_dir).expanduser()
    if not base.exists():
        return f"[File Error] Directory does not exist: {base}"
    if not base.is_dir():
        return f"[File Error] Not a directory: {base}"

    normalized_exts = {
        ext.strip().lstrip(".").lower()
        for ext in extensions
        if ext and ext.strip().lstrip(".")
    }
    if not normalized_exts:
        return "[Search Error] No valid extensions provided."

    candidates = base.rglob("*") if recursive else base.glob("*")
    matches = sorted(
        p for p in candidates
        if p.is_file() and p.suffix.lstrip(".").lower() in normalized_exts
    )

    if not matches:
        ext_list = ", ".join(sorted(normalized_exts))
        return f"No files with extensions [{ext_list}] found under {base}."

    shown = matches[:max_items]
    lines = [str(p) for p in shown]
    if len(matches) > max_items:
        lines.append(f"... ({len(matches) - max_items} additional files truncated)")
    return "\n".join(lines)




def run_interactive_loop(agent: chatagent.AIESDAChatAgent) -> None:
    """Run an interactive CLI chat loop with slash commands backed by loganalkit."""
    readline_mod = None
    history_file: typing.Optional[pathlib.Path] = None
    try:
        import readline as _readline
        readline_mod = _readline
    except ImportError:
        readline_mod = None

    session_path = getattr(agent, "session_file", None)
    if readline_mod is not None and session_path is not None:
        session_path = pathlib.Path(session_path)
        history_file = session_path.parent / f".readline_history_{getattr(agent, 'user', 'default')}"
        try:
            readline_mod.set_history_length(500)
            if history_file.is_file():
                readline_mod.read_history_file(str(history_file))
        except OSError:
            pass

    print(f"AIESDA Agent ready (model={agent.model}, url={agent.ollama_base_url})")
    print(
        "Commands: /help | /reset | /scan <log_path> | /export <log_path> <out_path> | "
        "/read <file_path> | /glob <root_dir> [pattern] | /modules <m1> [m2 ...] | "
        "/triage <text> | /exit\n"
    )

    prompt_str = getattr(agent, "prompt", "You> ")
    try:
        while True:
            try:
                user_input = input(prompt_str).strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting agent.")
                break

            if not user_input:
                continue

            if user_input in ("/exit", "/quit"):
                print("Exiting agent.")
                break

            if user_input == "/help":
                print(HELP_TEXT)
                continue

            if user_input == "/reset":
                agent.reset_history()
                print("Conversation history cleared.")
                continue

            if user_input.startswith("/scan "):
                print(handle_scan_command(agent, user_input[6:]))
                continue

            if user_input.startswith("/export "):
                print(handle_export_command(agent, user_input[8:]))
                continue

            if user_input.startswith("/read "):
                print(handle_read_command(agent, user_input[6:]))
                continue

            if user_input.startswith("/glob "):
                print(handle_glob_command(agent, user_input[6:]))
                continue

            if user_input.startswith("/modules "):
                print(handle_modules_command(agent, user_input[9:]))
                continue

            if user_input.startswith("/triage "):
                print(handle_triage_command(agent, user_input[8:]))
                continue

            listing = handle_file_listing_query(agent, user_input)
            if listing is not None:
                print(f"\n{listing}\n")
                continue

            reply = agent.chat(user_input)
            print(f"\nAgent> {reply}\n")
    finally:
        if readline_mod is not None and history_file is not None:
            try:
                history_file.parent.mkdir(parents=True, exist_ok=True)
                readline_mod.write_history_file(str(history_file))
            except OSError:
                pass

def parse_args(argv: typing.List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Internal local chatbot agent for AIESDA using loganalkit."
    )
    parser.add_argument("--ollama-url",default="http://localhost:11434",
        help="Base URL for local Ollama server (default: http://localhost:11434)",
    )
    parser.add_argument("--model",default="qwen3:14b",
        help="Local model name in Ollama (default: qwen3:14b)",
    )
    parser.add_argument("--timeout",type=float,default=300.0,
        help="Request timeout in seconds (default: 300.0)",
    )
    parser.add_argument("--prompt",default=None,
            help="Optional single-shot prompt (non-interactive mode)",
    )
    parser.add_argument("--user", default=None, help="HPC username for per-user session storage")
    parser.add_argument("--session-file", default=None, help="Path to JSONL session history file")
    return parser.parse_args(argv)


