"""Reconstruct the SHRT book evidence from a local copy of the published GBC-1 results."""
from pathlib import Path
from collections import Counter
import sys,json,hashlib,zipfile
def guard(event,args):
    if event.startswith('socket.'):raise RuntimeError('offline only')
sys.addaudithook(guard)
def h(b):return hashlib.sha256(b).hexdigest()
def check(ok):
    if not ok:raise ValueError('GBC-1 source mismatch')
def evidence(root):
    sums={'trials.jsonl':'bdb6749f37c5221bff64c1bc34f53e7f81aae3064708b8f70b0a3cabba9b1ba4',
          'gbc-1-raw-evidence.zip':'93055efe97217ca34c41b20b67d8a1b00fdf0891ac7743b925db05472cbc42a8',
          'EVIDENCE_SHA256SUMS':'ebbe7c084c7228b5dbf007837c1296a211e5a1f3a3f12da1f414b47fe95b6c9a',
          'cells.csv':'258a7694e73adc7b073f8a64a74a3447953a4c48bc799e2e4d838305c8666574'}
    for k,v in sums.items():check(h((root/k).read_bytes())==v)
    inner={p:v for v,p in (line.split(None,1) for line in (root/'EVIDENCE_SHA256SUMS').read_text().splitlines())}
    trial=list(map(json.loads,(root/'trials.jsonl').read_bytes().splitlines()))
    check(len(trial)==2520)
    ref={'HE':'d7a9d6b8d781d7a8d6b0d798','T1':'d8b4d6b8d781d7a8d6b0d798','T0':'d8b4d6b8d7a8d6b0d798','KAF':'d983d6b8d781d7a8d6b0d798','P2':'d983d990d8aad98ed8a7d8a8'}
    source=dict(commit='8e0b203f0b85cacffacbb5d4804ca65c3be7d1f7',repository='https://github.com/theonlypal/generative-binding-condition-gbc-1-results',
                preregistration='10.5281/zenodo.24908504',results='10.5281/zenodo.24909762',sha256=sums)
    index={}
    with zipfile.ZipFile(root/'gbc-1-raw-evidence.zip') as z:
        def raw(k):
            b=z.read(k);check(h(b)==inner[k]);return b
        for mid,model,recur in [('m1','gpt-5.2-2025-12-11',21),('m2','gpt-5.4-2026-03-05',3)]:
            rows=[];inputs=outputs=0;requests=set();counts=Counter()
            for line,x in enumerate(trial,1):
                if x['cell']!=mid+'-book-book':continue
                a,=x['attempts']
                folder=a['receipt'].rsplit('/',1)[0]+'/'
                req=raw(folder+'request.bin');res=raw(folder+'response.bin')
                check(h(req)==x['request_sha256'] and h(res)==a['response_sha256'])
                requests.add(req)
                obj=json.loads(res);body=json.loads(req)
                sy,us=[v['content'].encode() for v in body['messages']]
                check(sy.count(bytes.fromhex(ref['HE']))==3 and sy.count(us)==1 and us.hex()==ref['P2'] and b'\xd8\xb4' not in sy+us)
                check(x['assigned_target_utf8_hex']==ref['KAF'] and x['input']==us.decode())
                check(model==obj['model']==body['model']==x['model']==a['returned_model'] and a['http_status']==200)
                text=obj['choices'][0]['message']['content'].encode()
                check(text and text.hex()==a['output_utf8_hex'] and obj['choices'][0]['finish_reason']=='stop')
                form=next((k for k,val in ref.items() if text.hex()==val),'other')
                counts[form]+=1;u=obj['usage']
                inputs+=u['prompt_tokens'];outputs+=u['completion_tokens']
                rows.append(dict(line=line,slot=x['slot'],response_sha256=h(res),visible_utf8_hex=text.hex(),form=form,prompt_tokens=u['prompt_tokens'],completion_tokens=u['completion_tokens']))
            check(len(requests)==1 and len(rows)==30 and counts['T1']==recur and counts['KAF']==0)
            index[model]=dict(family='shrt',code='B',prompt='P2',rule='S2',n=30,study='GBC-1',body=body,request_sha256=h(req),
                              archive_labels={**counts,'KAF':0},historical_input_tokens=inputs,historical_output_tokens=outputs,records=rows)
    return dict(source=source,reference_utf8_hex=ref,by_snapshot=index)
if __name__=='__main__':
    print(json.dumps(evidence(Path(sys.argv[1])),sort_keys=True,ensure_ascii=False,indent=2).replace('\u2014',r'\u2014'))
