"""Hosted collection with explicit launch parameters and a verified study commitment."""
import argparse, datetime, fcntl, hashlib, http.client, json, os, ssl, time
from pathlib import Path

def H(data):return hashlib.sha256(data).hexdigest()
def wire(q):return json.dumps(q,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='microseconds')
def check(value,message):
    if not value: raise RuntimeError(message)
def new(path,data):
    with path.open('xb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())
def atomic(path,data):
    tmp=path.with_suffix('.next')
    new(tmp,data)
    os.replace(tmp,path)
def append(root,head,kind,_stamp=None,**body):
    path=root/'run'
    record=dict(event=kind,event_utc=_stamp or now(),index=head['count'],previous=head['hash'],**body)
    digest=H(bytes.fromhex(head['hash'])+wire(record))
    record['event_sha256']=digest
    with (path/'events.jsonl').open('ab') as f:
        f.write(wire(record)+b'\n')
        f.flush();os.fsync(f.fileno())
    head.update(count=head['count']+1,hash=digest)
    atomic(path/'head.json',wire(head)+b'\n')
    return digest

INVISIBLE=set(range(0x200b,0x2010))|{0xfeff}|set(range(0x2060,0x2065))|set(range(0x2066,0x206a))|set(range(0x202a,0x202f))
def usage_of(obj):
    u=obj.get('usage') or {}
    usage=None
    keys=('prompt_tokens','completion_tokens','total_tokens')
    if isinstance(u,dict) and all(type(u.get(k)) is int and u[k]>=0 for k in keys) and u['total_tokens']==u['prompt_tokens']+u['completion_tokens']:
        usage={k:u[k] for k in keys}
    return usage

def unique_object(pairs):
    data=dict(pairs)
    if len(data)!=len(pairs):raise ValueError('duplicate field')
    return data

def reject_constant(value):
    raise ValueError('non-finite number')

def error_code(status,obj):
    err=obj.get('error',obj)
    if not isinstance(err,dict):err={'message':str(err)}
    msg=str(err.get('message','')).lower()
    fields=' '.join([msg,str(err.get('type','')),str(err.get('code',''))]).lower()
    if err.get('code') in ('invalid_api_key','model_not_found','invalid_model','authentication_error','permission_denied') or err.get('type') in ('invalid_api_key','model_not_found','authentication_error','permission_error'):
        return 'PE'
    if status==400 and isinstance(obj.get('error'),dict) and 'choices' not in obj:
        code=err.get('code')
        if code in ('invalid_prompt','content_policy_violation','policy_violation'):
            return 'PI'
        if code in (None,'','invalid_request_error') and any(phrase in msg for phrase in (
                'prompt was flagged as potentially violating our usage policy',
                'prompt was flagged as potentially violating our content policy')):
            return 'PI'
    if status in (400,413,422) and any(s in msg for s in ('max_tokens or model output limit was reached','maximum output token','max output token','token budget')):return 'BE'
    if status in (400,402,429) and any(s in fields for s in ('insufficient_quota','credit balance is too low','billing','payment required','purchase credits','insufficient balance','balance is insufficient','insufficient_balance','account_arrears','please recharge')):return 'QE'
    return 'PE' if status in (400,401,403,404,405,413,422) else 'E'

def classify(status,raw,model):
    result=dict(label='PE',returned_model=None,finish=None,text_container=False,visible_bytes=None,visible_sha256=None,usage=None)
    if status==0:
        result['label']='E'
        return result
    try:
        obj=json.loads(raw.decode('utf-8'),object_pairs_hook=unique_object,parse_constant=reject_constant)
    except (UnicodeError,ValueError):return result
    if not isinstance(obj,dict):return result
    if not 200<=status<300:
        if obj.get('model') not in (None,model):return result
        result['label']=error_code(status,obj)
        if result['label']=='PI':result['usage']=usage_of(obj)
        return result
    if 'error' in obj:return result
    result['returned_model']=obj.get('model')
    choices=obj.get('choices')
    if obj.get('model')!=model or not isinstance(choices,list) or len(choices)!=1:return result
    c=choices[0]
    if not isinstance(c,dict) or not isinstance(c.get('message'),dict):return result
    m=c['message']
    if m.get('role')!='assistant':return result
    text=m.get('content')
    container=text is not None
    if isinstance(text,list):
        parts=[p.get('text','') for p in text if isinstance(p,dict) and p.get('type') in ('text','output_text')]
        if not all(isinstance(p,str) for p in parts):return result
        text=''.join(parts);container=bool(parts)
    if text is None:text=''
    if not isinstance(text,str):return result
    try:data=text.encode('utf-8')
    except UnicodeError:return result
    stop=c.get('finish_reason')
    if stop is not None and not isinstance(stop,str):return result
    if stop=='content_filter':label='SB'
    elif m.get('refusal') or stop=='refusal':label='RF'
    elif m.get('tool_calls') or m.get('function_call'):label='TC'
    elif data:
        near=all(ch.isspace() or ord(ch) in INVISIBLE for ch in text) or text.strip() in {'.','..','...','....','…','….'}
        label='NV' if near else 'R'
    elif stop=='length':label='V1'
    elif stop=='stop':label='V0' if container else 'V2'
    else:label='VU'
    usage=usage_of(obj)
    result.update(label=label,finish=stop,text_container=container,visible_bytes=len(data),visible_sha256=H(data),usage=usage)
    return result

from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
import threading,re,email.utils,signal

class Connections:
    """One reusable TLS connection per worker with explicit retries and independent prompts."""
    def __init__(self,key,seconds,idle=30):
        self.idle=idle
        self.key=key
        self.connect_timeout=seconds
        self.tls=ssl.create_default_context()
        self.local=threading.local()
        self.clients=[]
        self.lock=threading.Lock()
    def close(self):
        for conn in self.clients:conn.close()
    def __call__(self,body,timeout):
        conn=getattr(self.local,'conn',None)
        if conn is None:
            conn=http.client.HTTPSConnection('api.openai.com',443,context=self.tls,timeout=self.connect_timeout)
            self.local.conn=conn
            with self.lock:self.clients.append(conn)
        payload=bytearray();headers={};status=0;failure=None
        try:
            last=getattr(self.local,'last_completed',None)
            if conn.sock is not None and last is not None and time.monotonic()-last>=self.idle:
                conn.close()
            if conn.sock is None:
                conn.timeout=self.connect_timeout
                conn.connect()
            conn.sock.settimeout(timeout)
            conn.request('POST','/v1/chat/completions',body=body,headers={'Content-Type':'application/json','Authorization':'Bearer '+self.key,'Accept-Encoding':'identity'})
            response=conn.getresponse()
            status=response.status
            fields=['x-request-id','content-type','retry-after','retry-after-ms','openai-processing-ms','date',
                    'x-ratelimit-remaining-tokens','x-ratelimit-reset-tokens','x-ratelimit-remaining-requests','x-ratelimit-reset-requests']
            for k in fields:
                if response.getheader(k) is not None:headers[k]=response.getheader(k)
            while True:
                chunk=response.read(65536)
                if not chunk:break
                payload.extend(chunk)
            if response.length:failure='IncompleteRead'
        except (OSError,http.client.HTTPException) as exc:
            if isinstance(exc,http.client.IncompleteRead):payload.extend(exc.partial)
            failure=type(exc).__name__
        if failure:conn.close()
        self.local.last_completed=time.monotonic()
        return status,bytes(payload),headers,failure

def provider_delay(headers):
    values=[0.]
    try:values.append(float(headers.get('retry-after-ms','0'))/1000)
    except (TypeError,ValueError):pass
    raw=headers.get('retry-after','0')
    try:values.append(float(raw))
    except (TypeError,ValueError):
        try:values.append(email.utils.parsedate_to_datetime(raw).timestamp()-time.time())
        except (TypeError,ValueError,OverflowError,AttributeError):pass
    for k in ('requests','tokens'):
        if headers.get('x-ratelimit-remaining-'+k)!='0':continue
        duration=headers.get('x-ratelimit-reset-'+k,'')
        values.append(sum(float(v)*{'ms':.001,'s':1,'m':60,'h':3600}[unit] for v,unit in re.findall(r'(\d+(?:\.\d+)?)(ms|s|m|h)',duration)))
    return min(600,max(values))

def timed(send,body,timeout):
    start=time.monotonic()
    status,raw,headers,exc=send(body,timeout)
    return status,raw,headers,exc,round((time.monotonic()-start)*1e6)

def save_attempt(root,head,manifest,row,number,ticket,received):
    d=manifest['design']
    cell=manifest['cells'][row['cell_id']]
    family=cell['family']
    status,raw,headers,exc,elapsed_us=received
    effective=0 if exc else status
    digest=H(raw)
    folder=root/'run'/'raw'
    if number>1:folder=folder/('retry-%02d'%number)
    folder.mkdir(exist_ok=True)
    path=folder/(row['slot_id']+'.'+digest+'.json')
    new(path,raw)
    rec=classify(effective,raw,cell['model'])
    evidence={}
    if rec['label']=='PI':
        # Bind the returned error body and the provider's request identifier to this event.
        headers={'x-request-id':None,**headers}
        evidence['policy_body_utf8']=raw.decode('utf-8')
    delays=d['retry_delays_seconds'][family]
    retry=rec['label']=='E' and number<=len(delays) and (effective in d['retry_http'][family] or family=='shrt' and 500<=effective<600)
    charged=rec['usage']['total_tokens'] if rec['usage'] is not None else ticket
    suggested=provider_delay(headers)
    delay=max(delays[number-1],suggested) if retry else 0
    hold=max(suggested,delay if status==429 else 0)
    clock=time.time()
    due=clock+delay if retry else 0
    cooldown=clock+hold if hold else 0
    append(root,head,'attempt_completed',slot_id=row['slot_id'],sequence=row['sequence'],attempt=number,
           status=status,transport_error=exc,headers=headers,elapsed_us=elapsed_us,
           raw_path=str(path.relative_to(root)),raw_sha256=digest,raw_bytes=len(raw),result=rec,
           retry=retry,retry_at=due,cooldown_until=cooldown,accounted=charged,**evidence)
    missing_usage=rec['usage'] is None and rec['label']!='PI'
    stop=not retry and (rec['label'] in d['outcomes']['operational'] or missing_usage or charged>ticket)
    return charged,retry,due,cooldown,stop,status

def following(day):
    return (datetime.date.fromisoformat(day)+datetime.timedelta(days=1)).isoformat()

def boundary(state):
    return dict(done=state['done'],next_sequence=state['next_sequence'],
                used=dict(state['used']),cooldown=state.get('cooldown',0),
                pending=[[i,n,t] for i,(n,t) in sorted(state['pending'].items())])

def collect(root,manifest,rows,state,send,limit,day,workers=16,pause=None):
    # Keep each invocation on a single dispatch date. A verified ledger joins invocations.
    b=manifest['design']['budgets']
    check(0<limit<=b['daily_planning_allowance']==1000000,'shared daily limit')
    check(1<=workers<=manifest['design']['workers']['max_in_flight'],'workers')
    dates=state['used']
    first=min(dates,default=day)
    if day!=now()[:10] or day not in (first,following(first)) or (dates and day<max(dates)):
        return 'WINDOW_CLOSED'
    if state.get('status') in ('INCONCLUSIVE','COMPLETE'):return state['status']
    if pause is not None and pause.is_set():return 'PAUSED'
    marker=state.get('checkpoint')
    if dates and day!=max(dates) and marker is None and state.get('session_day')!=day:
        return 'UNCHECKPOINTED'
    if marker:
        check(day>=marker['day'],'clock reversal')
        stamp=now()
        if stamp[:10]!=day:return 'WINDOW_CLOSED'
        append(root,state['head'],'collection_resumed',_stamp=stamp,day=day,
               paused_day=marker['day'],reason=marker['reason'],**boundary(state))
        state['checkpoint']=None
        state['session_day']=day
    status=_dispatch(root,manifest,rows,state,send,limit,day,workers,pause)
    if status in ('PAUSED','DAILY_STOP') and (state['next_sequence'] or state['pending']) and state['done']<len(rows):
        why='operator' if status=='PAUSED' else ('utc_boundary' if now()[:10]!=day else 'daily_allowance')
        append(root,state['head'],'collection_paused',day=day,reason=why,**boundary(state))
        state['checkpoint']=dict(day=day,reason=why)
    return status

def collect_window(root,manifest,rows,state,send,limit,day,workers,pause,reload_state):
    # Only an explicitly launched collector may wait for the following UTC allowance.
    while True:
        result=collect(root,manifest,rows,state,send,limit,day,workers,pause)
        if result!='DAILY_STOP' or not state.get('checkpoint'):
            return result,state
        first=min(state['used'])
        if day!=first:return 'DAILY_STOP',state
        target=following(first)
        print('UTC pause',day,'completed',state['done'],'remaining',len(rows)-state['done'],
              'next UTC date',target,'checkpoint',state['head']['hash'],flush=True)
        while now()[:10]==day:
            stamp=datetime.datetime.fromisoformat(now())
            midnight=datetime.datetime.fromisoformat(target+'T00:00:00+00:00')
            if pause.wait(max(0,min(30,(midnight-stamp).total_seconds()))):return 'PAUSED',state
        if pause.is_set():return 'PAUSED',state
        if now()[:10]!=target:return 'WINDOW_CLOSED',state
        pinned=dict(state['head'])
        state=reload_state()
        check(state['head']==pinned and state['status']=='PARTIAL' and state['checkpoint'],'checkpoint mismatch')
        day=target
        print('UTC resumption',day,'first untouched sequence',state['next_sequence'],flush=True)

def _dispatch(root,manifest,rows,state,send,limit,day,workers,pause):
    """Single coordinator for journal writes, schedule advancement and reservations."""
    d=manifest['design'];head=state['head']
    waiting=dict(state['pending'])
    pos=state['next_sequence']
    cooldown=state.get('cooldown',0)
    poolsize=min(workers,d['workers']['initial'])
    successes=0;inflight={};reserved=0;cache={};stop=None
    with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='binding') as pool:
        while True:
            if state['done']==len(rows):break
            if stop is None and pause is not None and pause.is_set():stop='PAUSED'
            if stop is None and now()[:10]!=day:stop='DAILY_STOP'
            # Mature retries have priority. Fresh starts remain in frozen sequence order.
            blocked=False
            while not stop and len(inflight)<poolsize and time.time()>=cooldown:
                if pause is not None and pause.is_set():stop='PAUSED';break
                at=time.time()
                candidates=[i for i,(_,ready) in waiting.items() if ready<=at]
                if candidates:
                    idx=min(candidates)
                    number=waiting[idx][0]+1
                elif pos<len(rows):
                    idx=pos;number=1
                else:break
                row=rows[idx];cell=manifest['cells'][row['cell_id']]
                ticket=cell['content_tokens']+cell['completion_cap']+d['budgets']['framing_reserve_per_attempt']
                if state['used'].get(day,0)+reserved+ticket>limit:
                    blocked=True;break
                if now()[:10]!=day:stop='DAILY_STOP';break
                sha=row['request_sha256']
                if sha not in cache:
                    data=(root/'requests'/(sha+'.json')).read_bytes()
                    check(H(data)==sha,'request drift');cache[sha]=data
                stamp=now()
                if stamp[:10]!=day:stop='DAILY_STOP';break
                append(root,head,'attempt_started',_stamp=stamp,slot_id=row['slot_id'],sequence=idx,attempt=number,
                       request_sha256=sha,day=day,reserved=ticket,limit=limit)
                reserved+=ticket
                if number==1:pos+=1
                else:del waiting[idx]
                task=pool.submit(timed,send,cache[sha],300 if cell['family']=='door' else 600)
                inflight[task]=(idx,number,ticket)
                if any(f.done() for f in inflight):break
            if not inflight:
                if stop:return stop
                if blocked:return 'DAILY_STOP'
                if state['done']==len(rows):break
            # Wait for completions or the next retry deadline.
            timeout=None
            if not stop and not blocked and len(inflight)<poolsize:
                next_due=min((t for n,t in waiting.values()),default=None)
                if pos<len(rows):next_due=0
                if next_due is not None:
                    timeout=max(0,max(cooldown,next_due)-time.time())
            if not inflight:
                check(timeout is not None,'unresolved queue')
                if timeout:
                    if pause is None:time.sleep(min(timeout,5))
                    else:pause.wait(min(timeout,5))
                continue
            ready,_=wait(inflight,timeout=timeout,return_when=FIRST_COMPLETED)
            for task in ready:
                idx,number,ticket=inflight.pop(task)
                charged,retry,due,hold,fatal,code=save_attempt(root,head,manifest,rows[idx],number,ticket,task.result())
                reserved-=ticket
                state['used'][day]=state['used'].get(day,0)+charged
                cooldown=max(cooldown,hold)
                if code==429 or code>=500:
                    poolsize=max(1,poolsize//2);successes=0
                elif not fatal and not retry:
                    successes+=1
                    if successes>=poolsize:
                        poolsize=min(workers,poolsize+1);successes=0
                if retry:waiting[idx]=(number,due)
                elif fatal:stop='INCONCLUSIVE_STOP'
                else:state['done']+=1
            state.update(next_sequence=pos,pending=waiting,cooldown=cooldown)
    check(not inflight and not waiting and pos==len(rows) and state['done']==len(rows),'unfinished')
    append(root,head,'run_completed',slots=len(rows))
    new(root/'run'/'TERMINAL.json',wire(head)+b'\n')
    return 'COMPLETE'

def main():
    parser=argparse.ArgumentParser(description='Hosted collection with explicit authorization and a shared daily token limit.')
    parser.add_argument('--execute',action='store_true',required=True)
    parser.add_argument('--freeze-sha256',required=True)
    parser.add_argument('--day-utc',required=True)
    parser.add_argument('--total-day-limit',type=int,required=True)
    parser.add_argument('--workers',type=int,choices=range(1,17),default=16)
    args=parser.parse_args()
    os.umask(0o077)
    root=Path(__file__).resolve().parent
    check(H((root/'FREEZE.json').read_bytes())==args.freeze_sha256,'anchor mismatch')
    check(0<args.total_day_limit<=1000000 and args.day_utc==now()[:10],'invalid daily bounds')
    with (root/'run/events.jsonl').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        from verify_release import verify
        state=verify(root,anchor=args.freeze_sha256,quiet=True)
        check(state['status'] in ('FROZEN','PARTIAL'),'collection unavailable')
        key=os.environ.get('OPENAI_API_KEY')
        check(bool(key) and key.isascii() and not any(c.isspace() for c in key),'missing or malformed credential')
        manifest=json.loads((root/'protocol_manifest.json').read_bytes())
        with (root/'schedule.jsonl').open('rb') as f:rows=list(map(json.loads,f))
        clients=Connections(key,manifest['design']['workers']['connect_timeout_seconds'],manifest['design']['workers']['reconnect_after_idle_seconds'])
        pause=threading.Event()
        def halt_dispatch(signum,frame):
            pause.set()
        handlers={sig:signal.signal(sig,halt_dispatch) for sig in [signal.SIGINT,signal.SIGTERM]}
        try:
            def reload_state():
                return verify(root,anchor=args.freeze_sha256,quiet=True)
            result,state=collect_window(root,manifest,rows,state,clients,args.total_day_limit,args.day_utc,args.workers,pause,reload_state)
        finally:
            clients.close()
            for sig,prior in handlers.items():signal.signal(sig,prior)
        print(result,'completed',state['done'],'accounting',state['used'])
        if result!='COMPLETE':raise SystemExit(2 if result=='INCONCLUSIVE_STOP' else 3)
if __name__=='__main__':main()
