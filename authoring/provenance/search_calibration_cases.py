"""Offline targeted generator. Preserve only cases with demonstrated diagnostic splits."""
import json,random,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'solution'));sys.path.insert(0,str(ROOT/'tests'))
from reference_engine import simulate_cold_experiment
from cold_chain_checker import check

def case(seed):
 r=random.Random(seed+73921)
 K=1 if seed%3==0 else 2
 H=3 if seed%2==0 else 2
 N=2 if seed%5 else 3
 whqty=r.choice([1,2,2,3])
 leads=[r.choice([1,1,2]) for _ in range(K)]
 loss=[r.choice([6,8,12,17]) for _ in range(K)]
 ship=[r.choice([0,1,2]) for _ in range(K)]
 rows=[]
 for j in range(N):
  demands=[[0]*K for _ in range(H)]
  if H==3:
   for k in range(K):demands[1][k]=0
  for k in range(K):
   if K==2:
    demands[-1][k]=r.choice([0,1,2,3,4]) + (2 if (k==(j%2)) else 0)
   else:demands[-1][k]=r.choice([1,2,2,3,4])
  shock=[[0]*K for _ in range(H)]
  for k in range(K):
   if H>1:shock[1][k]=r.choice([0,1,2]) if j==0 else r.choice([1,2,3])
  if H==3:
   for k in range(K):shock[2][k]=r.choice([0,1,2])
  rows.append({'weight':r.choice([1,1,2,3,4]) if j==0 else r.choice([1,1,2]),
               'past_demand':[[1+j]*K],'past_alarm':[0],
               'demand':demands,'alarm':[0]*H,'arrival_loss':shock})
 c={'scenario_id':f'cold_cal_{seed}', 'experiment_mode':True,'cold_chain_mode':True,
   'horizon':H,'stores':K,'store_leads':leads,'warehouse_capacity':r.choice([1,2]),
   'protection_budget':r.choice([1,1,2]),'protection_capacity':1,
   'protection_cost':r.choice([0,1,2,3,4]),
   'init_wh_lots':[{'expires':H+2,'qty':whqty}],
   'init_store_lots':[[{'expires':H+2,'qty':1}] if r.random()<0.2 else [] for _ in range(K)],
   'init_pipeline':[{'dest':0,'arrive':1,'expires':H+2,'qty':r.choice([1,2])}],
   'history':[{'available':[0]*K,'sales':[0]*K,'alarm':0}],
   'scenarios':rows,'lost_cost':loss,'ship_cost':ship,
   'holding_cost':r.choice([0,0,1]),'waste_cost':r.choice([0,1,2]),
   'risk_weight':r.choice([1,2,3,4,6])}
 return c

def diagnose(c,actual):
 noloss=json.loads(json.dumps(c))
 for s in noloss['scenarios']:s['arrival_loss']=[[0]*c['stores'] for t in range(c['horizon'])]
 norisk=json.loads(json.dumps(c));norisk['risk_weight']=0
 a=simulate_cold_experiment(noloss);b=simulate_cold_experiment(norisk)
 status=[]
 for name,wrong in [('no_loss',a),('no_risk',b)]:
  try:check(c,wrong,actual);status.append(False)
  except AssertionError:status.append(True)
 return status

def main():
 got=[];stats=[0,0];t0=time.time()
 for seed in range(1200):
  c=case(seed)
  try:
   start=time.monotonic();o=simulate_cold_experiment(c)
   if time.monotonic()-start>1.0:continue
   status=diagnose(c,o)
  except (AssertionError,RecursionError,MemoryError):continue
  if status[0]:stats[0]+=1
  if status[1]:stats[1]+=1
  # Demand at a high enough future period should expose the stock divergence.
  if status[0] and len(got)<8 or status[1] and len(got)>=8 and len(got)<12:
   got.append((seed,c,o,status))
   print(len(got),'seed',seed,'K',c['stores'],'H',c['horizon'], 'damage',status[0], 'risk',status[1], 'J',o['objective'],flush=True)
  if len(got)==12:break
 for i,(seed,c,o,status) in enumerate(got):
  c['scenario_id']=f'cold_{i:02d}';o['scenario_id']=c['scenario_id']
  check(c,o,o)
  (ROOT/'tests/cases'/f'cold_{i:02d}.json').write_text(json.dumps(c,indent=2)+'\n')
  (ROOT/'tests/goldens'/f'cold_{i:02d}.json').write_text(json.dumps(o,indent=2)+'\n')
 print('RESULT',len(got),'tested',seed+1,'zero-loss-sensitive',stats[0], 'risk-sensitive',stats[1], 'elapsed',round(time.time()-t0,2),flush=True)
 if len(got)!=12:raise SystemExit('need 12 fully-diagnostic cases')
if __name__=='__main__':main()
