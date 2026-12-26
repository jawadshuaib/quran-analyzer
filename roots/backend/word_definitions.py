"""Plain definitions for the word pages. `sample` writes docs/word-definition-samples.html (before / after); nothing is written to the database."""
import sqlite3, os, re, html, json, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, 'eval/word_definitions/samples.json')
OUT = os.path.join(HERE, '../../docs/word-definition-samples.html')
WHO = {'1S': '“I”', '1P': '“we”', '2MS': '“you”, one person', '2FS': '“you”, one woman', '2D': '“you two”', '2MD': '“you two”', '2MP': '“you”, several people',
       '2FP': '“you”, several women', '3MS': '“he” or “it”', '3FS': '“she” or “it”', '3MD': '“they two”', '3FD': '“they two”', '3D': '“they two”', '3MP': '“they”', '3FP': '“they”, women'}
TO = {'2MS': 'one person', '2FS': 'one woman', '2D': 'two people', '2MD': 'two people', '2MP': 'several people', '2FP': 'several women'}

def db():
    return sqlite3.connect('file:%s?mode=ro' % os.path.realpath(os.environ['QURAN_DB']), uri=True)

def form_line(c, k):
    """One line on the form, read off the morphology table."""
    f = [r[0] for r in c.execute("select features_raw from morphology where chapter=? and verse=? and word_pos=? and features_raw like 'STEM%' order by segment", k)]
    if not f: return ''
    p = f[0].split('|'); pn = next((x for x in p if re.fullmatch(r'[123](?:[MF]?[SDP])', x)), '')
    if 'POS:V' in p:
        if 'IMPV' in p: return 'A command, spoken to ' + TO.get(pn, 'someone')
        t = 'Verb, for something done' if 'PERF' in p else 'Verb, for something going on or still to come'
        return f"{t}{', passive' if 'PASS' in p else ''}: {WHO.get(pn, '')}".rstrip(': ')
    if 'POS:N' in p or 'POS:ADJ' in p or 'POS:PN' in p:
        kind = 'Name' if 'POS:PN' in p else 'Describing word' if 'POS:ADJ' in p else 'Noun, naming the one who does it' if 'ACT' in p else 'Noun, naming what it is done to' if 'PASS' in p else 'Noun'
        g = next((x for x in p if x in ('MS', 'FS', 'MD', 'FD', 'MP', 'FP', 'P', 'S', 'D')), '')
        return kind + {'P': ', plural', 'D': ', two of them'}.get(g[-1:], '')
    return 'Particle'

PARTS = [("quran", "In the Qur’an"), ("languages", "In related languages"), ("poetry", "In pre-Islamic poetry"), ("dictionaries", "In the classical dictionaries")]


def md(t):
    return re.sub(r'\*([^*]+)\*', r'<i>\1</i>', html.escape(t, quote=False)).replace('\n', '<br>')

CSS = open(os.path.join(HERE, '../../docs/exegesis-style-samples.html')).read().split('<style>')[1].split('</style>')[0] if os.path.exists(os.path.join(HERE, '../../docs/exegesis-style-samples.html')) else ''

def sample():
    c = db(); S = json.load(open(SAMPLES)); out = []; nav = []; tb = ta = 0
    for s in S:
        a, b, p = k = tuple(map(int, s['ref'].split(':')))
        ar = ''.join(r[0] for r in c.execute("select form_arabic from morphology where chapter=? and verse=? and word_pos=? order by segment", k)).replace('@', '')
        v = c.execute("select coalesce(nullif(revised_text,''),translation_text) from ai_translations where config_id=10 and chapter=? and verse=?", (a, b)).fetchone()[0]
        r = c.execute("select coalesce(preferred_translation,meaning_short),meaning_detailed,cross_ref_notes,cognate_notes,morphology_notes,departure_notes,id from ai_word_meanings where chapter=? and verse=? and word_pos=? order by config_id desc limit 1", k).fetchone()
        old = c.execute("select old_gloss from word_gloss_revisions where chapter=? and verse=? and word_pos=?", k).fetchone()
        og = (old and old[0]) or r[0]; more = sum(len(x or '') for x in r[2:6]); tb += len(r[1]) + more; ta += len(s['text']) + sum(len(s.get(x, '')) for x, _ in PARTS)
        i = f"w{a}-{b}-{p}"; nav.append(f'<a href="#{i}">{a}:{b}</a>')
        out.append(f'<section id="{i}"><h2>{a}:{b} <span dir="rtl" lang="ar" style="font-size:28px;font-weight:400">{ar}</span></h2><p class="v">{md(v)}</p><div class="g"><div class="o"><h3>Before: “{html.escape(og)}”</h3><p>{md(r[1])}</p>{"".join(f"<h4>{t}</h4><p>{md(x)}</p>" for t, x in zip(("Cross-reference notes", "Cognate notes", "Morphology notes", "Departure from the conventional gloss"), r[2:6]) if x)}</div>'
                   f'<div class="n"><h3>After: “{html.escape(r[0])}”</h3><p>{md(s["text"])}</p>{"".join(f"<h4>{t}</h4><p>{md(s[x])}</p>" for x, t in PARTS if s.get(x))}<p class="w">{form_line(c, k)}</p></div></div></section>')
    open(OUT, 'w').write(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Word definitions: before and after samples</title><style>{CSS}h4{{font:600 13px/1.4 system-ui,sans-serif;margin:14px 0 4px}}</style></head><body><main><h1>Word definitions: before and after samples</h1><p class="i">{len(S)} words. Nothing has been changed in the database or on the site.</p><nav>{" ".join(nav)}</nav>{"".join(out)}</main></body></html>')
    print(len(S), 'samples; average length before', tb // len(S), 'after', ta // len(S))

if __name__ == '__main__':
    {'sample': sample}[sys.argv[1]]()
