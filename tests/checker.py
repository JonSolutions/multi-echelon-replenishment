import json

def _int(x):
    if isinstance(x,bool): return None
    return x if type(x) is int else None

def _vec(x,n):
    if not isinstance(x,list) or len(x)!=n:return None
    y=[_int(v) for v in x]
    return y if all(v is not None for v in y) else None

def check(s,out,max_report=8):
    if s.get("age_mode"):
        return check_age(s,out,max_report)
    bad=[]
    def fail(m): bad.append(m)
    if not isinstance(out,dict):return ['output is not an object']
    K=int(s['stores']); T=int(s['horizon']); L=int(s['supplier_lead']); leads=list(map(int,s['store_leads']))
    Swh=int(s['S_wh']); S=list(map(int,s['S_store'])); R=list(map(int,s['review_period'])); WC=int(s['warehouse_capacity']); SC=int(s['supplier_capacity'])
    dem=[[int(x) for x in r] for r in s['demand']]
    if out.get('scenario_id')!=s['scenario_id']:fail('scenario_id mismatch')
    P=out.get('periods');
    if not isinstance(P,list) or len(P)!=T:return bad+['periods shape mismatch']
    pad=T+max([L]+leads)+5; cal=[[0]*pad for _ in range(K+1)]
    for r in s.get('init_pipeline',[]):
        d=0 if r['dest']=='wh' else int(r['dest'])+1; a=int(r['arrive'])
        if 0<=a<pad:cal[d][a]+=int(r['qty'])
    supplier=[[int(r['ready']),i,int(r['qty'])] for i,r in enumerate(s.get('init_supplier_queue',[]))]
    wh=int(s['init_wh_onhand']); st=list(map(int,s['init_store_onhand'])); bo=[0]*K
    for t in range(T):
        p=P[t]; w=p.get('warehouse') if isinstance(p,dict) else None; stores=p.get('stores') if isinstance(p,dict) else None
        if not isinstance(w,dict) or not isinstance(stores,list) or len(stores)!=K:fail(f't{t}: malformed');break
        wa=cal[0][t]; wo=wh+wa
        if _int(w.get('arrivals'))!=wa or _int(w.get('onhand_open'))!=wo:fail(f't{t}: warehouse opening state')
        so=[]; ful=[]
        for k in range(K):
            a=cal[k+1][t]; op=st[k]+a; q=dem[t][k]+bo[k]; f=min(op,q); newbo=q-f
            x=stores[k]
            vals=[_int(x.get(z)) for z in ['onhand_open','arrivals','demand','fulfilled','backorder','ordered','onhand_close']]
            if None in vals: fail(f't{t} store{k}: noninteger field'); continue
            if vals[:6] != [op,a,dem[t][k],f,newbo,vals[5]]: pass
            if vals[0]!=op or vals[1]!=a or vals[2]!=dem[t][k] or vals[3]!=f or vals[4]!=newbo or vals[6]!=op-f: fail(f't{t} store{k}: demand/balance')
            so.append(op); ful.append(f); st[k]=op-f; bo[k]=newbo
        req=[0]*K; short=[0]*K
        for k in range(K):
            if t%R[k]==0:
                pos=st[k]+sum(cal[k+1][j] for j in range(t+1,pad))-bo[k]; short[k]=max(0,S[k]-pos); req[k]=short[k]
            if _int(stores[k].get('ordered'))!=req[k]: fail(f't{t} store{k}: order')
        rank=sorted(range(K),key=lambda k:(-bo[k],-short[k],k)); rem=wo; cap=WC; ship=[0]*K
        for k in rank:
            q=min(req[k],rem,cap); ship[k]=q; rem-=q; cap-=q
            if q and t+leads[k]<pad:cal[k+1][t+leads[k]]+=q
        if _vec(w.get('shipped_out'),K)!=ship or _int(w.get('onhand_close'))!=rem:fail(f't{t}: allocation')
        wh=rem; desired=max(0,Swh-(wh+sum(cal[0][j] for j in range(t+1,pad))))
        if _int(w.get('ordered'))!=desired:fail(f't{t}: warehouse order')
        supplier.append([t,len(supplier),desired]);supplier.sort(key=lambda x:(x[0],x[1]));left=SC;new=[]
        for ready,seq,q in supplier:
            if ready<=t and left:
                send=min(q,left);left-=send;q-=send
                if send and t+L<pad:cal[0][t+L]+=send
            if q:new.append([ready,seq,q])
        supplier=new
        if len(bad)>=max_report:break
    return bad[:max_report]


