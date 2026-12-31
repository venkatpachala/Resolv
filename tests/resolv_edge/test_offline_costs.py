from decimal import Decimal
import pytest
from resolv_edge.training.offline_costs import token_cost,analyze_run

RATE={'model_identifiers':['synthetic-model'],'per_tokens':1000000,'uncached_input_rate':'0.15','cached_input_rate':'0.075','output_rate':'0.60','currency':'USD','retrieved_on':'2026-12-25','estimate_label':'retrospective estimate'}

def row():return {'actual_model':'synthetic-model','response_id':'synthetic','usage':{'prompt_tokens':1000,'completion_tokens':100,'total_tokens':1100,'prompt_tokens_details':{'cached_tokens':800}},'input_tokens':1000,'output_tokens':100,'route_correct':False,'context_valid':False,'latency_seconds':1.0}

def test_cache_is_subset_and_incorrect_attempts_still_cost(tmp_path):
    import json
    p=tmp_path/'predictions.jsonl';p.write_text(json.dumps(row())+'\n')
    cost=token_cost(row(),RATE);assert cost['estimated_cost']==Decimal('0.00015')
    result=analyze_run({'name':'test','cohort':'smoke','requested_model':'synthetic-model','predictions':str(p)},RATE,{'samples':1,'correct_operational_decisions':0})
    assert result['total_estimated_cost']=='0.00015'
    assert result['cost_per_correct_routing_decision']is None
    assert result['cost_per_correct_operational_decision']is None
    assert result['projected_cost']['1000000']=='150.00000'


@pytest.mark.parametrize('problem',['missing_usage','excess_cache','wrong_model','bad_total','counter_mismatch','negative'])
def test_invalid_usage_fails_instead_of_undercharging(problem):
    r=row()
    if problem=='missing_usage':r.pop('usage')
    if problem=='excess_cache':r['usage']['prompt_tokens_details']['cached_tokens']=1001
    if problem=='wrong_model':r['actual_model']='other'
    if problem=='bad_total':r['usage']['total_tokens']=1
    if problem=='counter_mismatch':r['input_tokens']=3
    if problem=='negative':r['usage']['completion_tokens']=-1
    with pytest.raises(ValueError):token_cost(r,RATE)
