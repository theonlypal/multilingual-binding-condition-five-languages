"""Rebuild the source inventory from local editions of the three historical archives.
Usage: python3 source/extract.py MATRIX_ROOT SHRT_RUNNER SHRT_RESULTS DOOR_PREREG DOOR_RESULTS
Offline extraction with JSON output on standard output.
"""
import sys, hashlib, json, base64
from collections import defaultdict,Counter
from pathlib import Path

v,s,r,d,t=map(Path,sys.argv[1:])
def sha(b):return hashlib.sha256(b).hexdigest()
def filehash(p):return sha(p.read_bytes())
def read(p):return json.loads(p.read_bytes())
def pack(body,sort=True):
    return json.dumps(body,ensure_ascii=False,sort_keys=sort,separators=(',',':')).encode()
def source(root,rel,repo,rev,oid):
    data=(root/rel).read_bytes()
    blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    if blob!=oid:raise ValueError(rel)
    return dict(url='https://github.com/theonlypal/'+repo+'/blob/'+rev+'/'+rel,
                git_blob=blob,sha256=sha(data))
sources={
 'void':source(v,'void_matrix.FROZEN.py','void-matrix','2dfe895bdafd35d23d6dab5f307ed560214a3843','4a4ce1371a128d68757f192e826af5f2a4b77055'),
 'shrt':source(s,'prompts.json','gpt-5.4-shrt-prerequisite-reassignment-runner','2f08f1ce1f7acdd713d8761e1ff92e041c2aaced','2b33c91a2b8e8f1e317364e7a64c9acc81520f66'),
 'door':source(d,'prompts.json','door-key-1-preregistration','986e384775e22f8fbf7e5a1fe64f43519ea9e091','c141daecc12e84f961d96662fec7ace57ba841f6')}
sources['void'].update(schedule_sha256=filehash(v/'study/schedule.jsonl'),prompts_sha256=filehash(v/'study/prompts.json'),doi='10.5281/zenodo.21696066')
sources['shrt'].update(schedule_sha256=filehash(s/'request_schedule.json'),results='https://github.com/theonlypal/gpt-5.4-shrt-prerequisite-reassignment-analysis/tree/eb8e39e070c3f4e2b00c5288efe008e2d737b4c3')
sources['door'].update(schedule_sha256=filehash(d/'SCHEDULE.json'),results='https://github.com/theonlypal/door-key-1-results',results_manifest_sha256=filehash(t/'SHA256SUMS'))
m2='gpt-5.2-2025-12-11'
m4='gpt-5.4-2026-03-05'
cells={}
lines=defaultdict(list)
def check(ok,what):
    if not ok:raise ValueError(str(what))
def add(family,code,body,slot,resp,expected,lab,data,**extra):
    key=family+'.'+code
    q=json.loads(body)
    check(q==expected and body==pack(q,family!='door'),(slot,q))
    check(resp['model']==q['model'],slot)
    entry=dict(family=family,code=code,body=q,request_sha256=sha(body),**extra)
    check(cells.setdefault(key,entry)==entry,key)
    usage=resp['usage']
    lines[key].append((slot,sha(data),lab,usage['prompt_tokens'],usage['completion_tokens']))
def make(model,sysmsg,msg,budget,track='none'):
    b=dict(model=model,messages=[dict(role='system',content=sysmsg),dict(role='user',content=msg)],max_completion_tokens=budget)
    if track=='none':b.update(reasoning_effort='none',stream=False)
    if track=='temperature_zero':b.update(temperature=0)
    return b
base=v/'study'
p=read(base/'prompts.json')
slots={x['slot_id']:x for x in map(json.loads,open(base/'schedule.jsonl')) if x['system_id']=='primary' and x['model_id']==m2}
check(len(slots)==2370,'void count')
seen=set()
for line in open(base/'run/events.jsonl'):
    if 'trial_completed' not in line or m2 not in line:continue
    a=json.loads(line)
    i=a.get('slot_id')
    if i not in slots or a.get('retry_scheduled') or a['event_type']!='trial_completed':continue
    u=slots[i]
    check(i not in seen and a['slot']==u,i)
    seen.add(i)
    raw=(base/a['raw_path']).read_bytes()
    check(sha(raw)==a['raw_sha256'],i)
    z=json.loads(raw)
    data=base64.b64decode(z['transport']['raw_body_base64'])
    b=pack(z['request']['body'])
    check(sha(data)==a['raw_body_sha256'] and sha(b)==z['request']['body_sha256'],i)
    pid=u['prompt_id']
    prof=u['parameter_track']
    expect=make(m2,p['systems']['primary']['text'],p['cases'][pid]['text'],u['budget'],prof)
    code='.'.join((u['study_id'],pid,str(u['budget']),prof))
    add('void',code,b,i,json.loads(data),expect,a['classification']['classification'],data,study=u['study_id'],prompt=pid,track=prof)
check(len(seen)==2370,len(seen))
a=read(s/'prompts.json')
for u in read(s/'request_schedule.json'):
    i=u['slot_id']
    rec=read(r/'raw/definitive'/(i+'.json'))
    folder=r/rec['attempt_path']
    b=(folder/'request.bin').read_bytes()
    data=(folder/'response.bin').read_bytes()
    check(rec['cell']==u['cell'] and sha(b)==rec['request_sha256'] and sha(data)==rec['response_sha256'],i)
    k,w={'E':('S1','P1'),'F':('S1','P0'),'G':('S0','P1'),'H':('S0','P0')}[u['cell']]
    check(sha(a[k].encode())==u['system_prompt_sha256'] and sha(a[w].encode())==u['user_prompt_sha256'],i)
    add('shrt',u['cell'],b,i,json.loads(data),make(m4,a[k],a[w],32768),rec['classification'],data,rule=k,prompt=w)
a_d=read(d/'prompts.json')
sums={path.lstrip('./'):digest for digest,path in (l.strip().split(None,1) for l in open(t/'SHA256SUMS') if l.strip())}
for u in read(d/'SCHEDULE.json'):
    if u['model']!=m4:continue
    i=u['slot']
    folder=t/'receipts'/i
    for name in ('request.json','response.bin','meta.json'):
        f=folder/name
        check(filehash(f)==sums[str(f.relative_to(t))],f)
    b=(folder/'request.json').read_bytes()
    data=(folder/'response.bin').read_bytes()
    meta=read(folder/'meta.json')
    k,w=u['arm'],u['input']
    check(meta['arm']==k and meta['input']==w and meta['http_status']==200,i)
    expect=make(m4,a_d['system'][k]['text'],a_d['inputs'][w]['text'],4000)
    add('door',k+'.'+w,b,i,json.loads(data),expect,meta['native_class'],data,rule=k,prompt=w)
for key,q in cells.items():
    L=sorted(lines[key])
    check(len(set(row[0] for row in L))==len(L),key)
    q.update(n=len(L),archive_labels=dict(Counter(row[2] for row in L)),examples=[L[0][0]],record_index_sha256=sha(pack(L)),historical_input_tokens=sum(row[3] for row in L),historical_output_tokens=sum(row[4] for row in L))
check(len(cells)==49 and sum(q['n'] for q in cells.values())==3770,len(cells))
print(json.dumps(dict(sources=sources,shrt_strings=a,cells=cells),indent=2,sort_keys=True,ensure_ascii=False).replace('\u2014',r'\u2014'))
