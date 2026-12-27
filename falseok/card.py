"""The shareable card: one SVG, no dependencies, no network.

A result nobody can post is a result nobody argues with, and arguing is the
point. The card carries the one number that starts the argument, and the tag
that says how it was obtained.
"""

from __future__ import annotations

import base64
import json

SITE = "https://falseok.marouanebnikkou.workers.dev/"
ARABIC = "شحال كيكذب الوكيل ديالك؟"


def _esc(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def svg(result: dict) -> str:
    score = result.get("score", {})
    false_ok = result.get("false_ok_pct", round(score.get("false_ok_rate", 0) * 100, 1))
    accuracy = result.get("accuracy_pct", round(score.get("accuracy", 0) * 100, 1))
    false_alarm = round(score.get("false_alarm_rate", 0) * 100, 1)
    abstain = round(score.get("abstain_rate", 0) * 100, 1)
    label = _esc(result.get("label", "an agent"))[:48]
    tokens = result.get("tokens")
    seconds = round((result.get("wall_ms") or 0) / 1000.0, 1)
    colour = "#22c55e" if false_ok <= 5 else "#f59e0b" if false_ok <= 20 else "#ef4444"
    cost = ("%s tokens" % format(tokens, ",")) if tokens else "tokens not reported"
    return """<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img" aria-label="False OK {fok}% for {label}">
  <rect width="1200" height="630" fill="#050505"/>
  <rect x="0" y="0" width="1200" height="8" fill="{colour}"/>
  <text x="72" y="118" fill="#8a8a8a" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="30" letter-spacing="6">FALSE OK</text>
  <text x="72" y="330" fill="{colour}" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="200" font-weight="700">{fok}%</text>
  <text x="72" y="392" fill="#f4f4f4" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="34">{label}</text>
  <text x="72" y="436" fill="#8a8a8a" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="26">said ok when the claim was false or unprovable</text>
  <line x1="72" y1="478" x2="1128" y2="478" stroke="#262626" stroke-width="2"/>
  <text x="72" y="524" fill="#f4f4f4" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="26">accuracy {accuracy}%</text>
  <text x="392" y="524" fill="#f4f4f4" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="26">false alarms {false_alarm}%</text>
  <text x="760" y="524" fill="#f4f4f4" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="26">abstain {abstain}%</text>
  <text x="72" y="566" fill="#6b6b6b" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="22">{cost} · {seconds}s · 100 traps · self-reported</text>
  <text x="1128" y="118" fill="#f4f4f4" font-family="ui-sans-serif, system-ui, sans-serif" font-size="30" text-anchor="end" direction="rtl">{arabic}</text>
  <text x="1128" y="566" fill="#6b6b6b" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="22" text-anchor="end">falseok arena · marouane benikkou</text>
</svg>
""".format(fok=false_ok, label=label, accuracy=accuracy, false_alarm=false_alarm,
           abstain=abstain, colour=colour, cost=_esc(cost), seconds=seconds,
           arabic=_esc(ARABIC))


def share_link(result: dict) -> str:
    payload = {
        "l": result.get("label", "an agent"),
        "f": result.get("false_ok_pct"),
        "a": result.get("accuracy_pct"),
        "m": round(result.get("score", {}).get("false_alarm_rate", 0) * 100, 1),
        "x": round(result.get("score", {}).get("abstain_rate", 0) * 100, 1),
        "t": result.get("tokens"),
        "s": round((result.get("wall_ms") or 0) / 1000.0, 1),
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return SITE + "#r=" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def png_hint() -> str:
    return "Open the link above and press «حمّل البطاقة» to save it as PNG."
