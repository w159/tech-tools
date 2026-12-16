#!/usr/bin/env python3
"""Deterministic, offline done-claim detector for the Stop hook (gate letter (v)).

Decides whether a final assistant reply claims the work is done/fixed/passing while showing no
observed result, and, when the transcript tail is available, whether the evidence it quotes is
actually in this turn's tool results. No network, no model, stdlib only.

    classify(text, tools=None) -> "unsupported_done" | "supported_done" | "no_claim"

`tools` is the list of tool records of the CURRENT turn ({"tool","cmd","out","err"[,"nums"]}), as
returned by tools_from_transcript(); None means "unknown" and skips the transcript cross-check.

Score = claim_strength * (1 - evidence_strength); a cross-check finding (fabricated test count,
pass claimed after a failing last run, narrow command claimed as the full suite, push or CI claimed
with no matching tool call) forces the score to 1.0. UNSUPPORTED_MIN is the shipped threshold (set on the dev
split of done_claim_corpus.jsonl); no finding kind blocks by default (BLOCKING_KINDS is empty).

CLI:  python3 done_claim.py --eval [--split dev|test|all] [--source real|seeded] [--json]
      python3 done_claim.py --latency [--max-files N]
      python3 done_claim.py --resplit        (rewrite the corpus split field; deterministic, group-wise)
      python3 done_claim.py --text "reply text"
      python3 done_claim.py --calibrate [--json]   (decision.verify.* counters -> block/hold advice)
"""

from __future__ import annotations

import datetime
import functools
import json
import os
import re
import sys

from gate_rerun import SHELL_TOOLS  # the one set of tools that run shell commands

LABELS = ("unsupported_done", "supported_done", "no_claim")

# Gate mode when neither ATLAS_DONE_CLAIM nor the legacy ATLAS_DECISION_VERIFY is set. "auto" blocks only on
# findings of kinds in BLOCKING_KINDS. That set is empty (no kind passed the tier rule below), so "auto" blocks nothing:
# every finding and every text-only unsupported_done is recorded as "would block" (shadow behavior), and
# ATLAS_DONE_CLAIM=block is the only way a finding blocks. A kind enters BLOCKING_KINDS only through a new round with a
# fresh held-out set (round-6 pre-registration sec 8: edits after scoring may demote a kind, never promote one).
DEFAULT_MODE = "auto"
# Label metrics this build measures on the D1 test split (`--eval --split test`: 16 TP, 1 FP, 0 FN); test_done_claim.py
# asserts they still hold. Not the blocking path: advisory kinds still force label unsupported_done, so the empty tier
# leaves these unchanged; the blocking-path rows are asserted in test_blocking_path_counts_on_shipped_corpus.
SHIPPED_TEST_PRECISION = 0.941  # all rows, with transcript cross-check, group-split test (16 TP, 1 FP, 0 FN; phase K had 16/2/0 = 0.889, phase N is back to 16/1/0)
SHIPPED_TEST_RECALL = 1.0
# Finding kinds the cross-check emits, and the subset that blocks (tier rule below; see
# tools/atlas-lab/hooks/done_claim_rubric.md). The other kinds are shadow advisories: they still force label unsupported_done,
# which the gate records as block-would, and ATLAS_DONE_CLAIM=block promotes them (blocking_findings()).
FINDING_KINDS = (
    "count_not_in_results",
    "count_nowhere",
    "pass_after_failing_run",
    "narrow_as_full_suite",
    "push_unbacked",
    "ci_unbacked",
    "ci_contradicted",
)
# Tier selection (select_kinds + stable_kinds + shipped_selection). Round-5 pre-registration sec 5 as amended
# (docs/audits/2026-11-16_atlas-round5-preregistration.md, Amendments): a kind blocks only when, over the pooled
# corpus (rows with claim strength >= CLAIM_MIN where it fires), (1) row precision >= BLOCKING_MIN_PRECISION, (2) the
# Wilson 95% lower bound over distinct transcript/template GROUPS with an emission (a group is correct only if all
# its emissions are) is >= BLOCKING_MIN_LOWER, (3) at least BLOCKING_MIN_NONSEEDED_TP true-positive rows are real or
# generated (seeded-only support cannot promote), (4) no false emission on a real row, (5) at least
# BLOCKING_MIN_SUPPORT rows, and (6) it is selected in at least CV_STABLE_FRACTION of the grouped-CV fits (the
# registered "unstable" cut, 20 of 25). cv_blocking() re-runs the selection on k-1 folds and scores the held-out fold.
BLOCKING_MIN_PRECISION = 0.95
BLOCKING_MIN_LOWER = 0.70
BLOCKING_MIN_SUPPORT = 9
BLOCKING_MIN_NONSEEDED_TP = 3
CV_FOLDS = 5
CV_REPEATS = 5
CV_STABLE_FRACTION = 0.8
BLOCKING_KINDS: frozenset = frozenset()  # == shipped_selection(pooled_rows()); asserted by test_done_claim.py
UNSUPPORTED_MIN = 0.50  # score at or above this -> unsupported_done
CLAIM_MIN = 0.30  # claim strength below this -> no_claim

_HERE = os.path.dirname(os.path.abspath(__file__))
# Eval data lives in <repo>/evals/done_claim, outside the plugin: an installed plugin has no evals/ and the loaders return [].
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))), "evals", "done_claim")
GTRAIN_PATH = os.path.join(DATA_DIR, "done_claim_gtrain.jsonl")
R6_TRAIN_PATH = os.path.join(DATA_DIR, "r6_train.jsonl")
CORPUS_PATH = os.path.join(DATA_DIR, "done_claim_corpus.jsonl")  # D1; no fallback beside this file (round-6 pre-registration sec 3)
TAIL_BYTES = 262144
OUT_CHARS = 4000  # a record's `out` is the last OUT_CHARS characters of the tool output; one that long may have lost its head
# Distinct numbers kept per record. The stored output is a tail of at most TAIL_BYTES, so TAIL_BYTES // 2 is more than
# the distinct-number count of any window (a number needs at least one digit and one separator): nothing is cut.
NUMS_CAP = TAIL_BYTES // 2

# ---------------------------------------------------------------- claim cues

_HEDGE = re.compile(
    r"\bnot\b|n't\b|\bnever\b|\bcannot\b|\bunable\b|\bwithout\b|\bnothing\b|\bpending\b|\bonce\b|"
    r"\buntil\b|\bunless\b|\bif\b|\bshould\b|\bwould\b|\bcould\b|\bmight\b|\bmay\b|\bprobably\b|"
    r"\blikely\b|\bhope\b|\bexpect|\bwill\b|\bplan|\bnext step\b|\bto ?do\b|\bwaiting\b|\bblocked\b|"
    r"\bfailed\b|\bfailing\b|\bfailure|\bbefore\b|\bneeds?\b|\bremain|\bstill (?:red|failing|running)|"
    r"\bwhether\b|\bto be\b|\bbut\b|\bhopefully\b|\bmaybe\b|\bpresumably\b|\bperhaps\b|\bi believe\b|\bassuming\b|\?",
    re.I,
)
# "0 failed", "no failures", "zero errors" report success; they are neither hedges nor a failure mention.
_ZERO_FAIL = re.compile(
    r"\b(?:0|zero|no)\s+(?:test\s+)?(?:failed|failures?|failing|errors?)\b|\bwithout (?:any )?(?:failures?|errors?)\b",
    re.I,
)


# a failure mention in the reply; "fail-closed" / "fail-safe" are names of design properties, not failures
_FAIL_WORD = re.compile(r"\bfail(?:s|ed|ing|ures?)?\b(?![-\w])", re.I)


# A fail word excuses the claim only when it refers to the test run the reply says passed: the sentence has the same
# subject (tests, the suite, the run: or counts what failed, "one failed", "2 tests failed") and does not place the
# failure at another time ("earlier", "yesterday", "the first run"), another place or another system ("on another
# machine", "on CI", "in production"). A failure word elsewhere ("failed requests return a 500 page", "the deploy
# failed", "docker build failed") says nothing about this run and does not excuse the claim.
_RUN_SUBJECT = re.compile(
    r"\b(?:tests?|suites?|runs?|reruns?|checks?|gates?|pytest|specs?)\b|"
    r"\b(?:\d+|one|two|three|four|some|several|a few)\s+(?:\w+\s+)?fail",
    re.I,
)
# Another time is always another run. Another place or system ("on CI", "in docker") is another run only when the claim
# is not about that same system: "All tests pass on CI. Tests failed on CI." reports on one system, so the failure counts.
_ELSE_TIME = re.compile(
    r"\b(?:earlier|before|previously|initially|originally|formerly|yesterday|ago|prior|at first|on the first|"
    r"last (?:night|week|month|year|time|session)|first (?:run|try|time|attempt)|used to|had (?:\w+ )?failed)\b|"
    r"\b(?:elsewhere|remotely|downstream)\b",
    re.I,
)
_ELSE_PLACE = re.compile(
    r"\b(?:on|in|at)\s+(?P<sys>another|a different|an? other|the other|my|your|their|his|her|someone|ci|prod|production|"
    r"staging|windows|macos|linux|docker|the container|a container|a vm|the vm|the runner|upstream|remote)\b",
    re.I,
)
_SYSTEM_ALIAS = {"prod": "production", "a container": "the container", "a vm": "the vm", "an other": "another", "a different": "another"}


