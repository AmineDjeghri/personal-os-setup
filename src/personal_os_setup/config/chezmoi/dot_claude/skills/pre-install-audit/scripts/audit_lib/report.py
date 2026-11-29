"""Output: one target (verdict + notes + findings) or an updates table."""

import json

from .core import RANK


def findings_lines(findings):
    out = []
    for f in sorted(findings, key=lambda f: (f.severity != "AVOID", f.file, f.line)):
        loc = f"{f.file}:{f.line}" if f.line else f.file
        out.append(f"  [{f.severity}] {f.rule} {loc}: {f.msg}" + (f"\n      {f.text}" if f.text else ""))
    return out


def single(v, notes, files, findings, as_json):
    if as_json:
        return json.dumps({"verdict": v, "notes": notes, "files": files, "findings": [f.__dict__ for f in findings]}, indent=2)
    return "\n".join([f"VERDICT: {v}", *("  " + n for n in notes), f"  scanned: {', '.join(files) or 'nothing'}", *findings_lines(findings)])



def saved_note(rec):
    how = f"diff from {rec['from']}" if rec.get("from") else "full audit"
    return f"already audited {rec['at'][:10]} on {rec['host']} ({how}, {rec.get('findings', 0)} finding(s)): --force to audit again"


def saved(rec, as_json):
    """A saved verdict reused instead of a new audit. Findings are not stored: --force shows them."""
    if as_json:
        return json.dumps({"verdict": rec["verdict"], "saved": rec, "notes": [saved_note(rec)], "files": [], "findings": []}, indent=2)
    return "\n".join([f"VERDICT: {rec['verdict']}", "  " + saved_note(rec)])


def updates(manager, results, skipped, hints, as_json):
    worst = max((r["verdict"] for r in results), key=RANK.get, default="OK")
    ok = [r for r in results if r["verdict"] == "OK"]
    held = [n for r in results if r["verdict"] != "OK" for n in r["names"]]
    suggest = hints(ok) if ok else []
    if as_json:
        return worst, json.dumps({"manager": manager, "verdict": worst, "ok": [n for r in ok for n in r["names"]], "held": held, "skipped": skipped,
                                  "suggested": suggest, "packages": [{k: v for k, v in r.items() if k != "record"} | {"findings": [f.__dict__ for f in r["findings"]]} for r in results]}, indent=2)
    rows = sorted(((r["verdict"], r["base"] + (f" ({len(r['names'])} pkgs)" if len(r["names"]) > 1 else ""), f"{r['old']} -> {r['new']}",
                    "; ".join(dict.fromkeys(f.rule for f in r["findings"])) or ("error" if r["verdict"] == "ERROR" else "-")) for r in results),
                  key=lambda x: -RANK[x[0]])
    w = [max([len(h)] + [len(x[i]) for x in rows]) for i, h in enumerate(("VERDICT", "PACKAGE", "VERSION"))]
    out = [f"{'VERDICT':<{w[0]}}  {'PACKAGE':<{w[1]}}  {'VERSION':<{w[2]}}  REASONS"]
    out += [f"{a:<{w[0]}}  {b:<{w[1]}}  {c:<{w[2]}}  {d}" for a, b, c, d in rows]
    for r in sorted(results, key=lambda r: -RANK[r["verdict"]]):
        if r["verdict"] != "OK":
            out += ["", f"== {r['base']} [{r['verdict']}] {' '.join(r['names'])}", *("  " + n for n in r["notes"]), *findings_lines(r["findings"])]
    if skipped:
        out += ["", "Skipped (official repo, out of scope): " + " ".join(skipped)]
    out += ["", "OK to update:   " + (" ".join(n for r in ok for n in r["names"]) or "none"), "Hold back:      " + (" ".join(held) or "none")]
    out += [f"Suggested (not run): {s}" for s in suggest]
    return worst, "\n".join(out)
