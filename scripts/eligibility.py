"""Extraction des seuils de DFG, de protéinurie et d'âge dans les critères d'inclusion.

Le texte des critères est libre, en anglais, et rédigé différemment par chaque promoteur :
l'extraction est forcément approximative. Elle est donc volontairement PERMISSIVE — en cas de
doute on garde l'étude — parce qu'une étude affichée à tort se vérifie en dix secondes sur la
fiche, alors qu'une étude masquée à tort ne sera jamais vue.

Deux règles de prudence :
  * le plancher de DFG retenu est la plus basse valeur citée (les cohortes exploratoires
    descendent sous le critère principal : « eGFR ≥ 30 ... ou 20-<30 pour la cohorte
    exploratoire » a pour plancher réel 20) ;
  * un plafond n'est retenu que si la fiche ne donne aucun plancher, sinon le « <30 » de la
    même phrase deviendrait un plafond et masquerait un patient à 60.
"""
import re

NUM = r'(\d+(?:[.,]\d+)?)'
GFR_TERM = r'(?:e?GFR|glomerular filtration rate|filtration glom[eé]rulaire|\bDFG\b|creatinine clearance|CrCl)'
PAT_GFR = [
    (re.compile(GFR_TERM + r'[^.;\n]{0,60}?(?:of|de)?\s*' + NUM + r'\s*(?:to|-|–|and|et|a|à)\s*' + NUM + r'\s*(?:ml|mL)', re.I), 'range'),
    (re.compile(GFR_TERM + r'[^.;\n]{0,40}?(?:≥|>=|greater than or equal to|at least|above|superieur|supérieur|>)\s*' + NUM, re.I), 'min'),
    (re.compile(NUM + r'\s*(?:ml|mL)/min[^.;\n]{0,30}?(?:≤|<=|or less|<)\s*' + GFR_TERM, re.I), 'max'),
    (re.compile(GFR_TERM + r'[^.;\n]{0,40}?(?:≤|<=|less than or equal|below|under|inferieur|inférieur|<)\s*' + NUM, re.I), 'max'),
]
PROT_TERM = (r'(?:u?PCR|UACR|\bACR\b|urin\w*\s+(?:protein|albumin)[^.;\n]{0,30}?|protein\w*\s*/\s*creatinin\w*|'
             r'albumin\w*\s*/\s*creatinin\w*|proteinuria|prot[eé]inurie|albuminuria)')
PAT_PROT = re.compile(PROT_TERM + r'[^.;\n]{0,45}?(?:≥|>=|greater than or equal to|at least|above|>|de)\s*'
                      + NUM + r'\s*(m?g)\s*/?\s*(g|day|24\s*h|jour|mmol)?', re.I)
# phrase d'où vient le seuil, pour l'afficher à l'utilisateur
PAT_SENT = re.compile(r'[^.;\n*]*(?:e?GFR|glomerular filtration|u?PCR|UACR|proteinuria|albuminuria|urine protein)[^.;\n]*', re.I)

def _f(x):
    return float(x.replace(',', '.'))

def gfr(t):
    mins, maxs, rng = [], [], []
    for rx, kind in PAT_GFR:
        for m in rx.finditer(t):
            try:
                if kind == 'range':
                    a, b = _f(m.group(1)), _f(m.group(2))
                    if a > b: a, b = b, a
                    if 0 < a < 200 and 0 < b <= 200: rng.append((a, b))
                else:
                    v = _f(m.group(1))
                    if 0 < v < 200: (mins if kind == 'min' else maxs).append(v)
            except Exception:
                pass
    los = mins + [a for a, _ in rng]
    lo = min(los) if los else None
    hi = max(maxs) if (maxs and not los) else (max(b for _, b in rng) if (rng and not los and not maxs) else None)
    return lo, hi

def prot(t):
    """Seuil minimal de protéinurie, ramené en g/g (≈ g/24 h). mg/mmol converti par 8,84."""
    best = None
    for m in PAT_PROT.finditer(t):
        try:
            v = _f(m.group(1)); u = (m.group(2) or '').lower(); d = (m.group(3) or '').lower()
            if 'mmol' in d: v = v * 8.84 / 1000 if u == 'mg' else v * 8.84
            elif u == 'mg': v = v / 1000
            if 0 < v < 30: best = v if best is None else min(best, v)
        except Exception:
            pass
    return best

AGE = re.compile(r'(\d+)\s*(year|month|week|day)', re.I)
def age_years(s):
    m = AGE.search(s or '')
    if not m: return None
    v, u = int(m.group(1)), m.group(2).lower()
    return v if u == 'year' else round(v / {'month': 12, 'week': 52, 'day': 365}[u], 2)

def extract(criteria, min_age='', max_age=''):
    """-> dict compact pour data.json, ou {} si rien d'exploitable."""
    incl = re.split(r'exclusion criteri', criteria or '', flags=re.I)[0]
    lo, hi = gfr(incl)
    pr = prot(incl)
    a0, a1 = age_years(min_age), age_years(max_age)
    out = {}
    if lo is not None: out['gmin'] = lo
    if hi is not None: out['gmax'] = hi
    if pr is not None: out['pmin'] = round(pr, 3)
    if a0 is not None: out['amin'] = a0
    if a1 is not None: out['amax'] = a1
    if lo is not None or hi is not None or pr is not None:
        phr = [re.sub(r'\s+', ' ', x).strip(' -*') for x in PAT_SENT.findall(incl)]
        phr = [x for x in phr if len(x) > 12][:3]
        if phr: out['q'] = ' / '.join(phr)[:300]
    return out
