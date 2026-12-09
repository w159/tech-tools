"""Hook payload plumbing: nudge emission, context merging, channel dispatch and codex normalization.

Split from dispatch_tripwire_core.py with no behavior change; the core re-exports every name here.
"""

import contextlib
import json
import os
import sys

_HOOKS = os.path.dirname(__file__)
_SCRIPTS = os.path.join(_HOOKS, "..", "scripts")
for _p in (_SCRIPTS, _HOOKS):  # run directly or imported alone: siblings and scripts/ must resolve
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pathlib import Path
import atlas_env
from docs_drift import find_root
from tripwire_common import CODEX_DISPATCH_TOOL, DISPATCH_TOOLS, _deny, _in_subagent, _is_uri_path, _norm_agent, _record_fault
from tripwire_dispatch_spec import _block_body
from tripwire_agent_naming import DEFAULT_REPORT_LINE, _PENDING_AUTONAME, _PENDING_REPORT, _autoname


def _emit_nudge(nudge):
    """Print the native-tool allow-nudge once per session/tool.

    The once-marker is claimed HERE, not in the policy: a nudge that a later
    deny tier replaced must still be shown on that tool's next allowed call."""
    if not nudge:
        return
    marker, message = nudge
    with contextlib.suppress(Exception):  # marker unwritable: show anyway
        marker.parent.mkdir(parents=True, exist_ok=True)
        try:
            with marker.open("x", encoding="utf-8"):
                pass
        except FileExistsError:
            return  # a concurrent call already showed it
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": message,
                }
            }
        )
    )


def _merge_context(out, extra):
    """Prepend `extra` to the additionalContext of one hook-output document.

    Hook stdout must stay ONE JSON document: Claude Code and omp's
    parseHookOutput both drop a stream of two. `out` is what the tripwire body
    printed ("" when it was silent); a deny or any other shape is left alone and
    the extra text rides in its own document only when nothing else printed."""
    if not extra:
        return out
    if not out.strip():
        return extra + "\n"
    try:
        doc = json.loads(out)
        spec = doc["hookSpecificOutput"]
        if spec.get("permissionDecision") == "deny":
            return out  # a deny wins, as everywhere in this hook
        spec["additionalContext"] = (
            json.loads(extra)["hookSpecificOutput"]["additionalContext"]
            + "\n\n"
            + str(spec.get("additionalContext") or "")
        ).rstrip()
        return json.dumps(doc) + "\n"
    except (ValueError, KeyError, TypeError, AttributeError):
        return out  # unrecognised shape: keep the tripwire's own output intact


def _channel_dispatch(payload):
    """Claude Code lead dispatch (PreToolUse Task/Agent): open the lead's
    subchannel, register the subagent as a member and return the tool_input with
    the CHANNEL block appended to its prompt. None when not applicable. omp has no
    hook-side input rewrite; omp/channels.ts does the same there."""
    if payload.get("hook_event_name") != "PreToolUse":
        return None
    if (
        os.environ.get("ATLAS_HARNESS") == "omp"
        or atlas_env.knob_off("ATLAS_CHANNELS")
    ):
        return None
    if payload.get("tool_name") not in DISPATCH_TOOLS or _in_subagent(payload):
        return None
    tinput = payload.get("tool_input") or {}
    prompt = tinput.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or "CHANNEL:" in prompt:
        return None
    import atlas_todo

    cwd = payload.get("cwd")
    root = atlas_todo.find_root(cwd if isinstance(cwd, str) and cwd else None)
    lead = atlas_todo.lead_name(payload.get("session_id"))
    name = atlas_todo._sanitize_owner(tinput.get("name") or "")
    if name == "anon":
        tail = str(tinput.get("subagent_type") or "worker").split(":")[-1]
        name = f"{atlas_todo._sanitize_owner(tail)}-{os.urandom(2).hex()}"
    chan = atlas_todo.open_lead_channel(
        root, lead, [name], timeout=atlas_todo.CHANNEL_LOCK_TIMEOUT_S
    )
    if payload.get("tool_use_id"):  # the join key for PostToolUse (no name there)
        atlas_todo.set_member_tool_use_id(root, name, payload["tool_use_id"])
    if _norm_agent(tinput.get("subagent_type")).startswith("atlas:"):
        goal = " ".join((_block_body(prompt, ("GOAL:",)) or "").replace("*", " ").split())
        title = goal or " ".join(prompt.split())[:80]
        board_line = ""
        with contextlib.suppress(
            Exception
        ):  # contract C4: one owned todo per atlas member; never blocks the dispatch
            res = atlas_todo.add(
                root,
                title,
                session_id=payload.get("session_id"),
                origin="dispatch",
                owner=name,
                channel=chan["name"],
                role=_norm_agent(tinput["subagent_type"]).split(":")[-1],
            )
            if res.get("ok"):
                board_line = f"\nBOARD ITEM: {res['item']['id']}"
    else:
        board_line = ""
    role = _norm_agent(tinput.get("subagent_type")).split(":")[-1]
    brief = atlas_todo.channel_brief(root, chan["name"], lead, name, role)
    return {**tinput, "prompt": f"{prompt}\n\n{brief}{board_line}"}


