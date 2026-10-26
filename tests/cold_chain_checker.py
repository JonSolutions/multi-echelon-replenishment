"""Sealed executable auditor for the insulated-carrier experiment.

Replays each latent scenario independently. Scenario inventory is not assumed
identical merely because two scenarios share the same sales/alarm history.
The expected objective and canonical policy are checked against sealed goldens.
"""
from math import gcd

def lots(entries):
    d={}
    for e,q in entries:
        if q>0:d[e]=d.get(e,0)+q
    return tuple(sorted(d.items()))

def pipe_norm(entries):
    d={}
    for a,k,e,p,q in entries:
        if q>0:d[a,k,e,p]=d.get((a,k,e,p),0)+q
    return tuple(sorted((*key,q) for key,q in d.items()))

def check(case,result,golden):
    assert type(result)==dict and set(result)=={'scenario_id','posterior','objective','scenario_costs','policy'}
    assert result['scenario_id']==case['scenario_id']
    K=case['stores'];H=case['horizon']; leads=case['store_leads']
    ids=[]
    for i,s in enumerate(case['scenarios']):
        if all(s['past_alarm'][t]==h['alarm'] and
               all(min(h['available'][k],s['past_demand'][t][k])==h['sales'][k] for k in range(K))
               for t,h in enumerate(case['history'])):ids.append(i)
    assert ids
    weights=[case['scenarios'][i]['weight'] for i in ids];W=sum(weights)
    assert result['posterior']=={'indices':ids,'weights':weights,'denominator':W}

    def visit(t,subset,wh,all_st,pipe,budget,node):
        if t==H:
            assert node=={'end':True},'invalid terminal leaf'
            return {i:0 for i in subset}
        assert type(node)==dict and set(node)=={'dispatch','protect','branches'}
        warehouse={e:q for e,q in wh if e>t}
        base_waste=sum(q for e,q in wh if e<=t)
        u=[[] for _ in range(K)];p=[[] for _ in range(K)];pending=[]
        for a,k,e,flag,q in pipe:
            if a!=t:pending.append((a,k,e,flag,q));continue
            if e<=t:base_waste+=q
            elif k==-1:warehouse[e]=warehouse.get(e,0)+q
            else:(p if flag else u)[k].append((e,q))
        opened={};expired={}
        for index,j in enumerate(subset):
            loss=base_waste;st=[];s=case['scenarios'][j]
            for k in range(K):
                stock=dict((e,q) for e,q in all_st[index][k] if e>t)
                loss+=sum(q for e,q in all_st[index][k] if e<=t)
                vulnerable=dict(lots(u[k]));safe=dict(lots(p[k]))
                damage=min(s['arrival_loss'][t][k],sum(vulnerable.values()))
                n=damage
                for e in sorted(vulnerable):
                    taken=min(n,vulnerable[e]);vulnerable[e]-=taken;n-=taken
                loss+=damage
                for src in (vulnerable,safe):
                    for e,q in src.items():stock[e]=stock.get(e,0)+q
                st.append(lots(stock.items()))
            opened[j]=tuple(st);expired[j]=loss
        dispatch=node['dispatch'];protect=node['protect']
        assert type(dispatch)==list and type(protect)==list
        assert all(type(triple)==list and len(triple)==3 and all(type(x)==int for x in triple) for triple in dispatch+protect)
        last=(-1,-1);total=0;d={}
        for k,e,q in dispatch:
            assert 0<=k<K and e>t+leads[k] and q>0 and (k,e)>last
            assert warehouse.get(e,0)>=q
            warehouse[e]-=q;total+=q;d[k,e]=q;last=k,e
        assert total<=case['warehouse_capacity']
        last=(-1,-1);insured=0;insured_map={}
        for k,e,q in protect:
            assert 0<=k<K and q>0 and (k,e)>last and q<=d.get((k,e),0)
            insured+=q;insured_map[k,e]=q;last=k,e
        assert insured<=case['protection_capacity'] and insured<=budget
        for (k,e),q in d.items():
            safe=insured_map.get((k,e),0)
            if safe:pending.append((t+leads[k],k,e,1,safe))
            if q-safe:pending.append((t+leads[k],k,e,0,q-safe))
        new_warehouse=lots(warehouse.items());new_pipe=pipe_norm(pending)
        freight=sum(case['ship_cost'][k]*q for (k,e),q in d.items())+case['protection_cost']*insured
        branches={}
        for j in subset:
            s=case['scenarios'][j];day=s['demand'][t]
            sales=[];post=[];lost=0
            for k in range(K):
                x=dict(opened[j][k]);n=min(day[k],sum(x.values()))
                sales.append(n);lost+=case['lost_cost'][k]*(day[k]-n)
                pending_sales=n
                for e in sorted(x):
                    used=min(pending_sales,x[e]);x[e]-=used;pending_sales-=used
                post.append(lots(x.items()))
            observation=(tuple(sales),s['alarm'][t])
            charge=freight+case['waste_cost']*expired[j]+lost
            charge+=case['holding_cost']*(sum(q for _,q in new_warehouse)+sum(q for stock in post for _,q in stock))
            branches.setdefault(observation,[]).append((j,tuple(post),charge))
        expected=sorted(branches)
        authored=node['branches'];assert type(authored)==list and len(authored)==len(expected)
        results={}
        for ob,branch in zip(expected,authored):
            assert type(branch)==dict and set(branch)=={'sales','alarm','node'}
            assert branch['sales']==list(ob[0]) and branch['alarm']==ob[1]
            entries=branches[ob]
            subids=tuple(j for j,st,charge in entries)
            sub_st=tuple(st for j,st,charge in entries)
            child=visit(t+1,subids,new_warehouse,sub_st,new_pipe,budget-insured,branch['node'])
            for j,st,charge in entries:results[j]=charge+child[j]
        return results

    wh=lots((r['expires'],r['qty']) for r in case['init_wh_lots'])
    store=tuple(lots((r['expires'],r['qty']) for r in group) for group in case['init_store_lots'])
    pip=pipe_norm((r['arrive'],-1 if r['dest']=='wh' else r['dest'],r['expires'],0,r['qty'])
                  for r in case.get('init_pipeline',[]))
    realized=visit(0,tuple(ids),wh,tuple(store for _ in ids),pip,case['protection_budget'],result['policy'])
    costs=[realized[j] for j in ids]
    assert result['scenario_costs']==costs,'incorrect counterfactual losses'
    n=sum(w*c for w,c in zip(weights,costs))+case['risk_weight']*W*max(costs)
    g=gcd(n,W)
    assert result['objective']==[n//g,W//g],'incorrect risk-sensitive objective'
    assert result['objective']==golden['objective'],'not optimal'
    assert result['policy']==golden['policy'],'not canonical optimal policy'
    assert result['posterior']==golden['posterior']
    assert result['scenario_costs']==golden['scenario_costs']
