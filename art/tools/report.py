import json, collections
o = json.load(open('../texture-audit.json'))


def folder(p):
    s = p.split('/'); ns = s[1]
    if ns == 'gregtech':
        if s[2] == 'textures':
            if len(s) == 4:
                return 'gregtech/textures (top-level files)'
            if s[3] in ('items', 'blocks') and len(s) > 5 and s[4] in ('materialicons', 'iconsets'):
                return 'gregtech/textures/%s/%s' % (s[3], s[4])
            return 'gregtech/textures/' + s[3]
        return 'gregtech/' + s[2] + '/' + (s[3] if len(s) > 4 else '')
    return ns + '/' + (s[2] if len(s) > 3 else '')


def rkind(v):
    if v['commits']:
        return 'credited commit: ' + v['commits'][0]
    r = v['reasons'][0]
    if r.startswith('byte-identical'):
        return 'byte-identical blob to UU-Tex'
    if 'different path' in r:
        return 'pixel-identical to a UU-Tex file at another path'
    if r.startswith('pixel-identical to UU-Tex'):
        return 'pixel-identical to UU-Tex same-path file'
    if 'older UU-Tex' in r:
        return 'matches an older UU-Tex version of the same path'
    return 'near match (>=90% equal pixels) to UU-Tex'


tot = collections.defaultdict(collections.Counter)
for p, v in o.items():
    tot[folder(p)][v['status']] += 1; tot[folder(p)]['all'] += 1
S = collections.Counter(v['status'] for v in o.values())
L = []
L.append('# GT5u texture licence audit (UU-Tex derivation)\n')
L.append('GT5u master `b1aee6fa1af8a483d02e84e1598cc5fe74faa0ba`, 12307 PNGs under `src/main/resources/assets/`. Machine-readable result: `texture-audit.json`. Scripts: `tools/` (prep.py, cmp.py, classify.py, report.py).\n')
L.append('## Method\n')
L.append('''1. Blobless full-history clone of GT5u, plus a full clone of UU-Tex (https://github.com/Jimbno/UU-Tex, 419 commits, authors Jimbno 130 and revurii 289; pack targets "GTNH 2.9.X"; layout `assets/<namespace>/textures/...`, the same relative paths as GT5u's `src/main/resources/assets/...`; 16260 PNGs, 13400 under `gregtech`). The UU-Tex repo contains no LICENSE file and its README states no licence; the CC BY-NC-SA 3.0 claim comes from the task brief, not from the repo.
2. Per-file history: one `git log --name-status -M -- '*.png'` pass (renames followed, including the old subtree-merge paths such as `gtneioreplugin/src/...`), replayed oldest to newest into a per-path commit list.
3. Commit evidence: all commit messages (subject and body) touching any PNG were grepped for UU-Tex, UUTex, Jimbno, revurii, Hexa, MVUU, Dark.UI, "texture pack", "new textures from/by"; all commit authors were checked against UU-Tex contributors (Jimbno, revurii from its git log; Hexakosioihexekontahexa, Aerospacee, lilpaladin1, Ranzuu from its README).
4. Content evidence, each GT5u PNG against UU-Tex (current files and every historical blob of every UU-Tex path): (a) identical git blob hash at any path; (b) identical decoded RGBA pixels (transparent pixels normalised, at least 16 opaque pixels) at any current UU-Tex path; (c) for same-path pairs the share of equal pixels among pixels non-transparent in either image (integer-ratio resolution differences are downsampled, animation strips compare the first frame); 99.9% or more counts as "exact", 90% or more as "near".
5. Status: `redraw` if a credited commit touched the file or it matches UU-Tex by (a), (b) or (c); `exclude_ic2` for the `ic2` namespace; otherwise `ship`. Extra JSON fields: `direction` (`gt5u_content_older` when the GT5u file's content-producing commit predates the first UU-Tex commit holding that content, else `uutex_content_older_or_same`), `uutex_ref`, `flags`.
''')
L.append('## Totals\n')
L.append('| status | files |\n|---|---|')
for k in ('redraw', 'ship', 'exclude_ic2'):
    L.append('| %s | %d |' % (k, S[k]))
L.append('| all | %d |\n' % len(o))
L.append('## Per top-level folder\n')
L.append('The `materialicons` icon sets are on their own lines (items = the 10k meta-item icons).\n')
L.append('| folder | redraw | ship | exclude_ic2 | total |\n|---|---|---|---|---|')
for f, c in sorted(tot.items(), key=lambda x: -x[1]['all']):
    L.append('| %s | %d | %d | %d | %d |' % (f, c['redraw'], c['ship'], c['exclude_ic2'], c['all']))