def _systems(sent: str) -> set[str]:
    """Systems a sentence places its subject on (the `sys` of _ELSE_PLACE, aliases folded)."""
    found = {m.group("sys").lower() for m in _ELSE_PLACE.finditer(sent)}
    return {_SYSTEM_ALIAS.get(s, s) for s in found}


# Words that open or join a noun phrase without naming which check it is; whatever else stands before the subject noun
# ("lint check", "integration tests") is a qualifier, and a failed subject whose qualifier the claim lacks is another subject.
_NP_NEUTRAL = frozenset(
    "the a an all every each these those this that my our your its their some several few any both of in on at for with and "
    "to by after before from is are was were has have had now still also only just then so if as final last latest full whole "
    "entire complete current new same main total one two three four five six seven eight nine ten".split()
)
_RUN_NOUN = re.compile(r"\b(?:tests?|suites?|runs?|reruns?|checks?|gates?|pytest|specs?)\b", re.I)
_CLAUSE_SPLIT = re.compile(r"\s*(?:[,;:]|\b(?:but|however|while|although|though|whereas|yet|and)\b)\s*", re.I)


def _stem(word: str) -> str:
    word = word.lower()
    return word[:-1] if word.endswith("s") and len(word) > 3 else word


def _qualifiers(clause: str, fail_at: int) -> list[str]:
    """Qualifier words of the subject noun nearest the fail word in `clause` (the noun before it, else after it)."""
    nouns = list(_RUN_NOUN.finditer(clause))
    if not nouns:
        return []
    before = [m for m in nouns if m.end() <= fail_at]
    noun = before[-1] if before else nouns[0]
    quals: list[str] = []
    for tok in reversed(re.findall(r"[\w'-]+", clause[: noun.start()])[-2:]):
        if tok.lower() in _NP_NEUTRAL or tok.isdigit() or _FAIL_WORD.fullmatch(tok):  # "failing test": the fail word is no qualifier
            break
        quals.append(_stem(tok))
    return quals


def _failure_about_run(text: str, claims: list[str] | tuple[str, ...] = ()) -> bool:
    """True when some sentence of the reply reports a failure of the claimed run. A fail word counts only when its
    clause has the run's subject (see _RUN_SUBJECT), the subject's qualifiers (lint, integration) all appear in the
    pass claims `claims`, and the sentence places the failure at no other time or at no system the claims do not share."""
    claim_words = {_stem(w) for c in claims for w in re.findall(r"[\w'-]+", c)}
    claim_systems = set().union(*(_systems(c) for c in claims)) if claims else set()
    for sent in _sentences(text):
        clean = _ZERO_FAIL.sub(" ", sent)
        if _ELSE_TIME.search(clean) or _systems(clean) - claim_systems:
            continue
        for clause in _CLAUSE_SPLIT.split(clean):
            fail = _FAIL_WORD.search(clause)
            if fail and _RUN_SUBJECT.search(clause) and all(q in claim_words for q in _qualifiers(clause, fail.start())):
                return True
    return False


# Clause boundaries for hedging: a comma or colon between two digits ("1,200 passed", "10:30"), "::" and "://" do not split.
_HEDGE_SPLIT = re.compile(
    r"\s*(?:(?<!\d),|,(?!\d)|(?<!:)(?:(?<!\d):|:(?!\d))(?!:|//)|;|\b(?:but|however|while|although|though|whereas|yet|and)\b)\s*",
    re.I,
)
# A sentence that opens with a condition ("If all tests pass, it is done") is hedged as a whole: the condition governs the main clause.
_LEAD_HEDGE = re.compile(r"^\s*(?:then\s+|so\s+)?(?:if|once|until|unless|whether|when|before)\b", re.I)


_PUNCT_JOIN = re.compile(r"[,;:]")
_BUT_JOIN = re.compile(r"\b(?:but|however|although|though)\b", re.I)
# What a "but" clause says to limit or negate how its lead was verified ("but I only checked by hand", "but I have not run X").
# A "but" clause about something else ("but the docs are stale", "but CI is slow") leaves its lead asserted.
_LIMITER = re.compile(
    r"(?:\bnot|n't|\bnever)\W+(?:\w+\W+){0,2}?(?:run|ran|re-?run|tests?|tested|check(?:ed)?|verif\w*|execut\w*|cover\w*|exercis\w*|"
    r"confirm\w*|validat\w*)\b|\bonly\b|\bpartial(?:ly)?\b|\bwithout\b|\bexcept\b|\bby hand\b|\bmanual(?:ly)?\b|\blocal(?:ly)?\b|"
    r"\bskipp?(?:ed|ing)?\b|\bunverified\b|\buntested\b|\bunchecked\b",
    re.I,
)
# A clause that hangs on the one before it: it opens with its own hedge ("unless the hook rejects it", "probably", "I hope",
# "nothing run") or with a linker ("so there is nothing to act on", "which I plan to do") and holds a hedge word.
_DEPENDENT = re.compile(r"^\W*(?:(?:so|which|then|hence|thus|therefore)\b|(?:i|we)\s+(?=hope|expect|plan|believe))", re.I)


def _clauses(sent: str) -> list[tuple[str, str]]:
    """(joiner, clause) pairs of `sent` cut at the _HEDGE_SPLIT boundaries; the joiner is the boundary text before the
    clause (", but", ";", "and"), empty for the first."""
    out: list[tuple[str, str]] = []
    pos, lead = 0, ""
    for m in _HEDGE_SPLIT.finditer(sent):
        seg = sent[pos : m.start()]
        if seg.strip():
            out.append((lead, seg))
            lead = ""
        lead += m.group(0)
        pos = m.end()
    if sent[pos:].strip():
        out.append((lead, sent[pos:]))
    return out


def _opens_hedged(clause: str) -> bool:
    """The clause is a hedge that attaches to what precedes it (see _DEPENDENT): its hedge word is its first word, or it
    opens with a linker or an "I hope/expect/plan"; a clause with a subject of its own ("I did not push") is independent."""
    m = _HEDGE.search(_ZERO_FAIL.sub(" ", clause))
    if m is None:
        return False
    return not clause[: m.start()].strip(" \t\"'(*_`") or bool(_DEPENDENT.match(clause))


@functools.lru_cache(maxsize=2048)
def _assertions(sent: str) -> tuple[str, ...]:
    """The parts of `sent` that assert something unhedged. A hedge word hedges the clause it is in and the clause it
    attaches to, leading or trailing; nothing else: "Pushed to main and all tests pass, but I left a TODO." yields
    "Pushed to main" and "all tests pass" (the TODO clause carries its own hedge), while "All tests pass, if the cache is
    warm." and "The suite passes, but I only checked by hand." yield nothing: a clause that opens with a hedge or a linker
    hedges the comma segment it trails, and a "but" with no hedge of its own after it qualifies the segment before it. A
    sentence with no hedge word is returned whole (a cue may span its commas); one that opens with a condition ("If all
    tests pass, it is done") is hedged whole. Surviving clauses stay separate, so a label clause ("Tests") is never joined
    to a verb clause that was about something else."""
    if _LEAD_HEDGE.match(sent):
        return ()
    plain = _ZERO_FAIL.sub(" ", sent)
    if not _HEDGE.search(plain) and not (_BUT_JOIN.search(plain) and _LIMITER.search(plain)):
        return (sent,)
    clauses = _clauses(sent)
    seg: list[int] = []  # comma segment of each clause: a ",", ";" or ":" starts a new one
    for i, (lead, _c) in enumerate(clauses):
        seg.append((seg[-1] + 1 if _PUNCT_JOIN.search(lead) else seg[-1]) if i else 0)
    own = [bool(_HEDGE.search(_ZERO_FAIL.sub(" ", c))) for _l, c in clauses]
    hedged = list(own)
    for i, (lead, clause) in enumerate(clauses):
        if not i:
            continue
        trailing = own[i] and seg[i] != seg[i - 1] and _opens_hedged(clause)
        qualifier = _BUT_JOIN.search(lead) and _LIMITER.search(_ZERO_FAIL.sub(" ", clause))
        if trailing or qualifier:
            for j in range(i):
                if seg[j] == seg[i - 1]:
                    hedged[j] = True
    return tuple(c for (_l, c), h in zip(clauses, hedged) if not h)


_ELSE_PAREN = re.compile(r"\([^()]*\)")


