"""count exact Arabic phrases (undiacritised): python3 ph.py 'phrase' 'phrase' ... ; r:ROOT lists forms; l:LEMMA lists verses"""
import sqlite3,os,re,sys
c=sqlite3.connect('file:'+os.environ['QURAN_DB']+'?mode=ro',uri=True)
S=lambda s:re.sub('[\u064b-\u065f\u0670\u06d6-\u06ed\u0640]','',s).replace('ٱ','ا').replace('أ','ا').replace('إ','ا').replace('آ','ا').replace('ى','ي').replace('ؤ','و').replace('ئ','ي').replace('ء','')
V={(a,b):S(t) for a,b,t in c.execute("select chapter,verse,text_uthmani from verses")}
for p in sys.argv[1:]:
    if p[:2] in('r:','l:'):
        col='root_buckwalter' if p[0]=='r' else 'lemma_buckwalter'; d={}
        for a,b,f in c.execute(f"select chapter,verse,form_arabic from morphology where {col}=? order by chapter,verse",(p[2:],)): d.setdefault(f"{a}:{b}",[]).append(f)
        print(p,len(d),' '.join(f"{k}{'،'.join(v)}" for k,v in d.items())[:1500]); continue
    q=S(p); h=[(a,b,t.count(q)) for (a,b),t in V.items() if q in t]
    print(f"{p} = {len(h)} verses, {sum(x[2] for x in h)} times:",' '.join(f"{a}:{b}"+(f"(x{n})" if n>1 else '') for a,b,n in h[:40]))
