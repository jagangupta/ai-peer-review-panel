# AI Peer Review — standard workflow (portable across all research projects)

This is the standing convention for AI peer review on any of our research papers. It is **repo-agnostic**:
the tooling is installed globally, so this doc describes *how we use it*, and can be copied verbatim into
any research repo.

## TL;DR

When someone says *"review this paper"* / *"peer review"* / *"meta-review this PDF"* / *"act as reviewer 2"*,
use the **`paper-review`** skill (Claude Code). It is the default for review requests — do not hand-roll a
review.

## What it is / where it lives

- Skill: `paper-review`, installed **user-level** at `~/.claude/skills/paper-review` → available in **every
  repo, no per-repo install**. README + `SETUP.md` live in that directory.
- It spawns an anonymized panel of independent reviewer subagents (distinct lenses), grounds them in a
  **connector-collated prior-art brief** (Consensus + alphaXiv + arXiv), runs a **bibliography audit** and an
  **ACL format check**, and synthesizes a **meta-review** with a concerns table.
- Enhanced fork of AlexWortega/ai-peer-review-skill → poldrack/ai-peer-review.

## Standard procedure

1. **Locate the paper** (PDF/DOCX/tex/text). Extract text (`pypdf`).
2. **Prior-art sweep** (orchestrator): Consensus + alphaXiv + arXiv → `prior_art_brief.md`. Collate all;
   don't rely on one. (arXiv 429s under load — lean on the connectors; see `SETUP.md`.)
3. **Reviewer runtime:** try `claude` CLI; if absent, use background Agent subagents (Sonnet). Both work.
4. **Panel:** ≥3 reviewers with **distinct assigned lenses** (claims-vs-evidence / novelty / ablations /
   visualization-integrity / validity / …) + bibliography subagent + ACL format subagent (**ACL is the
   default**; if the venue differs, pass the venue name or a guidelines/LaTeX file) + coherence subagent
   (story-arc + inconsistency) + **figure/vision subagent** (rasterize the PDF via `extract_figures.py`,
   then a multimodal reviewer looks at the plots — truncated axes, missing error bars, cherry-picked
   figures). The figure leg runs in the orchestrator/multimodal subagent, not the text `claude -p` path.
5. **Meta-review in the main thread** (never a subagent). Emit `meta_review.md`, `concerns_table.csv`,
   `results.json`.

### Output convention (keep consistent across projects)

```
paper_feedback/ai_reviews/<run-label>_v<n>_<YYYYMMDD_HHMMSS>/
    RUN_META.md  prior_art_brief.md  review_*.md  bibliography_check.md
    format_check_acl.md  meta_review.md  concerns_table.csv  results.json
```
Version + timestamp every run so results stay tied to when/how they were produced.

## Leak guard (mandatory when comparing to real reviews)

If you also compare the AI review against **actual human reviews** (e.g. OpenReview):
- **Never** pass the human reviews to any subagent. Reviewers see only the paper (+ prior-art brief).
- Do the AI↔human comparison in the **main thread only**, after the AI reviews are finalized.
- **Verify no leak**: grep every AI output for human-review tokens (reviewer IDs, `Soundness:`,
  `Metareview`, venue score strings) → must be zero hits before trusting the comparison.

## Calibration notes (from the SA-LoRA reference run)

The enhanced AI panel, benchmarked against the real OpenReview panel on SA-LoRA:
- **Matched the human meta-verdict** (Major revision) and was **more specific** (exact deltas, real arXiv IDs)
  and **more internally consistent** than the human spread.
- **Found real issues the humans missed** (clip-bounds-vs-mechanism control; hyperparameter leakage on dev
  sets; a duplicated ablation row; a software-version integrity bug).
- **Missed** one mechanism-level concern the humans caught (optimizer semantics of the freeze under AdamW),
  under-weighted the paper's genuine strength (seed stability), and lacks venue/editorial calibration.
- **Use as a high-recall first-pass reviewer that a human then calibrates** — not a replacement for human
  judgment on significance/venue.

Reference artifacts: `paper_feedback/ai_reviews/baseline_v1_*` (before), `enhanced_v2_*` (after),
`COMPARISON_baseline_vs_enhanced.md`, `COMPARISON_ai_vs_human.md`.

## Portability checklist for a new repo

- [x] Nothing to install — skill + connectors are global.
- [ ] `pip install pypdf arxiv` in the env if not already present.
- [ ] Confirm connectors respond (`SETUP.md` §2).
- [ ] Create `paper_feedback/ai_reviews/` and follow the output convention above.
