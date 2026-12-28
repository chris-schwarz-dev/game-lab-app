"""Runs game-lab's ui/server.py inside the phone's browser and records your decisions.

The page's requests go to server.Handler without a socket. Every human decision is appended to
decisions.jsonl with what you saw, what you chose and what the bot would have done; every finished
deal adds a line with the seed, the rules and all moves, from which it can be replayed exactly.
"""
import io
import json
import os
import sys
import time
import uuid

DATA = os.environ.get("GAMELAB_DATA", "/data")
os.environ["GAMELAB_DUPLICATE_LOG"] = f"{DATA}/duplicate.jsonl"
sys.path.insert(0, "/app/ui" if os.path.isdir("/app/ui") else os.path.join(os.path.dirname(__file__), "ui"))

import model  # noqa: E402
import server  # noqa: E402

LOG = f"{DATA}/decisions.jsonl"
_apply, _start_deal, _finish = server.apply, server.start_deal, server.finish
deal = {}
think_ms = None


def write(entry):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, separators=(",", ":")) + "\n")


def start_deal(rules, hand_no=1):
    deal.clear()
    deal.update(id=uuid.uuid4().hex, moves=[], logged=False)
    _start_deal(rules, hand_no)


def apply(seat, action=None, raise_to=None):
    state = server.session["state"]
    if seat == server.HUMAN:
        name = server.session["game"]
        thought = model.analyse(state, name)
        write({"type": "decision", "deal": deal["id"], "no": len(deal["moves"]), "time": time.time(), "game": name,
               "obs": [round(float(x), 4) for x in state.observe(seat)], "legal": list(state.legal_actions()),
               "names": [state.action_name(a) for a in state.legal_actions()], "action": action,
               "raise_to": raise_to, "think_ms": think_ms, "bot": server.session["model"],
               "bot_probs": thought and thought["probs"], "hints_on": deal.get("hints")})
    deal["moves"].append((seat, action, raise_to))
    _apply(seat, action, raise_to)


def finish():
    _finish()
    state = server.session.get("state")
    if state is not None and state.done() and not deal["logged"]:
        deal["logged"] = True
        write({"type": "deal", "deal": deal["id"], "time": time.time(), "game": server.session["game"],
               "rules": server.session["rules"], "seed": server.session["seed"], "bot": server.session["model"],
               "moves": deal["moves"], "payoffs": state.payoffs()})


server.apply, server.start_deal, server.finish = apply, start_deal, finish


def handle(request):
    """{"path", "body", "think_ms", "hints"} as JSON -> {"status", "data"} as JSON."""
    global think_ms
    request = json.loads(request)
    think_ms = request.get("think_ms")
    deal["hints"] = request.get("hints")
    body = request.get("body")
    raw = json.dumps(body).encode()
    h = server.Handler.__new__(server.Handler)
    h.path = request["path"]
    h.headers = {"Host": "localhost", "Content-Type": "application/json", "Content-Length": str(len(raw))}
    h.rfile = io.BytesIO(raw)
    out = {}
    h.reply = lambda code, data, kind=None: out.update(status=code, data=data)
    h.do_GET() if body is None else h.do_POST()
    return json.dumps(out)


def export():
    """Both logs as one JSON-lines text."""
    parts = []
    for name in ("decisions.jsonl", "duplicate.jsonl"):
        path = f"{DATA}/{name}"
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    parts.append(line if name == "decisions.jsonl" else '{"type":"duplicate",' + line[1:])
    return "".join(parts)
