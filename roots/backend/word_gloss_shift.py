"""Lists words whose gloss has no support at their own position (glosses an earlier pass had put under the wrong word).
Usage: S=<dir for the lists> QURAN_DB=... python3 word_gloss_shift.py   ->  $S/s4.txt; * = the gloss fits a neighbouring word better."""
import os,sys,collections,re,pickle
sys.path.insert(0,'.'); import word_gloss_revise as w
c=w.db()
LIGHT=set("the a an of is are was were be been it its [ ] that".split())
def tok(g):
    g=re.sub(r"[‑-]"," ",(g or '').lower().replace("’","'")); W=re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?",g)
    return {x for x in W if x not in LIGHT}|{'~'+s for s in w.stems(g)}
conv={(a,b,p):x for a,b,p,x in c.execute("select chapter,verse,word_pos,translation_en from word_glosses")}
cur={k:x for k,x in conv.items()}; ms={}; src={}
for a,b,p,x,m,s in c.execute("select chapter,verse,word_pos,preferred_translation,meaning_short,preferred_source from ai_word_meanings order by id"): cur[a,b,p]=x or m; ms[a,b,p]=m; src[a,b,p]=s
lem={};form={}
for a,b,p,ar,l,r in c.execute("select chapter,verse,word_pos,group_concat(form_arabic,''),max(lemma_buckwalter),max(root_buckwalter) from (select * from morphology order by chapter,verse,word_pos,segment) group by 1,2,3"): lem[a,b,p]=(l or '',r or ''); form[a,b,p]=ar
T=collections.defaultdict(collections.Counter); N=collections.Counter()
for k,(l,r) in lem.items():
    q=l if r else form[k]; N[q]+=1
    for s in tok(conv.get(k))|tok(ms.get(k)): T[q][s]+=1
def ev(k):
    if k not in lem: return set()
    l,r=lem[k]; q=l if r else form[k]
    return tok(conv.get(k))|tok(ms.get(k))|{s for s,m in T[q].items() if m>=max(2,.08*N[q])}
E={k:ev(k) for k in lem}
F={}
for k in lem:
    g=tok(cur.get(k))
    if not g or g&E[k]: continue
    a,b,p=k
    near=[d for d in (-1,1,-2,2,-3,3) if (a,b,p+d) in E and any(x.startswith('~') or not lem[a,b,p+d][1] for x in g&E[a,b,p+d])]
    F[k]=near
sh={k for k,n in F.items() if n}; V=collections.Counter(k[:2] for k in sh)
print('no support at its own word',len(F),'| of these fits a neighbour',len(sh),'| verses',len(V),'| by source',collections.Counter(src.get(k) for k in sh).most_common())
print('verses by number of shifted words',sorted(collections.Counter(V.values()).items()))
pickle.dump((F,sh,cur,conv,ms,form,lem),open(os.environ['S']+'/shift.pkl','wb'))
import word_gloss_align as al
c=w.db(); F,sh,cur,conv,ms,form,lem=pickle.load(open(os.environ['S']+'/shift.pkl','rb'))
_,_,lem2,_,en=al.load(c); t=al.train(lem2,en)
src={(a,b,p):s for a,b,p,s in c.execute("select chapter,verse,word_pos,preferred_source from ai_word_meanings")}
P=collections.defaultdict(collections.Counter)
for k,(l,r) in lem.items(): P[l if r else form[k]][(cur.get(k) or '').lower()]+=1
out=[]
for k,near in F.items():
    l,r=lem[k]; g=(cur.get(k) or '').lower(); st=w.stems(g); q=l if r else form[k]
    if P[q][g]>=(3 if r else 5): continue
    if r and any(t.get((l,s),0)>.03 for s in st): continue
    if r and st&w.stems(en[k[:2]]) and src.get(k)=='verse_2026_12' and not near: continue
    out.append((k,near))
R=[x for x in out if lem[x[0]][1]]; U=[x for x in out if not lem[x[0]][1]]
print(len(out),'rooted',len(R),'(near',sum(bool(n) for _,n in R),') function',len(U),'(near',sum(bool(n) for _,n in U),')')
pickle.dump(out,open(os.environ['S']+'/shift2.pkl','wb'))
f=open(os.environ['S']+'/s4.txt','w')
for k,near in sorted(out):
    f.write(f"{k[0]}:{k[1]}:{k[2]}{'*' if near else ''} {form[k]} | {cur.get(k)} | {conv.get(k)}\n")