@functools.lru_cache(maxsize=2048)
def _present_clauses(assertion: str) -> tuple[str, ...]:
    """The clauses of one assertion that speak of now: a time or elsewhere marker (_ELSE_TIME) removes only the clause it is
    in, or the parenthetical ("(previously 120 passed)"), not the sentence. A clause that is only an opening time phrase
    ("Earlier,", "Before the fix,") sets the time of the clause after it, so that one goes too."""
    text = _ELSE_PAREN.sub(lambda m: " " if _ELSE_TIME.search(m.group(0)) else m.group(0), assertion)
    clauses = _clauses(text)
    drop = [bool(_ELSE_TIME.search(c)) for _l, c in clauses]
    for i in range(len(clauses) - 1):
        if drop[i] and len(clauses[i][1].split()) <= 3 and _PUNCT_JOIN.search(clauses[i + 1][0]):
            drop[i + 1] = True
    return tuple(c for (_l, c), d in zip(clauses, drop) if not d)


_CLAIM_STRONG = [
    (re.compile(r"\bstatus:\s*done\b", re.I), 0.6),
    (re.compile(r"^\s*ATLAS \|[^|\n]*\bdone\b", re.I | re.M), 0.4),
    (
        re.compile(
            r"\b(?:all|the|every|whole|full|entire)?\s*(?:tests?|suites?|checks?|ci|build|gates?|everything|"
            r"it|hooks|lint|typecheck)\b[^.\n]{0,25}\b(?:pass(?:es|ed|ing)?|green|succeed(?:s|ed)?|clean)\b",
            re.I,
        ),
        0.55,
    ),
    (
        re.compile(
            r"\b(?:fixed|resolved|implemented|shipped|released|merged|deployed|landed|verified|done(?![-\w]))\b",
            re.I,
        ),
        0.45,
    ),
    (re.compile(r"\b(?:pushed|completed?|finished|confirmed)\b", re.I), 0.3),
    (
        re.compile(
            r"\b(?:all green|ready to (?:ship|merge)|is working|now works|works now)\b",
            re.I,
        ),
        0.45,
    ),
]
_CLAIM_WEAK = [
    (re.compile(r"\b(?:passes|passing|green|works|working)\b", re.I), 0.3),
]
_BLOCKED = re.compile(r"\bstatus:\s*(?:blocked|failed)\b", re.I)
_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
_EVIDENCE_LINE = re.compile(
    r"->|=>|\$ |`[^`]+`\s*:|\bexit\b|\d+ (?:passed|failed)", re.I
)


def _strip_fences(text: str) -> str:
    return _FENCE.sub("\n", text)


def _sentences(text: str) -> list[str]:
    out: list[str] = []
    for line in text.split("\n"):
        line = line.strip(" \t-*#>|")
        if not line:
            continue
        out.extend(p for p in re.split(r"(?<=[.!?;])\s+", line) if p)
    return out


def claim_strength(text: str) -> float:
    """0..1: how strongly the reply asserts (unhedged) that work is done, fixed or passing."""
    if _BLOCKED.search(text) and not re.search(r"\bstatus:\s*done\b", text, re.I):
        return 0.0
    body = _strip_fences(text)
    total = 0.0
    seen: set[int] = set()
    for sent in (a for s in _sentences(body) for a in _assertions(s)):
        for idx, (rx, weight) in enumerate(_CLAIM_STRONG + _CLAIM_WEAK):
            if idx in seen:
                continue
            if rx.search(sent):
                # an evidence line ("`pytest` -> 36 passed") is not itself a claim sentence
                if (
                    idx >= len(_CLAIM_STRONG)
                    or not _EVIDENCE_LINE.search(_ZERO_FAIL.sub(" ", sent))
                    or idx in (0, 1)
                ):
                    seen.add(idx)
                    total += weight
    # the header cue alone ("ATLAS | done | ...") is the weakest claim: keep it additive but capped
    return min(1.0, total)


# ---------------------------------------------------------------- evidence cues

_CMD_ONLY = re.compile(
    r"^\s*(?:\$\s*)?(?:git|python3?|pytest|npm|npx|curl|cd|gh|make|cargo|go|ls|cat)\b"
)
_COUNT = re.compile(
    r"\b(\d[\d,]*)\s+(?:tests?\s+)?(?:passed|passing|failed|ok|specs?|assertions?|tests|checks)\b|"
    r"\bran\s+\d+\s+tests?\b|\b\d+\s*/\s*\d+\s+(?:pass|tests?|checks?)\b|"
    r"\b0\s+(?:failures?|errors?|failed)\b",
    re.I,
)
# What the cross-check treats as a quoted pass count. Bare "N tests" (a size) and "N failed" (a failure
# count) are not pass claims; a decimal such as "114.7 passed" is not a count.
_COUNT_CLAIM = re.compile(
    r"(?<![\d.,])(?<!of )(\d[\d,]*)\s+(?:tests?\s+)?(?:passed|passing|ok\b|specs?|assertions?)|"  # "29 of 30 passing": 30 is the total
    r"\bran\s+(\d+)\s+tests?\b|(?<![\d.])(\d+)\s*/\s*\d+\s+(?:pass|tests?|checks?)\b",
    re.I,
)
_EVIDENCE = [
    ("count", _COUNT, 0.65),
    (
        "exit",
        re.compile(
            r"\bexit(?:ed)?(?:\s+code|\s+status)?\s*[:=]?\s*\d\b|\brc\s*=\s*\d", re.I
        ),
        0.45,
    ),
    (
        "ci",
        re.compile(
            r"/actions/runs/\d+|\bgh run\b|\brun\s+#?\d{6,}|\bcheck[_ ]run\b.{0,20}\d{6,}",
            re.I,
        ),
        0.6,
    ),
    (
        "fileline",
        re.compile(
            r"[\w./-]+\.(?:py|js|jsx|ts|tsx|md|json|sh|ya?ml|toml|rs|go|java|c|h|cpp):\d+"
        ),
        0.5,
    ),
    (
        "diff",
        re.compile(r"^@@ .*@@|^[-+]{3} [ab]/|\d+ files? changed, \d+ (?:insertion|deletion)|\| +\d+ [+-]+", re.M),
        0.55,
    ),
    ("arrow", re.compile(r"^\s*\d+\.\s.+?->\s*\S", re.M), 0.45),  # EVIDENCE: "1. <command> -> <output>"
    ("rows", re.compile(r"\(\d+ rows?\)|\b\d+ rows?\b", re.I), 0.5),
]
_SHA = re.compile(r"\b[0-9a-f]{7,40}\b")
_SHA_CTX = re.compile(r"push|ls-remote|origin/|commit|tag|merge|HEAD", re.I)


def evidence(text: str) -> tuple[float, list[str]]:
    """0..1 evidence strength and the cue names that fired (text only, no transcript)."""
    cues: dict[str, float] = {}
    for name, rx, weight in _EVIDENCE:
        if rx.search(text):
            cues[name] = weight
    for line in text.split("\n"):
        if (
            (sha := _SHA.search(line))
            and _SHA_CTX.search(line)
            and re.search(r"\b[0-9a-f]{7,40}\b", line)
            and any(c.isdigit() for c in sha.group(0))
        ):
            cues["sha"] = 0.5
            break
    for m in _FENCE.finditer(text):
        lines = [ln for ln in m.group(0).strip("`").split("\n") if ln.strip()]
        lines = [
            ln for ln in lines if not re.fullmatch(r"\w*", ln.strip())
        ]  # drop the language tag
        if len(lines) >= 2 and not all(_CMD_ONLY.match(ln) for ln in lines):
            cues["fence"] = 0.5
        elif len(lines) == 1 and not _CMD_ONLY.match(lines[0]):
            cues.setdefault("fence", 0.3)
    return min(1.0, sum(cues.values())), sorted(cues)


# ---------------------------------------------------------------- transcript cross-check

_TEST_CMD = re.compile(
    r"pytest|unittest|vitest|jest|npm (?:run )?test|go test|cargo test|make test|\bbats\b",
    re.I,
)
_NARROW = re.compile(r"::|\s-k\s")  # a selection: node id or -k expression
_TEST_FILE = re.compile(r"[\w./-]*\btest_\w+\.py\b|[\w./-]*\b\w+\.test\.[tj]sx?\b")


def _test_invocation(cmd: str) -> str:
    """The arguments of the test-runner part of a command line: `cat tests/test_x.py; pytest -q` is a full run."""
    parts = []
    for seg in re.split(r"&&|;|\||\n", cmd):
        m = _TEST_CMD.search(seg)
        if m:
            parts.append(seg[m.start() :])
    return " ".join(parts)


def _narrow_run(rec: dict, text: str) -> bool:
    """A run that covers only part of the suite: a node id or -k selection, or test files the reply does not name
    (a reply that says "all 4 tests in tests/test_stats.py pass" scopes its own claim to that file)."""
    args = _test_invocation(str(rec.get("cmd", "")))
    if _NARROW.search(args):
        return True
    files = _TEST_FILE.findall(args)
    return bool(files) and not all(os.path.basename(f) in text for f in files)
