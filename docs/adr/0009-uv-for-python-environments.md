# ADR-0009: uv for Python environments and locking

- **Status:** Accepted
- **Date:** 2026-11-29
- **Deciders:** Ferdi
- **Phase(s):** cross-cutting

## Context

The pipeline needs reproducible environments on Windows laptops and in CI. The
Well-Architected Security MCP server is already launched with `uvx`.

## Decision

Use uv: `uv sync --all-extras` creates `.venv` from `pyproject.toml`, and `uv run` runs
commands. `uv.lock` is committed. Optional extras: `mcp`, `llm`, `aws`, `dev`.

## Consequences

- **Positive:** fast, reproducible installs; one tool for the project and the MCP servers.
- **Negative:** contributors need uv installed (`winget install astral-sh.uv`).
- **Risks:** a corporate package proxy. Configure `UV_INDEX_URL` or `[[tool.uv.index]]`.

## Alternatives considered

| Option | Why not |
|---|---|
| pip + venv | Slower; no lock file without extra tooling |
| Poetry | Heavier; uv already needed for `uvx` |

## Revisit when

The organisation mandates a different Python toolchain.
