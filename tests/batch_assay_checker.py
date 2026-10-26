"""Independent replay auditor for destructive warehouse-batch assay policies."""
from math import gcd

def norm_store(rows):
    d={}
    for e,q in rows:
        if q>0:d[int(e)]=d.get(int(e),0)+int(q)
    return tuple(sorted(d.items()))

def norm_wh(rows):
    d={}
    for b,e,q in rows:
        if q>0:d[str(b),int(e)]=d.get((str(b),int(e)),0)+int(q)
    return tuple(sorted((b,e,q) for (b,e),q in d.items() if q))

def norm_pipe(rows):
    d={}
    for a,k,b,e,p,q in rows:
        if q>0:d[int(a),int(k),str(b),int(e),int(p)]=d.get((int(a),int(k),str(b),int(e),int(p)),0)+int(q)
    return tuple(sorted((*key,q) for key,q in d.items()))

def _i(v): return type(v) is int

def check(case,got,golden):
    assert type(got) is dict and set(got)=={'scenario_id','posterior','objective','scenario_costs','policy'}
    assert got['scenario_id']==case['scenario_id']
    K=case['stores'];T=case['horizon'];leads=case['store_leads']
    retained=[]
    for i,s in enumerate(case['scenarios']):
        if all(s['past_alarm'][t]==h['alarm'] and all(min(h['available'][k],s['past_demand'][t][k])==h['sales'][k] for k in range(K)) for t,h in enumerate(case['history'])):
            retained.append(i)
    weights=[case['scenarios'][j]['weight'] for j in retained];W=sum(weights)
    assert got['posterior']=={'indices':retained,'weights':weights,'denominator':W}
    assert type(got['objective']) is list and len(got['objective'])==2 and all(_i(v) for v in got['objective'])
    assert type(got['scenario_costs']) is list and all(_i(v) for v in got['scenario_costs'])

    def sample(wh,batch):
        rows=[list(x) for x in wh];cands=[(e,i) for i,(b,e,q) in enumerate(rows) if b==batch and q>0]
        assert cands,'assayed batch is not on hand'
        _,idx=min(cands);rows[idx][2]-=1
        return norm_wh(rows)

    def visit(t,subset,wh,states,pipe,prot_left,assay_left,node):
        if t==T:
            assert node=={'end':True};return {j:0 for j in subset}
        assert type(node) is dict and set(node)=={'assay','readings'}
        assay=node['assay'];assert assay==-1 or type(assay) is str
        if assay!=-1: assert assay_left>0
        whd={(b,e):q for b,e,q in wh if e>t};ww=sum(q for b,e,q in wh if e<=t)
        vuln=[[] for _ in range(K)];safe=[[] for _ in range(K)];pending=[]
        for a,k,b,e,p,q in pipe:
            if a!=t:pending.append((a,k,b,e,p,q))
            elif e<=t:ww+=q
            elif k==-1:whd[b,e]=whd.get((b,e),0)+q
            else:(safe if p else vuln)[k].append((e,q))
        opened={};spoiled={}
        for pos,j in enumerate(subset):
            sc=case['scenarios'][j];localrows=[];loss=ww
            for k in range(K):
                cur=states[pos][k];d={e:q for e,q in cur if e>t};loss+=sum(q for e,q in cur if e<=t)
                u=dict(norm_store(vuln[k]));shock=min(sc['arrival_loss'][t][k],sum(u.values()));loss+=shock;left=shock
                for e in sorted(u):z=min(u[e],left);u[e]-=z;left-=z
                for src in (u,dict(norm_store(safe[k]))):
                    for e,q in src.items():d[e]=d.get(e,0)+q
                localrows.append(norm_store(d.items()))
            opened[j]=tuple(localrows);spoiled[j]=loss
        wh0=norm_wh((b,e,q) for (b,e),q in whd.items());wh1=wh0 if assay==-1 else sample(wh0,assay)
        grades={}
        for j in subset:
            g=None if assay==-1 else case['scenarios'][j]['batch_grade'][assay];grades.setdefault(g,[]).append(j)
        keys=sorted(grades,key=lambda g:-1 if g is None else g);reads=node['readings'];assert len(reads)==len(keys)
        result={}
        for grade,rd in zip(keys,reads):
            assert type(rd) is dict and set(rd)=={'grade','dispatch','protect','branches'} and rd['grade']==grade
            sub=tuple(grades[grade]); stock={(b,e):q for b,e,q in wh1};used={};total=0;last=None
            for row in rd['dispatch']:
                assert type(row) is list and len(row)==4 and _i(row[0]) and type(row[1]) is str and _i(row[2]) and _i(row[3])
                k,b,e,q=row; key=(k,b,e);assert 0<=k<K and q>0 and e>t+leads[k] and (last is None or key>last);last=key
                assert stock.get((b,e),0)>=q;stock[b,e]-=q;used[k,b,e]=q;total+=q
            assert total<=case['warehouse_capacity']
            insured={};amt=0;last=None
            for row in rd['protect']:
                assert type(row) is list and len(row)==4
                k,b,e,q=row;key=(k,b,e);assert q>0 and q<=used.get(key,0) and (last is None or key>last);last=key;insured[key]=q;amt+=q
            assert amt<=prot_left and amt<=case['protection_capacity']
            newwh=norm_wh((b,e,q) for (b,e),q in stock.items());newpipe=list(pending)
            for (k,b,e),q in used.items():
                p=insured.get((k,b,e),0)
                if p:newpipe.append((t+leads[k],k,b,e,1,p))
                if q-p:newpipe.append((t+leads[k],k,b,e,0,q-p))
            newpipe=norm_pipe(newpipe)
            freight=sum(case['ship_cost'][k]*q for (k,b,e),q in used.items())+case['protection_cost']*amt+(case['assay_cost'] if assay!=-1 else 0)
            obs={}
            for j in sub:
                sc=case['scenarios'][j];sales=[];rest=[];miss=0
                for k in range(K):
                    d=dict(opened[j][k]);v=min(sc['demand'][t][k],sum(d.values()));sales.append(v);miss+=case['lost_cost'][k]*(sc['demand'][t][k]-v);left=v
                    for e in sorted(d):z=min(left,d[e]);d[e]-=z;left-=z
                    rest.append(norm_store(d.items()))
                hold=case['holding_cost']*(sum(q for b,e,q in newwh)+sum(q for ss in rest for e,q in ss))
                inc=freight+miss+case['waste_cost']*spoiled[j]+hold
                key=(tuple(sales),sc['alarm'][t]);obs.setdefault(key,[]).append((j,tuple(rest),inc))
            branches=rd['branches'];okeys=sorted(obs);assert len(branches)==len(okeys)
            for ok,br in zip(okeys,branches):
                assert br['sales']==list(ok[0]) and br['alarm']==ok[1] and set(br)=={'sales','alarm','node'}
                ent=obs[ok];ci=tuple(j for j,st,c in ent);cs=tuple(st for j,st,c in ent)
                child=visit(t+1,ci,newwh,cs,newpipe,prot_left-amt,assay_left-(assay!=-1),br['node'])
                for j,st,c in ent: result[j]=c+child[j]
        return result

    wh=norm_wh((z['batch'],z['expires'],z['qty']) for z in case['init_wh_lots'])
    st=tuple(norm_store((z['expires'],z['qty']) for z in a) for a in case['init_store_lots'])
    pipe=norm_pipe((z['arrive'],-1 if z['dest']=='wh' else z['dest'],z.get('batch','_store'),z['expires'],0,z['qty']) for z in case.get('init_pipeline',[]))
    costs=visit(0,tuple(retained),wh,tuple(st for _ in retained),pipe,case['protection_budget'],case['assay_budget'],got['policy'])
    losses=[costs[j] for j in retained];assert got['scenario_costs']==losses
    n=sum(w*c for w,c in zip(weights,losses))+case['risk_weight']*W*max(losses);g=gcd(n,W)
    assert got['objective']==[n//g,W//g]
    assert got['objective']==golden['objective'],'batch-assay objective is not globally optimal'
    assert got['policy']==golden['policy'],'batch-assay policy is not the canonical optimum'
    assert got['scenario_costs']==golden['scenario_costs']
