"""One-time offline commitment of the immutable study inventory."""
import hashlib,datetime,json,os,sys
from pathlib import Path
def guard(name,args):
    if name.startswith('socket.'):raise RuntimeError('offline only')
sys.addaudithook(guard)
def h(b):return hashlib.sha256(b).hexdigest()
def j(q):return json.dumps(q,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def put(file,b):
    with Path(file).open('xb') as f:
        f.write(b);f.flush();os.fsync(f.fileno())
def seal():
    os.umask(0o077)
    root=Path(__file__).resolve().parent
    os.chdir(root)
    if any(Path(p).exists() for p in ('run','FREEZE.json','SHA256SUMS')):raise SystemExit('already sealed')
    x=json.loads(Path('protocol_manifest.json').read_bytes())
    files=sorted(p for p in Path('.').rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='.DS_Store')
    if any(p.is_symlink() or p.suffix not in {'.py','.json','.md','.html','.txt','.jsonl'} for p in files):raise ValueError('unexpected file')
    inventory={str(p):h(p.read_bytes()) for p in files}
    if inventory['runner.py']!=x['runner_sha256'] or inventory['schedule.jsonl']!=x['schedule_sha256']:raise ValueError('rebuild first')
    sums=''.join(digest+'  '+path+'\n' for path,digest in inventory.items()).encode()
    put('SHA256SUMS',sums)
    freeze=dict(event='protocol_frozen',index=0,event_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='microseconds'),
        previous='0'*64,schedule_sha256=x['schedule_sha256'],runner_sha256=x['runner_sha256'],manifest_sha256=inventory['protocol_manifest.json'],
        verifier_sha256=inventory['verify_release.py'],inventory_sha256=h(sums),seed=x['design']['seed'],slots=x['stats']['all']['slots'])
    freeze['event_sha256']=h(bytes(32)+j(freeze))
    Path('run/raw').mkdir(parents=True)
    put('FREEZE.json',j(freeze)+b'\n')
    put('run/events.jsonl',j(freeze)+b'\n')
    put('run/head.json',j(dict(count=1,hash=freeze['event_sha256']))+b'\n')
    print('Local anchor',h(Path('FREEZE.json').read_bytes()))
if __name__=='__main__':seal()
