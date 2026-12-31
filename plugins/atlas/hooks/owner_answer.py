"""What the owner allowed for git, read from the session transcript the harness names (Claude Code, omp, Pi).

Only the main chain counts: the owner's typed prompts, and the lead's last visible reply before each one.
Tool results, subagent records, injected messages and files the hook payload does not name are never read.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
from datetime import datetime

from phase_gate import _TAKEBACK, _typed, refused_verbs

_FRESH_S = 1800
# A choice made in Pi's question dialog names its action and branch, so talk after it does not blur it.
_CHOICE_S = 7200
_ACTIONS = ("commit", "push", "merge", "pr")
_APPROVAL_S = 120  # the guard approves `atlas_git.py allow` and the command runs at once
_PR = r"(?:pr|pull request)"
_QUESTION = re.compile(r"(?:[^.!?\n]|\.(?=\w))*\?")
_OPTION = re.compile(r"^\s*(\d+)[.)]\s")
_LIST_LINE = re.compile(r"^\s*(?:\d+[.)]|[-*])\s")
_REMOTES = {"origin", "upstream", "remote", "github"}
_REF = r"[\w./-]+"
# "push main" without "to": only names nobody uses for anything else ("push notifications" is talk).
_MAINLINE = r"(?:main|master|trunk|production|prod|staging|development|develop|dev)"
# One whole clause that tells the lead to act; anything longer ("push to main fails") is talk about it.
_ORDER = re.compile(
    r"(?:(?:yes|ok|okay|please|now|also|just|so|go ahead|you can|you may)\s+)*(?:go ahead and\s+)?"
    r"(?P<verb>commit|push|merge|(?:open|create|raise|make)(?: a| the)? %s)"
    r"(?:\s+(?:it|this|that|them|everything|all|(?:the|these|those|my|your) (?:changes?|branch|commit|fix|work|%s)"
    r"|[\w.-]*/[\w./-]+|(?<=push )(?P<bare_ref>%s)(?![\w./-])))?"
    r"(?:\s+(?:origin|upstream)\s+(?P<remote_ref>%s))?"
    r"(?:\s+(?:up )?(?:to|into|onto)\s+(?:(?:origin|upstream)[ /])?(?P<ref>%s))?"
    r"(?:\s+as\s+[\w.-]+)?(?:\s+(?:now|please|too|as well|then|thanks))*" % (_PR, _PR, _MAINLINE, _REF, _REF), re.I)
_CLAUSE = re.compile(r"[!;,\n]|\.(?=\s|$)|\s+(?:and then|and|then)\s+")
# A message approves only when every part of it is on this list; any other text means the lead asks again.
_GO = r"(?:yes|yep|yeah|y|ok|okay|sure|go ahead|go|do it|proceed|approved|approve|sounds good|ship it|lgtm|validate: ?approve)"
_COURTESY = r"(?:please|thanks|thank you)"
_PLAIN = re.compile(r"(?:%s[\s,.!]+)*%s(?:[\s,.!]+(?:%s|%s))*[\s.!]*" % (_COURTESY, _GO, _GO, _COURTESY), re.I)
_CHOICE = re.compile(r"(?:option )?(\d+)[.)]?(?:[\s,]+%s)?[.!]?" % _COURTESY, re.I)
# "Option 1: Push main, then tag": what a click on an answer button sends, or an option typed out.
_QUOTED_CHOICE = re.compile(r"(?:option )?(\d+)\s*[.):-]\s+(\S.*)", re.I | re.S)
_GO_THEN = re.compile(rf"^\s*({_GO})\s*(?::|\s-)\s+", re.I)
# "commit it, don't push" only narrows the order beside it, so it may stand as its own clause.
_REFUSE = re.compile(r"(?:(?:but|and) +)?(?:don'?t|do not) +(?:commit|push|merge|(?:open|create)(?: a| the)? %s)"
                     r"(?: +(?:it|this|that|them|anything|yet))*" % _PR, re.I)
# A question asks for an action only when all of it is an offer to do it: offer words, then steps joined by
# "and"/"then"/commas, each a git action with its object and target or a short preparatory one. Anything
# else ("why did the push fail?", "check the commit on main?") is talk about git, so it asks for nothing.
_OFFER = (r"(?:(?:so|ok|okay|also|now|then|and)[, ]+)*"
          r"(?:(?:(?:should|shall|may|can|could) (?:i|we)|(?:do you )?want me to|would you like me to"
          r"|(?:is it )?(?:ok|okay)(?: for me)? to|(?:is it )?(?:ok|okay) if i|ready for me to|approve(?: me to)?)\s+)?"
          r"(?:(?:go ahead and|also|now|then)\s+)?")
_HEAD = r"(?:commit|push|merge|(?:open|create|raise|make)(?: a| an| the)? %s)" % _PR
_OBJECT = (r"(?:it|this|that|them|everything|all(?: of (?:this|that|it|them))?"
           r"|(?:all )?(?:the|these|those|my|your) (?:\w+ )?(?:changes?|branch|commits?|fix|work|files?|%s)"
           r"|[\w.-]*/[\w./-]+|(?<=push )%s(?![\w./-]))" % (_PR, _MAINLINE))
_TARGET = r"(?:up )?(?:to|into|onto|on|against) (?:the )?(?:(?:origin|upstream) )?%s(?: branch)?" % _REF
_VERSION = r"as (?:[\w-]+ )?v?\d[\w.]*(?: and (?:[\w-]+ )?v?\d[\w.]*)*"
_GIT_STEP = (r"%s(?: %s)?(?: (?:for (?:this|it|the branch)))?(?: (?:origin|upstream) %s)?(?: %s)?(?: %s)?"
             r"(?: (?:now|please|too|as well|only|first|for you))*" % (_HEAD, _OBJECT, _REF, _TARGET, _VERSION))
_PREP_STEP = (r"(?:bump|tag|stage|add|update|fix|rebase|squash|amend|run|rerun|release|publish|finish)"
              r"(?: (?!(?:commit|push|merge|how|why|whether|what|so|that|which|to)\b)[\w.'-]+){0,4}")
_STEP = r"(?:%s|%s)" % (_GIT_STEP, _PREP_STEP)
_PROPOSAL = re.compile(r"%s(?P<steps>%s(?:(?:, and |, then |, | and then | and | then )%s)*)[.?]?" % (_OFFER, _STEP, _STEP),
                       re.I)
_STEP_VERB = re.compile(r"(?:^|, |\band |\bthen )(commit|push|merge|open|create|raise|make)\b", re.I)
_LABEL = re.compile(r"^\W*DECISION NEEDED[^:?]*:|^\s*(?:\d+[.)]|[-*])\s+|\((?:default|recommended)\)", re.I)
_STOP = re.compile(r"^\W*(?:no|stop|wait|cancel|hold)\b", re.I)
_STEP_SPLIT = re.compile(r", and |, then |, | and then | and | then ", re.I)
# The branch a git step names; a yes to "commit to feature-x?" is a yes for feature-x only.
_BRANCH = re.compile(r"\b(?:(?:to|into|onto|on|against) (?:the )?(?:(?:origin|upstream) )?|(?:origin|upstream) )(%s)" % _REF,
                     re.I)

_PUSH_BARE = re.compile(rf"\bpush ({_MAINLINE})(?![\w./-])", re.I)


def _branches(text: str) -> set:
    return {b.rstrip(".") for b in _BRANCH.findall(text) + _PUSH_BARE.findall(text)}


# An option may be written as the answer it stands for ("1. Yes, commit and push"). Only the option the
# owner's answer picks loses that "yes,": anywhere else it would make any "Yes, ..." line the question.
_YES_OPTION = re.compile(r"^(\s*\d+[.)]\s+)yes,\s*", re.I)


def _unquoted(text: str) -> str:
    """Drop a double quote that spans lines: the lines inside it are reported text. An odd count means the
    pairs cannot be told apart, so everything from the first quote to the last goes."""
    text = re.sub("[\u201c\u201d]", '"', text)

    def drop(m):
        return '""' if "\n" in m.group() else m.group()

    return re.sub(r'"[^"]*"' if text.count('"') % 2 == 0 else r'"(?s:.*)"', drop, text)


def _own_lines(block: list) -> list:
    """The block's lines outside every numbered option and the indented lines that continue one."""
    own, in_option = [], False
    for line in block:
        in_option = bool(_OPTION.match(line)) or (in_option and line[:1].isspace())
        if not in_option:
            own.append(line)
    return own


