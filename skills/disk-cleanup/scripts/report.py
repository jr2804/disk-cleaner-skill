#!/usr/bin/env python3
"""Render a scan plan as a self-contained HTML checklist.

The page works offline, makes no requests, stores nothing and cannot delete
anything: it only lets a person tick items and see what the selection adds up
to. The real approval still happens in the conversation, and the real work in
`clean.py`.

Example:
    uv run scripts/report.py --plan ~/.disk-cleanup/scan.json --out report.html
"""

# /// script
# requires-python = ">=3.13"
# dependencies = ["dclean"]
#
# [tool.uv.sources]
# dclean = { path = ".", editable = true }
# ///

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

from dclean import rules as catalogue
from dclean import text

TIER_NOTE = {
    "safe": "Regenerates by itself. Nothing is lost.",
    "rebuild": "Safe to delete, but costs time or bandwidth to get back.",
    "review": "Only you can judge. Moved to the Recycle Bin / Trash, never deleted outright.",
    "manual": "The owning application or tool removes it.",
    "system": "System change: needs elevation and a supported tool.",
}
STYLE = """
body{font:15px/1.5 system-ui,Segoe UI,sans-serif;margin:2rem auto;max-width:1100px;color:#1c1c1c;background:#fafafa}
h1{font-size:1.4rem} h2{font-size:1.05rem;margin-top:2rem}
table{border-collapse:collapse;width:100%;background:#fff} th,td{border:1px solid #ddd;padding:.35rem .5rem;text-align:left;vertical-align:top}
th{background:#f0f0f0} td.num{text-align:right;white-space:nowrap} code{font-size:.9em}
#bar{position:sticky;top:0;background:#1c1c1c;color:#fff;padding:.6rem .8rem;border-radius:6px}
.tier{color:#555;font-weight:normal} .muted{color:#666}
"""
SCRIPT = """
const boxes = Array.from(document.querySelectorAll('input[type=checkbox]'));
const out = document.getElementById('sum');
function update() {
  const sum = {safe: 0, rebuild: 0, review: 0};
  let count = 0;
  for (const box of boxes) {
    if (!box.checked) continue;
    count += 1;
    const tier = box.dataset.tier;
    if (tier in sum) sum[tier] += Number(box.dataset.bytes || 0);
  }
  const units = ['B','KiB','MiB','GiB','TiB'];
  const fmt = (n) => { let i = 0; while (n >= 1024 && i < 4) { n /= 1024; i++; } return n.toFixed(i ? 1 : 0) + ' ' + units[i]; };
  out.textContent = count + ' selected: safe ' + fmt(sum.safe) + ' | rebuild ' + fmt(sum.rebuild) + ' | review ' + fmt(sum.review);
}
boxes.forEach((box) => box.addEventListener('change', update));
update();
"""


def _cell(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _items_table(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        size = item.get("eligible_bytes")
        total = item.get("bytes") or 0
        notes = []
        if item.get("admin"):
            notes.append("needs elevation")
        if item.get("guards_running"):
            notes.append("close " + ", ".join(item["guards_running"]))
        if item.get("manifest") is False:
            notes.append("no manifest")
        if item.get("denied"):
            notes.append(f"{item['denied']} unreadable")
        rows.append(
            "<tr><td><input type='checkbox' data-tier='{tier}' data-bytes='{size}' id='{id}'></td>"
            "<td><label for='{id}'><code>{id}</code> {_title}</label><br><span class='muted'>{what}</span></td>"
            "<td class='num'>{total}</td><td class='num'>{eligible}</td><td>{cost}</td><td>{notes}</td></tr>".format(
                tier=_cell(item.get("tier")),
                size=size if size is not None else total,
                id=_cell(item.get("id")),
                _title=_cell(item.get("title")),
                what=_cell(item.get("what")),
                total=text.human(total),
                eligible=text.human(size) if size is not None else "-",
                cost=_cell(item.get("cost")),
                notes=_cell("; ".join(notes)),
            )
        )
    return "<table><tr><th></th><th>item</th><th>size</th><th>eligible</th><th>cost</th><th>notes</th></tr>" + "".join(rows) + "</table>"


def render(plan: dict[str, Any]) -> str:
    """Build the page for a plan."""
    host = plan.get("host", {})
    parts = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'><title>disk-cleanup report</title>",
        f"<style>{STYLE}</style></head><body>",
        "<h1>Disk cleanup report</h1>",
        f"<p class='muted'>{_cell(host.get('description'))} &middot; generated {_cell(plan.get('generated_at'))} &middot; "
        f"elevated: {_cell(host.get('elevated'))}</p>",
        "<div id='bar'><span id='sum'></span><br><small>This page cannot delete anything. Tell your agent which ids to "
        "approve; it runs clean.py.</small></div>",
    ]
    volumes = plan.get("volumes", [])
    if volumes:
        rows = "".join(
            f"<tr><td>{_cell(v.get('root'))}</td><td>{_cell(v.get('label') or '-')}</td>"
            f"<td class='num'>{text.human(v.get('total'))}</td><td class='num'>{text.human(v.get('free'))}</td></tr>"
            for v in volumes
        )
        parts.append("<h2>Volumes</h2><table><tr><th>volume</th><th>label</th><th>total</th><th>free</th></tr>" + rows + "</table>")
    items = plan.get("items", [])
    for tier in catalogue.TIERS:
        group = sorted((item for item in items if item.get("tier") == tier), key=lambda item: -(item.get("eligible_bytes") or item.get("bytes") or 0))
        if not group:
            continue
        parts.append(f"<h2>{tier} <span class='tier'>&mdash; {html.escape(TIER_NOTE[tier])}</span></h2>")
        parts.append(_items_table(group))
    trees = plan.get("trees", [])[:25]
    if trees:
        rows = "".join(f"<tr><td class='num'>{text.human(entry.get('bytes'))}</td><td>{_cell(entry.get('path'))}</td></tr>" for entry in trees)
        parts.append(
            "<h2>Largest folders <span class='tier'>&mdash; nested sizes overlap</span></h2><table><tr><th>size</th><th>folder</th></tr>" + rows + "</table>"
        )
    big = plan.get("big_files", [])[:25]
    if big:
        rows = "".join(
            f"<tr><td class='num'>{text.human(entry.get('bytes'))}</td><td>{_cell(entry.get('modified') or '-')}</td><td>{_cell(entry.get('path'))}</td></tr>"
            for entry in big
        )
        parts.append("<h2>Largest files</h2><table><tr><th>size</th><th>modified</th><th>file</th></tr>" + rows + "</table>")
    for warning in plan.get("warnings", []):
        parts.append(f"<p class='muted'>note: {_cell(warning)}</p>")
    parts.append(f"<script>{SCRIPT}</script></body></html>")
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", required=True, help="scan.json written by scan.py")
    parser.add_argument("--out", required=True, help="HTML file to write")
    args = parser.parse_args(argv)
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(plan), encoding="utf-8")
    print(f"report written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
