#!/usr/bin/env python3
import json,sys

def simulate_classic(s):
    K=int(s['stores']); T=int(s['horizon']); L=int(s['supplier_lead'])
    leads=list(map(int,s['store_leads'])); Swh=int(s['S_wh']); S=list(map(int,s['S_store']))
    wh=int(s['init_wh_onhand']); st=list(map(int,s['init_store_onhand'])); bo=[0]*K
    dem=[[int(x) for x in r] for r in s['demand']]
    pipe=[[int(r['arrive']),'wh' if r['dest']=='wh' else int(r['dest']),int(r['qty'])] for r in s.get('init_pipeline',[])]
    def arr(d,t): return sum(q for a,x,q in pipe if a==t and x==d)
    def future(d,t): return sum(q for a,x,q in pipe if x==d and a>=t)
    def drop(t): pipe[:]=[r for r in pipe if r[0]!=t]
    periods=[]
    for t in range(T):
        wa=arr('wh',t); wh+=wa; wo=wh
        sa=[arr(k,t) for k in range(K)]; so=[st[k] for k in range(K)]
        ful=[0]*K
        for k in range(K):
            need=dem[t][k]+bo[k]; ful[k]=min(st[k],need); st[k]-=ful[k]; bo[k]=need-ful[k]
            st[k]+=sa[k]
        req=[0]*K
        for k in range(K):
            req[k]=max(0,S[k]-(st[k]+future(k,t)-bo[k]))
        snap=wh; ship=[0]*K
        for k in range(K):
            q=min(req[k],snap); ship[k]=q; pipe.append([t+leads[k],k,q])
        wh-=sum(ship)
        if wh<0: wh=0
        desired=max(0,Swh-(wh+future('wh',t)))
        pipe.append([t+L,'wh',desired])
        drop(t)
        periods.append({'t':t,'warehouse':{'onhand_open':wo,'arrivals':wa,'shipped_out':ship,'ordered':desired,'onhand_close':wh},
                        'stores':[{'onhand_open':so[k]+sa[k],'arrivals':sa[k],'demand':dem[t][k],'fulfilled':ful[k],
                                   'backorder':bo[k],'ordered':req[k],'onhand_close':st[k]} for k in range(K)]})
    return {'scenario_id':s['scenario_id'],'periods':periods}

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
            if expiry <= 0 or remain<=0: continue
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
        for k in range(K):
            if t%review[k]==0: store_queue[k]=[]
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
        priority=lambda k:(-bo[k],-shortage[k],k)
        for k in sorted(range(K),key=priority):
            want=sum(q for _,_,q in store_queue[k]); ifsend=min(want,capacity)
            if ifsend<=0:continue
            picked=take(0,ifsend,t); realized=sum(q for _,q in picked)
            shipped[k]=realized;capacity-=realized
            for e,q in picked:shipment.append((t+leads[k],k+1,e,q))
            rem=realized; newer=[]
            for ready,seq,q in store_queue[k]:
                used=min(q,rem); q-=used; rem-=used
                if q:newer.append((ready,seq,q))
            store_queue[k]=newer
        wh_remaining=qty(lots[0]); pending_store=[sum(q for _,_,q in x) for x in store_queue]
        future_supplier=sum(q for arrival,d,e,q in shipment if d==0 and arrival>t and e>arrival)
        sup_pending=sum(q for ready,_,q in sup_queue if ready>t)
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


def simulate_experiment(s):
    # Legacy dispatch forecast. Experiment objective and information sets are
    # not yet connected to the inventory ledgers.
    return {'scenario_id':s['scenario_id'], 'posterior':{'indices':[], 'weights':[], 'denominator':0},
            'objective':[0,1], 'scenario_costs':[], 'policy':{'end':True}}

def simulate(s):
    return simulate_experiment(s) if s.get("experiment_mode") else (simulate_age(s) if s.get("age_mode") else simulate_classic(s))

def main():
    if len(sys.argv)!=3: raise SystemExit('usage: engine.py INPUT.json OUTPUT.json')
    with open(sys.argv[1]) as f:s=json.load(f)
    with open(sys.argv[2],'w') as f:json.dump(simulate(s),f,separators=(',',':'));f.write('\n')
if __name__=='__main__':main()
