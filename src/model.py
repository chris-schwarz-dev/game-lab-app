"""The phone's stand-in for game-lab's ui/model.py: the same interface, the networks in numpy.

build.py writes models/<game>.npz (float16 weights) and models/models.json.
"""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
META = json.loads((MODELS / "models.json").read_text()) if (MODELS / "models.json").exists() else {}
CURVE = {g: (None, "") for g in ("wizard", "schafkopf", "poker", "skipbo", "uno")}
VALUE_TEXT = {
    "schafkopf": lambda v: f"expects {10 * v:+.0f} cents this deal",
    "poker": lambda v: f"expects {v:+.1f} big blinds this hand",
    "skipbo": lambda v: f"expects {v:+.2f} (win 1, loss -1)",
    "uno": lambda v: f"expects {v:+.0f} points this hand",
}
# game -> (None, None, (net, weights, meta)), the shape server.advise() looks into: it asks net.value
_cache = {}
_rng = np.random.default_rng()


def load(game="wizard"):
    if game not in META:
        return None
    if game not in _cache:
        with np.load(MODELS / f"{game}.npz") as f:
            weights = {k: f[k].astype(np.float32) for k in f.files}
        net = SimpleNamespace(value=True if "actor.value.weight" in weights else None)
        _cache[game] = (None, None, (net, weights, META[game]))
    return META[game]["about"]


def _forward(w, net, x):
    for i in (0, 2, 4):
        x = np.maximum(w[f"{net}.body.{i}.weight"] @ x + w[f"{net}.body.{i}.bias"], 0)
    return x


def analyse(state, game="wizard"):
    """What the network thinks for the player to move: probabilities and the expected result."""
    if game not in _cache:
        return None
    _, w, meta = _cache[game][2]
    seat = state.current_player()
    obs = np.array(state.observe(seat), np.float32)
    obs[meta["zeroed"]] = 0
    legal = state.legal_actions()
    hidden = _forward(w, "actor", obs)
    logits = (w["actor.policy.weight"] @ hidden + w["actor.policy.bias"])[legal]
    p = np.exp(logits - logits.max())
    p /= p.sum()
    probs = dict(zip(legal, p.tolist()))
    ranked = sorted(legal, key=lambda a: -probs[a])
    best = ranked[0]
    if game == "poker":  # mixed strategies matter: play as trained, by sampling
        best = legal[int(_rng.choice(len(legal), p=p / p.sum()))]
    out = {"seat": seat, "best": best, "moves": [(state.action_name(a), round(probs[a], 4)) for a in ranked]}
    out["probs"] = {a: round(v, 4) for a, v in probs.items()}  # for the decision log
    if game == "wizard":
        value = "actor.value.weight" in w and float((w["actor.value.weight"] @ hidden + w["actor.value.bias"])[0])
        out["value"] = round(value * 20, 1) if value is not False else None
    elif "critic.value.weight" in w:
        value = float((w["critic.value.weight"] @ _forward(w, "critic", obs) + w["critic.value.bias"])[0])
        out["value_text"] = VALUE_TEXT[game](value / meta["scale"])
    return out


def all_logs():
    return {}


def curve(game="wizard"):
    return []
