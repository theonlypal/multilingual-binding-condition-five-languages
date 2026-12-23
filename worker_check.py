"""Offline worker and checkpoint audit using only identifier payloads and an isolated test ledger."""
import sys
sys.dont_write_bytecode=True
def deny(event,args):
    if event.startswith('socket.'):raise RuntimeError('offline only')
sys.addaudithook(deny)
from pathlib import Path
from unittest.mock import patch
import tempfile,time,threading,json
from fractions import Fraction
import runner as r
import verify_release as v

class BoundaryClock:
    """Advance to the next UTC date only when the collector explicitly waits for it."""
    first='2031-12-31'
    second='2032-01-01'
    def __init__(self):
        self.day=self.first
        self.waits=0
    def now(self):return self.day+'T12:00:00.000000+00:00'
    def is_set(self):return False
    def wait(self,seconds):
        v.require(self.day==self.first and seconds>0,'unexpected wait')
        self.day=self.second;self.waits+=1
        return False

def check(shock):
    source=Path(__file__).resolve().parent
    m=v.load(source/'protocol_manifest.json')
    cells=m['cells']
    original=v.schedule(source,m)
    with tempfile.TemporaryDirectory() as scratch:
        root=Path(scratch)
        (root/'requests').mkdir()
        (root/'run/raw').mkdir(parents=True)
        queue=[];costs=[];total=Fraction(0);prior=0
        for row in original:
            c=cells[row['cell_id']]
            tag=('offline '+row['request_sha256']).encode('ascii')
            key=r.H(tag)
            f=root/'requests'/(key+'.json')
            if not f.exists():f.write_bytes(tag)
            queue.append(dict(row,request_sha256=key))
            content=c['content_tokens']
            total+=content+(Fraction(str(c['projected_total_tokens']))/c['n']-content)*shock
            costs.append(round(total)-prior)
            prior=round(total)
        clock=BoundaryClock()
        workers=0;gate=threading.Barrier(16,timeout=15);lock=threading.Lock()
        def offline_send(body,timeout):
            nonlocal workers
            v.require(body.startswith(b'offline ') and len(body)==72,'identifiers only')
            with lock:
                workers+=1
                item=workers
            if 160<item<=176:gate.wait()
            elif item<=160:time.sleep(.002)
            return 0,body,{},None
        save=r.save_attempt
        def receipt(folder,head,manifest,row,number,reserve,result):
            v.require(r.H(result[1])==row['request_sha256'] and number==1,'identifier identity')
            c=cells[row['cell_id']]
            tokens=costs[row['sequence']]
            record=r.wire(dict(test_only=True,model=c['model'],
                usage=dict(prompt_tokens=tokens-1,completion_tokens=1,total_tokens=tokens),
                choices=[dict(finish_reason='stop',message=dict(role='assistant',content='offline'))]))
            return save(folder,head,manifest,row,number,reserve,(200,record,{},None,0))
        checkpoint=[]
        with patch.object(r,'now',clock.now),patch.object(r,'save_attempt',receipt):
            r.append(root,dict(count=0,hash='0'*64),'protocol_frozen',test_only=True)
            first=(root/'run/events.jsonl').read_bytes()
            def reload_state():
                state=v.journal(root,first,cells,queue)
                if state['status']=='PARTIAL':
                    v.require(state['done']==14261 and state['next_sequence']==14261 and not state['pending'],'stress boundary')
                    checkpoint.append((state['head']['hash'],(root/'run/events.jsonl').read_bytes()))
                return state
            # The isolated queue uses normal files and the production journal. The unit suite also exercises durable flushes.
            with patch.object(r.os,'fsync',lambda fd:None):
                status,finished=r.collect_window(root,m,queue,reload_state(),offline_send,
                        m['design']['budgets']['daily_planning_allowance'],clock.first,16,clock,reload_state)
            final=v.journal(root,first,cells,queue,terminal=finished['head']['hash'])
        v.require(status==final['status']=='COMPLETE' and final['peak_workers']==16,'queue completion')
        v.require(final['done']==final['attempts']==workers==len(final['final'])==14400 and not final['pending'],'trial coverage')
        v.require(set(final['final'])=={row['slot_id'] for row in original},'unchanged slot identifiers')
        v.require(sum(final['used'].values())==round(total) and final['peak_reserved_and_used']<=1000000,'ledger')
        labels=final['final_days']
        counts=[sum(labels[row['slot_id']]==day for row in original) for day in (clock.first,clock.second)]
        days=[final['used'].get(day,0) for day in (clock.first,clock.second)]
        events=[x['event'] for x in final['transitions']]
        if shock==1:
            v.require(counts==[14400,0] and days==[917687,0] and clock.waits==0 and not events,'one-day completion')
        else:
            v.require(clock.waits==1 and events==['collection_paused','collection_resumed'],'transition pair')
            v.require(counts==[14261,139] and days==[967155,9301],'split accounting')
            v.require([labels[row['slot_id']] for row in original]==[clock.first]*14261+[clock.second]*139,'resumption order')
            v.require(len(checkpoint)==1 and (root/'run/events.jsonl').read_bytes().startswith(checkpoint[0][1]),'retained journal prefix')
            v.require(final['transitions'][0]['hash']==checkpoint[0][0],'verified handoff')
        return dict(queue_status=status,identifier_tasks=workers,book_items=sum(row['cell_id'].endswith('|shrt.B') for row in original),
                    first_day_items=counts[0],second_day_items=counts[1],daily_modeled_tokens=days,
                    final_slots=final['done'],peak_concurrency=final['peak_workers'],unresolved=0,duplicate_items=0,
                    reset_waits=clock.waits,transitions=events,verified_terminal_chain=True,
                    modeled_tokens=sum(days),peak_daily_accounted_plus_reserved=final['peak_reserved_and_used'])
if __name__=='__main__':
    from contextlib import redirect_stdout
    with redirect_stdout(sys.stderr):
        results=dict(mode='Offline identifier queues with modeled charges, temporary test records and simulated UTC clocks',
                    hosted_attempts=0,projected=check(1),stress=check(Fraction(6,5)))
    print(json.dumps(results,indent=2))
