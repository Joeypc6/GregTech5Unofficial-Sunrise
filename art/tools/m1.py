import json,collections
t=json.load(open('trees.json'));gt,uu=t['gt'],t['uu']
same=[p for p in gt if p in uu]
ex=[p for p in same if gt[p]==uu[p]]
print('gt',len(gt),'same path',len(same),'exact same path',len(ex))
byh=collections.defaultdict(list)
for p,h in uu.items(): byh[h].append(p)
other=[p for p in gt if p not in uu and gt[p] in byh]
print('exact other-path',len(other))
c=collections.Counter(p.split('/')[1] for p in same); print(c.most_common(8))
c=collections.Counter('/'.join(p.split('/')[3:5]) for p in ex); print(c.most_common(15))
print(other[:10])
