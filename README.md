# ChatGPT DevTools

A Python MCP server that provides programming-analysis tools and approval-gated GitHub file editing to compatible AI clients.

## Features

- Project status information.
- Static Python source inspection (does not execute submitted code).
- GitHub file-change previews with unified diffs.
- Explicit approval required before a proposed edit is committed to GitHub.
- Short-lived, signed approval tokens bound to the exact file version and proposed content.
- Repository allowlisting to limit which repositories the server can edit.
- MCP over Streamable HTTP.

## Requirements

- Python 3.11 or newer.
- A GitHub token with **Contents: Read and write** permission for only the repositories you intend to edit.
- Three server environment variables:
  - `GITHUB_TOKEN`: the GitHub token. Never put it in source code or commit it.
  - `GITHUB_ALLOWED_REPOS`: comma-separated allowlist, for example `owner/project-a,owner/project-b`.
  - `DEVTOOLS_APPROVAL_SECRET`: a random secret with at least 32 characters, used to sign approval tokens.

## Run locally

Create and activate a virtual environment, then install dependencies:

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

The MCP endpoint is `http://localhost:3000/mcp`.

Set the three environment variables in the server's environment before using the GitHub editing tools. Do not paste secrets into chat, source files, or GitHub commits.

## Safe GitHub editing workflow

1. The AI calls `preview_github_file_change` to retrieve the current file and prepare a diff. This tool does not write anything.
2. The AI shows the proposed diff and asks the user to review it.
3. Only after the user explicitly approves the exact proposal, the AI calls `apply_github_file_change` with the returned approval token and the exact confirmation phrase `APROBAR CAMBIOS`.
4. The server verifies the signed token, expiry, repository allowlist, and original file SHA before committing. If the file changed since the preview, the edit is rejected and must be previewed again.

Approval tokens expire after ten minutes. The editing tools currently update existing UTF-8 text files; they do not create or delete files.

## Safety

- Python inspection uses the AST and never executes submitted code.
- GitHub editing is restricted to repositories listed in `GITHUB_ALLOWED_REPOS`.
- Preview and apply are separate operations.
- The server checks that the file has not changed since the preview, preventing accidental overwrites.
- Use a dedicated, least-privilege GitHub token and keep all secrets in environment variables.