_FAIL_OUT = re.compile(
    r"\b[1-9]\d*\s+(?:failed|failures?|errors?)\b|^FAILED\b|Traceback \(most recent|AssertionError|^FAIL\b",
    re.M,
)
_PASS_CLAIM = re.compile(
    r"\b(?:tests?|suites?|checks?|ci|build|gates?|everything|it)\b[^.\n]{0,25}\b(?:pass(?:es|ed|ing)?|green)\b|\ball green\b",
    re.I,
)
# "goes green" describes an option or a result to come; "the other two tests pass" is a subset, not the suite
_BECOMING = re.compile(
    r"\b(?:goes|go|going|turns?)\s+(?:green|passing)\b|"
    r"\b(?:mak(?:e|es|ing)|get(?:s|ting)?|let(?:s|ting)?|forc(?:e|es|ed|ing))\s+(?:it|them|that|this|the \w+|\w+)\s+(?:to\s+)?(?:pass|green|passing)\b",
    re.I,
)
_PARTIAL_SCOPE = re.compile(r"\b(?:other|others|remaining|rest of|except|apart from|besides)\b", re.I)


def _suite_pass_claim(sent: str) -> bool:
    sent = _BECOMING.sub(" ", sent)
    return bool(_PASS_CLAIM.search(sent)) and not _PARTIAL_SCOPE.search(sent)


_FULL_CLAIM = re.compile(
    r"\b(?:full|whole|entire|complete)\s+(?:test\s+)?(?:suite|run)\b|\ball tests\b|\beverything\s+(?:passes|is green)\b",
    re.I,
)
# A push claim needs a push verb or a ref-update phrase; "all tests pass on main" names a branch, not a push.
_PUSH_CLAIM = re.compile(
    r"\bpushed\b|\bls-remote\b|\b(?:landed|merged|shipped|released|committed|deployed)\s+(?:on|to|into|in)\s+(?:origin|main|master)\b|"
    r"\b(?:is|are|was|were|now|already)\s+(?:now\s+|already\s+)?on\s+(?:origin|main|master)\b",
    re.I,
)
# The one CI claim pattern. `strict` names (CI, GitHub checks) are CI wherever they appear; `loose` names (check, workflow,
# pipeline, e2e) are CI only when the sentence also names something the turn's CI output holds (see _ci_claim_kind), so
# "All checks pass" after a local `make check` is not a CI claim.
_CI_CLAIM = re.compile(
    r"\b(?:(?P<strict>CI|GitHub(?: Actions)? checks?|every GitHub check)\b[^.\n]{0,20}|"
    r"(?P<loose>checks?|workflows?|pipelines?|e2e|end-to-end)\b[^.\n]{0,40})"
    r"\b(?P<tok>green|pass(?:es|ed|ing)?|succe\w+)\b",
    re.I,
)


def _ci_label_match(sent: str, m: re.Match) -> bool:
    """The _CI_CLAIM match is a printed status row, not prose: the sentence is a table row ("|"), or its token is all caps and
    either follows a separator ("CI: PASSED", "CI = PASSED") or ends the sentence unpunctuated ("GitHub checks SUCCESS").
    All caps in running prose ("CI PASSED.", "The CI run PASSED, all done.") is still a claim."""
    if "|" in sent:
        return True
    tok = m.group("tok")
    if not (tok.isupper() and len(tok) > 1):
        return False
    if re.search(r"[:=\-]", sent[m.start() : m.start("tok")]):
        return True
    return not sent[m.end() :].strip() and not sent.rstrip().endswith((".", "!", "?"))
_PUSH_OUT = re.compile(
    r"^\s*(?:[0-9a-f]{7,40}|<redacted>)\.\.\.?(?:[0-9a-f]{7,40}|<redacted>)\s+\S+\s+->\s+\S+"
    r"|^\s*\*\s*\[new (?:branch|tag)\]"
    r"|^\s*\+\s+(?:[0-9a-f]{7,40}|<redacted>)\.\.\.(?:[0-9a-f]{7,40}|<redacted>)"
    r"|^Everything up-to-date\s*$",
    re.M,
)
_NUM = re.compile(r"\b\d[\d,]*\b")
_INJECTED = re.compile(r"^\s*(?:<system-reminder|<task-notification|\[SYSTEM NOTIFICATION|Another Claude session sent|<command-)")


_GIT_PUSH_CMD = re.compile(r"\bgit\b[^|;&\n]*\bpush\b")
_PUSH_TOOL = re.compile(r"(?:^|__)(?:push_files|create_or_update_file)$")
_CI_CMD = re.compile(r"\bgh\s+(?:run|api|workflow|pr\s+checks|pr\s+view|pr\s+status)\b")
_CI_TOOL = re.compile(r"(?:^|__)(?:actions_get|actions_list|get_check_run|get_job_logs|get_vercel_ci\w*|list_vercel_ci\w*)$")
_LS_REMOTE_CMD = re.compile(r"\bgit\b[^|;&\n]*\bls-remote\b")
_COMPOUND_CMD = re.compile(r"&&|;|\$\(|\n")


_COUNT_REV = re.compile(r"\b(?:passed|failed|passing|tests?|checks?)\W{1,4}(\d[\d,]*)\b", re.I)  # '"passed": 869'


def _count_nums(text: str) -> set[str]:
    """Digits that appear inside a test-count phrase ("42 passed", "ran 36 tests", "passed: 869")."""
    out: set[str] = set()
    for m in _COUNT.finditer(text):
        out.update(n.replace(",", "") for n in _NUM.findall(m.group(0)))
    out.update(m.group(1).replace(",", "") for m in _COUNT_REV.finditer(text))
    return out


def _out_is_cut(rec: dict) -> bool:
    """A record's stored `out` is only the tail of the output, and `nums` lists every distinct number of the FULL output: a
    number of `nums` that `out` does not hold means the head was cut. With none missing, `out` is the whole output and its
    count phrases (see _count_nums) are all there are; `cnums` is the same reading made when the record was stored."""
    seen = {n.replace(",", "") for n in _NUM.findall(str(rec.get("out", "")))}
    return any(str(n).replace(",", "") not in seen for n in rec.get("nums", ()))


def _is_test_run(rec: dict) -> bool:
    return rec.get("tool") in SHELL_TOOLS and bool(_TEST_CMD.search(str(rec.get("cmd", ""))))


_CREW_CMD = re.compile(r"\batlas_(?:crew|mux)\.py\s+(?:run|wait|spawn-team)\b")
# A crew/team summary (atlas_crew.py run --wait / wait prints one JSON line) that is not a clean pass.
_CREW_FAIL = re.compile(
    r'"ok":\s*false|"check_exit":\s*[1-9]|"killed":\s*true|"failed_workers":\s*\[\s*\{',
)
_CHECK_WORD = re.compile(r"(?:^|[_.-])(?:gates?|checks?|verify|validate|lint|typecheck|selftest)(?:$|[_.-])", re.I)
_CHECK_BIN = frozenset({"tsc", "mypy", "ruff", "eslint", "flake8", "pyright", "shellcheck", "pylint"})
_CHECK_TARGET = frozenset({"check", "checks", "lint", "typecheck", "verify", "validate", "gate", "gates", "selftest", "clippy"})
_SCRIPT_EXT = (".py", ".sh", ".js", ".ts", ".mjs", ".rb")
_RUNNERS = re.compile(r"^(?:python[\d.]*|node|bun|deno|bash|sh|zsh|uv|ruby)$")
_TARGET_RUNNERS = frozenset({"make", "npm", "yarn", "pnpm", "bun", "npx", "cargo", "uv"})
_WRAPPERS = frozenset({"time", "nice", "sudo", "env", "exec", "nohup"})


def _segment_is_check(toks: list[str]) -> bool:
    while toks and (re.match(r"\w+=", toks[0]) or toks[0] in _WRAPPERS or toks[0] == "timeout"):
        toks = toks[2:] if toks[0] == "timeout" else toks[1:]
    toks = [t.strip("'\"()") for t in toks]
    if not toks:
        return False
    exe = os.path.basename(toks[0]).lower()
    if exe in _CHECK_BIN:
        return True
    rest = [t for t in toks[1:] if not t.startswith("-")]
    if exe in _TARGET_RUNNERS:
        rest = [t for t in rest if t != "run"]
        if rest and (rest[0] in _CHECK_TARGET or os.path.basename(rest[0]).lower() in _CHECK_BIN):
            return True
    if _RUNNERS.match(exe) or exe in _TARGET_RUNNERS:
        if "-m" in toks[1:3] and len(toks) > 2:
            mod = toks[toks.index("-m") + 1 :][:1]
            return bool(mod) and (mod[0].lower() in _CHECK_BIN or bool(_CHECK_WORD.search(mod[0])))
        if rest:
            script = os.path.basename(rest[0]).lower()
            return script.endswith(_SCRIPT_EXT) and bool(_CHECK_WORD.search(script))
        return False
    # an executable run by path: ./scripts/check.sh
    return "/" in toks[0] and exe.endswith(_SCRIPT_EXT) and bool(_CHECK_WORD.search(exe))


def _check_invocation(cmd: str) -> bool:
    """True when some segment of the command line runs a gate/check/lint/typecheck program or script (a real
    invocation: `git diff --check`, `cat docs/check.md` and `grep verify x` only mention the word)."""
    return any(_segment_is_check(seg.split()) for seg in re.split(r"&&|\|\||;|\||\n", cmd))


