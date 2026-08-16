# ai-peer-review-panel

A multi-agent academic **peer-review panel** you run as a [Claude Code](https://claude.ai/code) skill. Given a
paper (PDF / DOCX / text), it spawns an anonymized panel of independent reviewer subagents under NATO codenames,
grounds them in a **connector-collated prior-art brief**, adds a line-by-line **bibliography audit** and an
**ACL/ARR format check**, then synthesizes a **meta-review** with a machine-readable concerns table — Claude-only,
no extra API keys.

Ask *"peer review this paper"*, *"meta-review this PDF"*, or *"act as reviewer 2 on paper.pdf"*.

---

## Lineage & attribution (where this was forked from)

This project stands on two earlier works — please credit them:

```
poldrack/ai-peer-review                     original idea: N proprietary LLMs each write a review,
  (Russ Poldrack)                           then a meta-review is synthesized.
        |  adapted to Claude Code
        v
AlexWortega/ai-peer-review-skill            ported into a Claude Code SKILL (parallel Claude subagents
  (MIT (c) 2026 AlexWortega)                instead of 6 paid APIs); provides the base skill + MIT license.
        |  enhanced fork  <- THIS REPO
        v
ai-peer-review-panel                        the enhancements listed below, developed and calibrated while
  (this repo)                               red-teaming a real EMNLP/ARR submission (SA-LoRA).
```

- **Original concept:** [poldrack/ai-peer-review](https://github.com/poldrack/ai-peer-review) — multi-LLM
  reviews + meta-review.
- **Claude Code skill base + license:** [AlexWortega/ai-peer-review-skill](https://github.com/AlexWortega/ai-peer-review-skill)
  (MIT). This repo keeps that MIT license and copyright (see `LICENSE`).

## What this fork adds (our changes)

Everything below is what **this repo** contributes on top of the AlexWortega skill base:

1. **Connector-collated prior-art brief.** Before reviewers spawn, the orchestrator sweeps **Consensus +
   alphaXiv + arXiv** and collates real, retrievable references into `prior_art_brief.md`, injected into every
   reviewer and the bibliography check. (`SKILL.md` -> Enhancements; degrades gracefully if a connector is absent.)
2. **Distinct-lens reviewer assignment (diversity fix).** String-Seed-of-Thought alone let multiple reviewers
   collapse onto the same lens; each reviewer is now assigned a **distinct primary lens/axis** (claims-vs-evidence
   / novelty / ablations / statistics / ...) so the panel gives complementary coverage.
3. **Bibliography-audit subagent** (`prompts/bibliography_check.md`) — walks the reference list entry by entry
   (completeness, arXiv-vs-published, duplicates, in-text <-> bib consistency) and cross-checks the prior-art brief
   for missing must-cite baselines.
4. **ACL/ARR format-check subagent** (`prompts/format_check.md`) — checks venue compliance (ACL default; pass a
   venue name or a guidelines/LaTeX file to check against another).
5. **CLI-or-subagent runtime fork.** Tries `claude -p` subprocesses (`scripts/spawn_reviewers.py`, true OS-level
   parallelism); if no `claude` CLI is on PATH, falls back to **background Agent subagents**. Same prompts either way.
6. **Leak guard for AI-vs-human comparison.** When benchmarking the panel against real human reviews (e.g.
   OpenReview), human reviews are **never** passed to any subagent; the comparison is done in the orchestrator
   only, and every AI output is grepped for human-review tokens to prove zero leakage before trusting it.
7. **Figure / visualization review (vision leg).** `scripts/extract_figures.py` rasterizes the PDF to PNGs
   and a multimodal reviewer (`prompts/figure_review.md`) actually *looks* at the plots — flagging truncated
   axes, missing error bars, cherry-picked qualitative examples, colorblind-unsafe palettes, caption↔figure
   mismatches, and figure↔narrative misalignment. Degrades to text-only if no rasterizer is installed.
8. **Broader attack angles.** Reviewer lenses extended to include **visualization integrity** and
   **threats-to-validity / causal inference**, and lenses are now **assigned distinctly** across the panel
   (not left to the seed) so complementary angles are guaranteed; the coherence check gained a full
   **story-arc / contribution-delivery** audit.
9. **Calibration notes** from benchmarking the panel against a real OpenReview panel (`SKILL.md` -> Calibration):
   it matched the human meta-verdict, found issues the humans missed, and has documented blind spots — so it is
   positioned as a **high-recall first-pass reviewer a human then calibrates**, not a replacement.

## Install (as a Claude Code skill)

```bash
git clone <this-repo> ai-peer-review-panel
ln -s "$(pwd)/ai-peer-review-panel" ~/.claude/skills/paper-review   # user-level -> available in every repo
# (or copy: cp -r ai-peer-review-panel ~/.claude/skills/paper-review)
```

Restart the Claude Code session. Dependencies + connector setup: see [`SETUP.md`](SETUP.md). Deep workflow +
options: [`SKILL.md`](SKILL.md) and [`WORKFLOW.md`](WORKFLOW.md).

## Repo layout

```
SKILL.md          the skill definition Claude Code loads (workflow, options, rules)
WORKFLOW.md       step-by-step orchestration reference
SETUP.md          deps (pypdf, arxiv) + connector setup
README.md         this file
LICENSE           MIT (preserves AlexWortega's copyright; see below)
prompts/          reviewer.md, reviewer_alignment_forum.md, bibliography_check.md, format_check.md,
                  coherence_check.md, figure_review.md, dataset_declaration.md, metareview.md
scripts/          spawn_reviewers.py (CLI parallelism), arxiv_search.py (prior-art lookup),
                  extract_figures.py (rasterize PDF → PNGs for the vision leg)
```

## License

MIT — see [`LICENSE`](LICENSE). This repo preserves the upstream MIT license and copyright
(c) 2026 AlexWortega as required, and adds a copyright line for the enhancements in this fork. If you use this,
please also credit [poldrack/ai-peer-review](https://github.com/poldrack/ai-peer-review) and
[AlexWortega/ai-peer-review-skill](https://github.com/AlexWortega/ai-peer-review-skill).