def _merge_updated_input(out, updated):
    """Add `updatedInput` (and the `allow` decision Claude Code requires with it)
    to the one hook-output document `out`; a deny is left alone."""
    if not out.strip():
        spec = {"hookEventName": "PreToolUse"}
        doc = {"hookSpecificOutput": spec}
    else:
        try:
            doc = json.loads(out)
            spec = doc["hookSpecificOutput"]
            if spec.get("permissionDecision") == "deny":
                return out
        except (ValueError, KeyError, TypeError, AttributeError):
            return out
    spec.setdefault("permissionDecision", "allow")
    spec["updatedInput"] = updated
    return json.dumps(doc) + "\n"


def _is_deny(out):
    """True when hook output `out` carries a deny decision. Parsed, so spacing, key
    order or extra keys cannot hide it; a denied dispatch never opens a channel."""
    try:
        return json.loads(out)["hookSpecificOutput"].get("permissionDecision") == "deny"
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def _inject_name(payload, out):
    """Complete the atlas:* dispatch `_pre_tool_use` accepted: name an unnamed one
    and append the default REPORT: line to a prompt that lacks only that block, on
    the payload's tool_input (so the channel step sees both) and in `out` as
    updatedInput + allow. Fail-open, recorded."""
    agent, _PENDING_AUTONAME[0] = _PENDING_AUTONAME[0], ""
    report, _PENDING_REPORT[0] = _PENDING_REPORT[0], False
    if not agent and not report:
        return out
    try:
        tinput = payload.get("tool_input") or {}
        updated = dict(tinput)
        if agent:
            cwd = payload.get("cwd")
            root = find_root(Path(cwd if isinstance(cwd, str) and cwd else os.getcwd()))
            updated["name"] = _autoname(
                root, payload.get("session_id"), agent, tinput.get("description")
            )
        if report:
            updated["prompt"] = f"{tinput.get('prompt') or ''}\n\n{DEFAULT_REPORT_LINE}"
        payload["tool_input"] = updated
        return _merge_updated_input(out, updated)
    except Exception as exc:
        _record_fault(exc)
        return out


def _normalize_codex_dispatch(payload):
    """Translate Codex collaboration.spawn_agent into the existing Agent contract."""
    if payload.get("tool_name") != CODEX_DISPATCH_TOOL:
        return
    tinput = payload.get("tool_input")
    tinput = dict(tinput) if isinstance(tinput, dict) else {}
    tinput.setdefault("subagent_type", tinput.get("agent_type", ""))
    tinput.setdefault("name", tinput.get("task_name", ""))
    tinput.setdefault("prompt", tinput.get("message", ""))
    payload["tool_name"] = "Agent"
    payload["tool_input"] = tinput
    payload["_atlas_codex_dispatch"] = True


_DEVICE_ARG_KEYS = {
    "pattern",
    "path",
    "queries",
    "query",
    "include",
    "exclude",
    "max_results",
    "mode",
    "command",
    "file_path",
    "i",
    "action",
}


def _device_args_overwrite(payload):
    """Deny a Write of a small device-arguments JSON over an EXISTING file (.json
    included): a mis-addressed xd:// device call that would clobber it. True when denied."""
    if str(payload.get("tool_name") or "").lower() != "write":
        return False
    tinput = payload.get("tool_input") or {}
    path = tinput.get("file_path") or tinput.get("path")
    content = tinput.get("content")
    if not isinstance(path, str) or not isinstance(content, str) or _is_uri_path(path):
        return False
    if len(content) > 4096 or not content.lstrip().startswith("{"):
        return False
    try:
        base = (
            payload.get("cwd") if isinstance(payload.get("cwd"), str) else os.getcwd()
        )
        if not os.path.isfile(os.path.join(base, os.path.expanduser(path))):
            return False
        obj = json.loads(content)
    except Exception:
        return False
    if not isinstance(obj, dict) or not obj or not set(obj) <= _DEVICE_ARG_KEYS:
        return False
    _deny(
        f"DENY - this looks like device arguments written over {os.path.basename(path)}; send them to the "
        "tool instead (omp: run it as a bash command, `<tool> -j '<JSON>'`)."
    )
    return True
