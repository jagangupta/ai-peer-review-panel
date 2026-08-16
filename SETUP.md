# SETUP — paper-review skill

Everything needed to make the skill fully functional. Nothing here is required to *install* the skill
(copy the dir + restart); this is about the optional legs that make it stronger.

## 0. Quick capability check

| Capability | Check | If missing |
|---|---|---|
| Skill discoverable | ask "what skills do I have" / `/paper-review` | copy dir to `~/.claude/skills/paper-review`, restart |
| PDF extraction | `python -c "import pypdf"` | `pip install pypdf` (or use `pdftotext`) |
| Figure rasterization (vision leg) | `python -c "import fitz"` | `pip install pymupdf` (or `pdf2image`/Poppler) — optional; skips to text-only if absent |
| arXiv fallback | `python -c "import arxiv"` | `pip install arxiv` |
| Consensus connector | ask "search Consensus for X" | see §2 |
| alphaXiv connector | "list my alphaXiv library" | see §2 |
| `claude` CLI (CLI-mode reviewers) | `command -v claude` | optional — subagent fallback works without it |

## 1. Python dependencies

```bash
pip install pypdf arxiv        # PDF text + arXiv fallback search
pip install pymupdf            # rasterize PDF → PNGs for the figure/vision review leg (optional)
# optional: python-docx  (DOCX papers)   |   pandoc (DOCX→text)   |   pdf2image+Poppler (figure fallback)
```

### Windows gotcha (important)
- `python3` on Windows may resolve to a **Microsoft Store app-execution alias**, not your real interpreter.
  Invoke scripts with **`python`** (or an absolute path). Verify:
  `python -c "import arxiv, sys; print(sys.executable)"`.
- The arXiv Atom API **rate-limits hard (HTTP 429)** under concurrent/repeated hits — exactly what a
  reviewer panel produces. `arxiv` being importable but returning 429 is the *normal* failure, **not** a
  missing package. When 429s dominate, the **connectors** (§2) carry the literature lookup instead.

## 2. Connectors (Consensus + alphaXiv) — the primary literature source

These are **account-level MCP connectors**, called from the orchestrator (main thread). They are the
reason the enhanced run beats plain arXiv: no per-IP throttle, and two corpora (200M+ papers via
Consensus incl. Semantic Scholar/PubMed/Scopus/arXiv; alphaXiv for recent arXiv + your library).

**Set them up once (per account, not per repo):**

- **claude.ai (Claude Code on web/desktop):** Settings → **Connectors** → add **Consensus** and **alphaXiv**
  → complete each OAuth flow. They then appear as `mcp__…__search` (Consensus) and
  `mcp__…__discover_papers` / `list_library` / `get_paper_content` (alphaXiv).
- **Claude Code CLI:** add via `claude mcp add` (or the interactive `/mcp` menu) pointing at the connector's
  MCP endpoint, then authorize. Non-interactive sessions cannot run OAuth — do the auth once in an
  interactive session.

**Verify:** ask Claude *"search Consensus for LoRA gradient imbalance"* and *"list my alphaXiv library"*.
If either is unavailable, the skill degrades gracefully to whatever sources remain (it never hard-depends
on one connector).

> Note: connector tool IDs are per-account hashes (`mcp__<hash>__…`), so the skill locates them by
> capability ("a Consensus-style paper search", "an alphaXiv discover/library tool"), not by a fixed name.

## 3. Reviewer runtime — CLI vs subagent

The skill **tries the `claude` CLI first, falls back to Agent subagents.** You do not have to choose.
- **CLI present** (`command -v claude` succeeds): `scripts/spawn_reviewers.py` forks true-parallel
  `claude -p --model sonnet` subprocesses.
- **CLI absent** (common on desktop/web installs): reviewers run as **background Agent subagents**,
  parallel within an interactive Claude Code session. Same prompts, same outputs.

To enable CLI mode later: install the Claude Code CLI and ensure `claude` is on PATH.

## 4. Portability — using this in other repos

**Yes, as-is.** The skill is installed at the **user level** (`~/.claude/skills/paper-review`), so it is
available in *every* repository automatically — no per-repo install. The connectors are **account-level**,
also global. The only per-repo effect is where outputs land (default `./papers/<stem>/`, i.e. relative to
the repo you're working in). Nothing about the skill is tied to this repository.

For a project-scoped copy instead (e.g. to pin a version with a repo), symlink into
`<project>/.claude/skills/paper-review` — but the global install already covers all projects.
