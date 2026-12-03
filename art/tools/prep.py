import json,sys,collections
P='src/main/resources/'
gt={}
for l in open('gt_tree.txt',encoding='utf8'):
    meta,path=l.rstrip('\n').split('\t',1); gt[path[len(P):]]=meta.split()[2]
uu={}
for l in open('uu_tree.txt',encoding='utf8'):
    meta,path=l.rstrip('\n').split('\t',1); uu[path]=meta.split()[2]
# history
commits=[];cur=None
for l in open('gtlog.txt',encoding='utf8'):
    l=l.rstrip('\n')
    if l.startswith('C\t'):
        _,sha,an,ad,subj=l.split('\t',4); cur=len(commits); commits.append((sha,an,ad,subj,[]))
    elif l and cur is not None:
        commits[cur][4].append(l.split('\t'))
hist=collections.defaultdict(list)  # path -> list of (commit idx, status)
for i in range(len(commits)-1,-1,-1):
    for parts in commits[i][4]:
        st=parts[0][0]
        if st=='R':
            old,new=parts[1],parts[2]
            h=hist.pop(old,[])+hist.get(new,[]); h.append((i,parts[0])); hist[new]=h
        elif st=='C': 
            hist[parts[2]]=list(hist.get(parts[1],[]))+[(i,'A')]
        elif st=='D': hist.pop(parts[1],None)
        else: hist[parts[1]].append((i,st))
json.dump({'gt':gt,'uu':uu},open('trees.json','w'))
out={}
miss=0
for p in gt:
    k=P+p
    if k not in hist: miss+=1
    out[p]=[(commits[i][0],s) for i,s in sorted(hist.get(k,[]),key=lambda x:-x[0])]
print('no history',miss)
json.dump({'commits':[c[:4] for c in commits],'hist':out},open('hist.json','w'))
