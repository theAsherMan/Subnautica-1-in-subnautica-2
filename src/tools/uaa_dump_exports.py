"""Print the property tree of chosen exports of a uaa.exe JSON dump (UAssetAPI), e.g. the components of a cooked L_Main World Partition cell.
Usage: python -I src/tools/uaa_dump_exports.py <dump.json> <export index> [<export index> ...]   (indices are 0-based positions in "Exports")
Recipe: research/features/biome_ambience.md "Tools". Only NormalExport data is decoded; RawExport (actors of cooked maps) is not."""
import json,sys
d=json.load(open(sys.argv[1],encoding='utf-8'))
ex=d['Exports']
def flat(p,ind=0):
    t=p['$type'].split('.')[-1].split(',')[0].replace('PropertyData','')
    n=p['Name']
    v=p.get('Value')
    if isinstance(v,list) and v and isinstance(v[0],dict) and '$type' in v[0]:
        print(' '*ind+f'{n} [{t}]')
        for q in v: flat(q,ind+2)
    else:
        s=json.dumps(v)
        if len(s)>140: s=s[:140]+'...'
        print(' '*ind+f'{n} [{t}] = {s}')
for i in map(int,sys.argv[2:]):
    e=ex[i]
    print('=====',i,e['ObjectName'],'outer',e.get('OuterIndex'))
    if 'Data' in e:
        for p in e['Data']: flat(p,2)
    else:
        print('  (raw) keys',list(e.keys()))
