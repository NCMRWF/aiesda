#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Wed Dec 16 12:18:39 2026

@author: gibies
"""

import os
import sys

CURR_PATH = os.path.dirname(os.path.abspath(__file__))
PKGHOME = os.path.dirname(CURR_PATH)
OBSLIBDIR = os.environ.get("OBSLIBDIR", os.path.join(PKGHOME, "pylib"))
OBSDICDIR = os.environ.get("OBSDICDIR", os.path.join(PKGHOME, "pydic"))
OBSNMLDIR = os.environ.get("OBSNMLDIR", os.path.join(PKGHOME, "nml"))

for path in (OBSLIBDIR, OBSDICDIR, OBSNMLDIR):
    if path not in sys.path:
        sys.path.append(path)

import agentkit
import chatagent
"""CLI runner in jobs/ for the AIESDA agent using only loganalkit."""

def main(argv: agentkit.typing.Optional[agentkit.typing.List[str]] = None) -> None:
    args = agentkit.parse_args(agentkit.sys.argv[1:] if argv is None else argv)
    agent = chatagent.AIESDAChatAgent(
        ollama_base_url=args.ollama_url,
        model=args.model,
        timeout=args.timeout,
        user=args.user,
        session_file=args.session_file,
    )
    if args.prompt:
        print(agent.chat(args.prompt))
    else:
        agentkit.run_interactive_loop(agent)






if __name__ == "__main__":
    main()


