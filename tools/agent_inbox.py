#!/usr/bin/env python3
"""Hands an agent the messages left for it while it works. Claude Code runs this by itself (a hook, set by tools/pipeline.py)
when the agent starts, after each step, and before it ends; the agent doesn't have to look.

    pipeline.py tell NAME "message"      leaves one (see there)

agent_inbox.py INBOX MARK: INBOX holds one message a line (JSON: at, text), and the agent can't write it. MARK says how many
it has been given. With nothing new it prints nothing, which costs the agent nothing.
"""
import json
import os
import sys

HEAD = ("New from the coordinator, left in your inbox while you worked. It is part of your task: where it differs from what you "
        "were told before, it counts.")


def unread(inbox, mark):
    """(the messages not given yet, how many there are in all). A line still being written waits for the next look."""
    try:
        with open(inbox) as f:
            lines = [x for x in f.read().split("\n")[:-1] if x.strip()]
    except OSError:
        return [], 0
    try:
        with open(mark) as f:
            seen = int(f.read())
    except (OSError, ValueError):
        seen = 0
    return [json.loads(x) for x in lines[seen:]], len(lines)


def answer(event, new):
    """What Claude Code reads: the text goes to the agent, and at the end it goes on working instead of stopping."""
    text = HEAD + "".join(f"\n\n[{m['at']} UTC] {m['text']}" for m in new)
    if event == "Stop":
        return {"decision": "block", "reason": text + "\n\nDo this before you finish, and bring your report and done.json up to date."}
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def main():
    inbox, mark = sys.argv[1:3]
    event = json.load(sys.stdin).get("hook_event_name")
    new, n = unread(inbox, mark)
    if new:
        with open(mark + ".new", "w") as f:
            f.write(str(n))
        os.replace(mark + ".new", mark)
        print(json.dumps(answer(event, new)))


if __name__ == "__main__":
    main()
