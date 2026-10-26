"""Offline authoring of synthetic, sale-censored adaptive experiments."""
import json,random,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'solution'))
from reference_engine import simulate_experiment
sys.path.insert(0,str(ROOT/'tests'))
from adaptive_checker import check
CASE=ROOT/'tests'/'cases';GOLD=ROOT/'tests'/'goldens'

def generate(seed):
    r=random.Random(seed)
    K=r.choice([1,2,2]);T=r.choice([2,3,3,4]);N=r.choice([2,3,3,4]);h=r.choice([1,1,2])
    avail=[[r.randrange(3) for _ in range(K)] for _ in range(h)]
    true_past=[[r.randrange(5) for _ in range(K)] for _ in range(h)]
    true_alarm=[r.randrange(2) for _ in range(h)]
    obs=[{'available':avail[t],'sales':[min(a,d) for a,d in zip(avail[t],true_past[t])], 'alarm':true_alarm[t]} for t in range(h)]
    scenarios=[]
    for j in range(N):
        past=[list(x) for x in true_past]
        alarm=list(true_alarm)
        if j and r.random()<0.6:
            for t in range(h):
                for k in range(K):
                    if true_past[t][k]>=avail[t][k]:past[t][k]=avail[t][k]+r.randrange(5)
        elif j and r.random()<0.45:
            at=r.randrange(h);alarm[at]=1-alarm[at]
        elif j:
            at=r.randrange(h);k=r.randrange(K);past[at][k]=r.randrange(5)
        demand=[[r.randrange(4) for _ in range(K)] for _ in range(T)]
        signals=[r.randrange(2) for _ in range(T)]
        if j and r.random()<0.8:signals[0]=scenarios[0]['alarm'][0]
        scenarios.append({'weight':r.randint(1,4),'past_demand':past,'past_alarm':alarm,'demand':demand,'alarm':signals})
    n=r.randint(1,3)
    wexp=r.sample(range(2,T+4),min(n,T+2))
    wh=[{'expires':e,'qty':r.randint(1,2)} for e in wexp]
    # Keep the optimizer useful and bounded, not predicated on huge data.
    while sum(x['qty'] for x in wh)>4:
        for x in wh:
            if x['qty']>1: x['qty']-=1;break
        else:wh.pop()
    leads=[r.randint(1,2) for _ in range(K)]
    st=[]
    for _ in range(K):
        st.append([{'expires':r.randint(1,T+3),'qty':r.randint(1,2)}] if r.random()<0.6 else [])
    pipe=[]
    if r.random()<0.5:
        dest=r.choice(['wh']+list(range(K)))
        arrival=r.randrange(1,T+1)
        pipe=[{'dest':dest,'arrive':arrival,'expires':arrival+r.randrange(0,4),'qty':1}]
    return {'scenario_id':f'adaptive_{seed:02d}', 'experiment_mode':True,'horizon':T,'stores':K,
        'store_leads':leads,'warehouse_capacity':r.randint(1,3),
        'init_wh_lots':wh,'init_store_lots':st,'init_pipeline':pipe,'history':obs,
        'scenarios':scenarios,'lost_cost':[r.randint(4,10) for _ in range(K)],
        'ship_cost':[r.randint(0,2) for _ in range(K)],'holding_cost':r.randint(0,2),
        'waste_cost':r.randint(0,3),'risk_weight':r.randint(0,3)}

def heavy(seed):
    r=random.Random(seed+900)
    s=generate(seed)
    old_k=s['stores']; s['stores']=3;s['horizon']=5
    s['store_leads']=(s['store_leads']+[1,2,1])[:3]
    s['init_store_lots']=(s['init_store_lots']+[[] for _ in range(3)])[:3]
    s['lost_cost']=(s['lost_cost']+[5,9,7])[:3]
    s['ship_cost']=(s['ship_cost']+[1,2,1])[:3]
    s['warehouse_capacity']=3
    for x in s['history']:
        x['available']=(x['available']+[1,1,2])[:3]
    for x in s['scenarios']:
        x['past_demand']=[(row+[r.randrange(4) for _ in range(3)])[:3] for row in x['past_demand']]
        x['demand']=[(row+[r.randrange(4) for _ in range(3)])[:3] for row in x['demand']]
        while len(x['demand'])<5:x['demand'].append([r.randrange(4) for _ in range(3)])
        while len(x['alarm'])<5:x['alarm'].append(r.randrange(2))
    for t,h in enumerate(s['history']):
        h['sales']=[min(h['available'][k],s['scenarios'][0]['past_demand'][t][k]) for k in range(3)]
        h['alarm']=s['scenarios'][0]['past_alarm'][t]
    s['scenario_id']=f'adaptive_heavy_{seed}'
    return s

def main():
    sample=json.load(open(ROOT/'environment/app/data/experiment_example.json'))
    for i,case in enumerate([sample]+[generate(i+101) for i in range(13)]+
                            [dict(generate(i),risk_weight=3) for i in (110,129,130)]+
                            [heavy(i) for i in (110,129,130)]):
        start=time.perf_counter()
        output=simulate_experiment(case)
        check(case,output,output)
        elapsed=time.perf_counter()-start
        name=f'adapt_{i:02d}.json'
        (CASE/name).write_text(json.dumps(case,indent=2)+'\n')
        (GOLD/name).write_text(json.dumps(output,indent=2)+'\n')
        print(name,f'{elapsed:.3f}s',f'K{case["stores"]} T{case["horizon"]} scenario{len(case["scenarios"])}',f'posterior={len(output["posterior"]["indices"])}',f'objective={output["objective"]}',flush=True)
if __name__=='__main__':main()
