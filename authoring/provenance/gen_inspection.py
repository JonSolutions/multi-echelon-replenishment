"""Seeded finite synthetic sensor-quality experiments; not company data."""
import json,random,sys

def case_from_seed(seed):
    r=random.Random(seed)
    K=2 if seed%5 else 1
    H=2+(seed%2)
    nsc=2+(seed%3==0)
    leads=[1]*K
    if K==2 and seed%7==0:leads[1]=2
    initial_wh=[{'expires':H+3,'qty':r.randrange(1,3)},
                {'expires':H+1+r.randrange(2),'qty':1}]
    if seed%4==0: initial_wh=initial_wh[:1]
    if sum(z['qty'] for z in initial_wh)>4: initial_wh[0]['qty']=2
    initial_store=[[{'expires':H+1,'qty':r.randrange(0,2)}] if seed%3==0 else [] for _ in range(K)]
    pipeline=[{'dest':k,'arrive':0,'expires':H+2,'qty':1+(seed+k)%2} for k in range(K)]
    if seed%5==1:pipeline=[]
    scenarios=[]
    for j in range(nsc):
        demand=[[r.randrange(0,4) for _ in range(K)] for t in range(H)]
        if j and seed%2==0:
            demand[0]=list(scenarios[0]['demand'][0])
        alarm=[0 if seed%3 else r.randrange(0,2) for t in range(H)]
        shock=[[r.randrange(0,3) if seed%4!=1 else 0 for _ in range(K)] for _ in range(H)]
        if j and seed%3==2:shock[0][0]=min(2,j)
        scenarios.append({'weight':r.randrange(1,4),'past_demand':[], 'past_alarm':[],
                          'demand':demand,'alarm':alarm,'arrival_loss':shock})
    return {'scenario_id':f'inspect_{seed:03d}','experiment_mode':True,
            'cold_chain_mode':True,'inspection_mode':True,
            'horizon':H,'stores':K,'store_leads':leads,
            'warehouse_capacity':min(2,seed%3+1),
            'init_wh_lots':initial_wh,'init_store_lots':initial_store,
            'init_pipeline':pipeline,'history':[], 'scenarios':scenarios,
            'lost_cost':[r.randrange(2,9) for _ in range(K)],
            'ship_cost':[r.randrange(0,3) for _ in range(K)],
            'holding_cost':r.randrange(0,3),'waste_cost':r.randrange(0,4),
            'risk_weight':r.randrange(0,4),'protection_budget':seed%3,
            'protection_capacity':min(2,seed%3), 'protection_cost':r.randrange(0,4),
            'scan_budget':seed%3 if seed%6 else 0,'scan_cost':r.randrange(0,3)}

if __name__=='__main__':
    for s in map(int,sys.argv[1:]):
        print(json.dumps(case_from_seed(s),sort_keys=True,separators=(',',':')))
