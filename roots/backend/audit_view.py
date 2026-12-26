"""Show the audit corrections that need a reader; plain link insertions ("He" -> "And He") are only counted.  python3 audit_view.py b005 b006 ..."""
import json, sys, re, collections
D = 'eval/translation_runs/audit-packets/'
plain = collections.Counter(); show = []
for n in sys.argv[1:]:
    for x in json.load(open(D + n + '.json')):
        m = re.match(r"^(.*?)\b(And|So|But|Then|Yet|and|so|but|then|yet) (.*)$", x['to'], re.S)
        if x['kind'] == 'link' and m and (m.group(1) + m.group(3)).lower().replace(' ', '') == x['from'].lower().replace(' ', ''): plain[m.group(2)] += 1
        else: show.append(x)
print('plain links', dict(plain), '| to read', len(show))
for x in show: print(x['ref'], x['kind'][:4], x['sev'], x['lost'][:30], '|', x['from'][:95], '->', x['to'][:135])
