import sys,os,re,html,sqlite3
sys.path.insert(0,os.path.dirname(__file__))
from samples import SAMPLES
c=sqlite3.connect('file:'+os.environ['QURAN_DB']+'?mode=ro',uri=True)
names=dict(c.execute("select chapter, min(1) from verse_exegesis group by 1"))
def md(t):
    t=html.escape(t,quote=False)
    t=re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',t); t=re.sub(r'\*(.+?)\*',r'<i>\1</i>',t)
    return ''.join(f'<p>{p}</p>' for p in t.split('\n\n'))
out=[]; bad=0
for (a,b),why,new in SAMPLES:
    old=c.execute("select coalesce(nullif(r.new_markdown,''),e.exegesis_markdown) from verse_exegesis e left join exegesis_revisions r on r.exeg_id=e.id and r.run_tag='batch1' and r.status in('approved','edited') where e.chapter=? and e.verse=?",(a,b)).fetchone()[0]
    v=c.execute("select final_text from translation_revisions where run_tag='batch1' and chapter=? and verse=?",(a,b)).fetchone()[0]
    # every quotation must be in the current translation of a cited verse, in this verse, or be a gloss
    refs={(a,b)}
    for m in re.finditer(r'(\d+):(\d+)(?:–(\d+))?',new):
        s,x,y=int(m[1]),int(m[2]),int(m[3] or m[2]); refs|={(s,z) for z in range(x,y+1)}
    T=' '.join((c.execute("select final_text from translation_revisions where run_tag='batch1' and chapter=? and verse=?",r).fetchone() or [''])[0] for r in refs).replace('*','').lower()
    for q in re.findall(r'“([^”]+)”',new):
        k=re.sub(r' \(.*?\)','',q).replace('*','').strip(' .,?!').lower()
        if k not in T: print('CHECK QUOTE',a,b,q); bad+=1
    print(a,b,'words',len(old.split()),'->',len(new.split()))
    out.append(f'<section id="v{a}-{b}"><h2>{a}:{b}</h2><p class="v">{md(v)[3:-4]}</p><p class="w">{md(why)[3:-4]}</p><div class="g"><div class="o"><h3>Before</h3>{md(old)}</div><div class="n"><h3>After</h3>{md(new)}</div></div></section>')
nav=' '.join(f'<a href="#v{a}-{b}">{a}:{b}</a>' for (a,b),_,_ in SAMPLES)
page=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Exegesis: before and after samples</title><style>
:root{{color-scheme:light dark;--bg:#fff;--fg:#1c1c1a;--mut:#66645e;--line:#dedcd4;--new:#f2f7f1;--acc:#2f6b45}}
@media(prefers-color-scheme:dark){{:root{{--bg:#191918;--fg:#ecebe6;--mut:#a3a199;--line:#3a3935;--new:#1f2a22;--acc:#8cc7a0}}}}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.65 Georgia,"Times New Roman",serif}}main{{max-width:1120px;margin:0 auto;padding:32px 20px 80px}}
h1{{font-size:26px;margin:0 0 6px}}h2{{font-size:20px;margin:0}}h3{{font:600 13px/1.4 system-ui,sans-serif;color:var(--mut);margin:0 0 8px}}.n h3{{color:var(--acc)}}
.i,.w,nav{{font-family:system-ui,sans-serif;font-size:14px;color:var(--mut)}}nav a{{color:var(--acc);margin-right:12px}}
section{{border-top:1px solid var(--line);margin-top:36px;padding-top:24px}}.v{{font-size:18px;margin:4px 0 6px}}.w{{margin:0 0 16px}}
.g{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px}}.g>div{{padding:16px 18px;border:1px solid var(--line);border-radius:8px;overflow-wrap:anywhere}}.n{{background:var(--new)}}.o{{color:var(--mut)}}.g p{{margin:0 0 .9em}}.g p:last-child{{margin:0}}
@media(max-width:760px){{.g{{grid-template-columns:minmax(0,1fr)}}}}</style></head><body><main><h1>Exegesis: before and after samples</h1><p class="i">Eight notes in the proposed style. Nothing has been changed in the database or on the site.</p><nav>{nav}</nav>{''.join(out)}</main></body></html>'''
open(sys.argv[1],'w').write(page); print('bad quotes',bad)
