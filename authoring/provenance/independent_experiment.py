"""Small-case exhaustive oracle in a different representation.

Physical stock is represented as individual units, not expiry buckets. This
oracle enumerates every admissible policy tree; it does not reuse the dynamic
Pareto frontier or import the reference implementation.
"""
import json
import itertools
from math import gcd

def exact_oracle(c):
    K=c['stores']; H=c['horizon']; leads=c['store_leads']
    surviving=[]
    for j,s in enumerate(c['scenarios']):
        if all(s['past_alarm'][t]==o['alarm'] and
            all(min(o['available'][k],s['past_demand'][t][k])==o['sales'][k]
                for k in range(K)) for t,o in enumerate(c['history'])):
            surviving.append(j)
    weights=[c['scenarios'][j]['weight'] for j in surviving];W=sum(weights)
    def enumerate_policies(t,indices,wh,stores,transit):
        if t==H:
            yield (0,)*len(indices),{'end':True}
            return
        spoiled=0
        w=[e for e in wh if e>t];spoiled+=len(wh)-len(w)
        st=[]
        for xs in stores:
            z=[e for e in xs if e>t];spoiled+=len(xs)-len(z);st.append(z)
        future=[]
        for arrival,dest,e in transit:
            if arrival!=t:future.append((arrival,dest,e))
            elif e<=t:spoiled+=1
            elif dest==-1:w.append(e)
            else:st[dest].append(e)
        w.sort();st=[sorted(x) for x in st]
        # Assign each physical warehouse unit to HOLD or a compatible route.
        seen=set()
        for choices in itertools.product(*[[None]+[k for k in range(K) if e>t+leads[k]] for e in w]):
            chosen=[(k,e) for e,k in zip(w,choices) if k is not None]
            if len(chosen)>c['warehouse_capacity']:continue
            trip=tuple(sorted((k,e,chosen.count((k,e))) for k,e in set(chosen)))
            if trip in seen:continue
            seen.add(trip)
            remain=list(w);next_transit=list(future)
            for k,e,q in trip:
                for _ in range(q):remain.remove(e);next_transit.append((t+leads[k],k,e))
            next_transit=tuple(sorted(next_transit));rest_w=tuple(sorted(remain))
            groups={}
            for j in indices:
                s=c['scenarios'][j]
                sale=tuple(min(s['demand'][t][k],len(st[k])) for k in range(K))
                post=tuple(tuple(st[k][sale[k]:]) for k in range(K))
                observation=(sale,s['alarm'][t])
                short=sum(c['lost_cost'][k]*(s['demand'][t][k]-sale[k]) for k in range(K))
                daily=short+c['waste_cost']*spoiled+sum(c['ship_cost'][k]*q for k,e,q in trip)
                daily+=c['holding_cost']*(len(remain)+sum(len(st[k])-sale[k] for k in range(K)))
                if observation not in groups:groups[observation]=[[],post,{}]
                if groups[observation][1]!=post:raise AssertionError('bad information partition')
                groups[observation][0].append(j);groups[observation][2][j]=daily
            blocks=[]
            for ob,(subset,post,offsets) in sorted(groups.items()):
                blocks.append((ob,subset,offsets,list(enumerate_policies(t+1,subset,rest_w,post,next_transit))))
            for picked in itertools.product(*[b[3] for b in blocks]):
                totals={};branches=[]
                for (ob,subset,offsets,_),(subcosts,node) in zip(blocks,picked):
                    totals.update({j:offsets[j]+z for j,z in zip(subset,subcosts)})
                    branches.append({'sales':list(ob[0]),'alarm':ob[1],'node':node})
                yield tuple(totals[j] for j in indices),{'dispatch':[list(z) for z in trip],'branches':branches}
    init_wh=tuple(sorted(e for r in c['init_wh_lots'] for e in [r['expires']]*r['qty']))
    init_store=tuple(tuple(sorted(e for r in rs for e in [r['expires']]*r['qty'])) for rs in c['init_store_lots'])
    init_transit=tuple(sorted((r['arrive'],-1 if r['dest']=='wh' else r['dest'],r['expires'])
                              for r in c.get('init_pipeline',[]) for _ in range(r['qty'])))
    best=None
    for costs,node in enumerate_policies(0,surviving,init_wh,init_store,init_transit):
        value=sum(a*b for a,b in zip(weights,costs))+c['risk_weight']*W*max(costs)
        key=json.dumps(node,sort_keys=True,separators=(',',':'))
        if best is None or (value,key)<best[:2]:best=(value,key,costs,node)
    n,key,costs,node=best
    g=gcd(n,W)
    return {'scenario_id':c['scenario_id'],
            'posterior':{'indices':surviving,'weights':weights,'denominator':W},
            'objective':[n//g,W//g],'scenario_costs':list(costs),'policy':node}