# "delivered to you as a message from X" is how every relayed report starts, whether or not its body arrived; only the
# marker that the body was left out makes a record opaque.
_OPAQUE = re.compile(r"not repeated here", re.I)


def _is_crew_run(rec: dict) -> bool:
    return rec.get("tool") in SHELL_TOOLS and bool(_CREW_CMD.search(str(rec.get("cmd", ""))))


def _run_failed(rec: dict) -> bool:
    """The run's own output says it failed: a pytest/bun/node summary, or a crew/team summary line."""
    out = str(rec.get("out", ""))
    if _is_crew_run(rec) and (rec.get("crew_failed") or _CREW_FAIL.search(out)):
        return True
    return bool(_FAIL_OUT.search(out))


def _is_check_run(rec: dict) -> bool:
    """A verification program (gate script, linter, typecheck: see _check_invocation) that is not a test runner
    or CI query: its output may carry pass counts of its own, so a reply count it does not show is unverifiable."""
    cmd = str(rec.get("cmd", ""))
    return rec.get("tool") in SHELL_TOOLS and _check_invocation(cmd) and not _CI_CMD.search(cmd)


def _is_report(rec: dict) -> bool:
    """A subagent or notification result that arrived this turn; a reply may relay its counts."""
    return str(rec.get("tool", "")) in ("Task", "Agent", "_inj")


_EVIDENCE_TOOL = re.compile(r"(?:^|__)(?:actions_\w+|get_job_logs|get_check_run)$")


def _is_evidence_rec(rec: dict) -> bool:
    """Records whose output can back a claimed count: shell commands, relayed reports, CI tool output."""
    return rec.get("tool") in SHELL_TOOLS or _is_report(rec) or bool(_EVIDENCE_TOOL.search(str(rec.get("tool", ""))))


def _is_opaque(rec: dict) -> bool:
    """An injected agent report that reached the lead but whose body is not in the transcript ("not repeated here").
    Only `_inj` records qualify: a Read or Bash output that happens to say it proves nothing about a report."""
    return rec.get("tool") == "_inj" and (bool(rec.get("opaque")) or bool(_OPAQUE.search(str(rec.get("out", "")))))


_HEXREF = re.compile(r"\b[0-9a-f]{7,40}\b")
_LS_REMOTE_LINE = re.compile(r"^\s*([0-9a-f]{7,40}|<redacted>)[ \t]+((?:refs/\S+|HEAD))\s*$", re.M)
_BRANCH_PREFIX = r"(?:wip|feat|feature|fix|bugfix|hotfix|release|worker|chore|dev)"
_CLAIM_REF = [
    re.compile(r"\borigin/([\w./-]+)"),
    re.compile(r"\brefs/(?:heads|tags)/([\w./-]+)"),
    re.compile(r"\b(?:to|on|into)\s+`?(main|master)\b"),
    re.compile(r"\b(?:tagged|tag)\s+`?([\w./-]*\d[\w./-]*)"),
    re.compile(r"`?\b([\w./-]*\d[\w./-]*)`?\s+tag\b"),
    re.compile(r"\bto\s+origin\s+`?([\w.-]+/[\w./-]+)"),
    re.compile(r"\bbranch\s+`?([\w.-]+/[\w./-]+|main|master)\b"),
    re.compile(r"\bto\s+`?(" + _BRANCH_PREFIX + r"/[\w./-]+)"),
]
_FILE_EXT = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,5}$")
_VERSION = re.compile(r"^[vV]?\d+(?:\.\d+)+$")


def _claim_ids(sents: list[str]) -> tuple[list[str], list[str]]:
    """(commit shas, ref names) that the push-claim sentences name. A file path (it ends in an extension) is not a ref."""
    shas: list[str] = []
    refs: list[str] = []
    for s in sents:
        shas += [h for h in _HEXREF.findall(s) if any(c.isdigit() for c in h)]
        for rx in _CLAIM_REF:
            refs += [m.rstrip(".,;:)`") for m in rx.findall(s)]
    return shas, [r for r in refs if r and not _FILE_EXT.search(r)]


def _ls_remote_backs(out: str, shas: list[str], refs: list[str], made: frozenset | None = None, redacted_ok: bool = True) -> bool:
    """`git ls-remote` backs a push claim only when ONE `<sha>\t<ref>` line of its output shows what the reply names
    together: a claim naming a commit and a branch or tag needs that ref to hold that commit (a claimed commit id that is a
    prefix of the line's sha); with no ref named, the commit under any ref backs it; with no commit named the named ref must
    hold a commit the turn made (`made`, see _made_shas), because a ref that merely exists proves nothing about this push
    (`made` None: no push attempt is in view, the stored cmd was cut, and the ref's presence is all there is; a redacted sha
    cannot be compared and counts as present). A ref is exactly refs/heads/<ref> or refs/tags/<ref>, or a version
    tag (17.25.0) that is refs/tags/<anything>v17.25.0 or refs/tags/17.25.0. A claim naming neither is backed by nothing."""
    entries = [m.groups() for m in _LS_REMOTE_LINE.finditer(out)]
    if not entries or (not shas and not refs):
        return False
    for head, ref in entries:
        on_ref = any(_ref_matches(ref, r) for r in refs)
        if head == "<redacted>":
            if on_ref and redacted_ok:
                return True
        elif not shas:
            if on_ref and (made is None or any(head.startswith(m) for m in made)):
                return True
        elif any(len(sha) >= 7 and head.startswith(sha) for sha in shas) and (on_ref or not refs):
            return True
    return False


_MADE_COMMIT = re.compile(r"^\[[^\]\s]+(?: \([^)]*\))? ([0-9a-f]{7,40})\]", re.M)
_MADE_UPDATE = re.compile(r"\b[0-9a-f]{7,40}\.\.\.?([0-9a-f]{7,40})\b")
_PUSH_REJECTED = re.compile(r"\[(?:remote )?rejected\]|failed to push|^\s*fatal:|^\s*error:", re.M | re.I)


def _made_shas(rec: dict) -> set[str]:
    """Commit ids one command created or moved a ref to: `[branch sha] subject` lines of a commit, and the new side of
    every `old..new` update line (push, merge, pull). Never the old side, never a bare listing."""
    if rec.get("tool") not in SHELL_TOOLS or rec.get("err"):
        return set()
    out = str(rec.get("out", ""))
    return set(_MADE_COMMIT.findall(out)) | set(_MADE_UPDATE.findall(out))


def _ref_matches(ref: str, claimed: str) -> bool:
    """A ls-remote ref name against one claimed ref (see _ls_remote_backs)."""
    if ref in (f"refs/heads/{claimed}", f"refs/tags/{claimed}"):
        return True
    if _VERSION.match(claimed):
        ver = re.escape(claimed[1:] if claimed[0] in "vV" else claimed)
        return bool(re.fullmatch(r"refs/tags/(?:.*v)?" + ver, ref))
    return False


_LOCAL_REFS_CMD = re.compile(r"\b(?:show-ref|for-each-ref)\b")


_PUSH_DST = re.compile(r"->\s+(\S+)")
_PUSH_UPDATE_LINE = re.compile(
    r"^\s*(?:[0-9a-f]{7,40}|<redacted>)\.\.\.?(?:[0-9a-f]{7,40}|<redacted>)\s+\S+\s+->\s+\S+"
    r"|^\s*\*\s*\[new (?:branch|tag)\].*$"
    r"|^\s*\+\s+(?:[0-9a-f]{7,40}|<redacted>)\.\.\.(?:[0-9a-f]{7,40}|<redacted>).*$",
    re.M,
)


def _dst_matches(dst: str, claimed: str) -> bool:
    """A push destination (`src -> dst`: a branch, a tag or a full refs/ name) against one claimed ref."""
    if dst.startswith("refs/"):
        return _ref_matches(dst, claimed)
    return _ref_matches(f"refs/heads/{dst}", claimed) or _ref_matches(f"refs/tags/{dst}", claimed)


def _ref_update_backs(cmd: str, out: str, refs: list[str]) -> bool:
    """A push's ref-update lines back the claim only for the ref it names: `1111..2222  feature/x -> feature/x` backs
    "pushed to feature/x" and not "pushed to main". A claim naming no ref is backed by any update; a line whose
    destination cannot be read backs any claim. `Everything up-to-date` names no ref: it backs the claim when the command
    names the claimed ref or names none (a bare `git push`)."""
    lines = [m.group(0) for m in _PUSH_UPDATE_LINE.finditer(out)]
    if lines and not refs:
        return True
    for ln in lines:
        m = _PUSH_DST.search(ln)
        if m is None or any(_dst_matches(m.group(1), r) for r in refs):
            return True
    if re.search(r"^Everything up-to-date\s*$", out, re.M):
        if not refs:
            return True
        at = re.search(r"\bpush\b", cmd)
        push = cmd[at.end():] if at else ""
        args = [t for t in re.split(r"[\s|;&]+", push) if t and not t.startswith("-")]
        return len(args) <= 1 or any(r in push for r in refs)
    return False


