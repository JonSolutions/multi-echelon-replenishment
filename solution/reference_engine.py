#!/usr/bin/env python3
import json,sys
class Pipeline:
    def __init__(self): self.r=[]
    def add(self,a,d,q):
        if q: self.r.append((int(a),d,int(q)))
    def arrive(self,t,d):
        hit=0; keep=[]
        for a,x,q in self.r:
            if a==t and x==d: hit+=q
            else: keep.append((a,x,q))
        self.r=keep; return hit
    def future(self,t,d): return sum(q for a,x,q in self.r if x==d and a>t)
    def total(self): return sum(q for _,_,q in self.r)

def simulate_classic(s):
    K=int(s['stores']); T=int(s['horizon']); L0=int(s['supplier_lead'])
    leads=[int(x) for x in s['store_leads']]; Swh=int(s['S_wh']); Sst=[int(x) for x in s['S_store']]
    review=[int(x) for x in s['review_period']]; wcap=int(s['warehouse_capacity']); scap=int(s['supplier_capacity'])
    wh=int(s['init_wh_onhand']); st=[int(x) for x in s['init_store_onhand']]
    demand=[[int(x) for x in r] for r in s['demand']]; bo=[0]*K
    p=Pipeline()
    for r in s.get('init_pipeline',[]): p.add(r['arrive'],'wh' if r['dest']=='wh' else int(r['dest']),r['qty'])
    queue=[(int(r['ready']),i,int(r['qty'])) for i,r in enumerate(s.get('init_supplier_queue',[]))]
    periods=[]; injected=served=0
    for t in range(T):
        wa=p.arrive(t,'wh'); wh+=wa; wo=wh
        sa=[]; so=[]
        for k in range(K):
            a=p.arrive(t,k); sa.append(a); st[k]+=a; so.append(st[k])
        ful=[0]*K
        for k in range(K):
            need=demand[t][k]+bo[k]; f=min(st[k],need); st[k]-=f; bo[k]=need-f; ful[k]=f; served+=f
        req=[0]*K; short=[0]*K
        for k in range(K):
            if t%review[k]==0:
                short[k]=max(0,Sst[k]-(st[k]+p.future(t,k)-bo[k])); req[k]=short[k]
        ranking=sorted(range(K),key=lambda k:(-bo[k],-short[k],k))
        avail=wh; cap=wcap; ship=[0]*K
        for k in ranking:
            q=min(req[k],avail,cap); ship[k]=q; avail-=q; cap-=q
            if q: p.add(t+leads[k],k,q)
        wh=avail
        desired=max(0,Swh-(wh+p.future(t,'wh')))
        queue.append((t,len(queue),desired)); queue.sort(key=lambda x:(x[0],x[1]))
        left=scap; newq=[]
        for ready,seq,q in queue:
            if ready<=t and left:
                send=min(q,left); left-=send; q-=send
                if send: p.add(t+L0,'wh',send); injected+=send
            if q: newq.append((ready,seq,q))
        queue=newq
        periods.append({'t':t,'warehouse':{'onhand_open':wo,'arrivals':wa,'shipped_out':ship,'ordered':desired,'onhand_close':wh},
                        'stores':[{'onhand_open':so[k],'arrivals':sa[k],'demand':demand[t][k],'fulfilled':ful[k],
                                   'backorder':bo[k],'ordered':req[k],'onhand_close':st[k]} for k in range(K)]})
    return {'scenario_id':s['scenario_id'],'periods':periods,'summary':{'total_served':served,'total_backorder_end':sum(bo),'wh_onhand_end':wh,'store_onhand_end':list(st),'in_transit_end':p.total(),'supplier_queue_end':sum(q for _,_,q in queue),'injected':injected}}

