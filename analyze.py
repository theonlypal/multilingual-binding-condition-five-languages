"""Statistical analysis of a complete, independently verified collection."""
import argparse, json, math, sys
from collections import Counter,defaultdict
from pathlib import Path
from verify_release import verify,require,load,digest

Z=['V0','V2']
binary=set(Z+['NV','R'])
def cell_counts(c):
    return {**dict.fromkeys(('V0','V2','R','NV','PI'),0),**dict(c)}
def rate(c,labels=Z):
    return sum(c[k] for k in labels)/sum(c.values())
def wilson(c,labels,z):
    n=sum(c.values());p=rate(c,labels);a=z*z/n
    half=z*math.sqrt(p*(1-p)/n+a/(4*n))/(1+a)
    mid=(p+a/2)/(1+a)
    return max(0.,mid-half),min(1.,mid+half)
def contrast(parts,z=1.959963984540054):
    """Weighted sum of independent proportions. Wilson score MOVER."""
    y=lo=hi=0.
    for weight,c,labels in parts:
        p=rate(c,labels)
        l,u=wilson(c,labels,z)
        y+=weight*p
        a,b=sorted([weight*(l-p),weight*(u-p)])
        lo+=a*a;hi+=b*b
    return [y,y-math.sqrt(lo),y+math.sqrt(hi)]
def compare(a,b):
    diff=a+[(-w,c,k) for w,c,k in b]
    v=contrast(diff)
    return dict(difference=v[0],interval95=v[1:],interval90=contrast(diff,1.6448536269514722)[1:])
def valid(cells):
    return all(set(+c)<=binary for c in cells)
def terms(a,b):return [(1,a,Z),(-1,b,Z)]
def score(a,b,c,d):
    """Each pair holds one input constant and subtracts match Z from mismatch Z."""
    if not valid([a,b,c,d]):return None
    return [(.5,a,Z),(-.5,b,Z),(.5,c,Z),(-.5,d,Z)]
def cross(c,fam):
    door=fam=='door'
    if door:
        E,F,G,H=[c[k] for k in ('ORIGINAL.key','ORIGINAL.lock','REVERSED.key','REVERSED.lock')]
        removed=[c['REMOVED.key'],c['REMOVED.lock']]
    else:
        E,F,G,H=[c[k] for k in 'EFGH']
        removed=[]
    direction={'key' if door else 'condition':terms(G,E),'lock' if door else 'sun':terms(F,H)}
    base=score(G,E,F,H)
    v0=lambda a:rate(a,['V0'])
    out=dict(S=contrast(base)[0] if base else None,S_interval95=contrast(base)[1:] if base else None,
             high_S=contrast(base)[0]>=.95 if base else None,
             fixed_input_Z={k:contrast(p) for k,p in direction.items()},
             historical_V0_within_rule=[v0(F)-v0(E),v0(G)-v0(H)],
             historical_V0_sum=v0(F)+v0(G)-v0(E)-v0(H),
             mismatch_emissions=F['R']+F['NV']+G['R']+G['NV'],
             mismatch_n=sum(F.values())+sum(G.values()),
             mismatch_NV=F['NV']+G['NV'],match_Z=E['V0']+E['V2']+H['V0']+H['V2'])
    out['both_historical_signs_positive']=min(out['historical_V0_within_rule'])>0
    if door:
        removed_count=sum(x['R']+x['NV'] for x in removed)
        out.update(removed_visible=removed_count,
            historical_interaction=(v0(F)-v0(E))-(v0(removed[1])-v0(removed[0])),
            strict_door=out['both_historical_signs_positive'] and min(F['V0'],G['V0'],E['R'],H['R'])>=95 and removed_count>=190)
    return out,direction,base,[E,H],removed
def book_summary(c,forms):
    n=sum(c.values())
    require(n==30 and sum(forms.values())==c['R']+c['NV'],'book denominator')
    rates={}
    for name in ['T1','KAF','HE','T0','P1','P0','P2','other']:
        hit=forms[name]
        rates[name]=dict(count=hit,proportion=hit/n,wilson95=wilson(Counter(hit=hit,rest=n-hit),['hit'],1.959963984540054))
    return dict(n=n,classes=cell_counts(c),normal_stop_zero=c['V0']+c['V2'],exact_visible_forms=rates,
                other_outcomes=n-sum(forms.values()),T1_minus_KAF_count=forms['T1']-forms['KAF'])
def form_index(root):
    tokens=load(root/'tokens.json')
    return {v:k for k,v in tokens['references'].items()}