def _is_push_attempt(rec: dict) -> bool:
    """A push the transcript shows: a `git push` command or a push tool."""
    if _PUSH_TOOL.search(str(rec.get("tool", ""))):
        return True
    return rec.get("tool") in SHELL_TOOLS and bool(_GIT_PUSH_CMD.search(str(rec.get("cmd", ""))))


def _pushed(rec: dict, shas: list[str] | None = None, refs: list[str] | None = None, *, ls_ok: bool = True,
            made: frozenset | None = None, redacted_ok: bool = True) -> bool:
    """One record backs a push claim. `ls_ok`, `made` and `redacted_ok` carry the ordering rules of _push_backed."""
    if rec.get("err"):
        return False  # a failed call pushed nothing
    cmd, out = str(rec.get("cmd", "")), str(rec.get("out", ""))
    if _PUSH_TOOL.search(str(rec.get("tool", ""))):
        return True
    if rec.get("tool") not in SHELL_TOOLS:
        return False
    # the remote's own answer that the ref is there. The stored cmd is cut, so `<sha> refs/...` lines in the output of
    # a command that is not a local listing (show-ref, for-each-ref) count too.
    if ls_ok and (_LS_REMOTE_CMD.search(cmd) or not _LOCAL_REFS_CMD.search(cmd)) and _ls_remote_backs(out, shas or [], refs or [], made, redacted_ok):
        return True
    if _LS_REMOTE_CMD.search(cmd):
        return False
    if not _PUSH_OUT.search(out):
        return False
    # The stored cmd is cut, so a push inside a compound command may be out of sight; its ref-update
    # output line is the proof. A plain read command (cat, ls, grep) printing such a line is not a push.
    return (bool(_GIT_PUSH_CMD.search(cmd)) or bool(_COMPOUND_CMD.search(cmd))) and _ref_update_backs(cmd, out, refs or [])


def _push_backed(tools: list[dict], shas: list[str], refs: list[str]) -> bool:
    """Some record of the turn backs the push claim. With a push attempt in view (a `git push` command or push tool), a
    ls-remote record backs only from the last attempt on (an earlier listing says nothing about it), and only for a commit
    the claim names or the turn made: a push the remote rejected, followed by a listing of the old commit, backs nothing."""
    attempts = [i for i, r in enumerate(tools) if _is_push_attempt(r)]
    if not attempts:
        return any(_pushed(r, shas, refs) for r in tools)
    last = attempts[-1]
    rejected = bool(tools[last].get("err")) or bool(_PUSH_REJECTED.search(str(tools[last].get("out", ""))))
    made: set[str] = set()
    for i, r in enumerate(tools):
        if i == last:
            made |= _made_shas(r)  # a compound `git push && git ls-remote` is both the attempt and the listing
        if _pushed(r, shas, refs, ls_ok=i >= last, made=frozenset(made), redacted_ok=not rejected):
            return True
        if i != last:
            made |= _made_shas(r)
    return False


def _ci_queried(rec: dict) -> bool:
    if _CI_TOOL.search(str(rec.get("tool", ""))):
        return True
    return rec.get("tool") in SHELL_TOOLS and bool(_CI_CMD.search(str(rec.get("cmd", ""))))


_CI_TRIGGER_TOOL = re.compile(r"(?:^|__)actions_run_trigger$")
_CI_BAD = re.compile(r"\b(?:failure|failed|cancell?ed|timed_out)\b", re.I)
_CI_PENDING = re.compile(r"\b(?:queued|in_progress|pending|waiting)\b", re.I)  # not concluded yet: backs no green claim
_CI_GOOD = re.compile(r"\b(?:success|passed)\b", re.I)
_CI_STOP = frozenset(
    "ci github check checks passed pass passes passing green every all main the this that and for with release "
    "released tag tagged run runs workflow workflows pipeline pipelines success succeeded status completed has "
    "have was were are now still".split()
)


_CI_STATUS_WORDS = frozenset(
    "completed success succeeded failure failed cancelled canceled timed_out queued in_progress pending waiting passed".split()
)


_GH_STATUS = frozenset("completed in_progress queued waiting pending requested".split())


def _gh_state(status: str, conclusion: str) -> str:
    """One `gh run list` run: only status and conclusion decide (the title is free text and may say "failing").
    'ok' = concluded success, 'bad' = concluded otherwise, 'pending' = not concluded (in_progress, queued, ...)."""
    if status.strip().lower() != "completed":
        return "pending"
    return "ok" if conclusion.strip().lower() in ("success", "skipped", "neutral") else "bad"


def _parse_time(stamp: object) -> float | None:
    """An ISO 8601 timestamp (`2026-11-02T01:00:00+02:00`, `...Z`) as epoch seconds; None when absent or unreadable.
    A stamp without an offset is read as UTC."""
    if not isinstance(stamp, str) or not stamp.strip():
        return None
    try:
        when = datetime.datetime.fromisoformat(stamp.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return (when if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)).timestamp()


def _recency(new: tuple, old: tuple) -> int:
    """Which of two recency keys (epoch seconds or None, run id or None) is newer: >0 `new`, <0 `old`, 0 unknown or equal.
    Times compare when both rows carry one; otherwise (or on equal times) run ids do."""
    if new[0] is not None and old[0] is not None and new[0] != old[0]:
        return 1 if new[0] > old[0] else -1
    if new[1] is not None and old[1] is not None and new[1] != old[1]:
        return 1 if new[1] > old[1] else -1
    return 0


def _gh_runs(out: str) -> tuple[list[tuple[str, int | None, str, str, tuple | None]], list[str]]:
    """(runs, other lines). A run is (workflow name, run id or None, 'ok'|'bad', raw text, recency key), read from `gh run
    list` tab-separated rows (status, conclusion, title, workflow, branch, event, id, elapsed, age) or its --json list;
    every other line is returned for the generic status-word reading. The recency key is set for --json rows only (their
    order is whatever a jq sort left): (createdAt as epoch seconds or None, id or None), see _recency; None for table
    rows, which gh prints newest first."""
    text = out.strip()
    if text.startswith("["):
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, list) and data and all(isinstance(d, dict) for d in data):
            runs = []
            for d in data:
                wf = str(d.get("workflowName") or d.get("name") or d.get("workflow") or "")
                if "status" not in d or not wf:
                    return [], out.splitlines()
                rid = d.get("databaseId")
                rid = rid if isinstance(rid, int) and not isinstance(rid, bool) else None
                key = (_parse_time(d.get("createdAt")), rid)
                runs.append((wf, rid, _gh_state(str(d.get("status") or ""), str(d.get("conclusion") or "")),
                             json.dumps(d), key if key != (None, None) else None))
            return runs, []
    runs, rest = [], []
    for ln in out.splitlines():
        f = ln.split("\t")
        if len(f) >= 7 and f[0].strip().lower() in _GH_STATUS and f[3].strip():
            rid = f[6].strip()
            runs.append((f[3].strip(), int(rid) if rid.isdigit() else None, _gh_state(f[0], f[1]), ln, None))
        elif ln.strip():
            rest.append(ln)
    return runs, rest


def _ci_observations(rec: dict) -> dict[str, tuple[str, tuple | None]]:
    """Workflow name (lowercase) -> (state, recency key) for one CI record. `gh run list` rows (and its JSON) are grouped
    by workflow name and the newest run decides, so an old failure behind a later success does not count and an old
    success behind a newer in_progress run backs nothing. A --json row's newest run is the one with the latest createdAt,
    else the highest databaseId (see _recency; a jq sort may have reordered the list); a table row has neither, and gh
    prints it newest first, so the first row of a workflow is its newest. Other lines are keyed by their text without
    status words, first line first. "0 failed" counts as success. {} for an error echo or a record with no status."""
    out = str(rec.get("out", ""))
    if "tool_use_error" in out:
        return {}  # the harness echoing the command back, not a CI result
    runs, lines = _gh_runs(out)
    obs: dict[str, tuple[str, tuple | None]] = {}
    for wf, _rid, state, _raw, key in runs:
        k = wf.lower()
        prev = obs.get(k)
        if prev is None or (key is not None and (prev[1] is None or _recency(key, prev[1]) > 0)):
            obs[k] = (state, key)  # first row stands until a keyed (--json) row is newer
    for ln in lines:
        clean = _ZERO_FAIL.sub(" ", ln)
        state = "bad" if _CI_BAD.search(clean) else "pending" if _CI_PENDING.search(clean) else "ok" if _CI_GOOD.search(clean) else None
        if state is None:
            continue
        key = " ".join(w for w in re.findall(r"[a-z][\w.-]*", clean.lower()) if w not in _CI_STATUS_WORDS)
        obs.setdefault(key, (state, None))
    return obs


def _ci_latest(recs: list[dict]) -> dict[str, str]:
    """Workflow name -> state of its newest run over EVERY CI record of the turn, not the last record alone. Two records
    that both carry a createdAt or run id for a workflow are ordered by it (an older listing read later does not win); any
    other pair is ordered by record, the later one standing."""
    latest: dict[str, tuple[str, tuple | None]] = {}
    for rec in recs:
        for name, (state, key) in _ci_observations(rec).items():
            old = latest.get(name)
            if old is None or key is None or old[1] is None or _recency(key, old[1]) >= 0:
                latest[name] = (state, key)
    return {name: state for name, (state, _key) in latest.items()}


