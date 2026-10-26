"""Reproducible synthetic age-ledger cases. No random generation at grade time."""
import json,random,pathlib
R=random.Random(20260923)
ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=ROOT/'tests/cases'; OUT.mkdir(exist_ok=True)

def batches(n,hi,lim):
    if not n:return []
    count=R.randint(1,min(4,n));cuts=sorted(R.sample(range(1,n),count-1)) if count>1 else []
    vals=[b-a for a,b in zip([0]+cuts,cuts+[n])]
    return [{'expires':R.randint(0,hi), 'qty':q} for q in vals]

def build(i,k,t):
    leads=[R.randint(1,5) for _ in range(k)]
    stock=R.randint(0,33);stores=[R.randint(0,16) for _ in range(k)]
    life=R.randint(2,8)
    x={'scenario_id':f'age{i:02d}','age_mode':True,'shelf_life':life,
       'stores':k,'horizon':t,'supplier_lead':R.randint(1,5),'store_leads':leads,
       'S_wh':R.randint(8,58),'S_store':[R.randint(4,28) for _ in range(k)],
       'review_period':[R.randint(1,5) for _ in range(k)],
       'warehouse_capacity':R.randint(0,24),'supplier_capacity':R.randint(0,19),
       'init_wh_onhand':stock,'init_store_onhand':stores,
       'init_wh_lots':batches(stock,10,life),
       'init_store_lots':[batches(z,9,life) for z in stores],
       'demand':[[R.randint(0,12) for _ in range(k)] for _ in range(t)],
       'init_pipeline':[], 'init_supplier_queue':[]}
    for j in range(R.randint(1,9)):
        d='wh' if R.random()<.4 else R.randrange(k)
        arrival=R.randint(0,6)
        exp=arrival + R.choice([-2,0,1,2,3,5,9])
        x['init_pipeline'].append({'dest':d,'arrive':arrival,'expires':exp,'qty':R.randint(1,12)})
    for j in range(R.randint(1,6)):
        x['init_supplier_queue'].append({'ready':R.randint(0,5),'qty':R.randint(1,30)})
    return x

for i in range(16):
    k=2+i%5;t=18+(i*7)%36
    c=build(i,k,t)
    if i==0:
        c['store_leads']=[1,4];c['review_period']=[4,1]
        c['init_wh_lots']=[{'expires':2,'qty':6},{'expires':8,'qty':c['init_wh_onhand']-6}] if c['init_wh_onhand']>=6 else batches(c['init_wh_onhand'],10,4)
    if i==1:c['warehouse_capacity']=1;c['supplier_capacity']=0
    if i==2:c['supplier_capacity']=2;c['warehouse_capacity']=1
    if i==3:c['review_period']=[5]*k;c['warehouse_capacity']=3
    if i==4:c['warehouse_capacity']=0;c['supplier_capacity']=0
    if i==5:c['store_leads']=[5]*k;c['shelf_life']=2
    if i==6:c['init_pipeline']=[{'dest':'wh','arrive':1,'expires':1,'qty':10}, {'dest':1,'arrive':2,'expires':2,'qty':5}]
    if i==7:c['demand']=[[0]*k for _ in range(t)]
    if i==8:c['demand']=[[20]*k for _ in range(t)]
    if i==9:c['review_period']=[1]*k;c['warehouse_capacity']=2
    if i==10:c['supplier_lead']=6;c['supplier_capacity']=1
    if i==11:c['init_supplier_queue']=[{'ready':0,'qty':28},{'ready':0,'qty':19},{'ready':2,'qty':20}]
    if i==12:c['demand']=[[1 if j==0 else 0 for j in range(k)] for _ in range(t)]
    if i==13:c['S_wh']=5;c['S_store']=[3]*k
    if i==14:c['warehouse_capacity']=34;c['supplier_capacity']=34
    if i==15:c['horizon']=86;c['demand']=[[R.randint(0,15) for _ in range(k)] for _ in range(c['horizon'])]
    (OUT/f'age_{i:02d}.json').write_text(json.dumps(c,separators=(',',':'))+'\n')
print('created 16 age cases')