def simulate_age(s):
    K = s['stores']; T = s['horizon']
    leads = s['store_leads']; sup_lead = s['supplier_lead']
    review = s['review_period']; levels = s['S_store']; shelf = s['shelf_life']
    lots = [list((int(z['expires']), int(z['qty'])) for z in a)
            for a in ([s['init_wh_lots']] + s['init_store_lots'])]
    shipment = [(int(r['arrive']), 0 if r['dest']=='wh' else int(r['dest']) + 1,
                 int(r['expires']), int(r['qty'])) for r in s.get('init_pipeline', [])]
    sup_queue = [(int(x['ready']), i, int(x['qty'])) for i,x in enumerate(s.get('init_supplier_queue', []))]
    store_queue = [[] for _ in range(K)]
    bo = [0] * K
    rows = []
    def qty(ls): return sum(q for _,q in ls)
    def prune(loc,t):
        expired = sum(q for e,q in lots[loc] if e <= t)
        lots[loc][:] = [(e,q) for e,q in lots[loc] if e > t and q > 0]
        return expired
    def take(loc,n,earliest):
        sent=[]; remain=n
        for expiry,q in sorted(lots[loc]):
            if expiry <= earliest or remain<=0: continue
            z=min(q,remain); remain-=z
            if z:sent.append((expiry,z))
        for expiry,z in sent:
            for j,(e,q) in enumerate(lots[loc]):
                if e==expiry and q:
                    zz=min(q,z); lots[loc][j]=(e,q-zz); z-=zz
                    if not z: break
        lots[loc][:]=[(e,q) for e,q in lots[loc] if q]
        return sent
    for t in range(T):
        ex=[prune(i,t) for i in range(K+1)]
        a=[0]*(K+1); remaining=[]
        for arrival,d,expiry,q in shipment:
            if arrival == t:
                if expiry <= t: ex[d]+=q
                else: lots[d].append((expiry,q)); a[d]+=q
            else: remaining.append((arrival,d,expiry,q))
        shipment=remaining
        opening=[qty(ls) for ls in lots]
        filled=[0]*K
        for k in range(K):
            need=bo[k] + int(s['demand'][t][k])
            parts=take(k+1,need,t)
            filled[k]=sum(q for _,q in parts)
            bo[k]=need-filled[k]
        requested=[0]*K; shortage=[0]*K
        for k in range(K):
            if t % review[k]: continue
            date=t+leads[k]
            eligible= sum(q for e,q in lots[k+1] if e>date)
            eligible += sum(q for arrival,d,e,q in shipment if d==k+1 and arrival>t and e>max(arrival,date))
            outstanding=sum(q for _,_,q in store_queue[k])
            position=eligible+outstanding-bo[k]
            shortage[k]=max(0,levels[k]-position)
            requested[k]=shortage[k]
            if requested[k]:store_queue[k].append((t,len(store_queue[k]),requested[k]))
        shipped=[0]*K; capacity=s['warehouse_capacity']
        priority=lambda k:(min((ready for ready,_,q in store_queue[k] if q),default=T+t+1),-bo[k],-shortage[k],k)
        for k in sorted(range(K),key=priority):
            want=sum(q for _,_,q in store_queue[k]); ifsend=min(want,capacity)
            if ifsend<=0:continue
            picked=take(0,ifsend,t+leads[k]); realized=sum(q for _,q in picked)
            shipped[k]=realized;capacity-=realized
            for e,q in picked:shipment.append((t+leads[k],k+1,e,q))
            rem=realized; newer=[]
            for ready,seq,q in store_queue[k]:
                used=min(q,rem); q-=used; rem-=used
                if q:newer.append((ready,seq,q))
            store_queue[k]=newer
        wh_remaining=qty(lots[0]); pending_store=[sum(q for _,_,q in x) for x in store_queue]
        future_supplier=sum(q for arrival,d,e,q in shipment if d==0 and arrival>t and e>arrival)
        sup_pending=sum(q for _,_,q in sup_queue)
        usable_wh=sum(q for e,q in lots[0] if e>t+sup_lead)
        desired=max(0,int(s['S_wh'])-(usable_wh+future_supplier+sup_pending))
        if desired: sup_queue.append((t,len(sup_queue),desired))
        sup_queue.sort(key=lambda x:(x[0],x[1])); left=s['supplier_capacity']; carried=[]
        for ready,seq,q in sup_queue:
            if ready<=t and left:
                send=min(q,left);left-=send;q-=send
                if send:shipment.append((t+sup_lead,0,t+sup_lead+shelf,send))
            if q:carried.append((ready,seq,q))
        sup_queue=carried
        rows.append({'t':t,'warehouse':{'onhand_open':opening[0],'arrivals':a[0],
                  'expired':ex[0], 'shipped_out':shipped,'ordered':desired,
                  'onhand_close':wh_remaining,'pending_store_orders':pending_store,
                  'supplier_pending':sum(q for _,_,q in sup_queue)},
                'stores':[{'onhand_open':opening[k+1], 'arrivals':a[k+1],
                  'expired':ex[k+1],'demand':s['demand'][t][k],
                  'fulfilled':filled[k],'backorder':bo[k],'ordered':requested[k],
                  'onhand_close':qty(lots[k+1]),'pending':pending_store[k]}
                  for k in range(K)]})
    return {'scenario_id':s['scenario_id'],'periods':rows}


# Decision optimization for the scenario-based, sale-censored cold-chain experiment.
# Embedded in the reference solution by the authoring build script. Standard library only.
import json
from itertools import product
from functools import lru_cache
from math import gcd

def _canon_lots(items):
    bins = {}
    for e, q in items:
        if q > 0: bins[int(e)] = bins.get(int(e), 0) + int(q)
    return tuple(sorted((e,q) for e,q in bins.items() if q))

def _canon_shipments(items):
    bins={}
    for t,d,e,q in items:
        if q>0:
            key=(int(t),int(d),int(e)); bins[key]=bins.get(key,0)+int(q)
    return tuple(sorted((*k,q) for k,q in bins.items() if q))

def _observe_stock(lots, at):
    kept=[(e,q) for e,q in lots if e>at]
    return _canon_lots(kept), sum(q for e,q in lots if e<=at)

def _take_stock(lots,n):
    out=[];left=n
    for e,q in lots:
        v=min(q,left);left-=v
        if q>v:out.append((e,q-v))
    return tuple(out)

def _policy_key(node):
    return json.dumps(node,sort_keys=True,separators=(',',':'))

def _posterior(case):
    observations=case['history']; candidates=[]
    for j,s in enumerate(case['scenarios']):
        ok=True
        for t,h in enumerate(observations):
            if s['past_alarm'][t]!=h['alarm'] or any(
                min(h['available'][k],s['past_demand'][t][k])!=h['sales'][k]
                for k in range(case['stores'])):
                ok=False;break
        if ok:candidates.append(j)
    if not candidates:raise ValueError('valid experiment must retain a scenario')
    weights=tuple(case['scenarios'][j]['weight'] for j in candidates)
    return tuple(candidates),weights

