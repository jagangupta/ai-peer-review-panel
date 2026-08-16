"""Spawn N peer reviewer subprocesses via claude -p in parallel.

Each reviewer is its own `claude -p` subprocess running concurrently. This
sidesteps the headless Claude Code host's tendency to serialize Agent tool
calls (one tool_use per turn), which we observed adding ~3 minutes of
unnecessary wall-clock time per reviewer in production runs.

Reviewers retain full tool access (Bash for arxiv_search, etc.) since each
child is a real Claude Code instance.

The orchestrator assigns each standard reviewer a **distinct** primary lens
(round-robin over LENSES) so the panel covers complementary angles instead of
collapsing onto one — the seed still drives each reviewer's stance intensity.
"""

from __future__ import annotations

import argparse
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path


NATO = ["alfa", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"]

# Must stay in sync with the lens table in prompts/reviewer.md (0-7).
LENSES = [
    "Statistical methodology",
    "Experimental design",
    "Claim-vs-evidence alignment",
    "Reproducibility",
    "Related work and novelty attribution",
    "External validity",
    "Visualization integrity",
    "Threats to validity / causal inference",
]


def build_prompt(
    template: Path,
    *,
    reviewer_id: str,
    paper_text: str,
    skill_dir: str,
    domain: str,
    lens: str,
) -> str:
    text = template.read_text(encoding="utf-8")
    # paper_text is substituted LAST so any literal "{...}" tokens inside the
    # paper are not themselves treated as placeholders.
    return (
        text.replace("{reviewer_id}", reviewer_id)
        .replace("{skill_dir}", skill_dir)
        .replace("{domain}", domain)
        .replace("{lens}", lens)
        .replace("{paper_text}", paper_text)
    )


def main() -> int:
    p = argparse.ArgumentParser(description="Spawn parallel peer reviewers via claude -p.")
    p.add_argument("--paper-text-file", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--skill-dir", required=True)
    p.add_argument("--num-reviewers", type=int, default=3)
    p.add_argument("--alignment-critic", dest="alignment_critic", action="store_true", default=True)
    p.add_argument("--no-alignment-critic", dest="alignment_critic", action="store_false")
    p.add_argument("--domain", default="this paper's domain (inferred from text)")
    p.add_argument("--model", default="sonnet")
    p.add_argument("--max-turns", type=int, default=None,
                   help="Optional per-reviewer turn cap passed to claude -p (guards runaway loops).")
    p.add_argument("--overwrite", action="store_true")
    args = p.parse_args()

    # Resolve the CLI launcher up front so Windows (claude.cmd) works and a
    # missing CLI fails loudly instead of throwing FileNotFoundError mid-spawn.
    claude_exe = shutil.which("claude")
    if not claude_exe:
        print(
            "[spawn_reviewers] 'claude' CLI not found on PATH. CLI mode is unavailable — "
            "use the subagent fallback (see SKILL.md). On Windows ensure claude.cmd is on PATH.",
            file=sys.stderr, flush=True,
        )
        return 3

    n = max(3, min(8, args.num_reviewers))
    codenames = NATO[:n]
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    skill_dir = str(Path(args.skill_dir).resolve())
    paper_text = Path(args.paper_text_file).read_text(encoding="utf-8", errors="replace")

    standard_template = Path(skill_dir) / "prompts" / "reviewer.md"
    af_template = Path(skill_dir) / "prompts" / "reviewer_alignment_forum.md"

    af_idx = random.randrange(n) if args.alignment_critic else -1

    # (code, proc, stdout_fh, stderr_path, out_path)
    procs: list[tuple[str, subprocess.Popen | None, object, Path | None, Path | None]] = []
    start = time.time()
    spawn_count = 0
    standard_slot = 0  # counts only standard-reviewer slots, for distinct lens assignment
    for i, code in enumerate(codenames):
        out_path = output_dir / f"review_{code}.md"
        if out_path.exists() and not args.overwrite:
            print(f"[spawn_reviewers] skip {code} (exists, --overwrite not set)", file=sys.stderr, flush=True)
            procs.append((code, None, None, None, None))
            continue
        # Stagger spawns by 10 s so concurrent reviewers don't all hit arXiv
        # in the same instant and trigger 429 cascades. Trades a small amount
        # of wall-clock for much higher reliability per reviewer.
        if spawn_count > 0:
            time.sleep(10)
        spawn_count += 1

        is_af = i == af_idx
        template = af_template if is_af else standard_template
        # The alignment critic self-derives its own 8-axis focus; standard
        # reviewers get a distinct assigned lens (round-robin, so no collision).
        lens = "" if is_af else LENSES[standard_slot % len(LENSES)]
        if not is_af:
            standard_slot += 1

        prompt = build_prompt(
            template,
            reviewer_id=code,
            paper_text=paper_text,
            skill_dir=skill_dir,
            domain=args.domain,
            lens=lens,
        )
        out_fh = open(out_path, "w", encoding="utf-8")
        # stderr -> its own file (not a PIPE): a chatty child that fills a pipe
        # buffer would otherwise block forever since we only read after wait().
        err_path = output_dir / f".stderr_{code}.log"
        err_fh = open(err_path, "w", encoding="utf-8")
        cmd = [claude_exe, "--dangerously-skip-permissions", "--model", args.model]
        if args.max_turns is not None:
            cmd += ["--max-turns", str(args.max_turns)]
        cmd += ["-p"]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=out_fh,
            stderr=err_fh,
            text=True,
            encoding="utf-8",
        )
        proc.stdin.write(prompt)
        proc.stdin.close()
        elapsed = time.time() - start
        lens_note = "alignment-critic" if is_af else f"lens={lens}"
        print(
            f"[spawn_reviewers] {code} started (pid={proc.pid}, template={template.name}, "
            f"{lens_note}, t+{elapsed:.1f}s)",
            file=sys.stderr, flush=True,
        )
        procs.append((code, proc, (out_fh, err_fh), err_path, out_path))

    rc_total = 0
    for code, proc, fhs, err_path, out_path in procs:
        if proc is None:
            continue
        rc = proc.wait()
        if fhs is not None:
            for fh in fhs:
                fh.close()
        err_text = ""
        if err_path is not None and err_path.exists():
            err_text = err_path.read_text(encoding="utf-8", errors="replace")
            err_path.unlink(missing_ok=True)
        elapsed = time.time() - start
        if rc != 0:
            print(
                f"[spawn_reviewers] {code} FAIL rc={rc} (t+{elapsed:.1f}s): {err_text[:500]}",
                file=sys.stderr, flush=True,
            )
            rc_total = max(rc_total, rc)
            continue
        # Content validation — claude -p can exit 0 with empty / truncated output
        # (rate-limit cascade, max-turns cutoff). Treat that as a content failure
        # so the host doesn't silently accept a broken review.
        content = out_path.read_text(encoding="utf-8", errors="replace") if out_path is not None else ""
        size = len(content)
        has_verdict = ("## Verdict" in content) or ("### Verdict" in content)
        if size < 500 or not has_verdict:
            print(
                f"[spawn_reviewers] {code} FAIL_CONTENT (t+{elapsed:.1f}s, size={size}, has_verdict={has_verdict})",
                file=sys.stderr, flush=True,
            )
            rc_total = max(rc_total, 1)
            continue
        print(f"[spawn_reviewers] {code} OK (t+{elapsed:.1f}s, size={size})", file=sys.stderr, flush=True)

    return rc_total


if __name__ == "__main__":
    sys.exit(main())
