"""Independent unpruned optimizer for deliberately tiny inspection experiments.

This is authoring-only evidence. Physical transitions are implemented anew;
no functions from the optimized reference are imported. It enumerates complete
feasible policy trees and applies the exact risk and canonical tie rule.
"""
import json,itertools,math
from pathlib import Path

def canonical(rows):
    d={}
    for e,q in rows:
        if q>0:d[e]=d.get(e,0)+q
    return tuple(sorted(d.items()))

def pipes(rows):
    d={}
    for a,k,e,s,q in rows:
        if q>0:d[a,k,e,s]=d.get((a,k,e,s),0)+q
    return tuple(sorted((*key,q) for key,q in d.items()))

def opt(c):
    K=c['stores'];H=c['horizon'];lead=c['store_leads']
    ids=tuple(j for j,s in enumerate(c['scenarios']) if all(
        s['past_alarm'][t]==h['alarm'] and
        all(min(h['available'][k],s['past_demand'][t][k])==h['sales'][k] for k in range(K))
        for t,h in enumerate(c['history'])))
    weights={j:c['scenarios'][j]['weight'] for j in ids};W=sum(weights.values())
    st=tuple(canonical((a['expires'],a['qty']) for a in group) for group in c['init_store_lots'])
    wh=canonical((a['expires'],a['qty']) for a in c['init_wh_lots'])
    pipe=pipes((a['arrive'],-1 if a['dest']=='wh' else a['dest'],a['expires'],0,a['qty']) for a in c.get('init_pipeline',[]))

    def action_choices(wh,t,remaining):
        supply={e:q for e,q in wh}
        targets=[(k,e) for e,q in wh for k in range(K) if e>t+lead[k]]
        for quantities in itertools.product(*(range(c['warehouse_capacity']+1) for x in targets)):
            if sum(quantities)>c['warehouse_capacity']:continue
            used={e:0 for e in supply}
            for (k,e),q in zip(targets,quantities):used[e]+=q
            if any(used[e]>n for e,n in supply.items()):continue
            dispatch=tuple((k,e,q) for (k,e),q in zip(targets,quantities) if q)
            for protected in itertools.product(*(range(q+1) for k,e,q in dispatch)):
                if sum(protected)>min(c['protection_capacity'],remaining):continue
                pt=tuple((k,e,p) for (k,e,q),p in zip(dispatch,protected) if p)
                yield tuple(sorted(dispatch)),tuple(sorted(pt))

    def node_choices(t,ids,wh,allst,pipe,pbudget,sbudget):
        if t==H:
            yield {j:0 for j in ids},{'end':True}
            return
        whd={e:q for e,q in wh if e>t}
        base=sum(q for e,q in wh if e<=t)
        arr=[[] for _ in range(K)];protected=[[] for _ in range(K)];future=[]
        for a,k,e,p,q in pipe:
            if a!=t:future.append((a,k,e,p,q))
            elif e<=t:base+=q
            elif k==-1:whd[e]=whd.get(e,0)+q
            else:(protected if p else arr)[k].append((e,q))
        opened={};damage={}
        for pos,j in enumerate(ids):
            s=c['scenarios'][j];st2=[];spoiled=base
            for k in range(K):
                cur=allst[pos][k]
                stock={e:q for e,q in cur if e>t}
                spoiled+=sum(q for e,q in cur if e<=t)
                incoming=dict(canonical(arr[k]))
                take=min(s['arrival_loss'][t][k],sum(incoming.values()))
                spoiled+=take
                for e in sorted(incoming):
                    z=min(take,incoming[e]);incoming[e]-=z;take-=z
                for src in (incoming,dict(canonical(protected[k]))):
                    for e,q in src.items():stock[e]=stock.get(e,0)+q
                st2.append(canonical(stock.items()))
            opened[j]=tuple(st2);damage[j]=spoiled
        warehouse=canonical(whd.items())
        for scan in ((-1,)+tuple(range(K)) if sbudget else (-1,)):
            rgroup={}
            for j in ids:
                reading=None if scan==-1 else sum(q for e,q in opened[j][scan])
                rgroup.setdefault(reading,[]).append(j)
            outcomes=[]
            for value,subids in sorted(rgroup.items(),key=lambda v:-1 if v[0] is None else v[0]):
                group_solutions=[]
                for dispatch,prot in action_choices(warehouse,t,pbudget):
                    sold={e:0 for e,q in warehouse}
                    for k,e,q in dispatch:sold[e]+=q
                    after_wh=canonical((e,q-sold[e]) for e,q in warehouse)
                    flags={(k,e):q for k,e,q in prot}
                    carried=list(future)
                    for k,e,q in dispatch:
                        p=flags.get((k,e),0)
                        if p:carried.append((t+lead[k],k,e,1,p))
                        if q-p:carried.append((t+lead[k],k,e,0,q-p))
                    nextpipe=pipes(carried)
                    now=c['scan_cost']*(scan!=-1)+c['protection_cost']*sum(x[2] for x in prot)
                    now+=sum(c['ship_cost'][k]*q for k,e,q in dispatch)
                    obs={}
                    for j in subids:
                        stock=opened[j];d=c['scenarios'][j]['demand'][t]
                        sales=[];newst=[];lost=0
                        for k in range(K):
                            qty=sum(q for e,q in stock[k]);n=min(qty,d[k]);sales.append(n)
                            lost+=c['lost_cost'][k]*(d[k]-n)
                            remain=n;updated=[]
                            for e,q in stock[k]:
                                z=min(q,remain);remain-=z
                                if q>z:updated.append((e,q-z))
                            newst.append(tuple(updated))
                        holding=c['holding_cost']*(sum(q for e,q in after_wh)+sum(q for ls in newst for e,q in ls))
                        charge=now+lost+c['waste_cost']*damage[j]+holding
                        label=(tuple(sales),c['scenarios'][j]['alarm'][t]);obs.setdefault(label,[]).append((j,tuple(newst),charge))
                    branches=[]
                    for label,entries in sorted(obs.items()):
                        child_ids=tuple(j for j,_,_ in entries)
                        child_st=tuple(st for j,st,_ in entries)
                        possibilities=[]
                        for later,node in node_choices(t+1,child_ids,after_wh,child_st,nextpipe,
                                                       pbudget-sum(x[2] for x in prot),
                                                       sbudget-(scan!=-1)):
                            vector={j:cost+later[j] for j,_,cost in entries}
                            branch={'sales':list(label[0]),'alarm':label[1],'node':node}
                            possibilities.append((vector,branch))
                        branches.append(possibilities)
                    for combo in itertools.product(*branches):
                        vec={};nodes=[]
                        for costs,branch in combo:vec.update(costs);nodes.append(branch)
                        readingnode={'stock':value,'dispatch':[list(x) for x in dispatch],
                                     'protect':[list(x) for x in prot],'branches':nodes}
                        group_solutions.append((vec,readingnode))
                outcomes.append(group_solutions)
            for combo in itertools.product(*outcomes):
                vec={};read=[]
                for costs,reading in combo:vec.update(costs);read.append(reading)
                yield vec,{'scan':scan,'readings':read}

    best=None
    for vec,policy in node_choices(0,ids,wh,tuple(st for _ in ids),pipe,
                                   c['protection_budget'],c['scan_budget']):
        numerator=sum(weights[j]*vec[j] for j in ids)+c['risk_weight']*W*max(vec.values())
        tie=json.dumps(policy,sort_keys=True,separators=(',',':'))
        cand=(numerator,tie,tuple(vec[j] for j in ids),policy)
        if best is None or cand[:2]<best[:2]:best=cand
    n,_,costs,policy=best;g=math.gcd(n,W)
    return {'scenario_id':c['scenario_id'],
            'posterior':{'indices':list(ids),'weights':[weights[j] for j in ids],'denominator':W},
            'objective':[n//g,W//g],'scenario_costs':list(costs),'policy':policy}

if __name__=='__main__':
    import sys,time
    for p in sys.argv[1:]:
        t=time.monotonic();got=opt(json.load(open(p)))
        print(Path(p).name,'%.3fs'%(time.monotonic()-t),got['objective'],flush=True)
