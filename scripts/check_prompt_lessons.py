#!/usr/bin/env python3
"""Lint plugin skills and agents against the Claude prompting lessons (docs/audits/2026-11-30_*).

Each rule maps to a lesson in the Claude prompting best practices docs (Nov 2026 set):

  errors (exit 1)
    desc-missing    skill/agent frontmatter has no `description`              (Agent Skills: description is required)
    desc-too-long   description over 1024 characters                          (Agent Skills: max 1024 chars)
    desc-xml        description holds an XML tag                              (Agent Skills: no XML tags)
    desc-no-when    description does not say when to use it                   (Agent Skills: say what it does AND when)
    name-invalid    skill name breaks the spec (<=64, a-z 0-9 -, no reserved) (Agent Skills: name rules)
    reasoning-ask   asks the model to write out its reasoning in the reply   (refusal category reasoning_extraction)
    think-less      tells the model to think less or answer without thinking (Fable 5.2 / Sonnet 5.5: lower effort instead)
    caps-emphasis   ALL-CAPS emphasis word in prose (MUST, NEVER, CRITICAL)   (best practices: soften aggressive language)
    verify-standing standing order to verify or double-check with a subagent  (Opus 5: causes over-verification)
    in-doubt-use    "if in doubt, use <tool>" style over-prompting            (best practices: causes overtriggering)

  report only
    body-words      SKILL.md body word count (spec: keep under ~5k tokens, ~3,700 words)

Code fences, inline code, quoted examples and the frontmatter are skipped for prose rules, so commands and
literal report labels (STATUS, STEPS) stay as they are.

Usage: check_prompt_lessons.py [--json] [--report] [paths...]
  default: every SKILL.md, agents/*.md, AGENTS.md and CLAUDE.md under plugins/, plus the root AGENTS.md and CLAUDE.md
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BODY_WORD_LIMIT = 3700

CAPS = re.compile(r"\b(MUST(?: NOT)?|NEVER|ALWAYS|CRITICAL(?:LY)?|IMPORTANT(?:LY)?|MANDATORY|ABSOLUTELY|DO NOT|DON'T|SHALL)\b")
REASONING = re.compile(
    r"\b(think(?:ing)? step[- ]by[- ]step|step[- ]by[- ]step reasoning|show (?:your|its) (?:work|reasoning|thinking)"
    r"|explain (?:your|its) (?:reasoning|thinking|thought process)|chain[- ]of[- ]thought|think (?:out loud|aloud)"
    r"|write (?:out )?(?:your|its) (?:reasoning|thinking|thought process)|include (?:your|its) reasoning"
    r"|reasoning trace|(?:verbatim|full) reasoning)\b",
    re.I,
)
THINK_LESS = re.compile(
    r"\b(think less|don'?t (?:over)?think|do not (?:over)?think|without (?:deliberating|thinking)|skip (?:your )?thinking"
    r"|answer directly without)\b",
    re.I,
)
VERIFY_STANDING = re.compile(
    r"\b(always (?:verify|double[- ]check)|double[- ]check (?:with|using) (?:a )?(?:subagent|agent)"
    r"|use a (?:sub)?agent to (?:verify|double[- ]check)|include a final verification step for any)\b",
    re.I,
)
IN_DOUBT = re.compile(r"\b(if in doubt,? (?:use|call|invoke|run)|when in doubt,? (?:use|call|invoke|run))\b", re.I)
WHEN = re.compile(
    r"\b(use (?:it |this |them |this skill |this agent )?(?:when|for|to|after|before|on|if|during|whenever|instead)|when (?:the |a |an |you|asked|work|code|it)"
    r"|trigger|invoke (?:when|for|after|before)|use only|run (?:when|after|before)|for (?:any|every) )",
    re.I,
)
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
RESERVED = ("anthropic", "claude")


def split_frontmatter(text):
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    raw, body = text[3:end], text[end + 4 :]
    meta, key = {}, None
    for line in raw.splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s?(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            meta[key] = val
        elif key and line.startswith((" ", "\t")):
            meta[key] = (meta[key] + " " + line.strip()).strip()
    for k, v in meta.items():
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            meta[k] = v[1:-1].replace('\\"', '"')
        elif v in (">", "|", ">-", "|-"):
            meta[k] = ""
    # folded/literal block scalars: collect indented lines
    for k in list(meta):
        pat = re.compile(rf"^{re.escape(k)}:\s*[>|]-?\s*\n((?:[ \t]+.*\n?)+)", re.M)
        m = pat.search(raw + "\n")
        if m:
            meta[k] = " ".join(x.strip() for x in m.group(1).splitlines()).strip()
    return meta, body


def prose_lines(body):
    """Yield (line_no_offset, text) for prose lines: no code fences, inline code or blockquoted examples."""
    fence = False
    for i, line in enumerate(body.splitlines(), 1):
        s = line.strip()
        if s.startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence or s.startswith(">") or line.startswith(("    ", "\t")):
            continue
        s = re.sub(r"`[^`]*`", "", s)
        s = re.sub(r"\"[^\"]{0,200}\"", "", s)  # quoted examples of what not to write
        yield i, s


def lint(path):
    text = path.read_text("utf-8", errors="replace")
    meta, body = split_frontmatter(text)
    offset = text[: len(text) - len(body)].count("\n")
    is_skill = path.name == "SKILL.md"
    out = []

    shown = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)

    def add(rule, line, msg):
        out.append({"file": shown, "line": line, "rule": rule, "msg": msg})

    is_agent = len(path.parts) >= 2 and path.parts[-2] == "agents"
    desc = meta.get("description", "")
    if not (is_skill or is_agent):
        pass  # reference files: prose rules only
    elif not desc:
        add("desc-missing", 1, "no description in frontmatter")
    else:
        if len(desc) > 1024:
            add("desc-too-long", 1, f"description is {len(desc)} chars (max 1024)")
        if re.search(r"<[A-Za-z/][^>]*>", desc):
            add("desc-xml", 1, "description holds an XML tag")
        if not WHEN.search(desc):
            add("desc-no-when", 1, "description does not say when to use it")
    if is_skill:
        name = meta.get("name", "")
        if not name or len(name) > 64 or not NAME.fullmatch(name) or any(r in name for r in RESERVED):
            add("name-invalid", 1, f"skill name {name!r} breaks the spec")
    for i, s in prose_lines(body):
        ln = i + offset
        for rx, rule, msg in (
            (REASONING, "reasoning-ask", "asks for reasoning in the reply; ask for a short explanation instead"),
            (THINK_LESS, "think-less", "tells the model to think less; lower effort instead"),
            (VERIFY_STANDING, "verify-standing", "standing verify/double-check order"),
            (IN_DOUBT, "in-doubt-use", "'if in doubt, use X' over-prompting"),
        ):
            m = rx.search(s)
            if m:
                add(rule, ln, f"{msg}: {m.group(0)!r}")
        for m in CAPS.finditer(s):
            add("caps-emphasis", ln, f"ALL-CAPS emphasis {m.group(0)!r}; state the rule and its reason instead")
    words = len(re.findall(r"\S+", body))
    return out, words


def targets(args):
    if args:
        return [Path(a).resolve() for a in args]
    found = []
    for p in sorted((ROOT / "plugins").rglob("*.md")):
        rel = p.relative_to(ROOT).parts
        if "node_modules" in rel:
            continue
        if p.name in ("SKILL.md", "AGENTS.md", "CLAUDE.md") or (len(rel) >= 2 and rel[-2] == "agents"):
            found.append(p)
    found += [ROOT / n for n in ("AGENTS.md", "CLAUDE.md") if (ROOT / n).is_file()]
    return found


def main(argv):
    as_json = "--json" in argv
    report = "--report" in argv
    files = targets([a for a in argv if not a.startswith("--")])
    findings, words = [], {}
    for f in files:
        got, w = lint(f)
        findings.extend(got)
        if f.name == "SKILL.md":
            words[str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f)] = w
    by_rule = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    over = {k: v for k, v in words.items() if v > BODY_WORD_LIMIT}
    if as_json:
        print(json.dumps({"files": len(files), "by_rule": by_rule, "findings": findings, "over_body_limit": over}, indent=1))
    else:
        if not report:
            for f in findings:
                print(f"{f['file']}:{f['line']}: {f['rule']}: {f['msg']}")
        for k, v in sorted(over.items()):
            print(f"REPORT {k}: body {v} words (over ~{BODY_WORD_LIMIT})")
        files_hit = len({f["file"] for f in findings})
        print(f"prompt lessons: {len(files)} files, {len(findings)} findings in {files_hit} files", json.dumps(by_rule, sort_keys=True))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