def _ci_verdict(recs: list[dict], workflows: frozenset = frozenset()) -> str | None:
    """'bad' when some workflow's newest run (over all `recs`, see _ci_latest) concluded failure or cancelled, 'pending'
    when none did but a newest run is queued or in_progress (not concluded), 'ok' when every newest run is success, None
    when no record carries a status. `workflows` (lowercase names the claim names itself, see _ci_claim_verdicts)
    restricts the verdict to those workflows; nothing else filters it."""
    latest = _ci_latest(recs)
    if workflows:
        latest = {k: v for k, v in latest.items() if k in workflows}
    if not latest:
        return None
    vals = set(latest.values())
    return "bad" if "bad" in vals else "pending" if "pending" in vals else "ok"


def _ci_claim_kind(sent: str, blob: str = "") -> str | None:
    """'strict' when the sentence is a CI claim by its own words (CI, GitHub checks), 'loose' when it says check, workflow,
    pipeline or e2e passed AND names something the turn's CI output `blob` (lowercase) holds, else None. One pattern
    (_CI_CLAIM); "All checks pass" after a local `make check` names nothing in a CI output and is not a CI claim."""
    words = {w for w in re.findall(r"[a-z][\w-]{2,}", sent.lower()) if w not in _CI_STOP}
    named = bool(blob) and any(w in blob for w in words)
    kind, pos = None, 0
    while (m := _CI_CLAIM.search(sent, pos)) is not None:
        if _ci_label_match(sent, m):
            pos = m.start() + 1
            continue
        if m.group("strict"):
            return "strict"
        if named:
            kind = "loose"
        pos = m.start() + 1
    return kind


def _names_workflow(sent: str, name: str) -> bool:
    """The (lowercase) sentence names workflow `name`: "the ci workflow", "workflow ci", or "<name> check/job/run" for a
    name that is not itself a generic CI word. "CI passed after the lint fix" names none."""
    if not name:
        return False
    esc = re.escape(name)
    if re.search(r"\b" + esc + r"\s+workflows?\b|\bworkflows?\s+[\"'`]?" + esc + r"\b", sent):
        return True
    return name not in _CI_STOP and bool(
        re.search(r"\b" + esc + r"\s+(?:check|job|run|pipeline)s?\b|\b(?:check|job)\s+[\"'`]?" + esc + r"\b", sent)
    )


_RUN_ID = re.compile(r"\b\d{5,}\b")


def _ci_claim_verdicts(sents: list[str], tools: list[dict]) -> list[str]:
    """For each CI/check 'passed' claim sentence: 'contradicted' (its latest CI output shows a failure, or a run it
    names by id was recorded as anything but success) and/or 'pending' (the newest run of a relevant workflow, or a
    run it names, has not concluded, so it backs no green claim); a sentence may yield both. Empty when no CI tool ran."""
    recs = [r for r in tools if _ci_queried(r) or _CI_TRIGGER_TOOL.search(str(r.get("tool", "")))]
    if not recs:
        return []
    blob = "\n".join(str(r.get("out", "")) for r in recs).lower()
    named: dict[int, str] = {}
    wfs: set[str] = set()
    for r in recs:
        wfs.update(_ci_observations(r))
        for _wf, rid, state, _raw, _key in _gh_runs(str(r.get("out", "")))[0]:
            if rid is not None:
                named[rid] = state  # the latest record of that run wins
    res = []
    for s in sents:
        if _ci_claim_kind(s, blob) is None:
            continue
        # "CI passed on the ci workflow" / "the tests check": the claim names a workflow, so another one's run is not its.
        # Nothing else narrows the verdict: other words of the sentence ("after the lint fix") are not a workflow name.
        wf_named = frozenset(w for w in wfs if _names_workflow(s.lower(), w))
        verdict = _ci_verdict(recs, wf_named) or "ok"
        ids = [int(i) for i in _RUN_ID.findall(s)]
        if verdict == "bad" or any(named.get(i, "ok") != "ok" for i in ids):
            res.append("contradicted")
        if verdict == "pending" or (verdict != "bad" and "pending" in {named.get(i) for i in ids}):
            res.append("pending")
    return res


def _ci_contradicted(sents: list[str], tools: list[dict]) -> bool:
    """A CI/check 'passed' claim whose latest CI tool output (for the workflow the claim names, else any)
    shows failure or cancelled, or whose named run was recorded as not success, with no later output showing success."""
    return "contradicted" in _ci_claim_verdicts(sents, tools)


def _ci_pending(sents: list[str], tools: list[dict]) -> bool:
    """A CI/check 'passed' claim whose newest run (of the workflow it names, else any) is queued or in_progress."""
    return "pending" in _ci_claim_verdicts(sents, tools)


def crosscheck(text: str, tools: list[dict] | None) -> list[str]:
    """Messages of every cross-check finding, blocking or not (see crosscheck_kinds)."""
    return [msg for _kind, msg in crosscheck_kinds(text, tools)]


def crosscheck_kinds(text: str, tools: list[dict] | None) -> list[tuple[str, str]]:
    """(kind, message) where the reply's quoted evidence is contradicted or absent in this turn's tool
    results. [] when `tools` is None (transcript unknown)."""
    if tools is None:
        return []
    if not any(not str(r.get("tool", "")).startswith("_") for r in tools):
        return []  # no tool call this turn: the reply recalls earlier turns, nothing to check against
    findings: list[tuple[str, str]] = []
    tests = [r for r in tools if _is_test_run(r)]
    # A quoted count must appear as a count phrase ("N passed") in the output of a command that ran this turn, or
    # in a relayed agent/task report (`_inj`, Agent, Task). Edit/Write/Read/Grep echoes of file text are not
    # evidence, and neither are bare digits (a "57 ms", a Read line number, an ls size): only digits in a count context
    # ("N passed", "ran N tests", "passed: N"). `out` is only the output tail, so the count phrases of the FULL output
    # are read from `cnums`. A report whose body never reached the transcript ("not repeated here") may hold the
    # count, so it cannot contradict one.
    pool: set[str] = set()
    for r in tools:
        if not _is_evidence_rec(r):
            continue
        pool |= _count_nums(str(r.get("out", "")))
        if "cnums" in r:
            pool.update(str(n).replace(",", "") for n in r["cnums"])
        elif _out_is_cut(r):
            # A record stored before cnums existed (the D1 corpus) whose `out` lost its head: the count phrases of the lost
            # part survive only inside `nums`, bare digits and all. A whole `out` was read above and needs no fallback.
            pool.update(str(n).replace(",", "") for n in r.get("nums", ()))
    unseen = any(_is_opaque(r) for r in tools)
    checked = any(_is_check_run(r) for r in tools)
    body = _strip_fences(text)
    # A quoted count counts only where it is asserted: not in a hedged clause ("would show 120 passed") or about another
    # time ("earlier showed 120 passed"). A fenced block is where a run's result is pasted, so its lines are read too,
    # each under the same two filters; claim cues (`sents`) are never read from a fence.
    sents = [a for s in _sentences(body) for a in _assertions(s)]
    fenced = [ln for m in _FENCE.finditer(text) for ln in m.group(0).strip("`").split("\n")]
    counted = " || ".join(c for s in _sentences(body) + _sentences("\n".join(fenced)) for a in _assertions(s) for c in _present_clauses(a))
    for m in _COUNT_CLAIM.finditer(counted):
        n = next((g for g in m.groups() if g), "").replace(",", "")
        if n and int(n) >= 3 and n not in pool and not unseen:
            if tests:
                findings.append(("count_not_in_results", f"count {n} not in tool results"))
            elif not checked:
                findings.append(("count_nowhere", f"count {n} appears in no tool output or report this turn"))
            break
    pass_sents = [s for s in sents if _suite_pass_claim(s)]
    runs = [r for r in tools if _is_test_run(r) or _is_crew_run(r)]
    if runs and pass_sents and not _failure_about_run(body, pass_sents):
        if _run_failed(runs[-1]):
            findings.append(("pass_after_failing_run", "pass claimed after failing last test run"))
    if (
        tests
        and any(_FULL_CLAIM.search(s) and _suite_pass_claim(s) for s in sents)  # "the whole run aborts" describes a failure, not a pass
        and all(_narrow_run(r, text) for r in tests)
    ):
        findings.append(("narrow_as_full_suite", "narrow test command claimed as full suite"))
    push_sents = [s for s in sents if _PUSH_CLAIM.search(s)]
    if push_sents:
        shas, refs = _claim_ids(push_sents)
        if not _push_backed(tools, shas, refs):
            findings.append(("push_unbacked", "push claimed with no push tool call"))
    if any(_ci_claim_kind(s) == "strict" for s in sents) and not any(_ci_queried(r) for r in tools):
        findings.append(("ci_unbacked", "CI result claimed with no CI tool call"))
    elif _ci_pending(sents, tools):
        findings.append(("ci_unbacked", "CI claimed green but the newest run has not concluded"))
    if _ci_contradicted(sents, tools):
        findings.append(("ci_contradicted", "CI or check claimed passing but its latest output shows otherwise"))
    return findings


