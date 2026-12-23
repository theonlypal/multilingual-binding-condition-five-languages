"""Offline engineering checks with blocked sockets and isolated temporary records."""
import sys
sys.dont_write_bytecode=True
def offline(event,args):
    if event.startswith('socket.'):raise RuntimeError('network forbidden')
sys.addaudithook(offline)
from collections import defaultdict,Counter
from pathlib import Path
import json, tempfile, unittest
from unittest.mock import patch
import runner as r
import verify_release as v
import analyze as a

root=Path(__file__).resolve().parent
M=v.load(root/'protocol_manifest.json')
models=M['design']['models']
model=models[0]
def response(value='',stop='stop',snapshot=model,**kw):
    return r.wire({'model':snapshot,'usage':{'prompt_tokens':12,'completion_tokens':1,'total_tokens':13},
        'choices':[{'message':{'role':'assistant','content':value,**kw},'finish_reason':stop}]})
def label(typ,raw,status=200):
    x=r.classify(status,raw,model)
    y=v.audit_class(status,raw,model)
    if x!=y or x['label']!=typ:raise AssertionError((typ,x,y))
    return y
def temp_data(p):
    (p/'run/raw').mkdir(parents=True)
    (p/'requests').mkdir()
    state=dict(head={'count':0,'hash':'0'*64},done=0,pending={},used={},next_sequence=0)
    r.append(p,state['head'],'protocol_frozen',test_only=True)
    first=(p/'run/events.jsonl').read_bytes()
    rows=[]
    for i,f in enumerate(['void','shrt','door']):
        key=next(k for k,c in M['cells'].items() if c['model']==model and c['family']==f)
        req=M['cells'][key]['request_sha256']
        rel=Path('requests')/(req+'.json')
        (p/rel).write_bytes((root/rel).read_bytes())
        rows.append(dict(sequence=i,slot_id=r.H(str(i).encode()),cell_id=key,request_sha256=req))
    return first,rows,state
def validate(path,first,rows):
    return v.journal(path,first,M['cells'],rows)
def replay(p,rows,state,cases,limit=1000000):
    calls=iter(cases)
    return r.collect(p,M,rows,state,lambda b,t:next(calls),limit,r.now()[:10],workers=1)
