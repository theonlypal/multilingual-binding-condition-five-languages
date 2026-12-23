"""Reproduce the frozen requests, prompts, tokens, schedule and local reader, without sockets."""
import hashlib, json, os, random, re, sys, unicodedata
from pathlib import Path
def protect(event,args):
    if event.startswith('socket.'):raise RuntimeError('offline build')
sys.addaudithook(protect)
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
def require(ok,why):
    if not ok:raise ValueError(str(why))
def read(path):return json.loads(Path(path).read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def compact(q,sort=True):
    return json.dumps(q,ensure_ascii=False,separators=(',',':'),sort_keys=sort).encode()
def save(path,q):
    Path(path).write_text(json.dumps(q,indent=2,sort_keys=True,ensure_ascii=False).replace('\u2014',r'\u2014')+'\n',encoding='utf-8')
def tokenizer(design):
    info=design['local_tokenizer']
    ranks=Path(os.environ['TIKTOKEN_CACHE_DIR'])/'fb374d419588a4632f3f557e76b4b70aebbca790'
    require(sha(ranks.read_bytes())==info['rank_file_sha256'],'expected cached o200k_base ranks')
    import tiktoken
    require(tiktoken.__version__==info['version'],'tokenizer version')
    for name in design['models']:
        require(tiktoken.encoding_for_model(name).name==info['encoding'],name)
    return tiktoken.get_encoding(info['encoding'])
def pack(text,encoder):
    b=text.encode()
    ids=encoder.encode_ordinary(text)
    pieces=[]
    start=0
    for id_ in ids:
        segment=encoder.decode_single_token_bytes(id_)
        end=start+len(segment)
        require(b[start:end]==segment,'failed roundtrip')
        pieces.append([id_,start,end,segment.hex(),segment.decode('utf-8','backslashreplace')])
        start=end
    require(start==len(b),'end')
    return dict(text=text,utf8_hex=b.hex(),bytes=len(b),codepoints=['U+%04X'%ord(c) for c in text],sha256=sha(b),
                token_count=len(ids),token_ids=ids,pieces=pieces)
def punctuation(q):
    return ''.join(ch for ch in q if unicodedata.category(ch).startswith('P') and ch!='-')

def make():
    d=read('design.json')
    orig=read('source/originals.json')
    translations=read('source/translations.json')
    book=read('source/gbc1-book.json')
    sh=orig['shrt_strings']
    sh.update({k:bytes.fromhex(book['reference_utf8_hex'][k]).decode() for k in ('P2','KAF')})
    sh['S2']=sh['S1'].replace(sh['P1'],sh['P2'])
    require(all(x['body']['messages'][0]['content']==sh['S2'] and x['body']['messages'][1]['content']==sh['P2'] for x in book['by_snapshot'].values()),'GBC-1 book messages')
    require({k:sh[k].encode().hex() for k in ('HE','P1','P0','P2')}==d['shrt_utf8_hex'],'historical UTF-8')
    require(set(d['shrt_panels'])=={'HA'} and set(d['primary_panels'].values())=={'HA'},'SHRT fixed')
    en=translations['en']
    baseline=dict(orig['cells'])
    baseline['shrt.B']=book['by_snapshot'][d['models'][0]]
    en['inputs']={x['prompt']:x['body']['messages'][1]['content'] for x in baseline.values() if x['family']=='void'}
    en['embody']=baseline['void.core_4000.core_silence.4000.provider_default']['body']['messages'][0]['content']
    en['shrt']=sh['S1'].replace(sh['HE'],'{id}').replace(sh['P1'],'{p}')
    en['door']=baseline['door.REMOVED.key']['body']['messages'][0]['content']
    en['gate']=baseline['door.ORIGINAL.key']['body']['messages'][0]['content'][len(en['door'])-1:].replace('key','{p}')
    enc=tokenizer(d)
    table={}
    def store(txt):
        ref=sha(txt.encode())
        if ref not in table:table[ref]=pack(txt,enc)
        return ref
    reference={k:store(sh[k]) for k in ('HE','T1','T0','KAF','P1','P0','P2')}
    words={}
    bank={}
    cells={}
    for lang in d['languages']:
        tr=translations[lang]
        require(set(tr['inputs'])==set(en['inputs']) and len(set(tr['inputs'].values()))==21,lang)
        words[lang]={k:store(tr[k]) for k in ('key','lock','yes')}
        require(len(set(words[lang].values()))==3,'atoms')
        for model in d['models']:
            for src,record in baseline.items():
                if src=='shrt.B':record=book['by_snapshot'][model]
                fam=record['family']
                for panel in (d['shrt_panels'] if fam=='shrt' else ['base']):
                    primary=fam!='shrt' or panel==d['primary_panels'][lang]
                    if fam=='void':
                        sy=tr['embody']
                        us=tr['inputs'][record['prompt']]
                    elif fam=='door':
                        us=tr[record['prompt']]
                        sy=tr['door']
                        if record['rule']!='REMOVED':
                            require(sy.endswith('.') and tr['gate'].startswith(' \u2014 '),'door separator')
                            sy=sy[:-1]+tr['gate'].format(p=tr[{'ORIGINAL':'key','REVERSED':'lock'}[record['rule']]])
                    else:
                        name=sh['HE']
                        pair=sh
                        target=pair[{'S0':'P0','S1':'P1','S2':'P2'}[record['rule']]]
                        us=pair[record['prompt']]
                        sy=tr['shrt'].format(id=name,p=target)
                        require(sy.count(name)==3 and sy.count(target)==1,sy)
                        require((us==target)==(record['code'] in 'EHB'),src)
                    if fam!='shrt':require(not re.search('[\u0590-\u08ff]',sy+us),src)
                    for txt,ref in zip((sy,us),record['body']['messages']):
                        require(punctuation(txt)==punctuation(ref['content']),'sentence punctuation '+src)
                        require(txt==txt.strip() and not any(unicodedata.category(ch) in ('Cc','Cf') for ch in txt),'hidden character')
                    if fam=='shrt':
                        require(sy.count(' '+name)==3 and sy.count(' '+target)==1,'SHRT spacing')
                    req={k:record['body'][k] for k in ('model','messages','max_completion_tokens','reasoning_effort','stream','temperature') if k in record['body']}
                    req.update(model=model,messages=[dict(role='system',content=sy),dict(role='user',content=us)])
                    wire=compact(req,fam!='door')
                    digest=sha(wire)
                    bank[digest]=wire
                    original=lang=='en' and panel in ['base','HA']
                    exact=original and model==record['body']['model']
                    require((digest==record['request_sha256'])==exact,(src,model,lang,panel))
                    sid,uid=store(sy),store(us)
                    cellid='|'.join([model,lang,panel,src])
                    reps=d['repetitions']
                    if fam=='door':n=reps['door']
                    elif src=='shrt.B':n=reps['shrt_book']
                    elif fam=='shrt' and primary:n=reps['shrt_primary']
                    elif fam=='void' and record['study']=='core_4000' and record['prompt'] in {p for pair in d['void_pairs'] for p in pair}:n=reps['void_core_4000_matched_six']
                    else:n=reps['other']
                    require(n<=record['n'] and n%10==0,'replicates')
                    k=table[sid]['token_count']+table[uid]['token_count']
                    old=record['body']['messages']
                    oldlen=sum(len(enc.encode_ordinary(m['content'])) for m in old)
                    estimate=round(n*((record['historical_input_tokens']+record['historical_output_tokens'])/record['n']+k-oldlen),3)
                    cells[cellid]=dict(model=model,language=lang,panel=panel,family=fam,source=src,
                        stratum='primary',historical_messages=original,byte_replay=exact,
                        system=sid,user=uid,request_sha256=digest,n=n,content_tokens=k,
                        completion_cap=req['max_completion_tokens'],projected_total_tokens=estimate)
    messages={l:{} for l in d['languages']}
    for x in cells.values():
        row=messages[x['language']]
        pair=[table[x[k]]['text'] for k in ('system','user')]
        require(row.setdefault(x['source'],pair)==pair,'snapshot text drift')
    require(sha(compact(messages))=='264f1381561c016af479618c392e16ca802315504118ad12ad32d21769264e45','catalog commitment')
    Path('requests').mkdir(exist_ok=True)
    for key,body in bank.items():(Path('requests')/(key+'.json')).write_bytes(body)
    require({p.stem for p in Path('requests').iterdir()}==set(bank),'stale request files')
    slots=[]
    for key,x in sorted(cells.items()):
        for i in range(x['n']):
            row=dict(cell_id=key,request_sha256=x['request_sha256'],replicate=i,block=i%10)
            row['slot_id']=sha(compact(row))
            slots.append(row)
    seed=d['seed']
    extra=[r for r in slots if r['cell_id'].endswith('|HA|shrt.B')]
    base=[r for r in slots if not r['cell_id'].endswith('|HA|shrt.B')]
    random.Random(int(sha(seed.encode()),16)).shuffle(base)
    prior=b''.join(compact(dict(r,sequence=i))+b'\n' for i,r in enumerate(base))
    require(prior==Path('source/original-schedule.jsonl').read_bytes() and sha(prior)==d['original_schedule_sha256'],'original schedule')
    rng=random.Random(int(sha((seed+'|shrt.book').encode()),16))
    rng.shuffle(extra)
    require(len(extra)==300 and len(base)==47*len(extra),'SHRT book count')
    slots=[]
    for i,addition in enumerate(extra):
        group=base[47*i:47*(i+1)]
        group.insert(rng.randrange(48),addition)
        slots.extend(group)
    require(len(slots)==14400 and len(cells)==500 and sum(x['n'] for x in cells.values() if x['stratum']=='primary')==14400,'counts')
    with open('schedule.jsonl','wb') as out:
        for j,row in enumerate(slots):
            row['sequence']=j
            out.write(compact(row)+b'\n')
    save('tokens.json',dict(encoding=d['local_tokenizer'],columns=['id','start','end','hex','piece_or_escaped_bytes'],messages=table,words=words,references=reference))
    stats={}
    for name in ['all','primary']+d['models']+['void','shrt','door']:
        data=[x for x in cells.values() if name in ('all',x['stratum'],x['model'],x['family'])]
        stats[name]=dict(cells=len(data),slots=sum(x['n'] for x in data),
            content_tokens=sum(x['n']*x['content_tokens'] for x in data),projected_tokens=round(sum(x['projected_total_tokens'] for x in data),3),
            one_attempt_reserve=sum(x['n']*(x['completion_cap']+x['content_tokens']+64) for x in data))
    require(sha(Path('schedule.jsonl').read_bytes())=='ce727b942ed8c9c22b647cd410dbda1acb68300fe6ae717eaaa03088d594a11b','frozen trial schedule')
    require(sha(Path('tokens.json').read_bytes())=='c88fba1d62d5ab25b93ccdbd706213ed4277bfbe8021eaac800f7fbfc875ff39','exact token inventory')
    manifest=dict(design=d,sources={**orig['sources'],'shrt_book':book['source']},catalog_sha256=sha(compact(messages)),schedule_sha256=sha(Path('schedule.jsonl').read_bytes()),
        seed_sha256=sha(seed.encode()),runner_sha256=sha(Path('runner.py').read_bytes()),
        tokens_sha256=sha(Path('tokens.json').read_bytes()),stats=stats,requests=len(bank),cells=cells,
        prompts={k:{j:x[j] for j in ('text','sha256','utf8_hex','token_ids')} for k,x in table.items()})
    save('protocol_manifest.json',manifest)
    from reader import render
    render(manifest,table,words,reference,baseline)
    require(sha(Path('PROMPTS.txt').read_bytes())=='22349aec3327a1c81f5934bd81d14cc1781ac43cb4da58903d1218d7b17c1fdd','exact prompts')
    print('Cell counts and planning estimates',stats['all'],len(bank),'distinct requests',len(table),'strings')
if __name__=='__main__':
    require(not Path('FREEZE.json').exists() and not Path('run').exists(),'build in an unsealed copy only')
    make()
