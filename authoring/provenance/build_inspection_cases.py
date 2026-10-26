"""Build fixed synthetic inspection cases; goldens computed separately."""
import copy,json,sys
from pathlib import Path
from gen_inspection import case_from_seed
BASE=Path(__file__).resolve().parent.parent.parent

def crafted(i):
    c=json.loads((Path(__file__).parent/'inspection_decisive.json').read_text())
    c['scenario_id']=f'inspect_crafted_{i}'
    c['scenarios'][0]['weight']=2+(i%2);c['scenarios'][1]['weight']=1+(i%3)
    if i==0:pass
    elif i==1:c['scan_cost']=0;c['risk_weight']=0
    elif i==2:c['scan_cost']=10;c['risk_weight']=2
    elif i==3:c['scan_cost']=2;c['lost_cost']=[8,5];c['risk_weight']=3
    elif i==4:c['scan_budget']=0;c['scan_cost']=0
    elif i==5:
        c['horizon']=3;c['init_wh_lots']=[{'expires':5,'qty':2}]
        c['store_leads']=[2,1];c['init_pipeline']=[{'dest':0,'arrive':0,'expires':4,'qty':2}]
        c['scenarios'][0]['demand']=[[0,0],[0,0],[2,2]]
        c['scenarios'][1]['demand']=[[0,0],[0,0],[2,2]]
        for s in c['scenarios']:s['alarm']=[0,0,0];s['arrival_loss'].append([0,0])
        c['protection_budget']=1;c['protection_capacity']=1;c['protection_cost']=2
    elif i==6:
        c['horizon']=3;c['init_wh_lots']=[{'expires':5,'qty':1}]
        c['scenarios'][0]['demand']=[[0,0],[0,0],[2,2]]
        c['scenarios'][1]['demand']=[[0,0],[0,0],[2,2]]
        for s in c['scenarios']:
            s['alarm']=[0,0,0]
            s['arrival_loss']=[[0,0],s['arrival_loss'][0],[0,0]]
        c['init_pipeline']=[{'dest':0,'arrive':1,'expires':4,'qty':2}]
    elif i==7:
        c['horizon']=3
        c['init_wh_lots']=[{'expires':5,'qty':2},{'expires':4,'qty':1}]
        c['init_pipeline']=[{'dest':0,'arrive':0,'expires':2,'qty':1},
                            {'dest':0,'arrive':1,'expires':4,'qty':1}]
        for j,s in enumerate(c['scenarios']):
            s['demand']=[[0,0],[0,0],[2,2]];s['alarm']=[0,0,0]
            s['arrival_loss']=[[1,0],[0,0],[0,0]] if j==0 else [[0,0],[1,0],[0,0]]
        c['protection_budget']=1;c['protection_capacity']=1;c['protection_cost']=1
    return c

if __name__=='__main__':
    output=BASE/'tests/cases';output.mkdir(exist_ok=True,parents=True)
    cases=[crafted(i) for i in range(8)]+[case_from_seed(i) for i in [2,3,7,8,12,14,15,19,21,25,27,33]]
    for i,c in enumerate(cases):
        c['scenario_id']=f'inspect_{i:02d}'
        (output/f'inspect_{i:02d}.json').write_text(json.dumps(c,sort_keys=True,indent=2)+'\n')
    print('inspection cases',len(cases))