def check_age(s,out,max_report=8):
    """Independent consequence checks for the dated-lot mode.

    Source for the exact trajectory is separately generated, sealed golden
    data. This checker has no imports from the reference or provenance modules.
    """
    if type(out) is not dict: return ['output must be a JSON object']
    if set(out)!={'scenario_id','periods'}: return ['wrong top-level keys']
    if out.get('scenario_id')!=s['scenario_id']: return ['scenario_id mismatch']
    periods=out.get('periods'); K=s['stores'];T=s['horizon']
    if type(periods) is not list or len(periods)!=T:return ['wrong period count']
    previous_wh=s['init_wh_onhand'];previous_st=s['init_store_onhand'][:]
    previous_bo=[0]*K;previous_pending=[0]*K;previous_sup=sum(x['qty'] for x in s.get('init_supplier_queue',[]))
    errs=[]
    def invalid(name):errs.append(name)
    for time,p in enumerate(periods):
        if type(p) is not dict or set(p)!={'t','warehouse','stores'}:
            invalid('malformed period');break
        if _int(p.get('t'))!=time:invalid(f't{time}: period index')
        w=p['warehouse']; stores=p['stores']
        if type(w) is not dict or set(w)!={'onhand_open','arrivals','expired','shipped_out',
                                          'ordered','onhand_close','pending_store_orders','supplier_pending'}:
            invalid(f't{time}: warehouse schema');break
        if type(stores) is not list or len(stores)!=K:
            invalid(f't{time}: store count');break
        if _vec(w['shipped_out'],K) is None or _vec(w['pending_store_orders'],K) is None:
            invalid(f't{time}: vectors');break
        if any(_int(w[name]) is None for name in ['onhand_open','arrivals','expired','ordered','onhand_close','supplier_pending']):
            invalid(f't{time}: noninteger warehouse');break
        if any(x<0 for x in [w['onhand_open'],w['arrivals'],w['expired'],w['ordered'],w['onhand_close'],w['supplier_pending']]):
            invalid(f't{time}: negative warehouse quantities')
        if any(x<0 for x in w['shipped_out']+w['pending_store_orders']):
            invalid(f't{time}: negative shipments or pending commitments')
        if w['onhand_close']!=w['onhand_open']-sum(w['shipped_out']):
            invalid(f't{time}: warehouse dispatch conservation')
        if sum(w['shipped_out'])>s['warehouse_capacity']:
            invalid(f't{time}: warehouse capacity')
        if w['onhand_open']>previous_wh+w['arrivals']:
            invalid(f't{time}: warehouse stock appeared without an arrival')
        if w['expired']>previous_wh+w['arrivals']+sum(
                r['qty'] for r in s.get('init_pipeline',[]) if r['arrive']==time and r['dest']=='wh'):
            # prior inventory + usable arrivals + initially scheduled spoiled arrivals
            # may be smaller than new queued supplier inbound spoiled, which in this policy cannot happen
            invalid(f't{time}: excessive warehouse expiry')
        previous_wh=w['onhand_close']
        if w['supplier_pending']> previous_sup + w['ordered']:
            invalid(f't{time}: supplier pending stock increased without an order')
        previous_sup=w['supplier_pending']
        for k,x in enumerate(stores):
            if type(x) is not dict or set(x)!={'onhand_open','arrivals','expired','demand','fulfilled',
                                              'backorder','ordered','onhand_close','pending'}:
                invalid(f't{time} store{k}: schema');continue
            if any(_int(x[name]) is None for name in x):
                invalid(f't{time} store{k}: noninteger field');continue
            if any(z<0 for z in x.values()):invalid(f't{time} store{k}: negative quantity')
            if x['demand']!=s['demand'][time][k]:invalid(f't{time} store{k}: demand echo')
            if x['backorder']!=previous_bo[k]+x['demand']-x['fulfilled']:
                invalid(f't{time} store{k}: backorder conservation')
            if x['onhand_close']!=x['onhand_open']-x['fulfilled']:
                invalid(f't{time} store{k}: onhand conservation')
            if x['onhand_open']>previous_st[k]+x['arrivals']:
                invalid(f't{time} store{k}: stock appeared without an arrival')
            if x['pending']!=previous_pending[k]+x['ordered']-w['shipped_out'][k]:
                invalid(f't{time} store{k}: commitment conservation')
            if x['pending']!=w['pending_store_orders'][k]:
                invalid(f't{time} store{k}: warehouse/store queue disagreement')
            if time % s['review_period'][k]!=0 and x['ordered']!=0:
                invalid(f't{time} store{k}: order on nonreview date')
            previous_st[k]=x['onhand_close']; previous_bo[k]=x['backorder']; previous_pending[k]=x['pending']
        if len(errs)>=max_report:break
    return errs[:max_report]
