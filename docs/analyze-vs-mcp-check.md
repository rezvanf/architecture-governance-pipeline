# `analyze` vs `mcp-check`: which one do I run?

Short answer: **run `analyze` to review a design. Run `mcp-check` only when you need
to check the connection to AWS.**

## The analogy

Think of the AWS Knowledge MCP server as an **expert you phone for advice**.

- **`mcp-check` tests the phone line.** You dial the expert, check they pick up, see
  what they can help with, and ask one sample question. It tells you nothing about
  your design. It only tells you whether the connection works.
- **`analyze` is the actual job: it reviews your design document.** On its own, it
  checks the design against your company's rulebook (`rules/custom/`). With `--llm`,
  it also phones the AWS expert for advice and gets Claude to combine the two into a review.

## When to use which

| Situation | Run |
|---|---|
| You have a design to review | `analyze` |
| You want Claude and live AWS guidance in the review | `analyze --llm` |
| First-time setup on a new machine | `mcp-check` |
| You changed `config/aggregator.yaml` | `mcp-check` |
| `analyze --llm` seems to be missing AWS guidance | `mcp-check`, to see whether the connection is the problem |

If `mcp-check` fails, `analyze` **still works**. It just reviews against your own rules
(plus Claude's general knowledge with `--llm`), without live AWS advice. That's why it's
worth checking the line once before relying on `analyze --llm`.

## Side by side

| | `mcp-check` | `analyze` |
|---|---|---|
| **Question it answers** | Can we reach the AWS servers, and what do they return? | Does this design meet our standards? |
| **Input** | A topic (e.g. `rds`) and a pillar | Your design document (Markdown) |
| **What it does** | Connects, lists the server's tools, runs one sample search | Parses the design and checks it against `rules/custom/`; with `--llm`, adds live AWS guidance and asks Claude for extra findings |
| **Contacts AWS** | Always | Only with `--llm` (and not with `--offline`) |
| **Uses Claude** | No | Only with `--llm` |
| **Output** | Connection and tools report (terminal, or Markdown with `-o`) | Risk profile: pass/fail, score per pillar, findings with fixes (JSON) |
| **Exit code 1 means** | A server failed to connect or returned nothing | The design has high or critical findings |
| **How often** | Once at setup, then only when troubleshooting | Every time you review a design |

## Examples

```bash
# Check the line to AWS, and save the result as a Markdown report
uv run govern mcp-check --query rds --pillar reliability -o reports/mcp-check.md

# Review a design against our rules only (fast, no network, same result every time)
uv run govern analyze examples/sample-design.md

# Full review: our rules + live AWS guidance + Claude (uses your Claude Code login)
uv run govern analyze examples/sample-design.md --llm --pillars security,reliability
```

## How the pieces fit

```mermaid
flowchart LR
    D[Design document] --> A[govern analyze]
    R[(Our rules<br/>rules/custom/)] --> A
    A -->|with --llm| B[Combined baseline]
    K[AWS Knowledge MCP server] --> B
    B --> C[Claude]
    C --> P[Risk profile]
    A --> P
    M[govern mcp-check] -.->|tests this connection only| K
```