def _asked(reply: str, choice: str | None = None, words: str = "") -> tuple:
    """({verb asked about: branches named for it}, the asking text). Statements outside a decision request
    never ask. `choice` is the option number the owner answered with, `words` what they quoted of it; without a
    choice the default is what was asked. Only the list of the decision itself counts, not one that follows it."""
    text = re.sub(r"(```|~~~).*?(?:\1|\Z)", "", reply, flags=re.S).replace("`", "").replace("*", "")
    lines = [ln for ln in _unquoted(text).splitlines() if not ln.lstrip().startswith(">")]
    block, rest, inside, options, numbered = [], [], False, {}, {}
    for i, line in enumerate(lines):
        if "DECISION NEEDED" in line:
            inside, options = True, {}
        elif inside and not line.strip():
            following = next((n for n in lines[i + 1 :] if n.strip()), "")
            inside = bool(_LIST_LINE.match(following))
        (block if inside else rest).append(line)
        if m := _OPTION.match(line):
            numbered[m.group(1)] = i
            if inside:
                options.setdefault(m.group(1), i)
    options = {number: lines[i] for number, i in options.items()}
    if choice:
        if choice not in options:
            return {}, ""
        own = _letters(_OPTION.sub("", options[choice]))
        # a bare number beside two lists could mean either
        if not (own + " ").startswith(words + " ") if words else lines[numbered[choice]] != options[choice]:
            return {}, ""
        block, rest = [_YES_OPTION.sub(r"\1", options[choice])], []
    elif len(options) > 1:  # a plain yes takes the default, so only that option is asked
        named = re.search(r"default\D{0,12}?(\d)", "\n".join(ln for ln in block if not _OPTION.match(ln)), re.I)
        default = options.get(named.group(1), "") if named else next(
            (ln for ln in options.values() if "default" in ln.lower()), "")
        block = _own_lines(block) + [_YES_OPTION.sub(r"\1", default)]
    sentences = [part for ln in block for part in re.split(r"(?<=[.?!])\s+", _LABEL.sub("", ln))]
    sentences += _QUESTION.findall("\n".join(rest))
    offers, verbs = [], {}
    for sentence in sentences:
        sentence = " ".join(re.sub(r"\b(?:origin|upstream)/", "", _LABEL.sub("", _typed(sentence))).split())
        sentence = re.sub(r" (?=[.?]$)", "", sentence)  # "main (default)." loses the marker, not the period
        m = _PROPOSAL.fullmatch(sentence)
        if m:
            steps = [(v.group(1).lower(), _branches(step)) for step in _STEP_SPLIT.split(m.group("steps"))
                     if (v := _STEP_VERB.match(step))]
            named = set().union(*(b for _, b in steps))
            for verb, own in steps:
                verbs.setdefault(verb if verb in ("commit", "push", "merge") else "pr", set()).update(own or named)
            offers.append(sentence)
    asking = "\n".join(offers)
    for verb in refused_verbs(asking):
        verbs.pop(verb, None)
    return verbs, asking


