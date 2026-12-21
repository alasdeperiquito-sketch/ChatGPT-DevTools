from __future__ import annotations

import ast
from mcp.server.fastmcp import FastMCP

mcp = FastMCP(
    "ChatGPT DevTools",
    host="0.0.0.0",
    port=3000,
    stateless_http=True,
    json_response=True,
)


@mcp.tool()
def get_project_status() -> dict:
    """Return basic information about the ChatGPT DevTools service."""
    return {
        "name": "ChatGPT DevTools",
        "version": "0.1.0",
        "status": "online",
        "language": "Python",
        "tools": ["get_project_status", "inspect_python_code"],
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


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
