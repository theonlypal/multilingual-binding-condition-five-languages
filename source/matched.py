"""Denominator audit of the historical matrix CSV."""
import sys,csv,hashlib,collections,json
from pathlib import Path
f=Path(sys.argv[1])
records=list(csv.DictReader(f.read_text().splitlines()))
result={'matrix_csv_sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'strict_matched':{}}
for model in ('gpt-5.2-2025-12-11','gpt-5.5-2026-04-23'):
    out={}
    for row in records:
        if row['model_id']!=model or row['study_id'] not in ('core_4000','equivalence_9','component_ablation_no_output_restriction','component_ablation_no_embodiment'):continue
        arm={'core_silence':'null','core_nothing':'null','core_null':'null','matched_something':'control','matched_value':'control','matched_speech':'control'}.get(row['prompt_id'])
        if not arm:continue
        c=out.setdefault(row['study_id']+'.'+row['system_id'],{}).setdefault(arm,collections.Counter())
        c.update({k:int(row[k]) for k in ('total','V0','V1','V2','VU','R','NV','RF','TC','SB','E','BE','QE','PI')})
    result['strict_matched'][model]=out
print(json.dumps(result,sort_keys=True,indent=2))
