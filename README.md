# ChatGPT DevTools

A Python MCP server that exposes safe project utilities and programming-analysis tools to compatible AI clients.

## Features

- Project status information.
- Static Python source inspection (does not execute submitted code).
- MCP over Streamable HTTP.

## Run locally

Requires Python 3.11 or newer.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

The MCP endpoint is `http://localhost:3000/mcp`.

## Safety

The initial code-inspection tool parses source with Python's AST. It does not execute user-provided code or access project files.