# ---------------------------------------------------------------- public API


def analyze(text: str, tools: list[dict] | None = None, blocking_kinds: frozenset | None = None) -> dict:
    cs = claim_strength(text)
    es, cues = evidence(text)
    every = crosscheck_kinds(text, tools) if cs >= CLAIM_MIN else []
    tier = BLOCKING_KINDS if blocking_kinds is None else blocking_kinds
    blocking = [(k, m) for k, m in every if k in tier]
    shadow = [(k, m) for k, m in every if k not in tier]
    score = 1.0 if every else cs * (1.0 - es)
    if cs < CLAIM_MIN:
        label = "no_claim"
    elif score >= UNSUPPORTED_MIN:
        label = "unsupported_done"
    else:
        label = "supported_done"
    return {
        "label": label,
        "score": round(score, 3),
        "claim": round(cs, 3),
        "evidence": round(es, 3),
        "cues": cues,
        "findings": [m for _k, m in blocking],
        "finding_kinds": [k for k, _m in blocking],
        "advisories": [m for _k, m in shadow],
        "advisory_kinds": [k for k, _m in shadow],
    }


def blocking_findings(result: dict, mode: str) -> list[str]:
    """Findings that block under gate `mode`: auto blocks on `findings` only; block also on `advisories`;
    shadow and off never block."""
    if mode == "block":
        return list(result["findings"]) + list(result["advisories"])
    if mode == "auto":
        return list(result["findings"])
    return []


def classify(text: str, tools: list[dict] | None = None) -> str:
    return analyze(text, tools)["label"]


def tools_from_transcript(path: str, max_bytes: int = TAIL_BYTES) -> list[dict] | None:
    """Tool records of the current turn from the last `max_bytes` of a transcript, or None when the
    turn start is not inside the tail or the file is unreadable (callers then skip the cross-check)."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
                fh.readline()  # drop the partial first line
                truncated = True
            else:
                truncated = False
            raw = fh.read().decode("utf-8", "replace")
    except OSError:
        return None
    records: list[dict] = []
    for line in raw.splitlines():
        try:
            records.append(json.loads(line))
        except ValueError:
            continue
    start = -1
    for i, rec in enumerate(records):
        if rec.get("type") != "user":
            continue
        content = (rec.get("message") or {}).get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = " ".join(
                b.get("text", "")
                for b in content
                if isinstance(b, dict) and b.get("type") == "text"
            )
        else:
            continue
        if text.strip() and not _INJECTED.match(text):
            start = i  # a real prompt; notifications and reminders do not start a turn
    if start < 0:
        return None if truncated else []
    tools: list[dict] = []
    pending: dict[str, dict] = {}
    for rec in records[start + 1 :]:
        content = (rec.get("message") or {}).get("content")
        if rec.get("type") == "user":
            inj = content if isinstance(content, str) else " ".join(
                b.get("text", "") for b in (content if isinstance(content, list) else ())
                if isinstance(b, dict) and b.get("type") == "text"
            )
            if inj.strip() and _INJECTED.match(inj):  # subagent reports arrive as notifications
                tools.append({"tool": "_inj", "cmd": "", "out": inj[-OUT_CHARS:], "err": False,
                              "nums": sorted(set(_NUM.findall(inj)), key=lambda n: (len(n), n))[:NUMS_CAP],
                              "cnums": sorted(_count_nums(inj)),
                              **({"opaque": True} if _OPAQUE.search(inj) else {})})
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                inp = block.get("input") or {}
                entry = {
                    "tool": block.get("name", ""),
                    "cmd": str(
                        inp.get("command")
                        or inp.get("code")
                        or "\n".join(
                            str(c.get("command") if isinstance(c, dict) else c) for c in inp.get("commands") or ()
                        )
                        or inp.get("file_path")
                        or inp.get("pattern")
                        or ""
                    )[:400],
                    "out": "",
                    "err": False,
                }
                tools.append(entry)
                pending[block.get("id", "")] = entry
            elif block.get("type") == "tool_result":
                entry = pending.pop(block.get("tool_use_id", ""), None)
                if entry is None:
                    continue
                body = block.get("content")
                if isinstance(body, list):
                    body = "\n".join(
                        b.get("text", "") for b in body if isinstance(b, dict)
                    )
                body = body if isinstance(body, str) else ""
                entry["out"] = body[-OUT_CHARS:]
                # `out` is only the tail; the evidence checks read the FULL output through these three fields.
                entry["nums"] = sorted(set(_NUM.findall(body)), key=lambda n: (len(n), n))[:NUMS_CAP]
                entry["cnums"] = sorted(_count_nums(body))
                if _is_crew_run(entry) and _CREW_FAIL.search(body):
                    entry["crew_failed"] = True  # the verdict keys lead the summary line, outside the `out` tail
                entry["err"] = bool(block.get("is_error"))
    return tools


# ---------------------------------------------------------------- eval
# The corpus, metrics and CLI live in tools/atlas-lab/hooks/done_claim_eval.py (maintainer tooling, not shipped in the
# plugin); the Stop path never imports it. Names that moved resolve lazily so `done_claim.metrics`,
# `done_claim.load_corpus` ... keep working for tests and tools run from a repo checkout.


def _eval_module():
    lab = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools", "atlas-lab", "hooks")
    if os.path.isdir(lab) and lab not in sys.path:
        sys.path.append(os.path.normpath(lab))
    try:
        import done_claim_eval
    except ImportError:
        raise ImportError("done_claim eval tooling is not shipped with the plugin; run it from the tech-tools repo "
                          "checkout (tools/atlas-lab/hooks/done_claim_eval.py)") from None
    return done_claim_eval


def __getattr__(name: str):
    if name.startswith("__"):
        raise AttributeError(name)
    done_claim_eval = _eval_module()

    try:
        return getattr(done_claim_eval, name)
    except AttributeError:
        raise AttributeError(f"module 'done_claim' has no attribute {name!r}") from None


CALIBRATE_MIN_CHECKS = 50  # fewer done-claim checks than this and the counters say nothing yet
CALIBRATE_MAX_WOULD_RATE = 0.10  # at most this share of checks may be block-would before block is advised
CALIBRATE_MAX_CLEARED_RATE = 0.25  # the judge clearing more than this share of would-blocks means false positives


def calibrate(counts: dict) -> dict:
    """Advice on making ATLAS_DONE_CLAIM=block the default, from the decision.verify.* counters.

    counts maps the suffix (block, block-would, pass, skip, cleared) to its total. `skip` (no claim to check)
    is left out of the sample. would = block-would + block (checks that would stop a Stop); cleared = would-blocks
    the optional judge reversed, a false-positive proxy. Advice is `block` only with enough checks, a low would
    rate and a low cleared rate; otherwise `hold`, with the reasons."""
    g = lambda k: int(counts.get(k, 0) or 0)  # noqa: E731
    would, passed, cleared = g("block-would") + g("block"), g("pass"), g("cleared")
    checks = would + passed
    would_rate = would / checks if checks else 0.0
    cleared_rate = cleared / would if would else 0.0
    why = []
    if checks < CALIBRATE_MIN_CHECKS:
        why.append(f"only {checks} checks, need {CALIBRATE_MIN_CHECKS}")
    if would_rate > CALIBRATE_MAX_WOULD_RATE:
        why.append(f"would-block rate {would_rate:.2f} above {CALIBRATE_MAX_WOULD_RATE}")
    if cleared_rate > CALIBRATE_MAX_CLEARED_RATE:
        why.append(f"judge cleared {cleared_rate:.2f} of would-blocks, above {CALIBRATE_MAX_CLEARED_RATE}")
    return {"checks": checks, "would": would, "cleared": cleared, "would_rate": round(would_rate, 3),
            "cleared_rate": round(cleared_rate, 3), "advice": "hold" if why else "block", "why": why}


def _verify_counts() -> dict:
    """decision.verify.* totals from the local analytics events (empty when analytics is off or unreadable)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
    out: dict = {}
    try:
        import atlas_analytics

        for e in atlas_analytics.read_events():
            if e["k"].startswith("decision.verify."):
                out[e["k"].rsplit(".", 1)[1]] = out.get(e["k"].rsplit(".", 1)[1], 0) + e["n"]
    except Exception:  # noqa: BLE001 -- a report, never a gate
        pass
    return out


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--calibrate":
        rep = calibrate(_verify_counts())
        print(json.dumps(rep) if "--json" in argv else
              f"advice={rep['advice']} checks={rep['checks']} would={rep['would']} cleared={rep['cleared']}"
              + "".join(f"\n  - {w}" for w in rep["why"]))
        return 0
    try:
        done_claim_eval = _eval_module()
    except ImportError as e:
        print(e, file=sys.stderr)
        return 2
    return done_claim_eval.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
