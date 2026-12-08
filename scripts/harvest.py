"""Collecte ClinicalTrials.gov (France + Belgique).

Deux passes :
 1. requête par condition (COND) — précise, elle fournit l'essentiel du corpus ;
 2. rattrapage : balayage de TOUTES les études actives FR/BE avec un jeu de champs réduit,
    puis filtre STRICT (rules.py) sur conditions / mots-clés / titre. Les fiches néphrologiques
    dont la condition déclarée ne contient aucun des termes de COND (« Sepsis » pour une étude
    de protéinurie, « Spinal Dysraphism » pour des complications urinéphrologiques…) ne sont
    plus perdues. Les fiches retenues en 2e passe sont ensuite rechargées en entier.
"""
import json, urllib.request, urllib.parse, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rules import STRICT, txt

out = sys.argv[1]
COND = ('kidney OR renal OR nephropathy OR nephritis OR glomerulonephritis OR glomerulopathy OR glomerulosclerosis '
        'OR "nephrotic syndrome" OR dialysis OR hemodialysis OR "peritoneal dialysis" OR nephrology OR uremic '
        'OR "IgA nephropathy" OR "lupus nephritis" OR "ANCA" OR "hemolytic uremic syndrome" OR "C3 glomerulopathy" '
        'OR "polycystic kidney" OR Alport OR Fabry OR cystinosis OR "membranous nephropathy" OR FSGS OR nephrolithiasis '
        'OR "kidney stones" OR hyperoxaluria OR "end stage renal disease" OR "kidney failure" OR hyperkalemia')
STAT = 'RECRUITING,NOT_YET_RECRUITING,ENROLLING_BY_INVITATION,ACTIVE_NOT_RECRUITING,UNKNOWN'  # UNKNOWN trié dans process.py
API = 'https://clinicaltrials.gov/api/v2/studies?'

def pages(params):
    tok = None
    while True:
        q = dict(params, pageSize=1000, countTotal='true', format='json')
        if tok: q['pageToken'] = tok
        d = json.load(urllib.request.urlopen(API + urllib.parse.urlencode(q), timeout=180))
        yield d
        tok = d.get('nextPageToken')
        if not tok: return

allst = {}
# ---- passe 1 : requête par condition
for country in ('France', 'Belgium'):
    n = 0
    for d in pages({'query.cond': COND, 'query.locn': country, 'filter.overallStatus': STAT}):
        for s in d['studies']:
            allst[s['protocolSection']['identificationModule']['nctId']] = s; n += 1
    print(country, 'condition', n)
print('passe 1 :', len(allst))

# ---- passe 2 : rattrapage sur le balayage complet
FIELDS = 'NCTId,BriefTitle,OfficialTitle,Condition,Keyword'
extra = set()
for country in ('France', 'Belgium'):
    seen = 0
    for d in pages({'query.locn': country, 'filter.overallStatus': STAT, 'fields': FIELDS}):
        for s in d['studies']:
            seen += 1
            idm = s['protocolSection']['identificationModule']
            nct = idm['nctId']
            if nct in allst or nct in extra: continue
            cm = s['protocolSection'].get('conditionsModule', {})
            if STRICT.search(txt(*cm.get('conditions', []), *cm.get('keywords', []),
                                 idm.get('briefTitle', ''), idm.get('officialTitle', ''))):
                extra.add(nct)
    print(country, 'balayage', seen)
print('rattrapage : ', len(extra), 'fiches à recharger')

ids = sorted(extra)
for i in range(0, len(ids), 50):
    lot = ids[i:i + 50]
    for d in pages({'filter.ids': ','.join(lot)}):
        for s in d['studies']:
            allst[s['protocolSection']['identificationModule']['nctId']] = s

json.dump(allst, open(out, 'w'))
print('unique', len(allst))