L.append('')
L.append('## UU-Tex-linked commits found\n')
L.append('''- `9c2b103c12` miozune, 2022-11-06, "Update textures by Jimbno (#23)" (history of the merged-in NEI ore plugin repo): rewrites the `gtneioreplugin/textures/blocks/*` ore preview cubes. Files still carrying it at HEAD: 105.
- `58c7446c85` boubou19, 2022-11-17, "added new capes, credit to @Jimbno (#1519)": adds the cape textures `gregtech/textures/Steam.png`, `Neutronium.png`, `Stargate.png`, `Titanium.png` (4 files).
- No commit in GT5u was authored by Jimbno or revurii. Ranzu (Shadow.UI author) is the only UU-Tex-ecosystem author who touched PNGs; those files are flagged in the JSON but stay `ship` unless they also match UU-Tex. Aerospacee's only commit touches sounds.
- Other credit lines seen but unrelated to UU-Tex (shipped): GDCloud circuits and coils (#2757, #1170 with BlueRaven), Spluff MAX circuits (#1030), EmeraldsEmerald items, LogicFalls coils (2018), Embri (#7925), EtVitki Spacetime (README).
- The README attribution ("Some textures/ideas have been taken from future versions of GT and texture pack authors for GTNH. Credit goes to Jimbno for the UU-Tex texture pack and its contributions to the base pack here") names no files, so per-file linkage beyond the two commits rests on content matching.
''')
L.append('## Content matches (including the credited commits)\n')
kinds = collections.Counter(rkind(v) for v in o.values() if v['status'] == 'redraw')
for k, n in kinds.most_common():
    L.append('- %s: %d' % (k, n))
dirs = collections.Counter(v.get('direction') for v in o.values() if v['status'] == 'redraw' and v['uutex_match'])
L.append('\nDirection of the content matches: %s. `gt5u_content_older` means the GT5u file reached its current content before UU-Tex first held it, so UU-Tex probably copied from GT5u (or both from a common GT source). Those are still listed as `redraw` to be safe; filter the JSON on `direction` to relax.\n' % dict(dirs))
fl = [p for p, v in o.items() if any('partial' in f for f in v.get('flags',[]))]
rz = sum(1 for v in o.values() if any('Ranzu' in f for f in v.get('flags',[])))
L.append('## Uncertainties\n')
L.append('''- UU-Tex is a retexture that mostly replaces GT5u art, so few paths match (7447 same-path pairs, only 25 byte-identical). A hand redraw of UU-Tex art (different pixels, same idea) cannot be detected by hashes; only the two credited commits and the README line speak to that.
- UU-Tex's git history starts 2022-04-09 although the pack existed earlier; GT5u files older than that cannot be dated against it.
- Many same-path identical files are generic placeholders shared by many GT5u files; their `direction` is mostly `gt5u_content_older`.
- %d files have 50-90%% similarity to a UU-Tex same-path file (flagged `partial similarity`, status `ship`); review if a stricter line is wanted.
- Ranzu-touched files (flag in JSON): %d, status `ship`.
- Non-PNG assets (mcmeta, lang, models, sounds) were not audited; `.mcmeta` files beside a redrawn PNG should be treated with it.
- The LGPL status of `ship` files rests on the GT5u repo licence; files with other credits (above) need their credit lines.
''' % (len(fl), rz))
L.append('## Redraw list\n')
groups = collections.defaultdict(list)
for p, v in o.items():
    if v['status'] == 'redraw':
        groups[folder(p)].append((p, v))
for f in sorted(groups):
    items = sorted(groups[f]); ks = collections.Counter(rkind(v) for _, v in items)
    L.append('### %s (%d)\n' % (f, len(items)))
    L.append('Reasons: ' + '; '.join('%s x%d' % (k, n) for k, n in ks.most_common()) + '\n')
    for p, v in items:
        extra = ''
        if v['uutex_match']:
            extra = ' [%s%s]' % (v['uutex_match'], ', ' + v['direction'].replace('_', ' ') if v.get('direction') else '')
        L.append('- `%s`%s' % (p[len('assets/'):], extra))
    L.append('')
open('../REDRAWN.md', 'w', encoding='utf8').write('\n'.join(L))
mi = sum(1 for p, v in o.items() if '/items/materialicons/' in p and v['status'] == 'redraw')
bi = sum(1 for p, v in o.items() if '/blocks/iconsets/' in p and v['status'] == 'redraw')
bm = sum(1 for p, v in o.items() if '/blocks/materialicons/' in p and v['status'] == 'redraw')
print(S, 'items/materialicons', mi, 'blocks/iconsets', bi, 'blocks/materialicons', bm)
print(kinds); print(dirs); print('partial', len(fl), 'ranzu', rz)