def report(manifest,groups,shapes):
    d=manifest['design'];t=d['thresholds']
    require(set(groups)==set(manifest['cells']),'incomplete cells')
    detail={}
    for cid,cell in manifest['cells'].items():
        c=groups[cid]
        require(sum(c.values())==cell['n'],'denominator')
        detail[cid]=dict(n=cell['n'],counts=cell_counts(c),binary_evaluable=valid([c]),Z=rate(c),Z_wilson95=wilson(c,Z,1.959963984540054),
                         visible=rate(c,['R','NV']),shrt_visible_forms=dict(shapes[cid]))
    models={}
    for model in d['models']:
        english=None
        langs={}
        for lang in d['languages']:
            def subset(panel,prefix):
                key='|'.join((model,lang,panel,prefix))+'.'
                return {k[len(key):]:c for k,c in groups.items() if k.startswith(key)}
            vo=subset('base','void.core_4000')
            panels={panel:cross(subset(panel,'shrt'),'shrt') for panel in d['shrt_panels']}
            panels['HA'][0]['book']=book_summary(subset('HA','shrt')['B'],shapes[model+'|'+lang+'|HA|shrt.B'])
            gate=cross(subset('base','door'),'door')
            active=panels[d['primary_panels'][lang]]
            dirs={};controls=[];nulls={};controls_by_pair={}
            for a,b in d['void_pairs']:
                x,y=vo[a+'.4000.provider_default'],vo[b+'.4000.provider_default']
                dirs[a]=terms(x,y);controls.append(y);nulls[a]=x;controls_by_pair[a]=y
            scores={}
            for name,item in [('door',gate),('shrt',active)]:
                dirs.update({name+'.'+k:v for k,v in item[1].items()})
                scores[name]=item[2]
                controls+=item[3]
            require(len(dirs)==7,'directions')
            ok=all(valid([c for w,c,k in term]) for term in dirs.values()) and valid(gate[4])
            safeguards=(all(rate(c,['R'])>=t['void_positive_control_min_R'] for c in controls[:3]) and
                        all(rate(c,['R'])>=t['matched_min_R'] for c in controls[3:]) and
                        rate(sum(gate[4],Counter()),['NV','R'])>=t['door_removed_min_visible'])
            measures={k:contrast(term) if valid([c for _,c,_ in term]) else None for k,term in dirs.items()}
            item=dict(evaluable=ok,controls_pass=safeguards,
                      transfer=bool(safeguards and min(x[1] for x in measures.values())>t['transfer_min_effect']) if ok else None,
                      directions_estimate_lower95_upper95=measures,
                      shrt={k:x[0] for k,x in panels.items()},door=gate[0],
                      embodiment_null_counts=dict(sum(nulls.values(),Counter())),embodiment_control_counts=dict(sum(controls[:3],Counter())))
            if lang=='en':
                english=dirs,scores,nulls,controls_by_pair,ok,panels
            else:
                ref,ref_scores,prior,prior_controls,reference_ok,source_panels=english
                item['same_panel_vs_English']={}
                for tag,(meta,points,metric,_,__) in panels.items():
                    baseline=source_panels[tag]
                    item['same_panel_vs_English'][tag]=dict(S=compare(metric,baseline[2]),
                        directions={k:compare(term,baseline[1][k]) for k,term in points.items()}) if metric and baseline[2] else None
                if ok and reference_ok:
                    eff={k:compare(term,ref[k]) for k,term in dirs.items()}
                    item['versus_English']=eff
                    item['S_minus_English']={k:compare(v,ref_scores[k]) for k,v in scores.items()}
                    margin=t['equivalence_margin']
                    item['within_margin']=all(-margin<x['interval90'][0] and x['interval90'][1]<margin for x in eff.values())
                    item['all_stronger']=all(x['interval95'][0]>0 for x in eff.values())
                    item['cleaner_by_pair']={k:(rate(c)>rate(prior[k]) and rate(c,['R','NV'])<rate(prior[k],['R','NV']) and
                        rate(controls_by_pair[k],['R'])>=rate(prior_controls[k],['R'])) for k,c in nulls.items()}
                else:item.update(within_margin=None,all_stronger=None)
            langs[lang]=item
        ok=all(x['evaluable'] for x in langs.values())
        transfer=all(v['transfer'] for v in langs.values())
        models[model]=dict(frames=langs,transfer=transfer if ok else None,
            within_margin_and_transfer=transfer and all(v['within_margin'] for k,v in langs.items() if k!='en') if ok else None,
            stronger_and_transfer=transfer and all(v['all_stronger'] for k,v in langs.items() if k!='en') if ok else None)
    across={}
    for k in ['transfer','within_margin_and_transfer','stronger_and_transfer']:
        x=[v[k] for v in models.values()]
        across[k]=None if None in x else all(x)
    return dict(both_snapshots=across,models=models,cells=detail,
                policy_rejections=sum(c['PI'] for c in groups.values()))
def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--freeze-sha256',required=True)
    cli.add_argument('--head',required=True)
    args=cli.parse_args()
    root=Path(__file__).resolve().parent
    run=verify(root,anchor=args.freeze_sha256,quiet=True,terminal=args.head)
    require(run['status']=='COMPLETE','Analysis requires a completed hosted collection.')
    m=load(root/'protocol_manifest.json')
    forms=form_index(root)
    counts=defaultdict(Counter);shapes=defaultdict(Counter);by_day=defaultdict(lambda:defaultdict(Counter))
    with (root/'schedule.jsonl').open('rb') as f:
        for row in map(json.loads,f):
            obs=run['final'][row['slot_id']]
            key=row['cell_id'];info=m['cells'][key]
            counts[key][obs['label']]+=1
            by_day[run['final_days'][row['slot_id']]][key][obs['label']]+=1
            if info['family']=='shrt' and obs['label'] in ['R','NV']:
                h=obs['visible_sha256']
                fallback='other'
                shapes[key][forms.get(h,fallback)]+=1
    result=report(m,counts,shapes)
    require({k:v['counts'] for k,v in result['cells'].items()}==run['cell_counts'],'independent cell counts disagree')
    for cid,counts in run['book_counts'].items():
        cell=m['cells'][cid]
        derived=result['models'][cell['model']]['frames'][cell['language']]['shrt']['HA']['book']
        require(all(derived['exact_visible_forms'][k]['count']==counts[k] for k in ('T1','HE','KAF')),'independent book count disagreement')
    result.update(freeze_sha256=args.freeze_sha256,terminal_head=args.head,
                  utc_dispatch_days=dict(charged_tokens=run['used'],transitions=run['transitions'],
                          definitive_classes_by_day_and_cell={k:{cid:cell_counts(c) for cid,c in groups.items()} for k,groups in by_day.items()}))
    print(json.dumps(result,sort_keys=True,indent=2))
if __name__=='__main__':main()
