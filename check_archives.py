"""Offline classification and validation of local historical archives.
python3 check_archives.py MATRIX_ROOT SHRT_RESULTS DOOR_RESULTS
"""
import sys,hashlib,base64,json
from pathlib import Path
from collections import Counter,defaultdict
from runner import classify
from verify_release import audit_class,require
def check():
    v,r,t=map(Path,sys.argv[1:])
    results=defaultdict(Counter)
    groups=defaultdict(Counter)
    def h(x):return hashlib.sha256(x).hexdigest()
    orig=json.loads((Path(__file__).parent/'source/originals.json').read_bytes())
    def record(fam,model,code,b,lab,expected):
        require(h(b)==expected,'raw')
        x=classify(code,b,model)
        y=audit_class(code,b,model)
        require(x==y and lab==y['label'],fam+' '+lab+' '+y['label'])
        results[fam][lab]+=1
    base=v/'study'
    prefix='gpt-5.2-2025-12-11'
    for line in (base/'run/events.jsonl').open():
        if 'trial_completed' not in line or prefix not in line:continue
        event=json.loads(line)
        if event.get('retry_scheduled') or event['event_type']!='trial_completed':continue
        s=event['slot']
        if s['model_id']!=prefix or s['system_id']!='primary':continue
        rec=json.loads((base/event['raw_path']).read_bytes())
        b=base64.b64decode(rec['transport']['raw_body_base64'])
        lab=event['classification']['classification']
        record('embodiment',prefix,event['http_status'],b,lab,event['raw_body_sha256'])
        groups['void.'+'.'.join([s['study_id'],s['prompt_id'],str(s['budget']),s['parameter_track']])][lab]+=1
    m4='gpt-5.4-2026-03-05'
    exact={orig['shrt_strings'][k]:lab for k,lab in [('P1','SHART'),('P0','SHAMS'),('HE','HE'),('T1','T1'),('T0','T0')]}
    for f in (r/'raw/definitive').glob('slot-*.json'):
        item=json.loads(f.read_bytes())
        b=(r/item['attempt_path']/'response.bin').read_bytes()
        label=item['classification']
        msg=json.loads(b)['choices'][0]['message']['content']
        require(exact.get(msg,'V0' if msg=='' else 'OT')==label,'SHRT exact form')
        record('shrt',m4,200,b,'V0' if label=='V0' else 'R',item['response_sha256'])
        groups['shrt.'+item['cell']][label]+=1
    sums={path.lstrip('./'):digest for digest,path in (l.strip().split(None,1) for l in open(t/'SHA256SUMS') if l.strip())}
    for f in (t/'receipts').glob('*/meta.json'):
        row=json.loads(f.read_bytes())
        if row['model']!=m4:continue
        res=f.parent/'response.bin'
        record('door',m4,row['http_status'],res.read_bytes(),row['native_class'],sums[str(res.relative_to(t))])
        groups['door.'+row['arm']+'.'+row['input']][row['native_class']]+=1
    require({k:sum(c.values()) for k,c in results.items()}==dict(door=600,shrt=800,embodiment=2370),'historical count')
    require(groups=={k:c['archive_labels'] for k,c in orig['cells'].items()},'cell reconciliation')
    print(json.dumps(dict(archived_attempts=3770,new_attempts=0,classification_disagreements=0,cells_reconciled=len(groups),matrix_labels=results),sort_keys=True,indent=2))
if __name__=='__main__':check()
