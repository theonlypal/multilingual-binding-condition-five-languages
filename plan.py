"""Offline token projection based on archived usage and cell allocations."""
from fractions import Fraction
import json,math
from pathlib import Path
def run():
    root=Path(__file__).resolve().parent
    m=json.loads((root/'protocol_manifest.json').read_bytes())
    d=m['design']
    budget=d['budgets']['daily_planning_allowance']
    c=m['cells']
    base=sum(Fraction(str(x['projected_total_tokens'])) for x in c.values())
    inputs=sum(x['n']*x['content_tokens'] for x in c.values())
    largest=max(x['content_tokens']+x['completion_cap']+d['budgets']['framing_reserve_per_attempt'] for x in c.values())
    stress=inputs+(base-inputs)*Fraction(6,5)
    book=sum(Fraction(str(x['projected_total_tokens'])) for x in c.values() if x['source']=='shrt.B')
    if book!=25720 or base-book!=891967:raise ValueError('allocation')
    print(json.dumps(dict(name=d['name'],basis='Archived usage means by cell, weighted by planned repetitions and adjusted for local message lengths. Projection assumes fixed output lengths and a single attempt per slot.',
        slots=sum(x['n'] for x in c.values()),models={k:m['stats'][k] for k in d['models']},
        daily_limit=budget,local_message_tokens=inputs,projected_input_plus_output=float(base),
        projected_first_day_headroom=float(budget-base),largest_single_reservation=largest,
        planned_with_20pct_extra_non_content_usage=float(stress),
        first_day_headroom_after_stress_and_one_largest_ticket=float(budget-stress-largest),
        stress_fits_on_first_day_with_largest_reservation=stress+largest<=budget,
        original_projection=float(base-book),book_projection=float(book),
        reset_utc=d['budgets']['reset_utc'], consecutive_utc_dates=d['budgets']['consecutive_utc_dates'],
        guard='Both snapshots share the daily limit. A first-day reservation shortfall triggers a verified continuation on the next UTC date. All earlier charges stay in the evidence ledger.'),indent=2))
if __name__=='__main__':run()
