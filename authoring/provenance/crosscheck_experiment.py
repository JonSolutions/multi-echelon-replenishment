"""Run physically independent exhaustive solution on small synthetic instances."""
import json,random,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'solution'))
from reference_engine import simulate_experiment
sys.path.insert(0,str(Path(__file__).resolve().parent))
from independent_experiment import exact_oracle

def case(seed):
    r=random.Random(seed)
    K=r.choice([1,2]);N=r.randint(1,3);H=r.randint(1,2)
    W=r.randint(0,2)
    group=[{'expires':r.randint(2,4),'qty':1} for _ in range(W)]
    scenarios=[{'weight':r.randint(1,3),'past_demand':[[r.randint(0,3) for k in range(K)]],
                'past_alarm':[0],'demand':[[r.randint(0,3) for k in range(K)] for t in range(H)],
                'alarm':[r.randint(0,1) for t in range(H)]} for j in range(N)]
    avail=[r.randint(0,2) for k in range(K)]
    obs=[{'available':avail,'sales':[min(avail[k],scenarios[0]['past_demand'][0][k]) for k in range(K)],'alarm':0}]
    return {'scenario_id':f'crosscheck-{seed}', 'experiment_mode':True,'stores':K,
            'horizon':H,'store_leads':[r.randint(1,2) for k in range(K)],
            'warehouse_capacity':r.randint(0,2),'init_wh_lots':group,
            'init_store_lots':[[] for k in range(K)],'init_pipeline':[],
            'history':obs,'scenarios':scenarios,'lost_cost':[r.randint(1,5) for k in range(K)],
            'ship_cost':[r.randint(0,2) for k in range(K)],'holding_cost':r.randint(0,2),
            'waste_cost':r.randint(0,2),'risk_weight':r.randint(0,2)}

if __name__=='__main__':
    t=time.perf_counter()
    for seed in range(80):
        s=case(seed)
        exact=exact_oracle(s)
        fast=simulate_experiment(s)
        assert exact==fast,(seed,exact,fast)
    print('independent exhaustive crosscheck PASS 80/80, elapsed %.2fs'%(time.perf_counter()-t))
