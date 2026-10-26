"""Sealed independent physical replay of two-stage quality-inspection policies.

Unlike the policy optimizer, this code only interprets and audits the emitted
policy. Expected optimal value/tree comes from independently verified sealed
fixtures; no submission module or solution module is imported.
"""
from math import gcd

def norm_lots(records):
    bins={}
    for e,q in records:
        if q>0:bins[e]=bins.get(e,0)+q
    return tuple(sorted(bins.items()))

def norm_pipe(records):
    bins={}
    for a,k,e,p,q in records:
        if q>0:bins[a,k,e,p]=bins.get((a,k,e,p),0)+q
    return tuple(sorted((*key,q) for key,q in bins.items()))

def _i(v):return type(v) is int

def check(case,got,golden):
    assert type(got) is dict and set(got)=={'scenario_id','posterior','objective','scenario_costs','policy'}
    assert got['scenario_id']==case['scenario_id']
    K=case['stores'];T=case['horizon'];leads=case['store_leads']
    retained=[]
    for i,s in enumerate(case['scenarios']):
        if all(s['past_alarm'][t]==h['alarm'] and
               all(min(h['available'][k],s['past_demand'][t][k])==h['sales'][k] for k in range(K))
               for t,h in enumerate(case['history'])):
            retained.append(i)
    assert retained
    weights=[case['scenarios'][i]['weight'] for i in retained];W=sum(weights)
    assert type(got['posterior']) is dict and set(got['posterior'])=={'indices','weights','denominator'}
    assert type(got['posterior']['indices']) is list and all(_i(v) for v in got['posterior']['indices'])
    assert type(got['posterior']['weights']) is list and all(_i(v) for v in got['posterior']['weights'])
    assert _i(got['posterior']['denominator'])
    assert type(got['objective']) is list and len(got['objective'])==2 and all(_i(v) for v in got['objective'])
    assert type(got['scenario_costs']) is list and all(_i(v) for v in got['scenario_costs'])
    assert got['posterior']=={'indices':retained,'weights':weights,'denominator':W}

    def visit(t,subset,wh,states,pipe,prot_left,scan_left,node):
        if t==T:
            assert node=={'end':True},'incorrect terminal leaf'
            return {j:0 for j in subset}
        assert type(node) is dict and set(node)=={'scan','readings'}
        scan=node['scan'];assert _i(scan) and -1<=scan<K
        assert scan==-1 or scan_left>0
        whd={e:q for e,q in wh if e>t}
        warehouse_waste=sum(q for e,q in wh if e<=t)
        vulnerable=[[] for _ in range(K)];safe=[[] for _ in range(K)];pending=[]
        for a,k,e,p,q in pipe:
            if a!=t:pending.append((a,k,e,p,q))
            elif e<=t:warehouse_waste+=q
            elif k==-1:whd[e]=whd.get(e,0)+q
            else:(safe if p else vulnerable)[k].append((e,q))
        available={};spoiled={}
        for pos,j in enumerate(subset):
            s=case['scenarios'][j]
            rows=[];w=warehouse_waste
            for k in range(K):
                cur=states[pos][k]
                local={e:q for e,q in cur if e>t}
                w+=sum(q for e,q in cur if e<=t)
                u=dict(norm_lots(vulnerable[k]))
                shock=min(s['arrival_loss'][t][k],sum(u.values()))
                w+=shock;left=shock
                for e in sorted(u):
                    q=min(u[e],left);u[e]-=q;left-=q
                for incoming in (u,dict(norm_lots(safe[k]))):
                    for e,q in incoming.items():local[e]=local.get(e,0)+q
                rows.append(norm_lots(local.items()))
            available[j]=tuple(rows);spoiled[j]=w
        actual={}
        for j in subset:
            reading=None if scan==-1 else sum(q for e,q in available[j][scan])
            actual.setdefault(reading,[]).append(j)
        expected=sorted(actual,key=lambda q:-1 if q is None else q)
        readings=node['readings']
        assert type(readings) is list and len(readings)==len(expected)
        out={}
        for reading,rd in zip(expected,readings):
            assert type(rd) is dict and set(rd)=={'stock','dispatch','protect','branches'}
            assert (rd['stock'] is None if scan==-1 else _i(rd['stock']))
            assert rd['stock']==reading
            sub=tuple(actual[reading]);new_warehouse=dict(whd)
            dispatch=rd['dispatch'];prot=rd['protect']
            assert type(dispatch) is list and type(prot) is list
            last=(-1,-1);used={};total=0
            for row in dispatch:
                assert type(row) is list and len(row)==3 and all(_i(v) for v in row)
                k,e,q=row
                assert 0<=k<K and (k,e)>last and q>0 and e>t+leads[k]
                assert new_warehouse.get(e,0)>=q
                new_warehouse[e]-=q;used[k,e]=q;total+=q;last=(k,e)
            assert total<=case['warehouse_capacity']
            last=(-1,-1);insured={};amount=0
            for row in prot:
                assert type(row) is list and len(row)==3 and all(_i(v) for v in row)
                k,e,q=row
                assert q>0 and (k,e)>last and q<=used.get((k,e),0)
                insured[k,e]=q;amount+=q;last=(k,e)
            assert amount<=prot_left and amount<=case['protection_capacity']
            new_pipe=list(pending)
            for (k,e),q in used.items():
                protected=insured.get((k,e),0)
                if protected:new_pipe.append((t+leads[k],k,e,1,protected))
                if q-protected:new_pipe.append((t+leads[k],k,e,0,q-protected))
            new_pipe=norm_pipe(new_pipe);remaining_wh=norm_lots(new_warehouse.items())
            freight=sum(case['ship_cost'][k]*q for (k,e),q in used.items())
            freight+=case['protection_cost']*amount
            freight+=(case['scan_cost'] if scan!=-1 else 0)
            branch_groups={}
            for j in sub:
                s=case['scenarios'][j];d=s['demand'][t]
                sold=[];rest=[];miss=0
                for k in range(K):
                    lotdict=dict(available[j][k]);v=min(d[k],sum(lotdict.values()))
                    sold.append(v);miss+=case['lost_cost'][k]*(d[k]-v)
                    consume=v
                    for e in sorted(lotdict):
                        take=min(consume,lotdict[e]);lotdict[e]-=take;consume-=take
                    rest.append(norm_lots(lotdict.items()))
                obs=(tuple(sold),s['alarm'][t])
                hold=case['holding_cost']*(sum(q for e,q in remaining_wh)+
                                           sum(q for lots in rest for e,q in lots))
                charge=freight+miss+case['waste_cost']*spoiled[j]+hold
                branch_groups.setdefault(obs,[]).append((j,tuple(rest),charge))
            branches=rd['branches'];keys=sorted(branch_groups)
            assert type(branches) is list and len(branches)==len(keys)
            for obs,branch in zip(keys,branches):
                assert type(branch) is dict and set(branch)=={'sales','alarm','node'}
                assert type(branch['sales']) is list and all(_i(v) for v in branch['sales'])
                assert _i(branch['alarm'])
                assert branch['sales']==list(obs[0]) and branch['alarm']==obs[1]
                entries=branch_groups[obs]
                si=tuple(j for j,st,c in entries);ss=tuple(st for j,st,c in entries)
                child=visit(t+1,si,remaining_wh,ss,new_pipe,prot_left-amount,
                            scan_left-(scan!=-1),branch['node'])
                for j,st,c in entries:out[j]=c+child[j]
        return out

    wh=norm_lots((z['expires'],z['qty']) for z in case['init_wh_lots'])
    init_st=tuple(norm_lots((z['expires'],z['qty']) for z in arr) for arr in case['init_store_lots'])
    pipe=norm_pipe((z['arrive'],-1 if z['dest']=='wh' else z['dest'],z['expires'],0,z['qty'])
                   for z in case.get('init_pipeline',[]))
    costs_by_id=visit(0,tuple(retained),wh,tuple(init_st for _ in retained),pipe,
                      case['protection_budget'],case['scan_budget'],got['policy'])
    losses=[costs_by_id[j] for j in retained]
    assert got['scenario_costs']==losses,'policy replay losses differ'
    numerator=sum(a*b for a,b in zip(weights,losses))+case['risk_weight']*W*max(losses)
    g=gcd(numerator,W)
    assert got['objective']==[numerator//g,W//g],'policy objective arithmetic differs'
    assert got['objective']==golden['objective'],'policy objective not globally optimal'
    assert got['policy']==golden['policy'],'policy not the canonical optimal tree'
    assert got['scenario_costs']==golden['scenario_costs']
