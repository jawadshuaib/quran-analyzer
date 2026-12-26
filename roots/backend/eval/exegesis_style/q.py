"q.py 14:21 36:10 ... -> full current translation; q.py -r root -> verses with that root"
import sys,os; sys.path.insert(0,'.')
import exegesis_rewrite as x
c=x.connect(); V=x.verses(c); a=sys.argv[1:]
if a[0]=='-r':
    for r in a[1:]:
        L=c.execute("select chapter,verse,group_concat(form_arabic,'') from morphology where root_buckwalter=? group by 1,2 order by 1,2",(r,)).fetchall()
        print(r,len(L),' '.join(f"{p}:{q}{x.plain(f)}" for p,q,f in L))
else:
    for r in a:
        k=tuple(map(int,r.split(':'))); print(r,x.plain(V[k][0]),'=',V[k][1])
