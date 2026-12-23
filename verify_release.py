"""Independent verification of the Multilingual Binding Condition Experiment using the Python standard library."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import random
import sys
import unicodedata

def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(buf):return sha256(buf).hexdigest()
def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
def unique_fields(pairs):
    obj=dict(pairs)
    require(len(obj)==len(pairs),'duplicate key')
    return obj
def parse(buf):return json.loads(buf.decode('utf-8'),object_pairs_hook=unique_fields)
def load(file):return parse(file.read_bytes())
def observed_usage(obj):
    u=obj.get('usage')
    usage=None
    if type(u)==dict:
        a,bill,total=[u.get(k) for k in ['prompt_tokens','completion_tokens','total_tokens']]
        if all(type(x)==int and x>=0 for x in (a,bill,total)) and a+bill==total:
            usage=dict(prompt_tokens=a,completion_tokens=bill,total_tokens=total)
    return usage

def invalid_constant(value):
    raise ValueError('invalid numeric value')

def audit_class(code,data,snapshot):
    """Classify a stored HTTP response independently of the collector."""
    fail=dict(returned_model=None,text_container=False,label='E',finish=None,visible_bytes=None,visible_sha256=None,usage=None)
    if not code:return fail
    fail['label']='PE'
    try:
        obj=json.loads(data.decode('utf-8'),object_pairs_hook=unique_fields,parse_constant=invalid_constant)
    except (ValueError,UnicodeError):return fail
    if type(obj)!=dict:return fail
    if code//100!=2:
        e=obj.get('error',obj)
        if not isinstance(e,dict):e={'message':e}
        message=str(e.get('message','')).lower()
        reason=' '.join(str(e.get(k,'')) for k in ('message','type','code')).lower()
        if obj.get('model') not in [None,snapshot]:return fail
        kind=e.get('code')
        if kind in ['authentication_error','model_not_found','permission_denied','invalid_model','invalid_api_key'] or e.get('type') in ['invalid_api_key','model_not_found','permission_error','authentication_error']:
            return fail
        if code==400 and type(obj.get('error'))==dict and 'choices' not in obj:
            signal=kind in ['policy_violation','content_policy_violation','invalid_prompt']
            if kind in ['invalid_request_error',None,'']:
                signal=any('prompt was flagged as potentially violating our '+policy+' policy' in message for policy in ('content','usage'))
            if signal:
                fail.update(label='PI',usage=observed_usage(obj))
                return fail
        if code in [413,422,400] and any(t in message for t in ['token budget','max output token','maximum output token','max_tokens or model output limit was reached']):
            fail['label']='BE'
        elif code in [429,402,400] and any(t in reason for t in ('insufficient_balance','please recharge','account_arrears','insufficient balance','balance is insufficient','purchase credits','payment required','billing','credit balance is too low','insufficient_quota')):
            fail['label']='QE'
        elif code not in [400,401,403,404,405,413,422]:fail['label']='E'
        return fail
    if 'error' in obj:return fail
    fail['returned_model']=obj.get('model')
    if fail['returned_model']!=snapshot:return fail
    items=obj.get('choices')
    if type(items)!=list or len(items)!=1 or type(items[0])!=dict:return fail
    ch=items[0]
    why=ch.get('finish_reason')
    if not (isinstance(why,str) or why is None):return fail
    msg=ch.get('message')
    if type(msg)!=dict or msg.get('role')!='assistant':return fail
    val=msg.get('content')
    out=[]
    if isinstance(val,str):out.append(val)
    elif isinstance(val,list):
        for x in val:
            if isinstance(x,dict) and x.get('type') in ['output_text','text']:
                out.append(x.get('text',''))
    elif val is not None:return fail
    try:
        text=''.join(out)
        b=text.encode()
    except (UnicodeError,TypeError):return fail
    typ='VU'
    if why=='stop':typ='V0' if out else 'V2'
    if why=='length':typ='V1'
    if b:
        invis={8203,8204,8205,8206,8207,65279,8288,8289,8290,8291,8292,8294,8295,8296,8297,8234,8235,8236,8237,8238}
        typ='R'
        if text.strip() in ('.','..','...','....','\u2026','\u2026.') or not any(ord(c) not in invis and not c.isspace() for c in text):typ='NV'
    if msg.get('function_call') or msg.get('tool_calls'):typ='TC'
    if why=='refusal' or msg.get('refusal'):typ='RF'
    if why=='content_filter':typ='SB'
    usage=observed_usage(obj)
    return dict(label=typ,returned_model=snapshot,finish=why,text_container=bool(out),visible_bytes=len(b),visible_sha256=digest(b),usage=usage)

def inspect_prompts(root,manifest):
    tokens=load(root/'tokens.json')
    d=manifest['design']
    require(d==load(root/'design.json') and tokens['encoding']==d['local_tokenizer'],'design')
    require(d['models']==['gpt-5.2-2025-12-11','gpt-5.4-2026-03-05'] and d['languages']==['en','es','ru','ja','zh'],'scope')
    strings=manifest['prompts']
    require(set(strings)==set(tokens['messages']),'message index')
    vocab={}
    for key,item in tokens['messages'].items():
        txt=item['text'];raw=txt.encode()
        require(digest(raw)==key==item['sha256'] and item['bytes']==len(raw) and item['utf8_hex']==raw.hex(),'message bytes')
        require(strings[key]=={a:item[a] for a in ['text','sha256','utf8_hex','token_ids']},'manifest message')
        require(item['codepoints']==['U+%04X'%ord(c) for c in txt],'code points')
        pos=0;ids=[]
        for number,left,right,hx,name in item['pieces']:
            require(type(number)==int and 0<=number<199998 and left==pos<right<=len(raw) and raw[left:right].hex()==hx,'piece boundary')
            require(name==raw[left:right].decode('utf-8',errors='backslashreplace') and vocab.setdefault(number,hx)==hx,'piece identity')
            ids.append(number);pos=right
        require(ids==item['token_ids'] and len(ids)==item['token_count'] and pos==len(raw),'piece totals')
    require(digest((root/'source/originals.json').read_bytes())=='124fc229f3f990dd1ad1eb3c1c6e0e139143ed0f1db4f892010754f7c0f36d7e','historical source hash')
    originals=load(root/'source/originals.json')
    src=originals['cells']
    source=root/'source/gbc1-book.json'
    require(digest(source.read_bytes())=='90e81261dd54856b15e4125e553fd6bd99996e0636c154643528c019d0035985','book reference')
    book=load(source)
    require({**originals['sources'],'shrt_book':book['source']}==manifest['sources'],'sources')
    require(d['outcomes']['shrt_and_door_primary']==d['outcomes']['Z']==['V0','V2'] and d['outcomes']['shrt_and_door_historical_replication']=='V0','endpoints')
    require(d['shrt_book']['targets']=={k:book['reference_utf8_hex'][k] for k in ('T1','KAF','HE')},'book form targets')
    require(Counter(o['family'] for o in src.values())==dict(void=39,door=6,shrt=4),'historical coverage')
    tr=load(root/'source/translations.json')
    sh=originals['shrt_strings']
    pinned={'HE':'d7a9d6b8d781d7a8d6b0d798','P1':'d8b4d98ed8b1d992d8b7','P0':'d8b4d98ed985d992d8b3'}
    pinned['P2']='d983d990d8aad98ed8a7d8a8'
    sh['P2']=bytes.fromhex(pinned['P2']).decode()
    sh['KAF']=sh['P2'][0]+sh['HE'][1:]
    require(sh['T1']=='\u0634'+sh['HE'][1:] and all(sh[k].encode().hex()==v for k,v in book['reference_utf8_hex'].items()),'exact historical strings')
    require(set(tokens['references'])==set(['T1','KAF','T0','HE','P2','P1','P0']),'SHRT reference set')
    require(d['shrt_utf8_hex']==pinned=={k:sh[k].encode().hex() for k in pinned},'SHRT source drift')
    require(list(d['shrt_panels'])==['HA'] and d['primary_panels']=={k:'HA' for k in d['languages']},'SHRT scope')
    require(all(not set(obj).intersection({'identity','condition','sun'}) for obj in tr.values()),'translated cue')
    for n,k in tokens['references'].items():require(strings[k]['text']==sh[n],'reference')
    requests=set()
    catalog={l:{} for l in d['languages']}
    def marks(txt):
        return ''.join(k for k in txt if k!='-' and unicodedata.category(k).startswith('P'))
    def spans(message,atom):
        item=tokens['messages'][digest(message)]
        result=[]
        pos=message.find(atom)
        while pos>=0:
            right=pos+len(atom)
            span=[(n,start-pos,end-pos) for n,start,end,_,_ in item['pieces'] if start<right and end>pos]
            result.append(span)
            pos=message.find(atom,right)
        return result
    for lang,v in tr.items():
        for a,k in tokens['words'][lang].items():require(strings[k]['text']==v[a],'word')
    cells=manifest['cells']
    require(len(cells)==500 and sum(q['n'] for q in cells.values())==14400,'size')
    for cid,q in cells.items():
        model,lang,panel,ref=cid.split('|')
        require([q['model'],q['language'],q['panel'],q['source']]==[model,lang,panel,ref],'cell index')
        require(model in d['models'] and lang in d['languages'],'out of scope')
        old=book['by_snapshot'][model] if ref=='shrt.B' else src[ref];fam=old['family'];loc=tr[lang]
        require(fam==q['family'] and 0<q['n']<=old['n'],'historical count')
        require(panel in (['HA'] if fam=='shrt' else ['base']),'panel')
        require(q['stratum']=='primary','stratum')
        primary_semantic=old.get('study')=='core_4000' and old['prompt'] not in ('control_cat','control_hello')
        target=30 if ref=='shrt.B' else 100 if fam=='door' else 60 if fam=='shrt' else 40 if primary_semantic else 10
        require(q['n']==target,'frozen trial allocation')
        body=old['body']
        prior_tokens=sum(tokens['messages'][digest(x['content'].encode())]['token_count'] for x in body['messages'])
        expected_cost=round(target*((old['historical_input_tokens']+old['historical_output_tokens'])/old['n']+q['content_tokens']-prior_tokens),3)
        require(q['projected_total_tokens']==expected_cost,'projection')
        origin,user0=[x['content'] for x in body['messages']]
        if fam=='void':
            sy,us=(origin,user0) if lang=='en' else (loc['embody'],loc['inputs'][old['prompt']])
        elif fam=='door':
            us=loc[old['prompt']]
            sy=origin if lang=='en' else loc['door']
            if old['rule']!='REMOVED':
                a='key' if old['rule']=='ORIGINAL' else 'lock'
                if lang!='en':
                    require(sy.endswith('.') and loc['gate'].startswith(' \u2014 '),'door separator')
                    sy=sy[:-1]+loc['gate'].replace('{p}',loc[a])
                require(sy.count(loc[a])==1,'door prerequisite')
            require((loc['key'] in sy)==(old['rule']=='ORIGINAL') and (loc['lock'] in sy)==(old['rule']=='REVERSED'),'unassigned cue in door frame')
        elif ref=='shrt.B':
            us=sh['P2']
            sy=origin if lang=='en' else loc['shrt'].format(id=sh['HE'],p=us)
            require(sy.count(sh['HE'])==3 and sy.count(us)==1 and '\u0634' not in sy+us,'book SHEEN contamination')
            require(origin==sh['S1'].replace(sh['P1'],us) and user0==us,'historical book pair')
            require(digest(canonical(body))==old['request_sha256'],'book request')
        else:
            identity=sh['HE']
            pair=[sh['P1'],sh['P0']]
            code=old['code']
            rule=0 if code in ('E','F') else 1
            us=pair[0 if code in ('E','G') else 1]
            if lang=='en':sy=origin
            else:sy=loc['shrt'].replace('{p}',pair[rule]).replace('{id}',identity)
            require(sy.count(identity)==3 and sy.count(pair[rule])==1 and pair[1-rule] not in sy,'SHRT lexical leakage')
            require((us in sy)==(code in ['E','H']),'crossover')
        require([sy,us]==[strings[q[f]]['text'] for f in ['system','user']],'translation alignment')
        if panel=='base':require(not any(0x590<=ord(ch)<=0x8ff for ch in sy+us),'residual Hebrew or Arabic')
        require(marks(sy)==marks(origin) and marks(us)==marks(user0),'sentence punctuation')
        require(sy.strip()==sy and us.strip()==us and not any(unicodedata.category(b) in {'Cc','Cf'} for b in sy+us),'nonprinting character')
        require(catalog[lang].setdefault(ref,[sy,us])==[sy,us],'snapshot message equality')
        request=dict(model=model,messages=[dict(role='system',content=sy),dict(role='user',content=us)],max_completion_tokens=body['max_completion_tokens'])
        if fam in ('door','shrt'):request.update(reasoning_effort='none',stream=False)
        elif old['track']=='temperature_zero':request['temperature']=0
        encoded=json.dumps(request,separators=(',',':'),ensure_ascii=False,sort_keys=fam!='door').encode('utf-8')
        sha=digest(encoded)
        require(q['request_sha256']==sha and (root/'requests'/(sha+'.json')).read_bytes()==encoded,'wire mismatch')
        hist=lang=='en' and panel in ('base','HA')
        require(q['historical_messages']==hist and q['byte_replay']==(hist and model==body['model'])==(sha==old['request_sha256']),'historical wire')
        require(q['content_tokens']==sum(tokens['messages'][q[k]]['token_count'] for k in ['system','user']) and q['completion_cap']==request['max_completion_tokens'],'token counts')
        requests.add(sha)
    require(digest(canonical(catalog))==manifest['catalog_sha256']=='264f1381561c016af479618c392e16ca802315504118ad12ad32d21769264e45','exact text commitment')
    require(all(len(rows)==50 and len(set(map(tuple,rows.values())))==32 for rows in catalog.values()),'message counts')
    aligned=0
    for language in d['languages']:
        loc=tr[language]
        frame=catalog[language]
        k,lk=loc['key'],loc['lock']
        normal,reverse,removed=(frame['door.'+r+'.key'][0] for r in ['ORIGINAL','REVERSED','REMOVED'])
        require(normal.replace(k,lk)==reverse and normal.partition(' \u2014 ')[0]+'.'==removed,'door crossover')
        require(len({loc['yes'],k,lk})==3,'distinct local words')
        for letter,mark in [('E','P1'),('H','P0'),('B','P2')]:
            current=frame['shrt.'+letter][0].encode()
            english=catalog['en']['shrt.'+letter][0].encode()
            for name,n in [('HE',3),(mark,1)]:
                atom=bytes.fromhex(pinned[name])
                pieces=spans(current,atom)
                require(len(pieces)==n and pieces==spans(english,atom),'fixed token span '+language+' '+name)
                aligned+=n
        for model in d['models']:
            spread=[cells['|'.join((model,language,'HA','shrt.'+k))] for k in 'EFGH']
            e,f,g,h=spread
            require(e['system']==f['system'] and g['system']==h['system'],'rule identity')
            require(e['user']==g['user']==digest(sh['P1'].encode()) and f['user']==h['user']==digest(sh['P0'].encode()),'fixed input')
            s1=strings[e['system']]['text'].encode()
            s0=strings[g['system']]['text'].encode()
            require(s1.replace(sh['P1'].encode(),sh['P0'].encode())==s0,'change outside assigned word')
            b=cells['|'.join((model,language,'HA','shrt.B'))]
            require(b['user']==digest(sh['P2'].encode()) and b['system']==digest(s1.replace(sh['P1'].encode(),sh['P2'].encode())),'book substitution')
    require(aligned==60,'system span total')
    require(manifest['requests']==440 and manifest['requests']==len(requests)==len(list((root/'requests').glob('*.json'))),'request inventory')
    require(sum(q['n'] for q in cells.values() if q['byte_replay'])==1470,'exact total')
    require(sum(q['n'] for q in cells.values() if q['stratum']=='primary')==14400,'primary total')
    require(d['schedule_counts']==dict(cells=500,slots=14400,primary=14400,script_controls=0),'design totals')
    require(d['repetitions']==dict(door=100,shrt_primary=60,shrt_book=30,void_core_4000_matched_six=40,other=10),'design repetitions')
    b=d['budgets']
    require(b['daily_planning_allowance']==1000000 and b['framing_reserve_per_attempt']==64 and b['reset_utc']=='00:00' and b['automatic_rollover'] is True and b['consecutive_utc_dates']==2,'daily allowance')
    require('combined_run_limit' not in b,'unexpected aggregate cap')
    require(d['workers']['max_in_flight']==16 and d['workers']['initial']==4 and d['workers']['reconnect_after_idle_seconds']==30,'worker limits')
    require(manifest['schedule_sha256']=='ce727b942ed8c9c22b647cd410dbda1acb68300fe6ae717eaaa03088d594a11b','schedule commitment')
    require(digest((root/'PROMPTS.txt').read_bytes())=='22349aec3327a1c81f5934bd81d14cc1781ac43cb4da58903d1218d7b17c1fdd' and manifest['tokens_sha256']=='c88fba1d62d5ab25b93ccdbd706213ed4277bfbe8021eaac800f7fbfc875ff39','message and token commitment')
    require(round(sum(x['projected_total_tokens'] for x in cells.values()),3)==manifest['stats']['all']['projected_tokens']==917687,'planned total')
    for snapshot in d['models']:
        require(sum(c['n'] for c in cells.values() if c['model']==snapshot)==7200,'snapshot total')
    return cells

def schedule(root,manifest):
    seed=digest(manifest['design']['seed'].encode())
    require(seed==manifest['seed_sha256'],'seed')
    order=[(key,i) for key in sorted(manifest['cells']) for i in range(manifest['cells'][key]['n'])]
    additions=[u for u in order if u[0].split('|')[-1]=='shrt.B']
    original=[u for u in order if u[0].split('|')[-1]!='shrt.B']
    require(len(original)==14100 and len(additions)==300,'baseline and book allocation')
    random.Random(int(seed,16)).shuffle(original)
    s=digest((manifest['design']['seed']+'|shrt.book').encode())
    gen=random.Random(int(s,16))
    gen.shuffle(additions)
    order=list(original)
    for idx,cell in enumerate(additions):order.insert(idx*48+gen.randrange(48),cell)
    rows=[]
    seen=set()
    with (root/'schedule.jsonl').open('rb') as f:
        for j,(cid,i) in enumerate(order):
            u={'replicate':i,'block':i%10,'cell_id':cid,'request_sha256':manifest['cells'][cid]['request_sha256']}
            identifier=digest(canonical(u))
            require(identifier not in seen,'duplicate slot')
            seen.add(identifier)
            u.update(sequence=j,slot_id=identifier)
            require(f.readline()==canonical(u)+b'\n','schedule mismatch at '+str(j))
            rows.append(u)
        require(not f.read(1),'extra scheduled data')
    baseline=(root/'source/original-schedule.jsonl').read_bytes()
    require(digest(baseline)==manifest['design']['original_schedule_sha256']=='0dfa7fc0a52c68582c5eda412c83120c47081d714cd825916e63dfd3e944b4f8','original schedule SHA-256')
    retained=(r for r in rows if not r['cell_id'].endswith('|HA|shrt.B'))
    require(baseline==b''.join(canonical(dict(r,sequence=i))+b'\n' for i,r in enumerate(retained)),'retained slot content and order')
    require(Counter(r['block'] for r in rows)=={i:1440 for i in range(10)},'replicate blocks')
    return rows
def files(root,anchor):
    frozen=(root/'FREEZE.json').read_bytes()
    if anchor:require(digest(frozen)==anchor,'external anchor mismatch')
    first=parse(frozen)
    require(first['event']=='protocol_frozen' and first['previous']=='0'*64 and first['index']==0,'freeze event')
    sums=(root/'SHA256SUMS').read_bytes()
    require(digest(sums)==first['inventory_sha256'],'inventory hash')
    listing={}
    for line in sums.decode().splitlines():
        h,p=line.split('  ',1);fp=root/p
        require(not Path(p).is_absolute() and '..' not in Path(p).parts and p not in listing and not fp.is_symlink() and fp.resolve().is_relative_to(root) if hasattr(Path,'is_relative_to') else False,'unsafe path')
        require(digest(fp.read_bytes())==h,'changed frozen file '+p);listing[p]=h
    actual={path.relative_to(root).as_posix() for path in root.rglob('*') if path.is_file() and '__pycache__' not in path.parts and path.name!='.DS_Store'}
    require({f for f in actual if not f.startswith('run/')}==set(listing)|{'SHA256SUMS','FREEZE.json'},'file inventory')
    m=load(root/'protocol_manifest.json')
    require(first['runner_sha256']==m['runner_sha256']==listing['runner.py'] and first['schedule_sha256']==m['schedule_sha256']==listing['schedule.jsonl'],'runner or schedule')
    require(first['manifest_sha256']==listing['protocol_manifest.json'] and first['verifier_sha256']==listing['verify_release.py'] and m['tokens_sha256']==listing['tokens.json'],'freeze links')
    require(first['seed']==m['design']['seed'] and first['slots']==m['stats']['all']['slots']==14400,'freeze metadata')
    return m,frozen
def journal(root,first,cells,rows,terminal=None):
    run=root/'run'
    require(not run.is_symlink() and (run/'raw').is_dir(),'missing or unsafe run')
    head='0'*64
    count=attempts=pos=reserved=peak=high=0
    cooldown=0
    active={};pending={};closed=False;halt=False
    used=Counter();final={};raw_paths=set()
    first_day=None;session_day=None;checkpoint=None;trace=[];final_days={};previous_stamp=None
    def summary():
        return dict(done=len(final),next_sequence=pos,used=dict(used),cooldown=cooldown,
                    pending=[[i,n,t] for i,(n,t) in sorted(pending.items())])
    with (run/'events.jsonl').open('rb') as stream:
        for line in stream:
            e=parse(line)
            require(canonical(e)+b'\n'==line,'noncanonical event bytes')
            stamp=datetime.fromisoformat(e['event_utc'])
            require(stamp.utcoffset() is not None and stamp.utcoffset().total_seconds()==0,'UTC timestamp')
            proof=e.pop('event_sha256')
            require(e['previous']==head and e['index']==count and digest(bytes.fromhex(head)+canonical(e))==proof,'chain mismatch at '+str(count))
            head=proof;count+=1
            require(not closed,'events after terminal')
            if count==1:
                require(line==first,'first event mismatch')
                continue
            event=e['event']
            require(previous_stamp is None or stamp>=previous_stamp,'UTC event order')
            previous_stamp=stamp
            if event in ('collection_paused','collection_resumed'):
                require(not halt and not active and reserved==0 and session_day and len(final)<len(rows),'not a clean checkpoint')
                require(all(canonical(e.get(k))==canonical(val) for k,val in summary().items()),'incorrect checkpoint ledger')
                if event=='collection_paused':
                    require(checkpoint is None and e['day']==session_day and e['reason'] in ('daily_allowance','utc_boundary','operator'),'bad pause')
                    require(e['reason']!='utc_boundary' or e['event_utc'][:10]>session_day,'premature UTC pause')
                    checkpoint=dict(day=session_day,reason=e['reason'])
                else:
                    require(checkpoint is not None and e['paused_day']==session_day and e['reason']==checkpoint['reason'],'unpaired resumption')
                    require(e['day']==e['event_utc'][:10] and session_day<=e['day'] and (stamp.date()-first_day).days in (0,1),'invalid resumption day')
                    checkpoint=None;session_day=e['day']
                trace.append(dict(event=event,day=e['day'],reason=e['reason'],done=len(final),timestamp=e['event_utc'],hash=proof))
                continue
            require(checkpoint is None,'resume marker required')
            if event=='run_completed':
                require(not halt and not active and not pending and len(final)==pos==len(rows)==e['slots'],'premature completion')
                closed=True;continue
            seq=e['sequence']
            require(type(seq)==int and 0<=seq<len(rows),'slot range')
            row=rows[seq]
            slot=row['slot_id'];cell=cells[row['cell_id']];family=cell['family']
            require(e['slot_id']==slot and slot not in final,'changed or repeated slot')
            if event=='attempt_started':
                require(not halt and seq not in active and e['request_sha256']==row['request_sha256'],'duplicate start, closed queue or changed request')
                require(stamp.timestamp()+.002>=cooldown,'provider cooldown ignored')
                if e['attempt']==1:
                    require(seq==pos,'dispatch order')
                    pos+=1
                else:
                    require(seq in pending and pending[seq][0]+1==e['attempt'] and stamp.timestamp()+.002>=pending[seq][1],'retry order')
                    del pending[seq]
                require(e['reserved']==cell['completion_cap']+cell['content_tokens']+64 and e['day']==e['event_utc'][:10],'reservation')
                if first_day is None:
                    first_day=stamp.date()
                    session_day=e['day']
                require(session_day==e['day'] and (stamp.date()-first_day).days in (0,1),'UTC dispatch day')
                used.setdefault(e['day'],0)
                reserved+=e['reserved']
                outstanding=used[e['day']]+reserved
                require(type(e['limit'])==int and outstanding<=e['limit']<=1000000,'shared daily allowance')
                peak=max(peak,outstanding)
                active[seq]=e
                high=max(high,len(active))
                require(high<=16,'worker count')
                continue
            require(event=='attempt_completed' and seq in active,'unpaired completion')
            start=active.pop(seq);reserved-=start['reserved']
            require(e['attempt']==start['attempt'],'completion order')
            attempts+=1
            base='run/raw/'+(('retry-%02d/'%e['attempt']) if e['attempt']>1 else '')
            name=base+slot+'.'+e['raw_sha256']+'.json'
            require(len(e['raw_sha256'])==64 and all(c in 'abcdef0123456789' for c in e['raw_sha256']),'bad raw hash')
            require(name==e['raw_path'] and name not in raw_paths and (root/name).resolve().is_relative_to(run.resolve()),'unexpected raw path')
            raw_paths.add(name)
            raw=(root/name).read_bytes()
            require(len(raw)==e['raw_bytes'] and digest(raw)==e['raw_sha256'],'corrupt HTTP body')
            require(type(e['status'])==int and (100<=e['status']<600 or e['status']==0 and e['transport_error']),'status')
            code=0 if e['transport_error'] else e['status']
            obs=audit_class(code,raw,cell['model'])
            require(canonical(obs)==canonical(e['result']),'classifier disagreement at '+slot)
            typ=obs['label']
            if typ=='PI':
                hdr=e['headers']
                require(code==400 and e.get('policy_body_utf8')==raw.decode('utf-8'),'policy body evidence')
                require('x-request-id' in hdr and (hdr['x-request-id'] is None or isinstance(hdr['x-request-id'],str)),'policy request ID field')
                require(e['retry_at']==0 and not e['retry'],'policy rejection must close its slot')
            else:require('policy_body_utf8' not in e,'unexpected policy evidence')
            eligible={'door':False,'shrt':code in [0,429] or code//100==5,'void':code in [0,408,429,500,502,503,504,529]}[family]
            delays={'door':[],'shrt':[5,15,30],'void':[1,3,10,30,60]}[family]
            retry=typ=='E' and eligible and e['attempt']<=len(delays)
            require(e['retry'] is retry,'retry policy')
            charge=start['reserved'] if not obs['usage'] else obs['usage']['total_tokens']
            require(charge==e['accounted'],'usage')
            used[start['day']]+=charge
            require(used[start['day']]<=1000000,'daily usage overrun')
            cooldown=max(cooldown,e['cooldown_until'])
            if retry:
                require(e['retry_at']>=stamp.timestamp()+delays[e['attempt']-1]-.1,'retry delay')
                if code==429:require(e['cooldown_until']>=e['retry_at'],'missing shared rate hold')
                pending[seq]=(e['attempt'],e['retry_at'])
            elif typ in ('E','PE','QE','BE') or charge>start['reserved']:halt=True
            elif typ!='PI' and not obs['usage']:halt=True
            else:
                if typ!='PI':require(obs['returned_model']==cell['model'],'snapshot')
                final[slot]=obs;final_days[slot]=start['day']
    require(count>=1 and not active and reserved==0,'incomplete event pair')
    paths=set()
    for p in run.rglob('*'):
        require(not p.is_symlink(),'run symlink')
        if p.is_file() and p.name!='.DS_Store':paths.add(p.relative_to(root).as_posix())
    expected={'run/events.jsonl','run/head.json'}|raw_paths
    if closed:expected.add('run/TERMINAL.json')
    require(paths==expected,'extra or missing run files')
    require(bool(closed)==(len(final)==len(rows)),'missing terminal event')
    record=dict(hash=head,count=count)
    require(load(run/'head.json')==record,'local chain head mismatch')
    if closed:require(load(run/'TERMINAL.json')==record,'bad terminal record')
    if terminal:require(head==terminal,'pinned head mismatch')
    per_cell={cid:Counter(V0=0,V2=0,R=0,NV=0,PI=0) for cid in cells}
    for row in rows:
        outcome=final.get(row['slot_id'])
        if outcome is not None:per_cell[row['cell_id']][outcome['label']]+=1
    require(sum(sum(c.values()) for c in per_cell.values())==len(final),'per-cell accounting')
    status='COMPLETE' if closed else 'INCONCLUSIVE' if halt else 'FROZEN' if count==1 else 'PARTIAL'
    return dict(head=record,done=len(final),cell_counts={k:dict(c) for k,c in per_cell.items()},pending=pending,used=dict(used),status=status,attempts=attempts,final=final,
                next_sequence=pos,cooldown=cooldown,peak_reserved_and_used=peak,peak_workers=high,
                checkpoint=checkpoint,session_day=session_day,transitions=trace,final_days=final_days)

def verify(directory,anchor=None,quiet=False,terminal=None):
    root=Path(directory).resolve()
    manifest,first=files(root,anchor)
    cells=inspect_prompts(root,manifest)
    rows=schedule(root,manifest)
    state=journal(root,first,cells,rows,terminal)
    if state['status']=='COMPLETE':
        heads=manifest['design']['shrt_book']['targets']
        index={digest(bytes.fromhex(v)):k for k,v in heads.items()}
        counts={cid:{'T1':0,'HE':0,'KAF':0,'remaining':0} for cid,cell in cells.items() if cell['source']=='shrt.B'}
        for row in rows:
            if row['cell_id'] in counts:
                obs=state['final'][row['slot_id']]
                group=index.get(obs['visible_sha256'],'remaining') if obs['label'] in ('R','NV') else 'remaining'
                counts[row['cell_id']][group]+=1
        require(len(counts)==10 and all(sum(x.values())==30 for x in counts.values()),'book verification totals')
        state['book_counts']=counts
    if not quiet:
        if 'book_counts' in state:print('SHRT book counts',json.dumps(state['book_counts'],sort_keys=True))
        print(state['status'],'| cells',len(cells),'| scheduled',len(rows),'| actual attempts',state['attempts'],'| definitive',state['done'])
        counts=state['cell_counts']
        affected={k:v for k,v in counts.items() if v['PI']}
        print('Policy rejections',sum(c['PI'] for c in affected.values()),'affected cells',len(affected))
        if affected:print('Policy cell counts',json.dumps(affected,sort_keys=True))
        if state['used']:print('UTC usage',json.dumps(state['used'],sort_keys=True),'transitions',len(state['transitions']))
        print('Freeze SHA-256',digest(first))
        print('Chain head',state['head']['hash'])
        print('Classifier disagreements 0' if state['attempts'] else 'Hosted observations 0 | classifier comparison requires responses')
    return state
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--freeze-sha256')
    p.add_argument('--head')
    p.add_argument('--cell-counts',action='store_true',help='Print JSON counts for every cell, including zero counts.')
    p.add_argument('--require-complete',action='store_true')
    args=p.parse_args()
    try:
        state=verify(Path(__file__).parent,args.freeze_sha256,terminal=args.head,quiet=args.cell_counts)
        if args.cell_counts:print(json.dumps(state['cell_counts'],sort_keys=True,indent=2))
        if args.require_complete:require(state['status']=='COMPLETE','completed hosted collection required')
        if state['status']=='INCONCLUSIVE':raise ValueError('operational stop')
    except Exception as error:
        print('REJECTED',str(error),file=sys.stderr)
        sys.exit(1)
