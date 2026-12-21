from __future__ import annotations

import ast
import binascii
import base64
import difflib
import hashlib
import hmac
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse

mcp = FastMCP(
    "ChatGPT DevTools",
    host="0.0.0.0",
    port=int(os.environ.get("PORT", "3000")),
    stateless_http=True,
    json_response=True,
)

GITHUB_API = "https://api.github.com"
TOKEN_TTL_SECONDS = 600


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Require a private bearer token for every route except the health check."""

    async def dispatch(self, request: StarletteRequest, call_next):
        if request.url.path == "/healthz":
            return JSONResponse({"status": "ok"})
        expected = os.environ.get("DEVTOOLS_API_TOKEN", "")
        supplied = request.headers.get("authorization", "")
        if not expected or not hmac.compare_digest(supplied, f"Bearer {expected}"):
            return JSONResponse(
                {"error": "unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        return await call_next(request)


def create_app():
    """Create the MCP HTTP app with bearer-token protection."""
    app = mcp.streamable_http_app()
    app.add_middleware(BearerAuthMiddleware)
    return app


def _github_request(method: str, url: str, payload: dict | None = None) -> dict:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise ValueError("GITHUB_TOKEN is not configured on the server.")

    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "ChatGPT-DevTools",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ValueError(f"GitHub API returned HTTP {exc.code}: {detail[:500]}") from exc
    except (URLError, TimeoutError) as exc:
        raise ValueError(f"Could not reach GitHub: {exc}") from exc


def _validate_target(repository: str, path: str) -> None:
    allowed = {
        item.strip()
        for item in os.environ.get("GITHUB_ALLOWED_REPOS", "").split(",")
        if item.strip()
    }
    if not allowed:
        raise ValueError("Configure GITHUB_ALLOWED_REPOS with explicitly allowed owner/repo names.")
    if repository not in allowed:
        raise ValueError("This repository is not in GITHUB_ALLOWED_REPOS.")
    parts = path.split("/")
    if not path or path.startswith("/") or any(part in {"", ".", ".."} for part in parts):
        raise ValueError("The file path is invalid.")


def _approval_secret() -> bytes:
    secret = os.environ.get("DEVTOOLS_APPROVAL_SECRET")
    if not secret or len(secret) < 32:
        raise ValueError("Set DEVTOOLS_APPROVAL_SECRET to a random secret of at least 32 characters.")
    return secret.encode("utf-8")


def _make_approval_token(data: dict) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).decode("ascii").rstrip("=")
    signature = hmac.new(_approval_secret(), payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def _read_approval_token(token: str) -> dict:
    try:
        payload, signature = token.rsplit(".", 1)
        expected = hmac.new(
            _approval_secret(), payload.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Approval token signature is invalid.")
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except (ValueError, KeyError, json.JSONDecodeError, binascii.Error) as exc:
        raise ValueError("Approval token is invalid.") from exc

    if int(data.get("expires_at", 0)) < int(time.time()):
        raise ValueError("Approval token expired. Create a new preview.")
    return data


def _file_url(repository: str, path: str) -> str:
    return f"{GITHUB_API}/repos/{repository}/contents/{quote(path, safe='/')}"


@mcp.tool()
def get_project_status() -> dict:
    """Return basic information about the ChatGPT DevTools service."""
    return {
        "name": "ChatGPT DevTools",
        "version": "0.2.0",
        "status": "online",
        "language": "Python",
        "tools": [
            "get_project_status",
            "inspect_python_code",
            "preview_github_file_change",
            "apply_github_file_change",
        ],
    }


@mcp.tool()
def inspect_python_code(code: str) -> dict:
    """Statically inspect Python source without executing it."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {
            "valid": False,
            "error": exc.msg,
            "line": exc.lineno,
            "column": exc.offset,
        }

    functions = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    classes = [
        node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
    ]
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)

    return {
        "valid": True,
        "functions": sorted(set(functions)),
        "classes": sorted(set(classes)),
        "imports": sorted(set(imports)),
        "message": "Python syntax is valid.",
    }


@mcp.tool()
def preview_github_file_change(
    repository: str,
    path: str,
    new_content: str,
    commit_message: str,
) -> dict:
    """Prepare a GitHub file edit and return a diff plus a short-lived approval token.

    This tool never writes to GitHub. Show the diff to the user and wait for an
    explicit approval before calling apply_github_file_change. The approval token
    expires after ten minutes and is bound to this exact repository, path, content,
    and current file version.
    """
    _validate_target(repository, path)
    if not commit_message.strip():
        raise ValueError("A commit message is required.")

    current = _github_request("GET", _file_url(repository, path))
    if current.get("type") != "file" or not current.get("sha"):
        raise ValueError("The requested GitHub path is not a regular file.")
    old_content = base64.b64decode(current["content"]).decode("utf-8")

    diff = "".join(
        difflib.unified_diff(
            old_content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
    )
    proposal_id = hashlib.sha256(
        f"{repository}:{path}:{current['sha']}:{new_content}".encode("utf-8")
    ).hexdigest()[:12].upper()
    token = _make_approval_token(
        {
            "repository": repository,
            "path": path,
            "content": new_content,
            "commit_message": commit_message.strip(),
            "blob_sha": current["sha"],
            "proposal_id": proposal_id,
            "expires_at": int(time.time()) + TOKEN_TTL_SECONDS,
        }
    )
    return {
        "status": "preview_only",
        "proposal_id": proposal_id,
        "repository": repository,
        "path": path,
        "diff": diff or "(No changes detected.)",
        "expires_in_seconds": TOKEN_TTL_SECONDS,
        "approval_token": token,
        "next_step": "Show the diff. Only after the user explicitly approves, call apply_github_file_change with this token and confirmation='APROBAR CAMBIOS'.",
    }


@mcp.tool()
def apply_github_file_change(approval_token: str, confirmation: str) -> dict:
    """Apply one previously previewed GitHub file edit.

    IMPORTANT: Call this only after the user has explicitly approved the exact
    preview. The user must provide the exact confirmation phrase 'APROBAR CAMBIOS'.
    Never infer approval from a request to preview, suggest, or prepare changes.
    """
    if confirmation != "APROBAR CAMBIOS":
        raise ValueError("The exact user confirmation phrase is required.")

    proposal = _read_approval_token(approval_token)
    repository = proposal["repository"]
    path = proposal["path"]
    _validate_target(repository, path)

    current = _github_request("GET", _file_url(repository, path))
    if current.get("sha") != proposal["blob_sha"]:
        raise ValueError("The GitHub file changed after the preview. Create a fresh preview.")

    result = _github_request(
        "PUT",
        _file_url(repository, path),
        {
            "message": proposal["commit_message"],
            "content": base64.b64encode(proposal["content"].encode("utf-8")).decode("ascii"),
            "sha": proposal["blob_sha"],
        },
    )
    return {
        "status": "applied",
        "proposal_id": proposal["proposal_id"],
        "repository": repository,
        "path": path,
        "commit_sha": result.get("commit", {}).get("sha"),
        "html_url": result.get("content", {}).get("html_url"),
    }


if __name__ == "__main__":
    if not os.environ.get("DEVTOOLS_API_TOKEN"):
        raise RuntimeError("DEVTOOLS_API_TOKEN must be configured before starting the server.")
    uvicorn.run(
        create_app(),
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "3000")),
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
