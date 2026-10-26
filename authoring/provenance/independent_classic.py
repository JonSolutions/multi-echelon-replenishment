import json

def simulate(s):
    K=int(s['stores']); T=int(s['horizon']); L=int(s['supplier_lead'])
    leads=list(map(int,s['store_leads'])); S=[int(x) for x in s['S_store']]
    R=list(map(int,s['review_period'])); WC=int(s['warehouse_capacity']); SC=int(s['supplier_capacity']); SW=int(s['S_wh'])
    wh=int(s['init_wh_onhand']); st=list(map(int,s['init_store_onhand'])); bo=[0]*K
    pad=T+max([L]+leads)+5
    cal=[[0]*pad for _ in range(K+1)]
    for r in s.get('init_pipeline',[]):
        d=0 if r['dest']=='wh' else int(r['dest'])+1; a=int(r['arrive'])
        if 0<=a<pad: cal[d][a]+=int(r['qty'])
    supplier=[[int(r['ready']),i,int(r['qty'])] for i,r in enumerate(s.get('init_supplier_queue',[]))]; seq=len(supplier); periods=[]; served=0; injected=0
    def incoming(d,t): return cal[d][t]
    def future(d,t): return sum(cal[d][j] for j in range(t+1,pad))
    for t in range(T):
        wa=incoming(0,t); wh+=wa; wo=wh
        sa=[incoming(k+1,t) for k in range(K)]
        for k in range(K): st[k]+=sa[k]
        so=list(st); ful=[0]*K
        for k in range(K):
            need=bo[k]+int(s['demand'][t][k]); ful[k]=min(st[k],need); st[k]-=ful[k]; bo[k]=need-ful[k]; served+=ful[k]
        req=[0]*K; short=[0]*K
        for k in range(K):
            if t%R[k]==0:
                short[k]=max(0,S[k]-(st[k]+future(k+1,t)-bo[k])); req[k]=short[k]
        # priority allocation; ties by index
        rank=sorted(range(K),key=lambda k:(-bo[k],-short[k],k)); rem=wh; cap=WC; ship=[0]*K
        for k in rank:
            q=min(req[k],rem,cap); ship[k]=q; rem-=q; cap-=q
            if q and t+leads[k]<pad: cal[k+1][t+leads[k]]+=q
        wh=rem
        desired=max(0,SW-(wh+future(0,t))); supplier.append([t,seq,desired]); seq+=1
        supplier.sort(key=lambda x:(x[0],x[1])); left=SC; new=[]
        for ready,si,q in supplier:
            if ready<=t and left:
                send=min(q,left); left-=send; q-=send
                if send:
                    if t+L<pad: cal[0][t+L]+=send
                    injected+=send
            if q:new.append([ready,si,q])
        supplier=new
        periods.append({'t':t,'warehouse':{'onhand_open':wo,'arrivals':wa,'shipped_out':ship,'ordered':desired,'onhand_close':wh},
                        'stores':[{'onhand_open':so[k],'arrivals':sa[k],'demand':int(s['demand'][t][k]),'fulfilled':ful[k],'backorder':bo[k],'ordered':req[k],'onhand_close':st[k]} for k in range(K)]})
    return {'scenario_id':s['scenario_id'],'periods':periods,'summary':{'total_served':served,'total_backorder_end':sum(bo),'wh_onhand_end':wh,'store_onhand_end':list(st),'in_transit_end':sum(sum(row[t:] for row in cal) for t,row in enumerate([])) if False else sum(sum(row[T:]) for row in cal),'supplier_queue_end':sum(x[2] for x in supplier),'injected':injected}}
