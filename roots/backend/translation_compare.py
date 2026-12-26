#!/usr/bin/env python3
"""One page that shows the live translation beside the staged one, verse by verse.

  python3 translation_compare.py --tag batch1 --out ../../docs/translation-before-after.html
  … --since translation_revisions_before_that_20261225   # also marks what changed after that copy was made
"""
import argparse
import ast
import json
import os
import re
import sqlite3

import translation_revise as tr

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Translation: live and new</title>
<style>
body{font:17px/1.55 Georgia,serif;margin:0;color:#292524;background:#fafaf9}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #e7e5e4;padding:12px 20px;font:14px system-ui,sans-serif;display:flex;gap:12px;flex-wrap:wrap;align-items:center}
select,input{font:inherit;padding:6px 8px;border:1px solid #d6d3d1;border-radius:6px;background:#fff;color:inherit}
input{flex:1;min-width:180px}
main{max-width:1200px;margin:0 auto;padding:12px 20px 60px}
.v{display:grid;grid-template-columns:4.2em 1fr 1fr;gap:20px;padding:14px 0;border-bottom:1px solid #e7e5e4}
.v>a{font:13px system-ui,sans-serif;color:#b45309;text-decoration:none;padding-top:3px}
.old{color:#78716c}
.prev{color:#a8a29e;font-size:14px;margin-top:6px}
label{display:flex;gap:6px;align-items:center}
.head{position:static;font:600 13px system-ui,sans-serif;color:#57534e}
@media(max-width:700px){.v{grid-template-columns:1fr;gap:6px}.head{display:none}.old{font-size:15px}}
</style></head><body>
<header><strong>Live wording and new wording (proposed, not live)</strong>
<select id="s" aria-label="Surah"></select>
<input id="q" type="search" placeholder="Find a word in the whole Qur’an" aria-label="Find a word">
<label id="cl"><input id="c" type="checkbox" style="flex:none;min-width:0"> Only verses corrected in the full reading</label>
<span id="n"></span></header>
<main id="m"></main>
<script>
const D=__DATA__,N=__NAMES__;
const s=document.getElementById('s'),q=document.getElementById('q'),m=document.getElementById('m'),n=document.getElementById('n'),c=document.getElementById('c');
if(!D.some(r=>r[4]))document.getElementById('cl').remove();
N.forEach((x,i)=>s.add(new Option((i+1)+'. '+x,i+1)));
const it=(p,t)=>t.split(/\\*([^*]+)\\*/).forEach((x,i)=>{if(!x)return;const e=document.createElement(i%2?'em':'span');e.textContent=x;p.append(e)});
function draw(){
  const w=q.value.trim().toLowerCase();
  const rows=D.filter(r=>(!c.checked||r[4])&&(w?(r[2]+' '+r[3]).toLowerCase().includes(w):c.checked||r[0]==s.value));
  const all=w||c.checked;s.disabled=c.checked;
  n.textContent=all?rows.length+' verses'+(rows.length>600?', first 600 shown':''):'';
  m.replaceChildren();
  const h=document.createElement('div');h.className='v head';h.innerHTML='<span></span><span>Live now</span><span>New (proposed)</span>';m.append(h);
  rows.slice(0,600).forEach(r=>{const d=document.createElement('div');d.className='v';
    const a=document.createElement('a');a.href='https://al-nuqta.com/verse/'+r[0]+':'+r[1];a.textContent=r[0]+':'+r[1];
    const o=document.createElement('div');o.className='old';it(o,r[2]);const e=document.createElement('div');it(e,r[3]||'(no change)');if(c.checked&&r[4]){const p=document.createElement('div');p.className='prev';it(p,'Before the reading: '+r[4]);e.append(p)}d.append(a,o,e);m.append(d)});
}
s.onchange=()=>{q.value='';draw();scrollTo(0,0)};q.oninput=draw;c.onchange=()=>{draw();scrollTo(0,0)};draw();
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("QURAN_DB", os.path.join(tr.HERE, "data", "quran.db")))
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--since", help="an earlier copy of translation_revisions, to mark what was corrected after it")
    ap.add_argument("--only", help="JSON list of refs: mark only these as corrected")
    args = ap.parse_args()
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT a.chapter, a.verse, COALESCE(a.revised_text, a.translation_text), COALESCE(r.final_text, r.draft_text, '') "
        "FROM ai_translations a LEFT JOIN translation_revisions r ON r.chapter=a.chapter AND r.verse=a.verse AND r.run_tag=? "
        "AND r.status IN ('approved','edited') WHERE a.config_id=? ORDER BY 1, 2", (args.tag, tr.CONFIG_ID)).fetchall()
    names = ast.literal_eval(re.search(r"^SURAH_NAMES = (\[.*?^\])", open(os.path.join(tr.HERE, "app.py"), encoding="utf-8").read(),
                                       re.S | re.M)[1])[1:]   # read, not imported: importing app.py starts the server's setup
    prev = {}
    if args.since:
        if not re.fullmatch(r"translation_revisions\w*", args.since):
            raise SystemExit("--since takes a copy of translation_revisions")
        prev = {(c, v): t for c, v, t in conn.execute(
            f"SELECT chapter, verse, final_text FROM {args.since} WHERE run_tag=? AND status IN ('approved','edited')", (args.tag,))}
    only = set(json.load(open(args.only))) if args.only else None

    def before(c, v, live, new):
        old = prev.get((c, v), live) if prev else ""
        return old if old != (new or live) and (only is None or f"{c}:{v}" in only) else ""

    data = json.dumps([[c, v, a, "" if a == b else b, before(c, v, a, b)] for c, v, a, b in rows], ensure_ascii=False).replace("</", "<\\/")
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(PAGE.replace("__DATA__", data).replace("__NAMES__", json.dumps(names, ensure_ascii=False)))
    print(f"{len(rows)} verses, {sum(1 for r in rows if r[3] and r[2] != r[3])} reworded -> {args.out}")


if __name__ == "__main__":
    main()
