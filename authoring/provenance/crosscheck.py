"""Authoring-only reproducibility and cross-implementation audit."""
import json, glob, pathlib, random, sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'solution'),str(ROOT/'authoring/provenance'),str(ROOT/'tests')]
import reference_engine, independent_classic, independent_age, checker, adaptive_checker

def main():
    paths=sorted(glob.glob(str(ROOT/'tests/cases/*.json')))
    for path in paths:
        scenario=json.loads(pathlib.Path(path).read_text())
        reference=reference_engine.simulate(scenario)
        expected=json.loads((ROOT/'tests/goldens'/pathlib.Path(path).name).read_text())
        if scenario.get('experiment_mode'):
            assert reference==expected,path
            adaptive_checker.check(scenario,reference,expected)
        else:
            independent=(independent_age if scenario.get('age_mode') else independent_classic).simulate(scenario)
            assert reference['periods']==independent['periods']==expected['periods'],path
            assert checker.check(scenario,reference)==[],path
    rng=random.Random(81); age_paths=[p for p in paths if pathlib.Path(p).name.startswith('age_')]
    for k in range(150):
        scenario=json.loads(pathlib.Path(rng.choice(age_paths)).read_text())
        scenario['scenario_id']='random-'+str(k)
        scenario['warehouse_capacity']=rng.randrange(40)
        scenario['supplier_capacity']=rng.randrange(25)
        scenario['review_period']=[rng.randrange(1,7) for _ in scenario['review_period']]
        scenario['store_leads']=[rng.randrange(1,7) for _ in scenario['store_leads']]
        scenario['shelf_life']=rng.randrange(1,10)
        assert reference_engine.simulate(scenario)==independent_age.simulate(scenario),k
    print(f'CHECKED: {len(paths)} fixtures, 150 independent randomized age cases; no mismatches')
if __name__=='__main__':main()