# Claude Code writes a slash command and its output as user records; the owner did not type that text.
_ECHO = ("<command-", "<local-command-")


# Said while work runs: keeps a standing yes, and never is one.
_GO_ON = re.compile(r"(?:please )?(?:go on|carry on|continue|keep going)(?: please)?[.!]*", re.I)


def _harmless(prompt: str) -> bool:
    """True when the whole message is go words, courtesy and bare "don't <verb>" (which narrows only)."""
    clauses = [c.strip() for c in _CLAUSE.split(_said(prompt)) if c.strip()]
    return bool(clauses) and all(_PLAIN.fullmatch(c) or _GO_ON.fullmatch(c) or re.fullmatch(_COURTESY, c, re.I) or _REFUSE.fullmatch(c)
                                 for c in clauses)


def _said(prompt: str) -> str:
    """The whole message, quotes and fences included: text of any kind beside a yes voids it."""
    return prompt.strip().replace("\u2019", "'")


def _letters(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def _picked(prompt: str, reply: str) -> tuple:
    """(number of the option the owner picked or None, the words they quoted of it). Words after the number must be that option's own, from its
    start: anything else beside a number is a question or a condition, and picks nothing."""
    said = _said(prompt)
    if bare := _CHOICE.fullmatch(said):
        return bare.group(1), ""
    quoted = _QUOTED_CHOICE.fullmatch(said)
    if not quoted:
        return None, ""
    number, words = quoted.group(1), _letters(quoted.group(2))
    options = [ln[m.end():].strip() for ln in reply.splitlines() if (m := _OPTION.match(ln)) and m.group(1) == number]
    # with a question mark it is an answer only when the whole option is that question
    fits = ((lambda option: option.endswith("?") and _letters(option) == words) if said.endswith("?")
            else (lambda option: (_letters(option) + " ").startswith(words + " ")))
    return (number, words) if words and any(map(fits, options)) else (None, "")


def _ordered(prompt: str) -> tuple:
    """(verbs the owner told the lead to run, branches named for them). Every clause must be an order, a go
    word, courtesy or a bare "don't <verb>", so a condition, delay, negation or question voids the order."""
    verbs, refs = set(), set()
    for clause in _CLAUSE.split(_GO_THEN.sub(r"\1, ", _said(prompt))):
        clause = clause.strip()
        if not clause or _PLAIN.fullmatch(clause) or re.fullmatch(_COURTESY, clause, re.I) or _REFUSE.fullmatch(clause):
            continue
        m = _ORDER.fullmatch(clause)
        if not m:
            return set(), set()
        verb = m.group("verb").lower()
        verbs.add(verb if verb in ("commit", "push", "merge") else "pr")
        refs.update(r for r in (m.group("ref"), m.group("remote_ref"), m.group("bare_ref")) if r and r.lower() not in _REMOTES)
    return verbs, refs


class Words:
    """The owner's standing answer per git action. A yes stands only while every later message is go words,
    courtesy or an order for the same action."""

    def __init__(self):
        self._yes = {}  # verb -> (when, asking text or None, branches it is bound to)
        self._no = set()
        self._ended = set()  # verbs a later message took the approval from: a grant does not outlive it
        self._heard = []
        self._chosen = {}  # (verb, branch) picked in the question dialog -> when

    @staticmethod
    def _actions(allows):
        for allow in allows if isinstance(allows, list) else []:
            verb, ref = (allow.get("action"), allow.get("ref")) if isinstance(allow, dict) else (None, None)
            if verb in _ACTIONS and (verb == "pr" or (isinstance(ref, str) and ref)):
                yield verb, "pr" if verb == "pr" else ref

    def choose(self, allows, refuses, said, when: float) -> None:
        """The owner picked an option in Pi's question dialog, which showed what it allows (pi/ask.ts). `refuses`
        is what the options they passed over would have allowed: an earlier yes to it ends. `said` is each answer's
        words: typed ones count as a message, and a refusal in any of them beats a pick beside it."""
        said = [(s["text"], s.get("typed") is True) for s in said if isinstance(s, dict) and isinstance(s.get("text"), str)
                ] if isinstance(said, list) else []
        for text, typed in said:
            if typed:
                self.hear(text, "", when)
        for verb, ref in self._actions(refuses):
            self._chosen.pop((verb, ref), None)
            self._yes.pop(verb, None)
            self._ended.add(verb)
        for verb, ref in self._actions(allows):
            self._chosen[verb, ref] = when
            self._no.discard(verb)
            self._ended.discard(verb)
        for text, typed in said:
            if typed and (_STOP.match(_typed(text)) or _TAKEBACK.search(_typed(text))):
                self.hear(text, "", when)
            self._refuse(text)

    def _chose(self, verb: str, ref: str | None = None) -> bool:
        return any(v == verb and (ref is None or verb == "pr" or r == ref) and time.time() - when <= _CHOICE_S
                   for (v, r), when in self._chosen.items())

    def hear(self, prompt: str, reply: str, when: float) -> None:
        self._heard.append(prompt)
        verbs, refs = _ordered(prompt)
        standing = set(self._yes) | {verb for verb, _ref in self._chosen}
        if _STOP.match(_typed(prompt)) or _TAKEBACK.search(_typed(prompt)):
            dropped = standing
        elif prompt.lstrip().startswith(_ECHO):
            dropped = set()
        elif verbs:
            dropped = standing - verbs
        else:
            dropped = set() if _harmless(prompt) else standing
        self._chosen = {k: at for k, at in self._chosen.items() if k[0] not in dropped}
        for verb in dropped:
            self._yes.pop(verb, None)
        if dropped & {"commit", "push"}:
            self._ended |= {"commit", "push"}
        said = {v: (when, None, refs) for v in verbs}
        choice, words = _picked(prompt, reply)
        if reply and (choice or _PLAIN.fullmatch(_said(prompt))):
            asked, asking = _asked(reply, choice, words)
            said.update({v: (when, asking, b) for v, b in asked.items() if v not in verbs})
        for verb, answer in said.items():
            self._yes[verb] = answer
            self._no.discard(verb)
            self._ended.discard(verb)
        self._refuse(prompt)

    def _refuse(self, text: str) -> None:
        for verb in refused_verbs(text):
            self._yes.pop(verb, None)
            self._chosen = {k: when for k, when in self._chosen.items() if k[0] != verb}
            self._no.add(verb)

    def named(self, branch: str) -> bool:
        """True when the owner typed this branch name. A plain word ("login") counts only beside "branch"."""
        name = re.compile(r"(?<![\w./-])%s(?![\w/-]|\.\w)" % re.escape(branch), re.I)
        plain = branch.isalpha()
        return any(name.search(text) and (not plain or re.search(r"\bbranch", text, re.I)) for text in self._heard)

    def refused(self, verb: str) -> bool:
        return verb in self._no

    def ended(self, verb: str) -> bool:
        return verb in self._ended and not self._chose(verb)

    def approved(self, verb: str, ref: str) -> bool:
        if verb == "allow":  # `atlas_git.py allow <branch>`: a yes to committing or pushing there
            return self.approved("commit", ref) or self.approved("push", ref)
        if self._chose(verb, ref):
            return True
        if verb not in self._yes:
            return False
        when, asking, refs = self._yes[verb]
        if time.time() - when > _FRESH_S or (refs and verb != "pr" and ref not in refs):
            return False
        if verb == "push" and asking is not None:
            return bool(re.search(r"(?<![\w./-])%s(?![\w/-]|\.\w)" % re.escape(ref), asking))
        return True


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def _when(rec: dict) -> float:
    try:
        return datetime.fromisoformat(str(rec.get("timestamp")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _turn(rec: dict) -> tuple:
    """(kind, text) of one record: owner, queued (typed mid-run), lead, tool, or (None, "") to skip."""
    if rec.get("isSidechain") or rec.get("isMeta") or rec.get("isCompactSummary"):
        return None, ""
    kind = rec.get("type")
    if kind == "attachment":
        att = rec.get("attachment") or {}
        if att.get("type") == "queued_command" and (att.get("origin") or {}).get("kind") == "human":
            return "queued", _text(att.get("prompt"))
        return None, ""
    msg = rec.get("message")
    if not isinstance(msg, dict):
        return None, ""
    content = msg.get("content")
    pi = kind == "message"  # omp and Pi session files
    role = msg.get("role") if pi else kind
    blocks = {b.get("type") for b in content if isinstance(b, dict)} if isinstance(content, list) else set()
    if role == "assistant":
        if rec.get("isApiErrorMessage") or msg.get("model") == "<synthetic>":
            return None, ""
        if blocks & {"tool_use", "toolCall"}:
            return "tool", _text(content)
        return "lead", _text(content)
    if role in ("toolResult",) or "tool_result" in blocks:
        return "tool", ""
    if role == "user":
        if not pi:
            human = (rec.get("origin") or {}).get("kind") == "human"
        else:
            human = msg.get("attribution") in (None, "user") and not msg.get("synthetic")
        if human:  # omp marks a message typed mid-run `steering`
            return "queued" if msg.get("steering") else "owner", _text(content)
    return None, ""


def load(payload: dict) -> Words | None:
    """The owner's words for this session, or None when none may be read: a seat, or no transcript."""
    import worker_inbox

    # the omp bridge leaves a lead's transcript_path empty and names its own session file beside it
    path, sid = payload.get("transcript_path") or payload.get("session_file"), payload.get("session_id")
    if worker_inbox.is_worker_env() or not isinstance(path, str) or not isinstance(sid, str) or not sid:
        return None
    if "/subagents/" in path.replace("\\", "/"):
        return None  # that file's "user" is the lead
    words, reply, stale = Words(), "", False
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(rec, dict):
                    continue
                if rec.get("type") == "session" and rec.get("id") not in (None, sid):
                    return None
                if rec.get("sessionId") not in (None, sid):
                    continue
                if rec.get("type") == "atlas-choice":
                    if rec.get("sessionId") == sid and not rec.get("isSidechain"):
                        words.choose(rec.get("allows"), rec.get("refuses"), rec.get("said"), _when(rec))
                    continue
                kind, text = _turn(rec)
                if kind == "owner":
                    words.hear(text, reply, _when(rec))
                    reply, stale = "", False
                elif kind == "queued":  # typed before any reply to it: an order or a refusal, never an answer
                    words.hear(text, "", _when(rec))
                elif kind == "lead" and text.strip():
                    reply = text if stale or not reply else reply + "\n" + text
                    stale = False
                elif kind == "tool":
                    if text.strip():
                        reply = text
                    stale = True  # text after a tool call starts the next visible message
    except OSError:
        return None
    return words


def _approval_path(sid: str, branch: str) -> str:
    from atlas_phase import _home

    return os.path.join(_home(), "git-approvals", hashlib.sha256(json.dumps([sid, branch]).encode()).hexdigest())


def _signature(sid: str, branch: str, until: int, path: str) -> str:
    from atlas_phase import sign_row

    status = "allow:" + json.dumps([branch, path])
    return sign_row({"id": sid, "status": status, "stamped_by": "git_guard", "verified_at": until})


def record_approval(sid: str, branch: str, transcript: str = "") -> None:
    """The guard saw the owner's approval of `atlas_git.py allow <branch>`: sign it for the CLI, which gets
    no hook payload and must not pick a transcript itself (a forged one would pass). The signed transcript
    path lets the CLI see a later message that ended the approval."""
    file, until = _approval_path(sid, branch), int(time.time()) + _APPROVAL_S
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file, "w", encoding="utf-8") as fh:
        json.dump({"until": until, "path": transcript, "sig": _signature(sid, branch, until, transcript)}, fh)


def has_approval(sid: str, branch: str) -> bool:
    from atlas_phase import PhaseError

    try:
        with open(_approval_path(sid, branch), encoding="utf-8") as fh:
            row = json.load(fh)
        path = row["path"]
        if not (row["until"] > time.time()
                and hmac.compare_digest(row["sig"], _signature(sid, branch, row["until"], path))):
            return False
    except (OSError, ValueError, KeyError, TypeError, PhaseError):
        return False
    if not path:
        return True
    words = load({"transcript_path": path, "session_id": sid})
    return bool(words and words.approved("allow", branch))