def simulate_experiment(case):
    K=case['stores']; H=case['horizon']; lead=case['store_leads']
    selected,weights=_posterior(case)
    probs={j:case['scenarios'][j]['weight'] for j in selected}
    init_w=_canon_lots((x['expires'],x['qty']) for x in case['init_wh_lots'])
    init_st=tuple(_canon_lots((x['expires'],x['qty']) for x in group) for group in case['init_store_lots'])
    init_pipe=_canon_shipments((x['arrive'], -1 if x['dest']=='wh' else x['dest'],x['expires'],x['qty'])
                                for x in case.get('init_pipeline',[]))
    capacity=case['warehouse_capacity']; shortage=case['lost_cost']; ship_cost=case['ship_cost']
    holding=case['holding_cost']; waste_cost=case['waste_cost'];risk=case['risk_weight']
    total_weight=sum(weights)

    def pareto_add(front,loss,node):
        prior=front.get(loss)
        if prior is not None:
            if _policy_key(node)<_policy_key(prior):front[loss]=node
            return
        for p in front:
            if all(x<=y for x,y in zip(p,loss)):return
        for p in list(front):
            if all(x<=y for x,y in zip(loss,p)):del front[p]
        front[loss]=node

    def actions(warehouse,t):
        choices=[]
        for e,n in warehouse:
            valid=[k for k in range(K) if e>t+lead[k]]
            for k in valid:choices.append((k,e,n))
        # Quantity assignments have a single canonical representation for each
        # destination/expiry pair. This is an implementation search choice,
        # not a public API constraint.
        rows=[]
        by_expiry={e:n for e,n in warehouse}
        used={e:0 for e in by_expiry}
        def rec(i,c,left):
            if i==len(choices):
                rows.append(tuple((k,e,q) for k,e,q in c if q));return
            k,e,n=choices[i]
            m=min(left,by_expiry[e]-used[e]);
            for q in range(m+1):
                used[e]+=q
                rec(i+1,c+[(k,e,q)],left-q)
                used[e]-=q
        rec(0,[],capacity)
        return rows

    @lru_cache(None)
    def solve(t,which,warehouse,store,pipe):
        if t==H:
            return {(0,)*len(which):{'end':True}}
        warehouse,unused=_observe_stock(warehouse,t)
        expired_w=unused
        store0=[];expired_s=0
        for ls in store:
            kept,exp=_observe_stock(ls,t);store0.append(kept);expired_s+=exp
        future=[]
        for at,d,e,q in pipe:
            if at==t:
                if e<=t:
                    if d==-1:expired_w+=q
                    else:expired_s+=q
                elif d==-1:warehouse=_canon_lots(warehouse+((e,q),))
                else:store0[d]=_canon_lots(store0[d]+((e,q),))
            else:future.append((at,d,e,q))
        expired=expired_w+expired_s
        base=waste_cost*expired
        ans={}
        for action in actions(warehouse,t):
            qty_by_expiry={e:0 for e,q in warehouse}
            transit=list(future)
            travel=0
            for k,e,q in action:
                qty_by_expiry[e]+=q
                transit.append((t+lead[k],k,e,q));travel+=q*ship_cost[k]
            next_w=_canon_lots((e,q-qty_by_expiry[e]) for e,q in warehouse)
            next_pipe=_canon_shipments(transit)
            hold=holding*(sum(q for e,q in next_w)+sum(q for ls in store0 for e,q in ls))
            groups={}
            for j in which:
                s=case['scenarios'][j]
                demand=s['demand'][t]
                sales=tuple(min(sum(q for e,q in store0[k]), demand[k]) for k in range(K))
                observation=(sales,s['alarm'][t])
                next_store=tuple(_take_stock(store0[k],sales[k]) for k in range(K))
                missed=sum(shortage[k]*(demand[k]-sales[k]) for k in range(K))
                delta=base+travel+hold-holding*sum(sales)+missed
                if observation not in groups:
                    groups[observation]=[[],next_store,{}]
                groups[observation][0].append(j)
                groups[observation][2][j]=delta
                if next_store !=groups[observation][1]:
                    raise AssertionError('same sale observation implies same physical store state')
            group_items=sorted(groups.items(),key=lambda kv:kv[0])
            child_fronts=[]
            for (sales,alarm),(indices,next_store,delta) in group_items:
                idx=tuple(indices)
                sub=solve(t+1,idx,next_w,next_store,next_pipe)
                child_fronts.append((sales,alarm,idx,delta,sub))
            for combination in product(*[list(x[4].items()) for x in child_fronts]):
                incurred={}
                branches=[]
                for (sales,alarm,idx,delta,_), (child_cost,child_policy) in zip(child_fronts,combination):
                    for j,v in zip(idx,child_cost):incurred[j]=delta[j]+v
                    branches.append({'sales':list(sales),'alarm':alarm,'node':child_policy})
                loss=tuple(incurred[j] for j in which)
                node={'dispatch':[list(a) for a in sorted(action)],'branches':branches}
                pareto_add(ans,loss,node)
        return ans

    frontier=solve(0,selected,init_w,init_st,init_pipe)
    best=None
    for costs,node in frontier.items():
        numerator=sum(probs[j]*v for j,v in zip(selected,costs)) + risk*total_weight*max(costs)
        cand=(numerator,_policy_key(node),costs,node)
        if best is None or cand[:2]<best[:2]:best=cand
    numerator,_,costs,node=best
    g=gcd(numerator,total_weight)
    return {
        'scenario_id':case['scenario_id'],
        'posterior':{'indices':list(selected),'weights':list(weights),'denominator':total_weight},
        'objective':[numerator//g,total_weight//g],
        'scenario_costs':list(costs),
        'policy':node
    }


# Optional insulated-carrier experiment. Kept separate from the legacy
# deterministic ledgers and the original adaptive contract.
def simulate_cold_experiment(case):
    K=case['stores']; H=case['horizon']; leads=case['store_leads']
    selected,weights=_posterior(case)
    W=sum(weights); weight_by_id={j:case['scenarios'][j]['weight'] for j in selected}
    start_wh=_canon_lots((r['expires'],r['qty']) for r in case['init_wh_lots'])
    start_st=tuple(_canon_lots((r['expires'],r['qty']) for r in group) for group in case['init_store_lots'])
    # Pipeline tuples: arrival, destination, expiry, quantity, insulated bit.
    def pipe_canon(records):
        counts={}
        for a,k,e,p,q in records:
            if q:
                key=(a,k,e,p);counts[key]=counts.get(key,0)+q
        return tuple(sorted((*key,qty) for key,qty in counts.items()))
    # Canonical 5-tuple order is (arrival, destination, expiry, protection, qty).
    start_pipe=pipe_canon((r['arrive'],-1 if r['dest']=='wh' else r['dest'],r['expires'],0,r['qty'])
                           for r in case.get('init_pipeline',[]))
    budget=case['protection_budget']; day_limit=case['protection_capacity']
    prot_cost=case['protection_cost']; cap=case['warehouse_capacity']
    shortage=case['lost_cost']; transport=case['ship_cost']
    hold=case['holding_cost']; waste=case['waste_cost'];risk=case['risk_weight']

    @lru_cache(None)
    def actions(wh,t,remaining):
        units=[e for e,q in wh for _ in range(q)]
        out=set()
        def go(i,alloc,protected):
            if i==len(units):
                reg={};ins={}
                for k,e,flag in alloc:
                    d=ins if flag else reg;d[k,e]=d.get((k,e),0)+1
                shipped={}
                for x,d in ((reg,0),(ins,1)):
                    for key,v in x.items():shipped[key]=shipped.get(key,0)+v
                out.add((tuple(sorted((*k,q) for k,q in shipped.items())),
                         tuple(sorted((*k,q) for k,q in ins.items()))))
                return
            go(i+1,alloc,protected)
            if len(alloc)>=cap:return
            e=units[i]
            for k in range(K):
                if e<=t+leads[k]:continue
                go(i+1,alloc+((k,e,0),),protected)
                if protected<min(day_limit,remaining):
                    go(i+1,alloc+((k,e,1),),protected+1)
        go(0,(),0)
        return tuple(sorted(out))

    def pareto(front,vec,policy):
        if vec in front:
            if _policy_key(policy)<_policy_key(front[vec]):front[vec]=policy
            return
        if any(all(a<=b for a,b in zip(other,vec)) for other in front):return
        for other in list(front):
            if all(a<=b for a,b in zip(vec,other)):del front[other]
        front[vec]=policy

    @lru_cache(None)
    def solve(t,ids,wh,store_states,pipe,remaining):
        if t==H:return {(0,)*len(ids):{'end':True}}
        # Warehouse is always public and shared, but the stock surviving at
        # each store need not be the same within one observable history.
        wh,spoiled_warehouse=_observe_stock(wh,t)
        unprotected=[[] for _ in range(K)];protected=[[] for _ in range(K)]
        expired_arrivals=0; future=[]
        for a,k,e,p,q in pipe:
            if a==t:
                if e<=t:expired_arrivals+=q
                elif k==-1:wh=_canon_lots(wh+((e,q),))
                else:(protected if p else unprotected)[k].append((e,q))
            else:future.append((a,k,e,p,q))
        arrivals=(tuple(_canon_lots(x) for x in unprotected),
                  tuple(_canon_lots(x) for x in protected))
        # Damage is a latent arrival-day event. It destroys FEFO units among
        # this day's *unprotected arrivals*, not already held store stock.
        opening={}; spoiled={}
        for index,j in enumerate(ids):
            own=store_states[index];parts=[]; loss=spoiled_warehouse+expired_arrivals
            s=case['scenarios'][j]
            for k in range(K):
                old,expire=_observe_stock(own[k],t);loss+=expire
                vulnerable=arrivals[0][k]; safe=arrivals[1][k]
                damage=min(s['arrival_loss'][t][k],sum(q for _,q in vulnerable))
                loss+=damage
                after_damage=_take_stock(vulnerable,damage)
                parts.append(_canon_lots(old+after_damage+safe))
            opening[j]=tuple(parts);spoiled[j]=loss
        answer={}
        for dispatch,protect in actions(wh,t,remaining):
            used={e:0 for e,_ in wh}
            transit=list(future);spent=sum(q for _,_,q in protect)
            for k,e,q in dispatch:used[e]+=q
            for k,e,q in protect:
                transit.append((t+leads[k],k,e,1,q))
            insulated={(k,e):q for k,e,q in protect}
            for k,e,q in dispatch:
                ordinary=q-insulated.get((k,e),0)
                if ordinary:transit.append((t+leads[k],k,e,0,ordinary))
            next_pipe=pipe_canon(transit)
            next_wh=_canon_lots((e,n-used[e]) for e,n in wh)
            freight=sum(transport[k]*q for k,e,q in dispatch)+prot_cost*spent
            groups={}
            for j in ids:
                s=case['scenarios'][j];d=s['demand'][t]; st=opening[j]
                sales=tuple(min(d[k],sum(q for _,q in st[k])) for k in range(K))
                next_store=tuple(_take_stock(st[k],sales[k]) for k in range(K))
                ob=(sales,s['alarm'][t])
                missed=sum(shortage[k]*(d[k]-sales[k]) for k in range(K))
                remaining_stock=sum(q for _,q in next_wh)+sum(q for ls in next_store for _,q in ls)
                delta=waste*spoiled[j]+freight+hold*remaining_stock+missed
                groups.setdefault(ob,[]).append((j,next_store,delta))
            blocks=[]
            for (sales,alarm),entries in sorted(groups.items()):
                subids=tuple(j for j,st,v in entries)
                subst=tuple(st for j,st,v in entries)
                offsets={j:v for j,st,v in entries}
                child=solve(t+1,subids,next_wh,subst,next_pipe,remaining-spent)
                blocks.append((sales,alarm,subids,offsets,child))
            for combination in product(*(list(b[4].items()) for b in blocks)):
                cost_by_id={};branches=[]
                for (sales,alarm,subids,offsets,_),(costs,child_node) in zip(blocks,combination):
                    for j,c in zip(subids,costs):cost_by_id[j]=offsets[j]+c
                    branches.append({'sales':list(sales),'alarm':alarm,'node':child_node})
                vec=tuple(cost_by_id[j] for j in ids)
                node={'dispatch':[list(x) for x in dispatch],
                      'protect':[list(x) for x in protect], 'branches':branches}
                pareto(answer,vec,node)
        return answer

    start_states=tuple(start_st for _ in selected)
    frontier=solve(0,selected,start_wh,start_states,start_pipe,budget)
    best=None
    for costs,node in frontier.items():
        numerator=sum(weight_by_id[j]*v for j,v in zip(selected,costs))+risk*W*max(costs)
        cand=(numerator,_policy_key(node),costs,node)
        if best is None or cand[:2]<best[:2]:best=cand
    n,_,costs,node=best;g=gcd(n,W)
    return {'scenario_id':case['scenario_id'],
            'posterior':{'indices':list(selected),'weights':list(weights),'denominator':W},
            'objective':[n//g,W//g],'scenario_costs':list(costs),'policy':node}


# Development source for the optional quality-inspection mode. The same function
# is embedded in solution/reference_engine.py for the single-file artifact.
def simulate_inspection_experiment(case):
    """Exact finite-horizon policy over pre-dispatch inventory inspections.

    Scanner choices precede warehouse dispatch. A reading splits a belief node
    before decisions; censored sales and alarms split the resulting node later.
    Non-dominated vectors retain the whole-horizon coupled risk objective.
    """
    K=case['stores'];H=case['horizon'];leads=case['store_leads']
    ids,weights=_posterior(case);W=sum(weights)
    weights_map={j:case['scenarios'][j]['weight'] for j in ids}
    init_wh=_canon_lots((z['expires'],z['qty']) for z in case['init_wh_lots'])
    init_st=tuple(_canon_lots((z['expires'],z['qty']) for z in group)
                  for group in case['init_store_lots'])
    def pipe_norm(rows):
        d={}
        for a,k,e,p,q in rows:
            if q:d[a,k,e,p]=d.get((a,k,e,p),0)+q
        return tuple(sorted((*key,v) for key,v in d.items() if v))
    init_pipe=pipe_norm((z['arrive'],-1 if z['dest']=='wh' else z['dest'],z['expires'],0,z['qty'])
                        for z in case.get('init_pipeline',[]))
    cap=case['warehouse_capacity'];protday=case['protection_capacity']
    lcost=case['lost_cost'];shipcost=case['ship_cost']
    holding=case['holding_cost'];waste=case['waste_cost']
    protcost=case['protection_cost'];scancost=case['scan_cost'];risk=case['risk_weight']

    @lru_cache(None)
    def choices(warehouse,t,protleft):
        # Enumerate unique quantities rather than nominally distinct identical units.
        bins=tuple((e,n) for e,n in warehouse if e>t)
        targets=tuple((k,e,n) for e,n in bins for k in range(K) if e>t+leads[k])
        avail={e:n for e,n in bins};used={e:0 for e,n in bins}
        result=set()
        def rec(i,chosen,safe,total,insulated):
            if i==len(targets):
                result.add((tuple(chosen),tuple(safe)));return
            k,e,n=targets[i]
            upto=min(cap-total,avail[e]-used[e])
            for q in range(upto+1):
                used[e]+=q
                # For each dispatched amount, pick how many units are protected.
                for pq in range(min(q,protday-insulated,protleft-insulated)+1):
                    rec(i+1,chosen+(((k,e,q),) if q else ()),
                        safe+(((k,e,pq),) if pq else ()),total+q,insulated+pq)
                used[e]-=q
        rec(0,(),(),0,0)
        return tuple(sorted(result))

    def pareto(front,costs,node):
        p=front.get(costs)
        key=_policy_key(node)
        if p is not None:
            if key<_policy_key(p):front[costs]=node
            return
        if any(all(a<=b for a,b in zip(existing,costs)) for existing in front):return
        for v in list(front):
            if all(a<=b for a,b in zip(costs,v)):del front[v]
        front[costs]=node

    @lru_cache(None)
    def solve(t,subset,warehouse,scenario_stores,pipe,protection_left,scan_left):
        if t==H:return {(0,)*len(subset):{'end':True}}
        # Start-of-day expiry and receipt occurs BEFORE the inspection choice.
        wa=dict((e,q) for e,q in warehouse if e>t)
        wast_wh=sum(q for e,q in warehouse if e<=t)
        arrivals=[[] for _ in range(K)];safe_arrivals=[[] for _ in range(K)]
        pending=[]
        for a,k,e,p,q in pipe:
            if a!=t:pending.append((a,k,e,p,q))
            elif e<=t:wast_wh+=q
            elif k==-1:wa[e]=wa.get(e,0)+q
            elif p:safe_arrivals[k].append((e,q))
            else:arrivals[k].append((e,q))
        opened=[];spoiled=[]
        for index,j in enumerate(subset):
            sc=case['scenarios'][j]
            st=[];loss=wast_wh
            for k in range(K):
                old=scenario_stores[index][k]
                x=dict((e,q) for e,q in old if e>t)
                loss+=sum(q for e,q in old if e<=t)
                u=dict(_canon_lots(arrivals[k]))
                n=min(sc['arrival_loss'][t][k],sum(u.values()))
                loss+=n
                for e in sorted(u):
                    r=min(n,u[e]);u[e]-=r;n-=r
                for src in (u,dict(_canon_lots(safe_arrivals[k]))):
                    for e,q in src.items():x[e]=x.get(e,0)+q
                st.append(_canon_lots(x.items()))
            opened.append(tuple(st));spoiled.append(loss)
        wh=_canon_lots(wa.items());pending=tuple(pending)
        scan_choices=(-1,)+tuple(range(K)) if scan_left>0 else (-1,)
        answer={}
        for scan in scan_choices:
            reading_groups={}
            for index,j in enumerate(subset):
                value=None if scan==-1 else sum(q for e,q in opened[index][scan])
                reading_groups.setdefault(value,[]).append((j,opened[index],spoiled[index]))
            readings=[]
            for stock,rows in sorted(reading_groups.items(),key=lambda z:-1 if z[0] is None else z[0]):
                subids=tuple(j for j,st,damage in rows)
                substore=tuple(st for j,st,damage in rows)
                group_waste={j:damage for j,st,damage in rows}
                front={}
                for dispatch,protect in choices(wh,t,protection_left):
                    drawn={e:0 for e,q in wh}
                    for k,e,q in dispatch:drawn[e]+=q
                    new_wh=_canon_lots((e,q-drawn[e]) for e,q in wh)
                    insulated={(k,e):q for k,e,q in protect}
                    new_pipe=list(pending)
                    for k,e,q in dispatch:
                        safe=insulated.get((k,e),0)
                        if safe:new_pipe.append((t+leads[k],k,e,1,safe))
                        if q-safe:new_pipe.append((t+leads[k],k,e,0,q-safe))
                    new_pipe=pipe_norm(new_pipe)
                    used_prot=sum(x[2] for x in protect)
                    freight=sum(shipcost[k]*q for k,e,q in dispatch)+protcost*used_prot
                    groups={}
                    for j,st,damage in rows:
                        sc=case['scenarios'][j]
                        demand=sc['demand'][t]
                        sales=tuple(min(demand[k],sum(q for e,q in st[k])) for k in range(K))
                        after=tuple(_take_stock(st[k],sales[k]) for k in range(K))
                        lost=sum(lcost[k]*(demand[k]-sales[k]) for k in range(K))
                        held=sum(q for e,q in new_wh)+sum(q for lots in after for e,q in lots)
                        delta=waste*damage+freight+holding*held+lost
                        obs=(sales,sc['alarm'][t]);groups.setdefault(obs,[]).append((j,after,delta))
                    blocks=[]
                    for (sales,alarm),entries in sorted(groups.items()):
                        ci=tuple(j for j,st,c in entries)
                        cs=tuple(st for j,st,c in entries)
                        increments={j:c for j,st,c in entries}
                        next_front=solve(t+1,ci,new_wh,cs,new_pipe,protection_left-used_prot,scan_left-(scan!=-1))
                        blocks.append((sales,alarm,ci,increments,next_front))
                    for combo in product(*(list(b[4].items()) for b in blocks)):
                        vec_by_id={};branches=[]
                        for (sales,alarm,ci,deltas,_),(costs,child) in zip(blocks,combo):
                            for j,c in zip(ci,costs):vec_by_id[j]=deltas[j]+c
                            branches.append({'sales':list(sales),'alarm':alarm,'node':child})
                        vec=tuple(vec_by_id[j] for j in subids)
                        reading={'stock':stock,'dispatch':[list(x) for x in dispatch],
                                 'protect':[list(x) for x in protect],'branches':branches}
                        pareto(front,vec,reading)
                readings.append((stock,subids,front))
            for combination in product(*(list(row[2].items()) for row in readings)):
                all_cost={};read_nodes=[]
                for (_,subids,_),(costs,readnode) in zip(readings,combination):
                    for j,v in zip(subids,costs):all_cost[j]=v+(scancost if scan!=-1 else 0)
                    read_nodes.append(readnode)
                node={'scan':scan,'readings':read_nodes}
                vec=tuple(all_cost[j] for j in subset)
                pareto(answer,vec,node)
        return answer

    frontier=solve(0,ids,init_wh,tuple(init_st for _ in ids),init_pipe,
                   case['protection_budget'],case['scan_budget'])
    best=None
    for costs,node in frontier.items():
        objective=sum(weights_map[j]*v for j,v in zip(ids,costs))+risk*W*max(costs)
        cand=(objective,_policy_key(node),costs,node)
        if best is None or cand[:2]<best[:2]:best=cand
    assert best is not None
    n,_,costs,node=best;g=gcd(n,W)
    return {'scenario_id':case['scenario_id'],
            'posterior':{'indices':list(ids),'weights':list(weights),'denominator':W},
            'objective':[n//g,W//g],'scenario_costs':list(costs),'policy':node}



def simulate_batch_assay_experiment(case):
    """Exact policy search for warehouse-batch assays with destructive sampling.

    Warehouse batch identity is intentionally retained even when lots share an
    expiry. An assay choice is common to the current information set, removes
    one unit from the selected batch, reveals the scenario's batch grade, and
    only then may dispatch/protection depend on that grade.
    """
    K=case['stores'];H=case['horizon'];leads=tuple(case['store_leads'])
    ids,weights=_posterior(case);W=sum(weights)
    weight_by_id={j:case['scenarios'][j]['weight'] for j in ids}
    cap=case['warehouse_capacity'];protday=case['protection_capacity']
    lcost=tuple(case['lost_cost']);shipcost=tuple(case['ship_cost'])
    holding=case['holding_cost'];waste=case['waste_cost'];protcost=case['protection_cost']
    assaycost=case['assay_cost'];risk=case['risk_weight']

    def wh_norm(rows):
        d={}
        for b,e,q in rows:
            if q>0:d[str(b),int(e)]=d.get((str(b),int(e)),0)+int(q)
        return tuple(sorted((b,e,q) for (b,e),q in d.items() if q))
    def store_norm(rows):
        return _canon_lots(rows)
    def pipe_norm(rows):
        d={}
        for a,k,b,e,p,q in rows:
            if q>0:d[int(a),int(k),str(b),int(e),int(p)]=d.get((int(a),int(k),str(b),int(e),int(p)),0)+int(q)
        return tuple(sorted((*key,q) for key,q in d.items() if q))

    init_wh=wh_norm((z['batch'],z['expires'],z['qty']) for z in case['init_wh_lots'])
    init_st=tuple(store_norm((z['expires'],z['qty']) for z in grp) for grp in case['init_store_lots'])
    init_pipe=pipe_norm((z['arrive'],-1 if z['dest']=='wh' else z['dest'],z.get('batch','_store'),z['expires'],0,z['qty'])
                        for z in case.get('init_pipeline',[]))

    @lru_cache(None)
    def choices(warehouse,t,protleft):
        # Identity is (batch, expiry); quantities of the same identity are merged.
        targets=tuple((k,b,e,q) for b,e,q in warehouse for k in range(K) if e>t+leads[k])
        avail={(b,e):q for b,e,q in warehouse}; used={(b,e):0 for b,e,q in warehouse}
        out=set()
        def rec(i,disp,prot,total,pused):
            if i==len(targets):
                out.add((tuple(disp),tuple(prot)));return
            k,b,e,n=targets[i];m=min(cap-total,avail[b,e]-used[b,e])
            for q in range(m+1):
                used[b,e]+=q
                for pq in range(min(q,protday-pused,protleft-pused)+1):
                    rec(i+1,disp+(((k,b,e,q),) if q else ()),prot+(((k,b,e,pq),) if pq else ()),total+q,pused+pq)
                used[b,e]-=q
        rec(0,(),(),0,0)
        return tuple(sorted(out))

    def pareto(front,costs,node):
        old=front.get(costs); key=_policy_key(node)
        if old is not None:
            if key<_policy_key(old):front[costs]=node
            return
        if any(all(a<=b for a,b in zip(v,costs)) for v in front):return
        for v in list(front):
            if all(a<=b for a,b in zip(costs,v)):del front[v]
        front[costs]=node

    def sample_one(warehouse,batch):
        rows=[list(x) for x in warehouse]
        idx=None
        best=None
        for i,(b,e,q) in enumerate(rows):
            if b==batch and q>0 and (best is None or e<best):idx=i;best=e
        if idx is None:return None
        rows[idx][2]-=1
        return wh_norm(rows)

    @lru_cache(None)
    def solve(t,subset,warehouse,scenario_stores,pipe,prot_left,assay_left):
        if t==H:return {(0,)*len(subset):{'end':True}}
        # Start-of-day expiry and arrivals. Warehouse retains batch identity;
        # stores only need expiry identity after arrival.
        whd={(b,e):q for b,e,q in warehouse if e>t}
        warehouse_waste=sum(q for b,e,q in warehouse if e<=t)
        vulnerable=[[] for _ in range(K)];safe=[[] for _ in range(K)];pending=[]
        for a,k,b,e,p,q in pipe:
            if a!=t:pending.append((a,k,b,e,p,q))
            elif e<=t:warehouse_waste+=q
            elif k==-1:whd[b,e]=whd.get((b,e),0)+q
            else:(safe if p else vulnerable)[k].append((e,q))
        opened=[];spoiled=[]
        for pos,j in enumerate(subset):
            sc=case['scenarios'][j]; rows=[];loss=warehouse_waste
            for k in range(K):
                old=scenario_stores[pos][k]
                local={e:q for e,q in old if e>t};loss+=sum(q for e,q in old if e<=t)
                u=dict(store_norm(vulnerable[k]));shock=min(sc['arrival_loss'][t][k],sum(u.values()));loss+=shock
                left=shock
                for e in sorted(u):
                    z=min(u[e],left);u[e]-=z;left-=z
                for src in (u,dict(store_norm(safe[k]))):
                    for e,q in src.items():local[e]=local.get(e,0)+q
                rows.append(store_norm(local.items()))
            opened.append(tuple(rows));spoiled.append(loss)
        wh=wh_norm((b,e,q) for (b,e),q in whd.items());pending=tuple(pending)
        assay_choices=(-1,)+tuple(sorted({b for b,e,q in wh if q>0})) if assay_left>0 else (-1,)
        answer={}
        for assay in assay_choices:
            sampled_wh=wh if assay==-1 else sample_one(wh,assay)
            if sampled_wh is None:continue
            groups={}
            for pos,j in enumerate(subset):
                grade=None if assay==-1 else int(case['scenarios'][j]['batch_grade'][assay])
                groups.setdefault(grade,[]).append((j,opened[pos],spoiled[pos]))
            reading_rows=[]
            for grade,rows in sorted(groups.items(),key=lambda z:-1 if z[0] is None else z[0]):
                subids=tuple(j for j,st,dam in rows); front={}
                for dispatch,protect in choices(sampled_wh,t,prot_left):
                    drawn={(b,e):0 for b,e,q in sampled_wh}
                    for k,b,e,q in dispatch:drawn[b,e]+=q
                    new_wh=wh_norm((b,e,q-drawn[b,e]) for b,e,q in sampled_wh)
                    insured={(k,b,e):q for k,b,e,q in protect}
                    new_pipe=list(pending)
                    for k,b,e,q in dispatch:
                        pq=insured.get((k,b,e),0)
                        if pq:new_pipe.append((t+leads[k],k,b,e,1,pq))
                        if q-pq:new_pipe.append((t+leads[k],k,b,e,0,q-pq))
                    new_pipe=pipe_norm(new_pipe);pused=sum(x[3] for x in protect)
                    freight=sum(shipcost[k]*q for k,b,e,q in dispatch)+protcost*pused
                    obs_groups={}
                    for j,st,damage in rows:
                        sc=case['scenarios'][j];dem=sc['demand'][t]
                        sales=[];after=[];lost=0
                        for k in range(K):
                            ld=dict(st[k]);v=min(dem[k],sum(ld.values()));sales.append(v);lost+=lcost[k]*(dem[k]-v)
                            left=v
                            for e in sorted(ld):
                                z=min(left,ld[e]);ld[e]-=z;left-=z
                            after.append(store_norm(ld.items()))
                        hold=holding*(sum(q for b,e,q in new_wh)+sum(q for ss in after for e,q in ss))
                        inc=waste*damage+freight+hold+lost
                        obs=(tuple(sales),sc['alarm'][t]);obs_groups.setdefault(obs,[]).append((j,tuple(after),inc))
                    blocks=[]
                    for (sales,alarm),entries in sorted(obs_groups.items()):
                        ci=tuple(j for j,st,c in entries);cs=tuple(st for j,st,c in entries);delta={j:c for j,st,c in entries}
                        nxt=solve(t+1,ci,new_wh,cs,new_pipe,prot_left-pused,assay_left-(assay!=-1))
                        blocks.append((sales,alarm,ci,delta,nxt))
                    for combo in product(*(list(b[4].items()) for b in blocks)):
                        cv={};branches=[]
                        for (sales,alarm,ci,delta,_),(costs,child) in zip(blocks,combo):
                            for j,c in zip(ci,costs):cv[j]=delta[j]+c
                            branches.append({'sales':list(sales),'alarm':alarm,'node':child})
                        vec=tuple(cv[j] for j in subids)
                        rd={'grade':grade,'dispatch':[list(x) for x in dispatch],'protect':[list(x) for x in protect],'branches':branches}
                        pareto(front,vec,rd)
                reading_rows.append((grade,subids,front))
            for combo in product(*(list(x[2].items()) for x in reading_rows)):
                cv={};reads=[]
                for (_,subids,_),(costs,node) in zip(reading_rows,combo):
                    for j,v in zip(subids,costs):cv[j]=v+(assaycost if assay!=-1 else 0)
                    reads.append(node)
                node={'assay':assay,'readings':reads};vec=tuple(cv[j] for j in subset);pareto(answer,vec,node)
        return answer

    frontier=solve(0,ids,init_wh,tuple(init_st for _ in ids),init_pipe,case['protection_budget'],case['assay_budget'])
    best=None
    for costs,node in frontier.items():
        n=sum(weight_by_id[j]*v for j,v in zip(ids,costs))+risk*W*max(costs)
        cand=(n,_policy_key(node),costs,node)
        if best is None or cand[:2]<best[:2]:best=cand
    assert best is not None
    n,_,costs,node=best;g=gcd(n,W)
    return {'scenario_id':case['scenario_id'],'posterior':{'indices':list(ids),'weights':list(weights),'denominator':W},
            'objective':[n//g,W//g],'scenario_costs':list(costs),'policy':node}

def simulate(s):
    return (simulate_batch_assay_experiment(s) if s.get("batch_assay_mode") else simulate_inspection_experiment(s) if s.get("inspection_mode") else simulate_cold_experiment(s) if s.get("cold_chain_mode") else simulate_experiment(s)) if s.get("experiment_mode") else (simulate_age(s) if s.get("age_mode") else simulate_classic(s))

def main():
    if len(sys.argv)!=3: raise SystemExit('usage: engine.py INPUT.json OUTPUT.json')
    with open(sys.argv[1]) as f: s=json.load(f)
    with open(sys.argv[2],'w') as f: json.dump(simulate(s),f,separators=(',',':')); f.write('\n')
if __name__=='__main__': main()

