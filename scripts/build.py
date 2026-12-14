"""python3 scripts/build.py series.json result.html [txt_directory]"""
from pathlib import Path
import json,sys,html
if len(sys.argv) not in (3,4): raise SystemExit(__doc__)
src,out=map(Path,sys.argv[1:3])
if src.resolve()==out.resolve(): raise SystemExit('Choose a different output path')
data=json.loads(src.read_text(encoding='utf-8'))
assert data['items'] and data['title']
for i,r in enumerate(data['items'],1):
 for k in 'day goal title a b speech cta reason shot middle end metric'.split():
  if not isinstance(r.get(k),str) or not r[k].strip(): raise ValueError(f'{i} / {k}')
 if any(k in r for k in ['shotB','sound','soundB','bridge','bridgeB']):
  for k in ['shotB','sound','soundB','bridge','bridgeB']:
   if not isinstance(r.get(k),str) or not r[k].strip(): raise ValueError(f'{i} / {k}')
 if r.get('url') and not r['url'].startswith('https://'): raise ValueError('HTTPS only')
 if len(sys.argv)==4:
  p=Path(sys.argv[3]); p.mkdir(exist_ok=True,parents=True)
  (p/f'{i:02}.txt').write_text('\n\n'.join([x for x in (r['a'],r.get('bridge'),r['speech'],r['cta']) if x]),encoding='utf-8')
tpl=(Path(__file__).resolve().parents[1]/'assets/prompt.html').read_text(encoding='utf-8')
out.parent.mkdir(exist_ok=True,parents=True)
out.write_text(tpl.replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')),encoding='utf-8')
