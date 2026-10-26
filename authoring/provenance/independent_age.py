"""Independent provenance simulator: expiry-bucket vectors and dated event calendars.
Unlike the delivery engine's mutable lot lists, every ledger is an expiry-indexed
quantity map; arrivals and commitments are recorded in separate dated calendars.
"""
from collections import defaultdict


def simulate(s):
    n=s['stores']; h=s['horizon']; L=s['supplier_lead']; sl=s['store_leads']; expiry_span=s['shelf_life']
    # ledger 0 denotes central warehouse; ledgers 1..n denote stores
    inventory=[defaultdict(int) for _ in range(n+1)]
    for i,batches in enumerate([s['init_wh_lots']]+s['init_store_lots']):
        for row in batches: inventory[i][row['expires']]+=row['qty']
    arrivals=defaultdict(list)
    for item in s.get('init_pipeline',[]):
        arrivals[item['arrive']].append((0 if item['dest']=='wh' else item['dest']+1,item['expires'],item['qty']))
    outside=[[r['ready'],j,r['qty']] for j,r in enumerate(s.get('init_supplier_queue',[]))]
    obligations=[[] for _ in range(n)]; debt=[0]*n; history=[]
    sum_stock=lambda i:sum(inventory[i].values())
    def withdraw(i,units,min_expires):
        served=[]
        for e in sorted(inventory[i]):
            if e<=min_expires:continue
            selected=min(units,inventory[i][e]); units-=selected
            if selected:served.append((e,selected));inventory[i][e]-=selected
            if units==0:break
        return served
    for time in range(h):
        wasted=[0]*(n+1);received=[0]*(n+1)
        for loc in range(n+1):
            for e in list(inventory[loc]):
                if e<=time:
                    wasted[loc]+=inventory[loc][e];del inventory[loc][e]
        for loc,e,q in arrivals.pop(time,[]):
            if e<=time:wasted[loc]+=q
            else:inventory[loc][e]+=q;received[loc]+=q
        opened=[sum_stock(i) for i in range(n+1)]
        fulfilled=[]
        for k in range(n):
            due=s['demand'][time][k]+debt[k]
            sent=withdraw(k+1,due,time); f=sum(q for _,q in sent)
            debt[k]=due-f;fulfilled.append(f)
        new=[0]*n; deficit=[0]*n
        for k in range(n):
            if time%s['review_period'][k]:continue
            receipt_date=time+sl[k]
            usable=sum(q for e,q in inventory[k+1].items() if e>receipt_date)
            usable+=sum(q for date,shipments in arrivals.items() for dest,e,q in shipments
                         if dest==k+1 and date>time and e>max(date,receipt_date))
            already=sum(rec[2] for rec in obligations[k])
            deficit[k]=max(0,s['S_store'][k]-(usable+already-debt[k]))
            new[k]=deficit[k]
            if deficit[k]:obligations[k].append([time,len(obligations[k]),deficit[k]])
        def store_key(k):
            oldest=min((record[0] for record in obligations[k] if record[2]),default=2*h+time)
            return oldest,-debt[k],-deficit[k],k
        cap=s['warehouse_capacity'];released=[0]*n
        for k in sorted(range(n),key=store_key):
            due=sum(rec[2] for rec in obligations[k]);picked=withdraw(0,min(due,cap),time+sl[k])
            sent=sum(q for _,q in picked);released[k]=sent;cap-=sent
            for exp,q in picked:arrivals[time+sl[k]].append((k+1,exp,q))
            rest=sent;keep=[]
            for ready,order,q in obligations[k]:
                used=min(q,rest);rest-=used;q-=used
                if q:keep.append([ready,order,q])
            obligations[k]=keep
        remaining_orders=[sum(row[2] for row in obligations[k]) for k in range(n)]
        supplier_receipts=sum(q for day,rs in arrivals.items() for loc,e,q in rs
                              if day>time and loc==0 and e>day)
        usable_wh=sum(q for e,q in inventory[0].items() if e>time+L)
        undelivered=sum(row[2] for row in outside)
        replenish=max(0,s['S_wh']-usable_wh-supplier_receipts-undelivered)
        if replenish:outside.append([time,len(outside),replenish])
        rest=s['supplier_capacity'];new_outside=[]
        for ready,seq,remaining in sorted(outside,key=lambda row:(row[0],row[1])):
            move=min(remaining,rest) if ready<=time else 0
            rest-=move;remaining-=move
            if move:arrivals[time+L].append((0,time+L+expiry_span,move))
            if remaining:new_outside.append([ready,seq,remaining])
        outside=new_outside
        history.append({'t':time,
                        'warehouse':{'onhand_open':opened[0],'arrivals':received[0],
                                     'expired':wasted[0],'shipped_out':released,'ordered':replenish,
                                     'onhand_close':sum_stock(0),'pending_store_orders':remaining_orders,
                                     'supplier_pending':sum(row[2] for row in outside)},
                        'stores':[{'onhand_open':opened[k+1],'arrivals':received[k+1],
                                   'expired':wasted[k+1],'demand':s['demand'][time][k],
                                   'fulfilled':fulfilled[k],'backorder':debt[k],
                                   'ordered':new[k],'onhand_close':sum_stock(k+1),
                                   'pending':remaining_orders[k]} for k in range(n)]})
    return {'scenario_id':s['scenario_id'],'periods':history}
