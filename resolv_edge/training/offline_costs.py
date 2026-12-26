"""Reconstruct logged API token costs offline from an explicitly dated rate card.

No network/model dependencies. Estimates are not provider invoices or local TCO.
"""
from __future__ import annotations
import argparse,csv,json,math,statistics
from decimal import Decimal
from pathlib import Path


def _integer(value,name):
    if isinstance(value,bool)or not isinstance(value,int)or value<0:raise ValueError(f'{name} must be a nonnegative integer')
    return value


def token_cost(row,pricing):
    usage=row.get('usage')or{}
    if not usage:raise ValueError('Missing API usage; attempted-request cost cannot silently be zero')
    actual=row.get('actual_model')
    if actual not in pricing['model_identifiers']:raise ValueError('Actual model does not match rate card')
    inp=_integer(usage.get('prompt_tokens'),'prompt_tokens');out=_integer(usage.get('completion_tokens'),'completion_tokens')
    details=usage.get('prompt_tokens_details')or{}
    cached=_integer(details.get('cached_tokens',0),'cached_tokens')
    if cached>inp:raise ValueError('Cached input exceeds total input')
    if 'total_tokens'in usage and _integer(usage['total_tokens'],'total_tokens')!=inp+out:raise ValueError('API total-token mismatch')
    for key,expected in [('input_tokens',inp),('output_tokens',out)]:
        if key in row and row[key]!=expected:raise ValueError('Saved token counter disagrees with API usage')
    divisor=Decimal(str(pricing['per_tokens']))
    if divisor<=0:raise ValueError('Positive token denominator required')
    rates=[Decimal(str(pricing[k]))for k in ('uncached_input_rate','cached_input_rate','output_rate')]
    if any(x<0 or not x.is_finite()for x in rates):raise ValueError('Finite nonnegative rates required')
    return {'input_tokens':inp,'cached_input_tokens':cached,'uncached_input_tokens':inp-cached,'output_tokens':out,'total_tokens':inp+out,'estimated_cost':(Decimal(inp-cached)*rates[0]+Decimal(cached)*rates[1]+Decimal(out)*rates[2])/divisor,'cached_usage_field_present':'cached_tokens'in details}


def analyze_run(spec,pricing,quality=None):
    rows=[json.loads(l)for l in Path(spec['predictions']).read_text().splitlines()if l.strip()]
    if not rows:raise ValueError('Empty run')
    if spec.get('requested_model')not in pricing['model_identifiers']:raise ValueError('Requested model/rate-card mismatch')
    usages=[token_cost(r,pricing)for r in rows];cost=sum((r['estimated_cost']for r in usages),Decimal(0));n=len(rows)
    routing=sum(r.get('route_correct')is True for r in rows)
    quality=quality or{}
    if quality and quality.get('samples')!=n:raise ValueError('Quality denominator/run-size mismatch')
    operational=quality.get('correct_operational_decisions')
    if operational is not None and(not isinstance(operational,int)or not 0<=operational<=n):raise ValueError('Invalid operational count')
    def normalized(denom):return str(cost/denom)if denom else None
    lat=sorted(float(r['latency_seconds'])for r in rows if r.get('latency_seconds')is not None)
    result={'run':spec['name'],'cohort':spec['cohort'],'requested_model':spec['requested_model'],'actual_models':sorted(set(r['actual_model']for r in rows)),'logged_attempted_requests':n,'successful_API_responses':sum(bool(r.get('response_id'))and bool(r.get('usage'))for r in rows),'accepted_parsed_predictions':sum(bool(r.get('context_valid'))for r in rows),'usage_records':len(usages),'currency':pricing['currency'],'pricing_label':pricing['estimate_label'],'pricing_retrieved_on':pricing['retrieved_on'],'pricing_effective_date':pricing.get('effective_date'),'total_estimated_cost':str(cost),'cost_per_logged_request':str(cost/n),'projected_cost':{str(k):str(cost*Decimal(k)/n)for k in (1000,10000,100000,1000000)},'correct_routing_decisions':routing,'correct_operational_decisions':operational,'accepted_false_proceed':sum(r.get('accepted_false_proceed')is True for r in rows),'cost_per_correct_routing_decision':normalized(routing),'cost_per_correct_operational_decision':normalized(operational),'quality_adjusted_denominator':'Cost of all logged attempted requests divided by correct decisions; null when zero/unavailable. No free rejected/wrong outputs.','missing_cache_usage_fields':sum(not r['cached_usage_field_present']for r in usages),'latency_scope':'saved remote API request seconds','latency_samples':len(lat),'p50_latency_seconds':statistics.median(lat)if lat else None,'p95_latency_seconds':lat[math.ceil(.95*len(lat))-1]if lat else None,'limitations':['Retrospective dated-rate estimate, not actual billed spend','Unlogged retries/failures/discounts/taxes and other service charges not recovered','Projected volumes assume the same observed token/cache mix','No local energy/utilization/engineering/fallback TCO measured']}
    for k in ('input_tokens','cached_input_tokens','uncached_input_tokens','output_tokens','total_tokens'):result[k]=sum(r[k]for r in usages)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--pricing',type=Path,required=True);p.add_argument('--runs',type=Path,required=True);p.add_argument('--quality',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    pricing=json.loads(a.pricing.read_text());runs=json.loads(a.runs.read_text());quality=json.loads(a.quality.read_text())if a.quality else{}
    if a.output.exists():raise RuntimeError('Output already exists; use a new version')
    result=[analyze_run(r,pricing,quality.get(r['name']))for r in runs]
    a.output.mkdir(parents=True)
    (a.output/'costs.json').write_text(json.dumps({'pricing':pricing,'runs':result},indent=2)+'\n')
    flat=[]
    for r in result:
        flat.append({k:v for k,v in r.items()if not isinstance(v,(dict,list))}|{f'cost_per_{k}_requests':v for k,v in r['projected_cost'].items()})
    with (a.output/'costs.csv').open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(flat[0]));w.writeheader();w.writerows(flat)
    print('Offline cost estimate complete:',sum(r['logged_attempted_requests']for r in result),'logged requests; API calls0')


if __name__=='__main__':main()
