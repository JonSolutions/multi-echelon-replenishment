"""Independent expected values; authoring-only modules are NOT shipped in /tests."""
import json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'authoring/provenance'))
import independent_classic, independent_age
for path in sorted((ROOT/'tests/cases').glob('*.json')):
    c=json.loads(path.read_text())
    out=(independent_age if c.get('age_mode') else independent_classic).simulate(c)
    (ROOT/'tests/goldens'/path.name).write_text(json.dumps(out,separators=(',',':'))+'\n')
for path in ['example.json','age_example.json']:
    c=json.loads((ROOT/'environment/app/data'/path).read_text())
    out=(independent_age if c.get('age_mode') else independent_classic).simulate(c)
    (ROOT/'environment/app/data'/path.replace('.json','_expected.json')).write_text(json.dumps(out,separators=(',',':'))+'\n')
