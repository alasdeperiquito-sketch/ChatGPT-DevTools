# ChatGPT DevTools

A Python MCP server with static code inspection and approval-gated GitHub file editing.

## Features

- Project status information.
- Static Python source inspection (submitted code is never executed).
- GitHub file-change previews with unified diffs.
- Explicit user approval required before a proposed edit is committed.
- Short-lived, signed approval tokens bound to the exact file version and proposed content.
- Repository allowlisting.
- Bearer-token authentication for the hosted MCP endpoint.
- Render Blueprint for deployment in Frankfurt.

## Local requirements

- Python 3.11 or newer.
- A GitHub token with Contents: Read and write permission for only the repositories you intend to edit.
- Environment variables:
  - `GITHUB_TOKEN`: GitHub credential; never commit it.
  - `GITHUB_ALLOWED_REPOS`: comma-separated allowlist, e.g. `owner/repo`.
  - `DEVTOOLS_API_TOKEN`: private bearer token required by all MCP HTTP requests.
  - `DEVTOOLS_APPROVAL_SECRET`: random secret of at least 32 characters used to sign approval tokens.

## Run locally

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

The MCP endpoint is `http://localhost:3000/mcp`. Send the header `Authorization: Bearer YOUR_DEVTOOLS_API_TOKEN` with MCP requests. The health endpoint `/healthz` is intentionally public for the hosting platform's health check and exposes no project data.

## Render deployment

The root `render.yaml` defines a free web service in Frankfurt. It generates `DEVTOOLS_API_TOKEN` and `DEVTOOLS_APPROVAL_SECRET` on Render. During the first Blueprint setup, Render will ask for `GITHUB_TOKEN`; enter it only in Render's secure environment-variable prompt. Do not paste it into chat or commit it to GitHub.

The GitHub token should be fine-grained and restricted to the repository listed in `GITHUB_ALLOWED_REPOS`, with Contents read/write permission only.

## Safe GitHub editing workflow

1. Call `preview_github_file_change` to retrieve the current file and prepare a diff. This tool does not write anything.
2. Show the proposed diff and ask the user to review it.
3. Only after the user explicitly approves the exact proposal, call `apply_github_file_change` with the returned approval token and the exact confirmation phrase `APROBAR CAMBIOS`.
4. The server verifies the token signature, expiry, repository allowlist, and original file SHA before committing. If the file changed since preview, the edit is rejected.

Approval tokens expire after ten minutes. Editing currently updates existing UTF-8 text files; it does not create or delete files.

## Security notes

- The MCP endpoint requires a bearer token. Only `/healthz` is public.
- Python inspection uses the AST and never executes submitted code.
- GitHub editing is restricted to the configured repository allowlist.
- Preview and apply are separate operations.
- Keep all credentials in Render environment variables or another secret manager.
