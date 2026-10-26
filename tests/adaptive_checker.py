"""Independent feasibility and accounting auditor for the finite experiment.

No agent or reference modules are imported. The emitted policy is replayed on each
sealed counterfactual demand path; all observable information sets are checked.
"""
import json
from math import gcd

def _lots(data):
    d={}
    for e,q in data:
        e=int(e); q=int(q)
        if q>0:d[e]=d.get(e,0)+q
    return tuple(sorted(d.items()))

def _pipeline(data):
    d={}
    for a,dst,e,q in data:
        key=(int(a),int(dst),int(e));q=int(q)
        if q>0:d[key]=d.get(key,0)+q
    return tuple(sorted((*k,q) for k,q in d.items()))

def check(case,result,golden):
    assert type(result)==dict and set(result)=={'scenario_id','posterior','objective','scenario_costs','policy'}
    assert result['scenario_id']==case['scenario_id']
    K=case['stores'];T=case['horizon']
    selected=[]
    for j,s in enumerate(case['scenarios']):
        matches=all(h['alarm']==s['past_alarm'][t] and all(
            h['sales'][k]==min(h['available'][k],s['past_demand'][t][k])
            for k in range(K)) for t,h in enumerate(case['history']))
        if matches:selected.append(j)
    assert selected
    weights=[case['scenarios'][j]['weight'] for j in selected]
    W=sum(weights)
    assert result['posterior']=={'indices':selected,'weights':weights,'denominator':W},'incorrect censored-sales posterior'
    lost=case['lost_cost']; transport=case['ship_cost']; hold=case['holding_cost']; waste=case['waste_cost']
    lead=case['store_leads']
    def visit(t,indices,warehouse,store,pipeline,node):
        if t==T:
            assert node=={'end':True},'terminal policy mismatch'
            return {j:0 for j in indices}
        assert type(node)==dict and set(node)=={'dispatch','branches'}
        wh={e:q for e,q in warehouse if e>t}
        spoiled=sum(q for e,q in warehouse if e<=t)
        store_new=[]
        for ls in store:
            store_new.append({e:q for e,q in ls if e>t})
            spoiled+=sum(q for e,q in ls if e<=t)
        later=[]
        for a,d,e,q in pipeline:
            if a==t:
                if e<=t:spoiled+=q
                elif d==-1:wh[e]=wh.get(e,0)+q
                else:store_new[d][e]=store_new[d].get(e,0)+q
            else: later.append((a,d,e,q))
        action=node['dispatch'];assert type(action)==list
        used=0;last=(-1,-1); shipped=[]
        for item in action:
            assert type(item)==list and len(item)==3
            k,e,q=item
            assert all(type(x)==int for x in item),'noninteger dispatch'
            assert 0<=k<K and q>0 and (k,e)>last,'duplicate or unsorted dispatch'
            assert e>t+lead[k],'dispatch will expire in transit'
            assert wh.get(e,0)>=q,'shipment exceeds warehouse lot'
            last=(k,e);wh[e]-=q;used+=q
            shipped.append((t+lead[k],k,e,q))
        assert used<=case['warehouse_capacity'],'warehouse throughput exceeded'
        new_w=_lots(wh.items());new_p=_pipeline(later+shipped)
        groups={}
        before=sum(sum(ls.values()) for ls in store_new)
        for j in indices:
            s=case['scenarios'][j]
            sale=[];rest=[];miss=0
            for k in range(K):
                d=s['demand'][t][k]
                n=min(d,sum(store_new[k].values()))
                sale.append(n);miss+=lost[k]*(d-n)
                after=[];pending=n
                for e,q in sorted(store_new[k].items()):
                    consumed=min(q,pending);pending-=consumed
                    if q>consumed:after.append((e,q-consumed))
                rest.append(tuple(after))
            ob=(tuple(sale),s['alarm'][t]);end=tuple(rest)
            amount=(waste*spoiled+sum(transport[k]*q for k,e,q in action)
                    +hold*(sum(q for e,q in new_w)+before-sum(sale))+miss)
            if ob not in groups:groups[ob]=[[],end,{}]
            assert groups[ob][1]==end,'unobservable scenario state mismatch'
            groups[ob][0].append(j);groups[ob][2][j]=amount
        expected=sorted(groups)
        branches=node['branches'];assert type(branches)==list and len(branches)==len(expected)
        aggregate={}
        for branch,ob in zip(branches,expected):
            assert type(branch)==dict and set(branch)=={'sales','alarm','node'}
            assert branch['sales']==list(ob[0]) and branch['alarm']==ob[1],'invalid observable split'
            inds,end,deltas=groups[ob]
            sub=visit(t+1,inds,new_w,end,new_p,branch['node'])
            for j in inds:aggregate[j]=deltas[j]+sub[j]
        return aggregate
    initial_wh=_lots((x['expires'],x['qty']) for x in case['init_wh_lots'])
    initial_st=tuple(_lots((x['expires'],x['qty']) for x in r) for r in case['init_store_lots'])
    initial_pipe=_pipeline((x['arrive'],-1 if x['dest']=='wh' else x['dest'],x['expires'],x['qty']) for x in case.get('init_pipeline',[]))
    measured=visit(0,selected,initial_wh,initial_st,initial_pipe,result['policy'])
    costs=[measured[j] for j in selected]
    assert result['scenario_costs']==costs,'reported losses are not the executed losses'
    n=sum(w*c for w,c in zip(weights,costs))+case['risk_weight']*W*max(costs)
    factor=gcd(n,W)
    assert result['objective']==[n//factor,W//factor],'incorrect expected-plus-worst objective'
    assert result['objective']==golden['objective'],'feasible policy is not globally optimal'
    # Specification tie rule: compare canonical policy text after the objective.
    assert result['policy']==golden['policy'],'not the canonical optimal policy'
    assert result['posterior']==golden['posterior']
    assert result['scenario_costs']==golden['scenario_costs']
