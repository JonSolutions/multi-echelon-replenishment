"""Independent small-case enumerator; individual stock units, no Pareto pruning.

Use only for author-side tiny validation. Never imported by grading.
"""
import itertools,json
from math import gcd

def exact(case):
    K=case['stores']; H=case['horizon'];leads=case['store_leads']
    ids=[j for j,s in enumerate(case['scenarios']) if all(
        h['alarm']==s['past_alarm'][t] and all(min(h['available'][k],s['past_demand'][t][k])==h['sales'][k]
                                             for k in range(K))
        for t,h in enumerate(case['history']))]
    assert ids;weights=[case['scenarios'][j]['weight'] for j in ids];W=sum(weights)
    unit_wh=tuple(sorted(e for lot in case['init_wh_lots'] for e in [lot['expires']]*lot['qty']))
    unit_st=tuple(tuple(sorted(e for lot in group for e in [lot['expires']]*lot['qty']))
                  for group in case['init_store_lots'])
    unit_pipe=tuple(sorted((x['arrive'],-1 if x['dest']=='wh' else x['dest'],x['expires'],0)
                          for x in case.get('init_pipeline',[]) for _ in range(x['qty'])))

    def rec(t,ids,wh,states,pipe,budget):
        if t==H:
            yield (0,)*len(ids),{'end':True}
            return
        kept_wh=sorted(e for e in wh if e>t)
        dead_wh=len(wh)-len(kept_wh);fixed_arrivals=[[],[]]
        current=[];fut=[]
        for a,k,e,protected in pipe:
            if a!=t:fut.append((a,k,e,protected));continue
            if e<=t:dead_wh+=1
            elif k==-1:kept_wh.append(e)
            else:current.append((k,e,protected))
        kept_wh.sort()
        beginning={};dead={}
        for i,j in enumerate(ids):
            s=case['scenarios'][j];wasted=dead_wh;new=[]
            for k in range(K):
                old=[e for e in states[i][k] if e>t];wasted+=len(states[i][k])-len(old)
                vulnerable=sorted(e for dest,e,pro in current if dest==k and not pro)
                safe=sorted(e for dest,e,pro in current if dest==k and pro)
                shock=min(len(vulnerable),s['arrival_loss'][t][k]);wasted+=shock
                new.append(tuple(sorted(old+vulnerable[shock:]+safe)))
            beginning[j]=tuple(new);dead[j]=wasted
        action_map={}
        for assigns in itertools.product(*(
            [None]+[(k,flag) for k in range(K) if e>t+leads[k] for flag in (0,1)]
            for e in kept_wh)):
            sent=[(k,e,flag) for e,a in zip(kept_wh,assigns) if a is not None for k,flag in [a]]
            used=len(sent);insurance=sum(flag for k,e,flag in sent)
            if used>case['warehouse_capacity'] or insurance>min(case['protection_capacity'],budget):continue
            dispatch={};protect={}
            for k,e,flag in sent:
                dispatch[k,e]=dispatch.get((k,e),0)+1
                if flag:protect[k,e]=protect.get((k,e),0)+1
            x=tuple(sorted((*k,q) for k,q in dispatch.items()));y=tuple(sorted((*k,q) for k,q in protect.items()))
            action_map[x,y]=sent
        for (dispatch,protected),sent in action_map.items():
            remain=list(kept_wh);next_pipe=list(fut)
            for k,e,flag in sent:
                remain.remove(e);next_pipe.append((t+leads[k],k,e,flag))
            next_pipe=tuple(sorted(next_pipe))
            groups={}
            for j in ids:
                s=case['scenarios'][j];post=[];sales=[]
                for k in range(K):
                    n=min(len(beginning[j][k]),s['demand'][t][k]);sales.append(n)
                    post.append(tuple(beginning[j][k][n:]))
                ob=(tuple(sales),s['alarm'][t])
                daily=sum(case['lost_cost'][k]*(s['demand'][t][k]-sales[k]) for k in range(K))
                daily+=sum(case['ship_cost'][k]*q for k,e,q in dispatch)
                daily+=case['protection_cost']*sum(q for k,e,q in protected)
                daily+=case['waste_cost']*dead[j]
                daily+=case['holding_cost']*(len(remain)+sum(len(ls) for ls in post))
                groups.setdefault(ob,[]).append((j,tuple(post),daily))
            blocks=[]
            for ob,entries in sorted(groups.items()):
                subset=tuple(j for j,_,_ in entries)
                sub_st=tuple(st for _,st,_ in entries)
                blocks.append((ob,entries,list(rec(t+1,subset,tuple(remain),sub_st,next_pipe,
                                                  budget-sum(q for k,e,q in protected)))))
            for selection in itertools.product(*(block[2] for block in blocks)):
                costs={};branches=[]
                for (ob,entries,_),(subcost,node) in zip(blocks,selection):
                    for (j,_,daily),extra in zip(entries,subcost):costs[j]=daily+extra
                    branches.append({'sales':list(ob[0]),'alarm':ob[1],'node':node})
                yield tuple(costs[j] for j in ids),{
                    'dispatch':[list(x) for x in dispatch], 'protect':[list(x) for x in protected],
                    'branches':branches}

    root=rec(0,tuple(ids),unit_wh,tuple(unit_st for _ in ids),unit_pipe,case['protection_budget'])
    best=None
    for losses,policy in root:
        numerator=sum(w*c for w,c in zip(weights,losses))+case['risk_weight']*W*max(losses)
        cand=(numerator,json.dumps(policy,sort_keys=True,separators=(',',':')),losses,policy)
        if best is None or cand[:2]<best[:2]:best=cand
    numerator,_,costs,node=best;g=gcd(numerator,W)
    return {'scenario_id':case['scenario_id'],'posterior':{'indices':ids,'weights':weights,'denominator':W},
            'objective':[numerator//g,W//g],'scenario_costs':list(costs),'policy':node}