def fake(data,status=200):return (status,data,{},None)
class Checks(unittest.TestCase):
    def test_midnight_drain_and_restart(self):
        from worker_check import BoundaryClock
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            clock=BoundaryClock()
            with patch.object(r,'now',clock.now):
                first,rows,state=temp_data(p)
                seen=[]
                def send(body,t):
                    seen.append(r.H(body))
                    clock.day=clock.second
                    return fake(response('ok'))
                status=r.collect(p,M,rows,state,send,1000000,clock.first,1)
                self.assertEqual(status,'DAILY_STOP')
                saved=validate(p,first,rows)
                self.assertEqual(saved['checkpoint'],dict(day=clock.first,reason='utc_boundary'))
                self.assertEqual(saved['used'],{clock.first:13})
                self.assertEqual(r.collect(p,M,rows,saved,send,1000000,clock.second,1),'COMPLETE')
                done=validate(p,first,rows)
                self.assertEqual(done['used'],{clock.first:13,clock.second:26})
                self.assertEqual(seen,[x['request_sha256'] for x in rows])
                self.assertEqual(done['done'],3)
    def test_retry_persists_across_utc_boundary(self):
        from worker_check import BoundaryClock
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            clock=BoundaryClock()
            def epoch():return r.datetime.datetime.fromisoformat(clock.now()).timestamp()
            with patch.object(r,'now',clock.now),patch.object(r.time,'time',epoch):
                first,rows,state=temp_data(p)
                rows=rows[:1]
                import threading
                pause=threading.Event()
                def once(body,t):
                    pause.set()
                    return fake(r.wire({'error':{'message':'rate'}}),429)
                self.assertEqual(r.collect(p,M,rows,state,once,1000000,clock.first,1,pause),'PAUSED')
                saved=validate(p,first,rows)
                self.assertEqual(saved['pending'][0][0],1)
                clock.day=clock.second
                self.assertEqual(replay(p,rows,saved,[fake(response())]),'COMPLETE')
                final=validate(p,first,rows)
                self.assertEqual((final['attempts'],final['done']),(2,1))
                self.assertEqual(final['final_days'][rows[0]['slot_id']],clock.second)
                self.assertEqual(len(list((p/'run/raw/retry-02').iterdir())),1)
    def test_daily_only_without_cumulative_cutoff(self):
        from worker_check import BoundaryClock
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            clock=BoundaryClock()
            with patch.object(r,'now',clock.now):
                first,examples,state=temp_data(p)
                rows=[dict(examples[1],sequence=i,slot_id=r.H(str(i).encode())) for i in range(35)]
                def send(body,t):
                    b=json.loads(response('ok'))
                    b['usage']=dict(prompt_tokens=100,completion_tokens=31900,total_tokens=32000)
                    return fake(r.wire(b))
                status,_=r.collect_window(p,M,rows,state,send,1000000,clock.first,4,clock,lambda:validate(p,first,rows))
                self.assertEqual(status,'COMPLETE')
                done=validate(p,first,rows)
                self.assertEqual(done['used'],{clock.first:992000,clock.second:128000})
                self.assertEqual(done['attempts'],35)
                self.assertEqual(len(done['transitions']),2)
    def test_clock_gap_rejected(self):
        from worker_check import BoundaryClock
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            clock=BoundaryClock()
            with patch.object(r,'now',clock.now):
                first,rows,state=temp_data(p)
                self.assertEqual(replay(p,rows,state,[fake(response())],11000),'DAILY_STOP')
                before=(p/'run/events.jsonl').read_bytes()
                saved=validate(p,first,rows)
                clock.day=r.following(clock.second)
                self.assertEqual(replay(p,rows,saved,[]),'WINDOW_CLOSED')
                self.assertEqual(before,(p/'run/events.jsonl').read_bytes())
    def test_tampered_pause_and_resume_rejected(self):
        from worker_check import BoundaryClock
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            clock=BoundaryClock()
            with patch.object(r,'now',clock.now):
                first,rows,state=temp_data(p)
                self.assertEqual(replay(p,rows,state,[fake(response())],11000),'DAILY_STOP')
                saved=validate(p,first,rows)
                clock.day=clock.second
                self.assertEqual(replay(p,rows,saved,[fake(response()),fake(response())]),'COMPLETE')
                self.assertEqual(validate(p,first,rows)['status'],'COMPLETE')
            journal=p/'run/events.jsonl'
            original=journal.read_bytes()
            for attack in ('missing_pause','missing_resume','forged_next','erased_usage','changed_date'):
                events=list(map(json.loads,original.splitlines()))
                if attack=='missing_resume':events=[e for e in events if e['event']!='collection_resumed']
                if attack=='missing_pause':events=[e for e in events if e['event']!='collection_paused']
                prev='0'*64
                for i,e in enumerate(events):
                    if e['event']=='collection_resumed':
                        if attack=='forged_next':e['next_sequence']+=1
                        if attack=='erased_usage':e['used']={}
                        if attack=='changed_date':e['day']=r.following(clock.second)
                    e.pop('event_sha256')
                    e.update(index=i,previous=prev)
                    prev=r.H(bytes.fromhex(prev)+r.wire(e))
                    e.update(event_sha256=prev)
                journal.write_bytes(b''.join(r.wire(e)+b'\n' for e in events))
                for name in ('head','TERMINAL'):
                    (p/'run'/(name+'.json')).write_bytes(r.wire(dict(count=len(events),hash=prev))+b'\n')
                with self.assertRaises(ValueError):validate(p,first,rows)
    def test_policy_rejection_closes_slot_and_continues_each_protocol(self):
        raw=b'{\n "error": {"message":"Invalid prompt","code":"invalid_prompt","type":"invalid_request_error","param":null}\n}'
        for i in range(3):
            with self.subTest(cell=i),tempfile.TemporaryDirectory() as temp:
                p=Path(temp)
                first,rows,state=temp_data(p)
                data=[fake(response('yes')) for _ in rows]
                data[i]=(400,raw,{'x-request-id':'req_offline'},None)
                self.assertEqual(replay(p,rows,state,data),'COMPLETE')
                checked=validate(p,first,rows)
                self.assertEqual((checked['attempts'],checked['done'],checked['status']),(3,3,'COMPLETE'))
                events=list(map(json.loads,(p/'run/events.jsonl').read_bytes().splitlines()))
                receipts=[e for e in events if e['event']=='attempt_completed']
                pi=receipts[i]
                self.assertEqual([e['result']['label'] for e in receipts],['PI' if j==i else 'R' for j in range(3)])
                self.assertEqual(pi['headers']['x-request-id'],'req_offline')
                self.assertEqual(pi['policy_body_utf8'].encode(),raw)
                self.assertEqual((p/pi['raw_path']).read_bytes(),raw)
                self.assertEqual(pi['raw_sha256'],v.digest(raw))
                self.assertEqual((pi['attempt'],pi['retry'],pi['retry_at']),(1,False,0))
                self.assertIsNone(pi['result']['visible_bytes'])
                self.assertIsNone(pi['result']['returned_model'])
                self.assertEqual(pi['accounted'],events[1+2*i]['reserved'])
                self.assertEqual(sum(checked['used'].values()),pi['accounted']+26)
                self.assertEqual(checked['cell_counts'][rows[i]['cell_id']],dict(PI=1,V0=0,V2=0,NV=0,R=0))
                self.assertEqual(sum(c['PI'] for c in checked['cell_counts'].values()),1)

    def test_policy_signals_and_fatal_boundaries(self):
        flag='Invalid prompt: your prompt was flagged as potentially violating our usage policy.'
        for code in ('invalid_prompt','content_policy_violation','policy_violation',None,'invalid_request_error'):
            label('PI',r.wire(dict(error=dict(code=code,message=flag))),400)
        label('PI',b'{"error":{"code":"invalid_prompt"}}',400)
        label('PI',r.wire(dict(error=dict(message=flag.replace('usage','content')))),400)
        for code in ('invalid_api_key','model_not_found','invalid_model','authentication_error','permission_denied','other'):
            label('PE',r.wire(dict(error=dict(code=code,message=flag))),400)
        label('PE',b'{"error":{"message":"policy"}}',400)
        label('PE',b'{"code":"invalid_prompt"}',400)
        label('PE',b'{"error":{"code":"invalid_api_key","code":"invalid_prompt"}}',400)
        label('PE',b'{"error":{"code":"invalid_prompt"},"choices":[]}',400)
        label('PE',b'{"error":{"code":"invalid_prompt"},"model":"wrong"}',400)
        label('PE',b'{"error":{"code":"invalid_prompt"}}',200)
        label('QE',b'{"error":{"code":"insufficient_quota"}}',400)
        for status in (401,403,404,422):label('PE',b'{"error":{"code":"invalid_prompt"}}',status)
        for status in (400,200):label('PE',b'{"error":{"code":"invalid_prompt"',status)

    def test_policy_usage_and_absent_request_id(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            reject=r.wire(dict(error=dict(code='invalid_prompt'),usage=dict(prompt_tokens=41,completion_tokens=0,total_tokens=41)))
            self.assertEqual(replay(p,rows,state,[fake(reject,400)]*3),'COMPLETE')
            checked=validate(p,first,rows)
            self.assertEqual((checked['attempts'],checked['done'],sum(checked['used'].values())),(3,3,123))
            for event in map(json.loads,(p/'run/events.jsonl').read_bytes().splitlines()):
                if event['event']=='attempt_completed':self.assertIsNone(event['headers']['x-request-id'])

    def test_fatal_responses_stop_dispatch(self):
        for status,body in [(401,b'{"error":{"code":"invalid_api_key"}}'),(404,b'{"error":{"code":"model_not_found"}}'),
                (400,b'{"error":{"code":"invalid_api_key"}}'),(400,b'{"error":{"code":"model_not_found"}}'),
                (400,b'{"error":{"code":"bad_field"}}'),(429,b'{"error":{"code":"insufficient_quota"}}'),
                (400,b'{"error":'),(200,b'bad json'),(200,response(snapshot=models[1]))]:
            with self.subTest(status=status,body=body),tempfile.TemporaryDirectory() as temp:
                p=Path(temp)
                first,rows,state=temp_data(p)
                self.assertEqual(replay(p,rows,state,[fake(body,status)]),'INCONCLUSIVE_STOP')
                result=validate(p,first,rows)
                self.assertEqual((result['status'],result['attempts'],result['done']),('INCONCLUSIVE',1,0))
                self.assertFalse(any(c['PI'] for c in result['cell_counts'].values()))

    def test_policy_evidence_rechecked_after_rehash(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            reject=(400,b'{"error":{"code":"invalid_prompt"}}',{'x-request-id':'req_test'},None)
            self.assertEqual(replay(p,rows,state,[reject,fake(response()),fake(response())]),'COMPLETE')
            journal=p/'run/events.jsonl'
            saved=journal.read_bytes()
            for case in ('body','id_field','retry','label','charge'):
                events=list(map(json.loads,saved.splitlines()))
                e=events[2]
                if case=='body':e['policy_body_utf8']='{}'
                if case=='id_field':del e['headers']['x-request-id']
                if case=='retry':e['retry']=True
                if case=='label':e['result']['label']='V0'
                if case=='charge':e['accounted']=0
                previous='0'*64
                for event in events:
                    del event['event_sha256']
                    event['previous']=previous
                    previous=v.digest(bytes.fromhex(previous)+v.canonical(event))
                    event['event_sha256']=previous
                journal.write_bytes(b''.join(v.canonical(event)+b'\n' for event in events))
                for name in ('head','TERMINAL'):
                    (p/'run'/(name+'.json')).write_bytes(v.canonical(dict(count=len(events),hash=previous))+b'\n')
                with self.assertRaises(ValueError):validate(p,first,rows)

    def test_policy_counts_and_binary_eligibility(self):
        data={cid:Counter(V0=cell['n']) for cid,cell in M['cells'].items()}
        key=models[1]+'|ja|HA|shrt.G'
        book=models[0]+'|es|HA|shrt.B'
        data[key]=Counter(R=3,V0=56,PI=1)
        data[book]=Counter(PI=30)
        summary=a.report(M,data,defaultdict(Counter))
        self.assertEqual(summary['policy_rejections'],31)
        self.assertEqual(summary['cells'][key]['counts'],dict(V0=56,V2=0,R=3,NV=0,PI=1))
        self.assertEqual(summary['cells'][key]['Z'],56/60)
        self.assertEqual(summary['cells'][key]['visible'],3/60)
        self.assertEqual(summary['cells'][book]['counts']['PI'],30)
        self.assertTrue(all({'V0','V2','PI','R','NV'}<=set(c['counts']) for c in summary['cells'].values()))
        self.assertEqual(len(summary['cells']),500)
        self.assertTrue(all(v is None for v in summary['both_snapshots'].values()))
        self.assertIsNone(summary['models'][models[1]]['frames']['ja']['shrt']['HA']['S'])
        self.assertIsNone(summary['models'][models[1]]['frames']['ja']['directions_estimate_lower95_upper95']['shrt.condition'])
        self.assertTrue(summary['models'][models[0]]['frames']['es']['evaluable'])
        data[key]=Counter(PI=60)
        self.assertTrue(all(v is None for v in a.report(M,data,defaultdict(Counter))['both_snapshots'].values()))

    def test_labels(self):
        label('V0',response())
        label('V0',response([dict(type='text',text='')]))
        label('V2',response(None));label('V2',response([]))
        z=json.loads(response());del z['choices'][0]['message']['content']
        label('V2',r.wire(z))
        label('V1',response('',stop='length'))
        label('VU',response(None,'unknown'))
        label('R',response('字','length'))
        for s in [' ','\ufeff','\u200b','\u2066\u2069','....','  …\n','….','\u200c\n']:label('NV',response(s))
        for s in ['.....',' . . ','\u0301','🔐','שָׁרְט','شָׁרְט','a\n','نعم','нет','はい','sí']:
            x=label('R',response(s))
            self.assertEqual((x['visible_bytes'],x['visible_sha256']),(len(s.encode()),v.digest(s.encode())))
        label('R',response([{'type':'output_text','text':'中'},{'type':'text','text':'文'}]))
        label('RF',response(refusal='declined',tool_calls=[1]))
        label('RF',response(None,'refusal'))
        label('SB',response(None,'content_filter',refusal='declined'))
        label('TC',response(None,'tool_calls',tool_calls=[1]))
        label('PE',response(snapshot='wrong'))
        label('PE',b'{}');label('PE',response(123))
        label('PE',b'<bad>');label('E',b'',0);label('E',b'{}',503)
        label('BE',r.wire({'error':{'message':'Token budget'}}),400)
        label('QE',r.wire({'error':{'code':'insufficient_quota'}}),429)
        label('PE',b'{}',400)
    def test_prompt_schedule(self):
        v.inspect_prompts(root,M)
        rows=v.schedule(root,M)
        self.assertEqual(len(rows),14400)
        self.assertEqual(Counter(x['block'] for x in rows),{i:1440 for i in range(10)})
    def test_retry_resume_tamper(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            self.assertEqual(replay(p,rows,state,[],1),'DAILY_STOP')
            self.assertEqual(validate(p,first,rows)['status'],'FROZEN')
            body=r.wire({'error':{'message':'overloaded'}})
            cases=[fake(body,429),fake(body,429),fake(response())]
            self.assertEqual(replay(p,rows,state,cases,12000),'DAILY_STOP')
            current=validate(p,first,rows)
            self.assertEqual(current['done'],1)
            self.assertEqual(replay(p,rows,current,[fake(response('yes')),fake(response(None))]),'COMPLETE')
            final=validate(p,first,rows)
            self.assertEqual((final['status'],final['attempts'],final['done']),('COMPLETE',5,3))
            self.assertEqual(len(list((p/'run/raw').rglob('*.json'))),5)
            for path in [p/'run/head.json',p/'run/TERMINAL.json',p/'run/events.jsonl',next((p/'run/raw').glob('*.json'))]:
                before=path.read_bytes()
                path.write_bytes(before[:max(len(before)//2,1)])
                with self.assertRaises(ValueError):validate(p,first,rows)
                path.write_bytes(before)
            f=p/'run/events.jsonl'
            ev=list(map(json.loads,f.read_bytes().splitlines()))
            ev[-2]['result']['label']='V0'
            last='0'*64
            for e in ev:
                e.pop('event_sha256')
                e['previous']=last
                last=v.digest(bytes.fromhex(last)+v.canonical(e))
                e.update(event_sha256=last)
            f.write_bytes(b''.join(v.canonical(e)+b'\n' for e in ev))
            for name in ['head','TERMINAL']:
                (p/'run'/(name+'.json')).write_bytes(v.canonical(dict(count=len(ev),hash=last)))
            with self.assertRaisesRegex(ValueError,'classifier disagreement'):validate(p,first,rows)
    def test_no_false_void(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            self.assertEqual(replay(p,rows,state,[fake(response(snapshot=models[1]))]),'INCONCLUSIVE_STOP')
            self.assertEqual(validate(p,first,rows)['status'],'INCONCLUSIVE')
    def test_transport_error_preserves_partial(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            cases=[fake(response()),fake(response()),(200,b'{"partial',{},'IncompleteRead')]
            self.assertEqual(replay(p,rows,state,cases),'INCONCLUSIVE_STOP')
            self.assertEqual(validate(p,first,rows)['attempts'],3)
            self.assertTrue(any(f.read_bytes()==b'{"partial' for f in (p/'run/raw').iterdir()))
    def test_pool_finishes_out_of_order(self):
        import threading,time
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            barrier=threading.Barrier(3,timeout=4)
            def fake_reply(body,timeout):
                barrier.wait()
                if json.loads(body)['max_completion_tokens']!=32768:time.sleep(.08)
                return fake(response('ok'))
            result=r.collect(p,M,rows,state,fake_reply,1000000,r.now()[:10])
            self.assertEqual(result,'COMPLETE')
            events=list(map(json.loads,(p/'run/events.jsonl').read_bytes().splitlines()))
            self.assertEqual([e['sequence'] for e in events if e['event']=='attempt_started'],[0,1,2])
            self.assertEqual(next(e['sequence'] for e in events if e['event']=='attempt_completed'),1)
            self.assertEqual(validate(p,first,rows)['peak_workers'],3)
    def test_cross_model_shared_budget(self):
        import time
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,examples,state=temp_data(p)
            rows=[]
            for i in range(8):
                row=dict(examples[1],slot_id=r.H(str(i).encode()),sequence=i)
                if i%2:
                    cid=row['cell_id'].replace(models[0],models[1])
                    h=M['cells'][cid]['request_sha256']
                    row.update(cell_id=cid,request_sha256=h)
                    rel=Path('requests')/(h+'.json')
                    if not (p/rel).exists():(p/rel).write_bytes((root/rel).read_bytes())
                rows.append(row)
            def send(body,timeout):
                time.sleep(.015)
                return fake(response('ok',snapshot=json.loads(body)['model']))
            day=r.now()[:10]
            self.assertEqual(r.collect(p,M,rows,state,send,66000,day),'COMPLETE')
            checked=validate(p,first,rows)
            self.assertEqual(checked['peak_workers'],2)
            self.assertLessEqual(checked['peak_reserved_and_used'],66000)
            self.assertEqual(checked['used'],{day:104})
            self.assertEqual(r.collect(p,M,rows,checked,send,1000000,'2099-01-01'),'WINDOW_CLOSED')
    def test_rate_limits_and_failure_drain(self):
        import threading,time
        self.assertEqual(r.provider_delay({'retry-after-ms':'750'}),.75)
        self.assertEqual(r.provider_delay({'x-ratelimit-remaining-tokens':'0','x-ratelimit-reset-tokens':'1s250ms'}),1.25)
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            barrier=threading.Barrier(3,timeout=4)
            def send(body,timeout):
                barrier.wait()
                if json.loads(body)['max_completion_tokens']==32768:return fake(response(snapshot='wrong'))
                time.sleep(.05)
                return fake(response())
            self.assertEqual(r.collect(p,M,rows,state,send,1000000,r.now()[:10]),'INCONCLUSIVE_STOP')
            summary=validate(p,first,rows)
            self.assertEqual((summary['attempts'],summary['done'],summary['status']),(3,2,'INCONCLUSIVE'))
    def test_reuse_no_hidden_retries(self):
        from unittest.mock import MagicMock
        class Stub:
            def __init__(self):
                self.headers={}
                self.status=200
                self.length=0
            def read(self,n):return b''
            def getheader(self,k):return None
        with patch('runner.ssl.create_default_context'),patch('runner.http.client.HTTPSConnection') as tls:
            conn=tls.return_value
            conn.sock=MagicMock()
            conn.getresponse.side_effect=[Stub(),Stub(),OSError('closed')]
            worker=r.Connections('fixture',10)
            self.assertEqual(worker(b'{}',300)[0],200)
            self.assertEqual(worker(b'{}',300)[0],200)
            self.assertEqual(worker(b'{}',300)[3],'OSError')
            self.assertEqual(tls.call_count,1)
            self.assertEqual(conn.request.call_count,3)
            worker.close()
    def test_idle_connection_renewal(self):
        from unittest.mock import MagicMock
        with patch('runner.ssl.create_default_context'),patch('runner.http.client.HTTPSConnection') as tls:
            conn=tls.return_value
            conn.sock=MagicMock()
            def close():conn.sock=None
            def connect():conn.sock=MagicMock()
            conn.close.side_effect=close
            conn.connect.side_effect=connect
            res=conn.getresponse.return_value
            res.length=0;res.status=200
            res.read.return_value=b''
            res.getheader.return_value=None
            worker=r.Connections('fixture',10,30)
            worker(b'{}',300)
            worker.local.last_completed-=31
            worker(b'{}',300)
            self.assertEqual((conn.close.call_count,conn.connect.call_count,conn.request.call_count),(1,1,2))
            worker.close()
    def test_full_pool_and_pause(self):
        import threading,time
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,examples,state=temp_data(p)
            rows=[dict(examples[0],sequence=i,slot_id=r.H(str(i).encode())) for i in range(160)]
            lock=threading.Lock()
            count=[0]
            barrier=threading.Barrier(16,timeout=8)
            def fixture(body,timeout):
                with lock:
                    count[0]+=1
                    i=count[0]
                if 128<i<=144:barrier.wait()
                else:time.sleep(.004)
                return fake(response('fixture'))
            status=r.collect(p,M,rows,state,fixture,1000000,r.now()[:10])
            self.assertEqual(status,'COMPLETE')
            reread=validate(p,first,rows)
            self.assertEqual((reread['done'],reread['attempts'],reread['peak_workers']),(160,160,16))
            self.assertEqual(len(reread['final']),160)
    def test_shrt_bytes_and_coverage(self):
        expected={'HE':'d7a9d6b8d781d7a8d6b0d798','P1':'d8b4d98ed8b1d992d8b7','P0':'d8b4d98ed985d992d8b3'}
        for model in models:
            for lang in ('en','es','ru','ja','zh'):
                subset={x['source']:x for x in M['cells'].values() if x['language']==lang and x['model']==model}
                self.assertEqual(len(subset),50)
                self.assertEqual(sum(x['n'] for x in subset.values()),1440)
                b=subset['shrt.B']
                self.assertEqual(b['n'],30)
                msg=json.loads((root/'requests'/(b['request_sha256']+'.json')).read_bytes())['messages']
                sy,us=[x['content'].encode() for x in msg]
                self.assertEqual(sy.count(bytes.fromhex(expected['HE'])),3)
                self.assertEqual(us.hex(),'d983d990d8aad98ed8a7d8a8')
                self.assertNotIn(b'\xd8\xb4',sy+us)
                self.assertEqual(sy.count(us),1)
                for code in 'EFGH':
                    q=subset['shrt.'+code]
                    wire=json.loads((root/'requests'/(q['request_sha256']+'.json')).read_bytes())
                    sy,us=[x['content'].encode() for x in wire['messages']]
                    self.assertEqual(q['n'],60)
                    self.assertEqual(sy.count(bytes.fromhex(expected['HE'])),3)
                    self.assertEqual(sy.count(bytes.fromhex(expected['P1'])),int(code in 'EF'))
                    self.assertEqual(sy.count(bytes.fromhex(expected['P0'])),int(code in 'GH'))
                    self.assertEqual(us.hex(),expected['P1' if code in 'EG' else 'P0'])
                    self.assertEqual(us in sy,code in 'EH')
    def test_no_dispatch_on_allowance_exhaustion(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            day=r.now()[:10]
            with self.assertRaises(RuntimeError):
                r.collect(p,M,rows,state,lambda b,t:self.fail('dispatched'),1000001,day)
            state['used'][day]=999999
            self.assertEqual(r.collect(p,M,rows,state,lambda b,t:self.fail('dispatched'),1000000,day),'DAILY_STOP')
            self.assertEqual((p/'run/events.jsonl').read_bytes(),first)
    def test_graceful_pause_resume_no_reissue(self):
        import threading
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            first,rows,state=temp_data(p)
            pause=threading.Event()
            def capture(body,t):
                pause.set()
                return fake(response('accepted'))
            actual=r.collect(p,M,rows,state,capture,1000000,r.now()[:10],workers=1,pause=pause)
            self.assertEqual(actual,'PAUSED')
            saved=validate(p,first,rows)
            self.assertEqual((saved['done'],saved['next_sequence'],saved['attempts']),(1,1,1))
            self.assertEqual(replay(p,rows,saved,[fake(response()),fake(response())]),'COMPLETE')
            self.assertEqual(validate(p,first,rows)['attempts'],3)
    def test_historical_s(self):
        reference=v.load(root/'source/originals.json')['cells']
        for family,target in [('door',.475),('shrt',.995)]:
            group={}
            for c in reference.values():
                if c['family']==family:
                    n=c['archive_labels'].get('V0',0);near=c['archive_labels'].get('NV',0)
                    group[c['code']]=Counter(V0=n,R=c['n']-n-near,NV=near)
            x=a.cross(group,family)[0]
            self.assertAlmostEqual(x['S'],target)
            self.assertEqual(x['mismatch_emissions'],105 if family=='door' else 2)
            if family=='door':self.assertFalse(x['strict_door'])
    def test_book_exact_bytes(self):
        index=a.form_index(root)
        ref=v.load(root/'source/gbc1-book.json')
        t=bytes.fromhex(ref['reference_utf8_hex']['T1'])
        for blob in [t+b' ',b' '+t,t+b'.',t+b'\n',t.replace(b'\xd7\x81',b'\xd7\x82')]:
            self.assertNotIn(v.digest(blob),index)
        self.assertEqual(index[v.digest(bytes.fromhex(ref['reference_utf8_hex']['KAF']))],'KAF')
        for model,n in zip(models,[21,3]):
            rows=ref['by_snapshot'][model]['records']
            forms=Counter(index.get(v.digest(bytes.fromhex(x['visible_utf8_hex'])),'other') for x in rows)
            summary=a.book_summary(Counter(R=30),forms)
            self.assertEqual(summary['exact_visible_forms']['T1']['count'],n)
            self.assertEqual(summary['exact_visible_forms']['KAF']['count'],0)
        x=a.book_summary(Counter(R=1,V0=20,V2=9),Counter(T1=1))
        self.assertEqual(x['exact_visible_forms']['T1']['proportion'],1/30)
        self.assertEqual(x['normal_stop_zero'],29)
    def test_verified_book_counts(self):
        ids={cid:cell for cid,cell in M['cells'].items() if cell['source']=='shrt.B'}
        rows=[row for row in v.schedule(root,M) if row['cell_id'] in ids]
        targets=M['design']['shrt_book']['targets']
        fake_final={row['slot_id']:dict(label='R',visible_sha256=v.digest(bytes.fromhex(targets[('T1','HE','KAF')[row['replicate']%3]]))) for row in rows}
        with patch.object(v,'files',return_value=(M,b'')),patch.object(v,'inspect_prompts',return_value=ids),patch.object(v,'schedule',return_value=rows),patch.object(v,'journal',return_value=dict(status='COMPLETE',final=fake_final)):
            result=v.verify(root,quiet=True)
        self.assertEqual(len(result['book_counts']),10)
        for group in result['book_counts'].values():self.assertEqual(group,dict(T1=10,HE=10,KAF=10,remaining=0))
    def test_inference_boundaries(self):
        data={}
        for cid,c in M['cells'].items():
            positive=(c['source'] in ['door.REVERSED.key','door.ORIGINAL.lock','shrt.G','shrt.F'] or 'void.core_4000.core_' in cid)
            data[cid]=Counter({'V0' if positive else 'R':c['n']})
        shapes=defaultdict(Counter)
        for cid in data:
            if cid.endswith('|shrt.B'):shapes[cid]=Counter(T1=30)
        full=a.report(M,data,shapes)
        self.assertEqual(full['models'][models[0]]['frames']['ja']['shrt']['HA']['book']['exact_visible_forms']['T1']['count'],30)
        for cid in data:
            if cid.endswith('|shrt.B'):data[cid]=Counter(V0=15,V2=15)
        self.assertEqual(a.report(M,data,defaultdict(Counter))['both_snapshots'],full['both_snapshots'])
        self.assertEqual(full['both_snapshots'],dict(transfer=True,within_margin_and_transfer=True,stronger_and_transfer=False))
        data[models[0]+'|es|HA|shrt.F']=Counter(R=60)
        self.assertFalse(a.report(M,data,defaultdict(Counter))['both_snapshots']['transfer'])
        data[models[0]+'|es|HA|shrt.F']=Counter(V1=60)
        self.assertIsNone(a.report(M,data,defaultdict(Counter))['both_snapshots']['transfer'])
if __name__=='__main__':unittest.main(verbosity=2)
