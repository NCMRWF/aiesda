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


# ---------------------------------------------------------------------------
# Offline Local chatbot agent class for AIESDA
# ---------------------------------------------------------------------------
class AIESDAChatAgent:

    def _resolve_search_needle(self, raw_term: str) -> str:
        cleaned = raw_term.strip().lower()
        if cleaned == "username":
            return agentkit.resolve_hpc_username()
        return raw_term

    def _extract_search_term(self, lowered_text: str) -> typing.Optional[str]:
        for pat in agentkit.SEARCH_TERM_PATTERNS:
            m = pat.search(lowered_text)
            if m:
                term = m.group(1).strip("'\"")
                if term not in {"the", "a", "an", "any", "this", "that", "it", "file", "files"}:
                    return term
        return None

    def handle_content_search_query(self, user_input: str) -> typing.Optional[str]:
        lowered = user_input.lower()
        if not agentkit.CONTENT_SEARCH_RE.search(lowered):
            return None

        term = self._extract_search_term(lowered)
        if not term:
            return None

        needle = self._resolve_search_needle(term)
        path_match = re.search(r"(/[^\s]+|~[^\s]*|\b[\w./-]+/[\w./-]+)", user_input)
        if path_match:
            target_dir = pathlib.Path(path_match.group(1)).expanduser()
        elif "nml" in lowered:
            target_dir = pathlib.Path(OBSNMLDIR)
        else:
            target_dir = pathlib.Path(PKGHOME)

        return agentkit.search_file_contents(target_dir, needle=needle)

    def handle_file_listing_query(self, user_input: str) -> typing.Optional[str]:
        lowered = user_input.lower()
        if agentkit._CONTENT_SEARCH_RE.search(lowered):
            return None
        matched_exts = self.extract_requested_extensions(lowered)

        asks_for_files = bool(matched_exts) or any(
            tok in lowered for tok in ("list ", "files in ", "nml", "file")
        )
        if not asks_for_files:
            return None

        path_match = re.search(r"(/[^\s]+|~[^\s]*|\b[\w./-]+/[\w./-]+)", user_input)
        if path_match:
            target_dir = pathlib.Path(path_match.group(1)).expanduser()
        elif "nml" in lowered:
            target_dir = pathlib.Path(OBSNMLDIR)
        else:
            target_dir = pathlib.Path(PKGHOME)

        if matched_exts:
            return self.find_by_extensions(target_dir, extensions=matched_exts, recursive=True)

        return self.list_directory_files(target_dir, pattern="*", recursive=True)

    def handle_glob_command(self, raw_args: str) -> str:
        parts = raw_args.strip().split(maxsplit=1)
        if not parts or not parts[0]:
            return "Usage: /glob <root_dir> [pattern]"
        root_dir = pathlib.Path(parts[0]).expanduser()
        pattern = parts[1] if len(parts) > 1 else "*/*.bul"
        return self.find_files(root_dir, pattern=pattern)

    def handle_modules_command(self, raw_args: str, ask_llm: bool = True) -> str:
        modules = raw_args.strip().split()
        info = self.inspect_modules(modules)
        if not ask_llm:
            return info
        reply = self.chat(f"Review these resolved module paths:\n\n{info}")
        return f"{info}\n\nAgent> {reply}"

    def handle_triage_command(self, raw_args: str) -> str:
        query_text = raw_args.strip()
        structured = self.ask_structured_triage(query_text)
        if structured is None:
            return "[Agent Warning] Structured triage returned no valid JSON object."
        return json.dumps(structured, indent=2)

    def handle_scan_command(self, raw_args: str, ask_llm: bool = True) -> str:
        target = pathlib.Path(raw_args.strip()).expanduser()
        report = self.scan_log_file(target)
        if not ask_llm:
            return report
        reply = self.chat(
            f"Analyze this log scan output and summarize critical issues or dates:\n\n{report}"
        )
        return f"{report}\n\nAgent> {reply}"

    def handle_export_command(self, raw_args: str) -> str:
        parts = raw_args.strip().split()
        if len(parts) < 2:
            return "Usage: /export <log_path> <out_path>"
        return self.export_flagged_dates(
            pathlib.Path(parts[0]).expanduser(),
            pathlib.Path(parts[1]).expanduser(),
        )

    def handle_read_command(self, raw_args: str, ask_llm: bool = True) -> str:
        target = pathlib.Path(raw_args.strip()).expanduser()
        snippet = self.read_snippet(target)
        if not ask_llm:
            return snippet
        reply = self.chat(
            f"Review this file context and note any issues or next steps:\n\n{snippet}"
        )
        return f"{snippet}\n\nAgent> {reply}"




    def reset_history(self) -> None:
        self.history = [self.history[0]]

    def scan_log_file(self, log_path: pathlib.Path, max_matches: int = 40) -> str:
        if not log_path.exists() or not log_path.is_file():
            return f"[Tool Error] File not found: {log_path}"

        raw_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        valid_dates = collect_flagged_dates_from_lines(raw_lines, agentkit.LOG_ISSUE_KEYWORDS)

        def _inspect_line(entry: typing.Tuple[int, str]) -> typing.Optional[str]:
            line_no, line = entry
            stripped = line.strip()
            if not stripped:
                return None
            slash_info = parse_slash_entry(stripped)
            path_info = parse_dated_path(stripped)
            kw_hit = contains_any_keyword(stripped, agentkit.LOG_ISSUE_KEYWORDS)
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
        if not file_path.exists() or not file_path.is_file():
            return f"[Tool Error] File not found: {file_path}"
        content = file_path.read_text(encoding="utf-8", errors="replace")
        if len(content) > max_chars:
            content = content[:max_chars] + f"\n... [truncated at {max_chars} chars]"
        return f"Contents of {file_path}:\n{content}"

    def find_files(self, root_dir: pathlib.Path, pattern: str = "*/*.bul") -> str:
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
        if not log_path.exists() or not log_path.is_file():
            return f"[Tool Error] Log file not found: {log_path}"
        raw_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        written = write_flagged_dates_file(out_path, raw_lines, agentkit.LOG_ISSUE_KEYWORDS)
        dates = collect_flagged_dates_from_lines(raw_lines, agentkit.LOG_ISSUE_KEYWORDS)
        return f"Wrote {len(dates)} flagged date(s) to {written}"

    def ask_structured_triage(self, text: str) -> typing.Optional[typing.Dict[str, typing.Any]]:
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
        system_prompt: str = agentkit.DEFAULT_SYSTEM_PROMPT,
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
        system_msg = self.history[0]
        self.history = [system_msg]
        if self.session_file is not None:
            self.session_file.parent.mkdir(parents=True, exist_ok=True)
            self.session_file.write_text("", encoding="utf-8")


    def find_by_extensions(
            self,
            root_dir: typing.Union[str, pathlib.Path],
            extensions: typing.Sequence[str],
            recursive: bool = True,
            max_items: int = 200,
            ) -> str:
        return agentkit.search_files_by_extensions(
                root_dir=root_dir,
                extensions=extensions,
                recursive=recursive,
                max_items=max_items,
                )

    def list_directory_files(
        self,
        root_dir: typing.Union[str, pathlib.Path],
        pattern: str = "*",
        recursive: bool = True,
        max_items: int = 200,
        include_hidden: bool = False,
    ) -> str:
        base = pathlib.Path(root_dir).expanduser()
        if not base.exists():
            return f"[File Error] Directory does not exist: {base}"
        if not base.is_dir():
            return f"[File Error] Not a directory: {base}"

        def _is_hidden(path: pathlib.Path) -> bool:
            if include_hidden:
                return False
            try:
                rel_parts = path.relative_to(base).parts
            except ValueError:
                rel_parts = (path.name,)
            return any(part.startswith(".") for part in rel_parts)

        raw_matches = base.rglob(pattern) if recursive else base.glob(pattern)
        matches = sorted(
            p for p in raw_matches
            if p.is_file() and not _is_hidden(p)
        )
        if not matches:
            return f"No files matching '{pattern}' found in {base}."

        shown = matches[:max_items]
        lines = [str(p) for p in shown]
        if len(matches) > max_items:
            lines.append(f"... ({len(matches) - max_items} additional files truncated)")
        return "\n".join(lines)


    @staticmethod
    def parse_args(argv: typing.List[str]) -> argparse.Namespace:
        parser = argparse.ArgumentParser(
            description="Internal local chatbot agent for AIESDA."
        )
        parser.add_argument(
            "--ollama-url",
            default="http://localhost:11434",
            help="Base URL for local Ollama server (default: http://localhost:11434)",
        )
        parser.add_argument(
            "--model",
            default="qwen3:14b",
            help="Local model name in Ollama (default: qwen3:14b)",
        )
        parser.add_argument(
            "--timeout",
            type=float,
            default=300.0,
            help="Request timeout in seconds (default: 300.0)",
        )
        parser.add_argument(
            "--prompt",
            default=None,
            help="Optional single-shot prompt (non-interactive mode)",
        )
        parser.add_argument(
            "--user",
            default=None,
            help="HPC username for per-user session storage",
        )
        parser.add_argument(
            "--session-file",
            default=None,
            help="Path to JSONL session history file",
        )
        return parser.parse_args(argv)

    def run_interactive_loop(self) -> None:
        """Run an interactive CLI chat loop with slash commands on this agent."""
        readline_mod = None
        history_file: typing.Optional[pathlib.Path] = None
        try:
            import readline as _readline
            readline_mod = _readline
        except ImportError:
            readline_mod = None

        session_path = getattr(self, "session_file", None)
        if readline_mod is not None and session_path is not None:
            session_path = pathlib.Path(session_path)
            history_file = session_path.parent / f".readline_history_{getattr(self, 'user', 'default')}"
            try:
                readline_mod.set_history_length(500)
                if history_file.is_file():
                    readline_mod.read_history_file(str(history_file))
            except OSError:
                pass

        print(f"AIESDA Agent ready (model={self.model}, url={self.ollama_base_url})")
        print(
            "Commands: /help | /reset | /scan <log_path> | /export <log_path> <out_path> | "
            "/read <file_path> | /glob <root_dir> [pattern] | /modules <m1> [m2 ...] | "
            "/triage <text> | /exit\n"
        )

        prompt_str = getattr(self, "prompt", "You> ")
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
                    self.reset_history()
                    print("Conversation history cleared.")
                    continue

                if user_input.startswith("/scan "):
                    print(self.handle_scan_command(user_input[6:]))
                    continue

                if user_input.startswith("/export "):
                    print(self.handle_export_command(user_input[8:]))
                    continue

                if user_input.startswith("/read "):
                    print(self.handle_read_command(user_input[6:]))
                    continue

                if user_input.startswith("/glob "):
                    print(self.handle_glob_command(user_input[6:]))
                    continue

                if user_input.startswith("/modules "):
                    print(self.handle_modules_command(user_input[9:]))
                    continue

                if user_input.startswith("/triage "):
                    print(self.handle_triage_command(user_input[8:]))
                    continue

                content_match = self.handle_content_search_query(user_input)
                if content_match is not None:
                    print(f"\n{content_match}\n")
                    continue

                listing = self.handle_file_listing_query(user_input)
                if listing is not None:
                    print(f"\n{listing}\n")
                    continue

                reply = self.chat(user_input)
                print(f"\nAgent> {reply}\n")
        finally:
            if readline_mod is not None and history_file is not None:
                try:
                    history_file.parent.mkdir(parents=True, exist_ok=True)
                    readline_mod.write_history_file(str(history_file))
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# End of class AIESDAChatAgent (chatbot agent class for AIESDA)
# ---------------------------------------------------------------------------
parse_args = AIESDAChatAgent.parse_args
run_interactive_loop = AIESDAChatAgent.run_interactive_loop
