"""Word-by-word audit of the staged translation. Reads translation_revisions; `apply` writes reviewed corrections to final_text there.

    python3 translation_audit.py packets --out DIR [--chars 27000]
    python3 translation_audit.py check ANSWER.json
    python3 translation_audit.py apply ANSWER.json [--skip 5:20 ...] [--min 1]
"""
import argparse, json, os, sqlite3
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "eval", "translation_runs", "verdicts", "audit-applied.json")


def texts(conn):
    return {f"{a}:{b}": (ar, o, f) for a, b, ar, o, f in conn.execute(
        "SELECT t.chapter, t.verse, v.text_uthmani, COALESCE(t.pre_text, t.original_text), t.final_text FROM translation_revisions t "
        "JOIN verses v ON v.chapter=t.chapter AND v.verse=t.verse WHERE t.run_tag='batch1' ORDER BY t.chapter, t.verse")}


def packets(conn, a):
    os.makedirs(a.out, exist_ok=True)
    planted = json.load(open(a.planted)) if a.planted else {}
    cur, size, n = [], 0, 0
    def close():
        nonlocal cur, size, n
        if cur:
            n += 1
            open(os.path.join(a.out, f"t{n:03d}.txt"), "w").write("\n\n".join(cur))
            cur, size = [], 0
    for ref, (ar, o, f) in texts(conn).items():
        x = f"{ref}\nAR  {ar}\nOLD {o}\nNEW {planted.get(ref, f)}"
        if size + len(x) > a.chars:
            close()
        cur.append(x); size += len(x)
    close()
    print(n, "packets")


def check(conn, a, save=False):
    T, bad, done, log = texts(conn), 0, 0, json.load(open(LOG)) if os.path.exists(LOG) else []
    skip = set(getattr(a, "skip", None) or [])
    for path in a.files:
        for it in json.load(open(path)):
            ref = it["ref"]
            if ref in skip or it.get("sev", 1) < getattr(a, "min", 1):
                continue
            t = T[ref][2]
            if t.count(it["from"]) != 1:
                print(f"!! {ref}: '{it['from'][:60]}' occurs {t.count(it['from'])} times"); bad += 1
                continue
            new = t.replace(it["from"], it["to"])
            T[ref] = (T[ref][0], T[ref][1], new); done += 1
            if save:
                c, v = map(int, ref.split(":"))
                conn.execute("UPDATE translation_revisions SET final_text=? WHERE chapter=? AND verse=? AND run_tag='batch1'", (new, c, v))
                log.append({**it, "before": t, "after": new})
    if save:
        conn.commit(); json.dump(log, open(LOG, "w"), ensure_ascii=False, indent=1)
    print(("applied" if save else "ok"), done, "problems", bad)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); s = ap.add_subparsers(dest="cmd", required=True)
    p = s.add_parser("packets"); p.add_argument("--out", required=True); p.add_argument("--chars", type=int, default=27000); p.add_argument("--planted")
    for n in ("check", "apply"):
        p = s.add_parser(n); p.add_argument("files", nargs="+")
        if n == "apply": p.add_argument("--skip", nargs="*"); p.add_argument("--min", type=int, default=1)
    a = ap.parse_args(); conn = sqlite3.connect(os.environ["QURAN_DB"], timeout=60)
    packets(conn, a) if a.cmd == "packets" else check(conn, a, a.cmd == "apply")
