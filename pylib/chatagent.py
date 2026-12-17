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

import agentkit
import argparse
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
    "  /scan <log_path>              Scan log & extract valid YYYYMMDD dates\n"
    "  /export <log_path> <out_path> Write flagged YYYYMMDD dates to out_path\n"
    "  /read <file_path>             Attach bounded file snippet into chat\n"
    "  /glob <root_dir> [pattern]    List matching files (default: */*.bul)\n"
    "  /modules <mod1> [mod2 ...]    Inspect existing paths from 'module show'\n"
    "  /triage <text>                Run structured JSON triage via Ollama\n"
    "  /reset                        Reset conversation history\n"
    "  /exit                         Quit the agent"
)


# ---------------------------------------------------------------------------
# Offline Local chatbot agent for AIESDA
# ---------------------------------------------------------------------------
class AIESDAChatAgent:
    """Multi-turn local chatbot agent that delegates parsing, I/O, and triage to loganalkit."""

    def __init__(
        self,
        ollama_base_url: str = "http://localhost:11434",
        model: str = "qwen3:14b",
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        timeout: float = 60.0,
    ) -> None:
        self.ollama_base_url = ollama_base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.history: typing.List[typing.Dict[str, str]] = [
            {"role": "system", "content": system_prompt}
        ]

    def reset_history(self) -> None:
        """Clear conversation turns while preserving the system prompt."""
        self.history = [self.history[0]]

    def scan_log_file(self, log_path: pathlib.Path, max_matches: int = 40) -> str:
        """Scan a log/report file using loganalkit helpers and extract valid YYYYMMDD dates."""
        if not log_path.exists() or not log_path.is_file():
            return f"[Tool Error] File not found: {log_path}"

        raw_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        valid_dates = collect_flagged_dates_from_lines(raw_lines, LOG_ISSUE_KEYWORDS)

        def _inspect_line(entry: typing.Tuple[int, str]) -> typing.Optional[str]:
            line_no, line = entry
            stripped = line.strip()
            if not stripped:
                return None
            slash_info = parse_slash_entry(stripped)
            path_info = parse_dated_path(stripped)
            kw_hit = contains_any_keyword(stripped, LOG_ISSUE_KEYWORDS)
            if slash_info or path_info or kw_hit:
                line_dates = filter_valid_calendar_dates(
                    extract_yyyymmdd_dates(stripped, unique=True)
                )
                date_tag = f" [dates={','.join(line_dates)}]" if line_dates else ""
                return f"L{line_no}{date_tag}: {stripped}"
            return None

        inspected, skipped = run_with_graceful_skip(
            enumerate(raw_lines, start=1),
            _inspect_line,
        )
        matched_lines = [item for item in inspected if item is not None][:max_matches]

        summary = [
            f"Log scan for {log_path} ({len(raw_lines)} lines read):",
            f"Matched issue lines : {len(matched_lines)} (showing up to {max_matches})",
            f"Skipped line errors : {len(skipped)}",
            f"Valid YYYYMMDD dates: {', '.join(valid_dates) if valid_dates else 'none'}",
        ]
        if matched_lines:
            summary.append("Sample matched lines:")
            summary.extend(f"  {entry}" for entry in matched_lines)
        return "\n".join(summary)

    def read_snippet(self, file_path: pathlib.Path, max_chars: int = 4000) -> str:
        """Read a bounded text snippet from a config, script, or diagnostic file."""
        if not file_path.exists() or not file_path.is_file():
            return f"[Tool Error] File not found: {file_path}"
        content = file_path.read_text(encoding="utf-8", errors="replace")
        if len(content) > max_chars:
            content = content[:max_chars] + f"\n... [truncated at {max_chars} chars]"
        return f"Contents of {file_path}:\n{content}"

    def find_files(self, root_dir: pathlib.Path, pattern: str = "*/*.bul") -> str:
        """Discover matching files under root_dir via loganalkit.iter_files_by_pattern."""
        matches = iter_files_by_pattern(root_dir, pattern=pattern)
        if not matches:
            return f"No files matched pattern '{pattern}' under {root_dir}."
        formatted = [f"Found {len(matches)} file(s) under {root_dir} ({pattern}):"]
        for path in matches[:50]:
            dated = parse_dated_path(str(path))
            if dated:
                formatted.append(
                    f"  {path} [date={dated['date']}, category={dated['category']}]"
                )
            else:
                formatted.append(f"  {path}")
        if len(matches) > 50:
            formatted.append(f"  ... ({len(matches) - 50} more)")
        return "\n".join(formatted)

    def inspect_modules(self, modules: typing.Sequence[str]) -> str:
        """Inspect existing filesystem paths exposed by environment modules."""
        paths = inspect_module_paths(modules)
        if not paths:
            return f"No existing paths resolved for modules: {', '.join(modules)}"
        lines = [f"Existing paths for modules ({', '.join(modules)}):"]
        lines.extend(f"  {p}" for p in paths)
        return "\n".join(lines)

    def export_flagged_dates(
        self,
        log_path: pathlib.Path,
        out_path: pathlib.Path,
    ) -> str:
        """Extract flagged YYYYMMDD dates from log_path and write them using loganalkit."""
        if not log_path.exists() or not log_path.is_file():
            return f"[Tool Error] Log file not found: {log_path}"
        raw_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        written = write_flagged_dates_file(out_path, raw_lines, LOG_ISSUE_KEYWORDS)
        dates = collect_flagged_dates_from_lines(raw_lines, LOG_ISSUE_KEYWORDS)
        return f"Wrote {len(dates)} flagged date(s) to {written}"

    def ask_structured_triage(self, text: str) -> typing.Optional[typing.Dict[str, typing.Any]]:
        """Query local Ollama for structured JSON triage using loganalkit.query_ollama_json."""
        generate_url = f"{self.ollama_base_url}/api/generate"
        prompt = (
            "Analyze the AIESDA log or diagnostic text below.\n"
            "Return ONLY a JSON object with keys:\n"
            '  "summary": string,\n'
            '  "flagged_dates": list of YYYYMMDD strings,\n'
            '  "recommended_action": string\n\n'
            f"Input:\n{text}"
        )
        parsed = query_ollama_json(
            ollama_url=generate_url,
            model=self.model,
            prompt=prompt,
            timeout=self.timeout,
        )
        if parsed is None:
            return None
        parsed["flagged_dates"] = filter_valid_calendar_dates(
            parsed.get("flagged_dates", [])
        )
        return parsed

    def chat(self, user_message: str) -> str:
        """Send user_message with conversation history to Ollama /api/chat and return reply."""
        user_turn = {"role": "user", "content": user_message}
        self.history.append(user_turn)

        endpoint = f"{self.ollama_base_url}/api/chat"
        payload = json.dumps(
            {
                "model": self.model,
                "messages": self.history,
                "stream": False,
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                assistant_text = data.get("message", {}).get("content", "").strip()
                if not assistant_text:
                    self.history.pop()
                    return "[Agent Warning] Empty response received from Ollama."
                assistant_turn = {"role": "assistant", "content": assistant_text}
                self.history.append(assistant_turn)
                agentkit.append_jsonl_messages(
                    getattr(self, "session_file", None),
                    [user_turn, assistant_turn],
                )
                return assistant_text
        except urllib.error.URLError as exc:
            self.history.pop()
            return f"[Connection Error] Could not reach Ollama at {endpoint}: {exc}"
        except (TimeoutError, ValueError, KeyError, TypeError) as exc:
            self.history.pop()
            return f"[Response Error] Failed to parse Ollama response: {exc}"

    def __init__(
        self,
        ollama_base_url: str = "http://localhost:11434",
        model: str = "qwen3:14b",
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        timeout: float = 60.0,
        user: typing.Optional[str] = None,
        session_file: typing.Optional[typing.Union[str, pathlib.Path]] = None,
    ) -> None:
        self.ollama_base_url = ollama_base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.user = agentkit.resolve_hpc_username(user or "")
        self.prompt = f"{self.user}> "
        self.session_file = pathlib.Path(session_file) if session_file else None

        system_msg = {"role": "system", "content": system_prompt}
        self.history: typing.List[typing.Dict[str, str]] = [system_msg]

        if self.session_file is not None:
            for prior in agentkit.load_jsonl_messages(self.session_file, max_messages=8):
                if prior.get("role") != "system":
                    self.history.append(prior)

    def reset_history(self) -> None:
        """Clear conversation turns while preserving the system prompt and resetting JSONL."""
        system_msg = self.history[0]
        self.history = [system_msg]
        if self.session_file is not None:
            self.session_file.parent.mkdir(parents=True, exist_ok=True)
            self.session_file.write_text("", encoding="utf-8")

    def list_directory_files(
        self,
        root_dir: typing.Union[str, pathlib.Path],
        pattern: str = "*",
        recursive: bool = True,
        max_items: int = 200,
    ) -> str:
        """List matching files under root_dir for grounded inspection."""
        base = pathlib.Path(root_dir).expanduser()
        if not base.exists():
            return f"[File Error] Directory does not exist: {base}"
        if not base.is_dir():
            return f"[File Error] Not a directory: {base}"

        matches = sorted(
            p for p in (base.rglob(pattern) if recursive else base.glob(pattern))
            if p.is_file()
        )
        if not matches:
            return f"No files matching '{pattern}' found in {base}."

        shown = matches[:max_items]
        lines = [str(p) for p in shown]
        if len(matches) > max_items:
            lines.append(f"... ({len(matches) - max_items} additional files truncated)")
        return "\n".join(lines)

    def find_by_extensions(
            self,
            root_dir: typing.Union[str, pathlib.Path],
            extensions: typing.Sequence[str],
            recursive: bool = True,
            max_items: int = 200,
            ) -> str:
        """Agent wrapper for searching files by extension under root_dir."""
        return agentkit.search_files_by_extensions(
                root_dir=root_dir,
                extensions=extensions,
                recursive=recursive,
                max_items=max_items,
                )



