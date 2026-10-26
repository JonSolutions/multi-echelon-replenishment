import json, random, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=ROOT/'tests/cases'; GOLD=ROOT/'tests/goldens'; PUBLIC=ROOT/'environment/app/data'
OUT.mkdir(exist_ok=True); GOLD.mkdir(exist_ok=True)
rng=random.Random(20260922)
def make(i,K,T):
    leads=[rng.randint(1,5) for _ in range(K)]
    c={'scenario_id':f's{i:02d}','stores':K,'horizon':T,'supplier_lead':rng.randint(1,5),
       'store_leads':leads,'S_wh':rng.randint(8,80),'S_store':[rng.randint(5,45) for _ in range(K)],
       'review_period':[rng.randint(1,4) for _ in range(K)],
       'warehouse_capacity':rng.randint(3,35),'supplier_capacity':rng.randint(4,28),
       'init_wh_onhand':rng.randint(0,45),'init_store_onhand':[rng.randint(0,25) for _ in range(K)],
       'demand':[[rng.randint(0,14) for _ in range(K)] for _ in range(T)],'init_pipeline':[],'init_supplier_queue':[]}
    for _ in range(rng.randint(0,4)):
        d='wh' if rng.random()<.35 else rng.randrange(K)
        c['init_pipeline'].append({'dest':d,'arrive':rng.randint(0,min(4,T-1)),'qty':rng.randint(1,20)})
    for _ in range(rng.randint(0,3)):
        c['init_supplier_queue'].append({'ready':rng.randint(0,min(3,T-1)),'qty':rng.randint(1,25)})
    return c
# 20 deterministic cases, with targeted extremes mixed in
for old in list(OUT.glob('*.json')): old.unlink()
for old in list(GOLD.glob('*.json')): old.unlink()
for i in range(20):
    K=2+(i%3); T=12+(i*7)%25
    c=make(i,K,T)
    if i==0: c['warehouse_capacity']=3; c['supplier_capacity']=5
    if i==1: c['review_period']=[4,1,3][:K]
    if i==2: c['supplier_capacity']=4; c['init_supplier_queue']=[{'ready':0,'qty':35},{'ready':1,'qty':20}]
    if i==3: c['warehouse_capacity']=5; c['S_wh']=12
    json.dump(c,open(OUT/f'case_{i:02d}.json','w'),separators=(',',':'))
# public case intentionally exercises review/capacity but leaves room for exploration
pub={'scenario_id':'example','stores':2,'horizon':8,'supplier_lead':4,'store_leads':[2,3],'S_wh':36,'S_store':[18,22],
     'review_period':[2,1],'warehouse_capacity':11,'supplier_capacity':9,'init_wh_onhand':17,'init_store_onhand':[7,10],
     'demand':[[5,4],[6,3],[2,8],[7,2],[3,5],[6,6],[4,1],[8,3]],
     'init_pipeline':[{'dest':0,'arrive':1,'qty':4},{'dest':'wh','arrive':2,'qty':5}],
     'init_supplier_queue':[{'ready':0,'qty':3}]}
json.dump(pub,open(PUBLIC/'example.json','w'),separators=(',',':'))
