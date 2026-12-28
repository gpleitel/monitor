# Actualizador del Monitor internacional (versión iPhone). Uso: python3 -I actualizar.py CARPETA
# Lee CARPETA/datos.json, CARPETA/hist.json y CARPETA/motor.js, consulta solo fuentes públicas que admiten lectura automática y escribe datos.json, hist.json, nucleo.json, series.json y argm.json.
# Reglas: si una fuente falla o da algo raro, queda el último valor válido con su fecha. Nunca se estima un dato.
# Sin actualización automática (TradingView, Yahoo, CME, A3, WSJ y Rava no la admiten): futuros, ETF, DXY, MOVE, bolsas del mundo
# (salvo Nikkei), gamma, McClellan, balances y cartera 4x25. Quedan con la fecha de la última foto de la PC.
import sys, json, re, io, csv, os, math, statistics, subprocess, datetime as dt
from zoneinfo import ZoneInfo
W = sys.argv[1]
P = lambda f: os.path.join(W, f)
D = json.load(open(P('datos.json'), encoding='utf-8'))
H = json.load(open(P('hist.json'), encoding='utf-8'))
AR, NY = ZoneInfo('America/Argentina/Buenos_Aires'), ZoneInfo('America/New_York')
now = dt.datetime.now(AR); hoy = now.strftime('%Y-%m-%d')
M = D['meta']; G = M['grupos']; LOG = []
ANTES = json.dumps([D, H], sort_keys=True)
z = lambda s: int(str(s).replace('-', '')[:8])
iso = lambda n: f'{str(n)[:4]}-{str(n)[4:6]}-{str(n)[6:8]}'
r = lambda x, n: round(float(x), n)


def get(url, t=40):
    for i in range(2):
        p = subprocess.run(['curl', '-gsSfL', '-m', str(t), url], capture_output=True)
        if p.returncode == 0 and p.stdout: return p.stdout
    raise RuntimeError(f'sin respuesta ({p.stderr.decode()[-80:].strip()})')
J = lambda u: json.loads(get(u))
def fred(i, desde='1999-12-31'):
    o = []
    for l in get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={i}&cosd={desde}').decode().splitlines()[1:]:
        a = l.split(',')
        if len(a) > 1 and re.match(r'^-?[\d.]+$', a[1]) and a[1] != '.': o.append((a[0], float(a[1])))
    if not o: raise RuntimeError(f'FRED {i} vacío')
    return o

def grupo(gid):
    """Corre una fuente. Devuelve la fecha del dato; ante un error deja todo como estaba."""
    def deco(fn):
        bk = json.dumps([D, H])
        g = G[gid]
        try:
            f = fn()
            if f: g['f'] = f
            g['ok'] = 1; g.pop('err', None)
        except Exception as e:
            d, h = json.loads(bk); m = D['meta']; D.clear(); D.update(d); D['meta'] = m; H.clear(); H.update(h)
            g['ok'] = 0; g['err'] = str(e)[:140]; LOG.append(f"{g['n']}: {e}")
        return fn
    return deco

def mesantes(d):  # misma fecha, un mes antes
    a = dt.date.fromisoformat(d); y, m = (a.year, a.month - 1) if a.month > 1 else (a.year - 1, 12)
    for k in (a.day, 30, 29, 28):
        try: return dt.date(y, m, min(k, a.day)).isoformat()
        except ValueError: pass
def foto(k, s, src, prov=0, dec=None):
    """tv[k] desde una serie [(fecha, cierre)]"""
    d, c = s[-1]; ant = [v for x, v in s if x <= mesantes(d)]
    v = [x for _, x in s[-200:]]
    old = D['tv'].get(k) or {}
    if old.get('c') and old.get('f') and z(old['f']) > z(d): return
    if old.get('c') and abs(c / old['c'] - 1) > .35 and k not in ('VIX',): raise RuntimeError(f'{k}: salto fuera de rango {old["c"]} -> {c}')
    D['tv'][k] = {'c': c, 'h': (c / s[-2][1] - 1) * 100, 'm': sum(v) / 200 if len(v) == 200 else None, 'p': (c / ant[-1] - 1) * 100 if ant else None, 'f': d, 'src': src, 'prov': prov}
def serie(k, s, n=501):
    s = s[-n:]; D['s'][k] = {'t': [z(d) for d, _ in s], 'c': [float('%.6g' % v) for _, v in s]}

# ---------- EE.UU.: índices ----------
SPX = []
@grupo('cboe')
def _():
    X = {}
    for i in ('SPX', 'VIX', 'VIX3M', 'VVIX'):
        o = []
        for a in csv.reader(io.StringIO(get(f'https://cdn-api.cboe.com/api/global/us_indices/daily_prices/{i}_History.csv').decode())):
            if re.match(r'\d\d/\d\d/\d{4}$', a[0]) and float(a[-1]) > 0: o.append((f'{a[0][6:]}-{a[0][:2]}-{a[0][3:5]}', float(a[-1])))
        o.sort(); X[i] = [x for x in o if dt.date.fromisoformat(x[0]).weekday() < 5]   # el archivo a veces trae un domingo
    s = X['SPX']; SPX[:] = s; rd = {d for d, _ in s}; X['VIX'] = [x for x in X['VIX'] if x[0] in rd]; X['VVIX'] = [x for x in X['VVIX'] if x[0] in rd]   # solo ruedas de NY
    for i, k in (('SPX', 'SPX'), ('VIX', 'VIX')): foto(k, X[i][-600:], 'Cboe'); serie(k, X[i], 501)
    serie('VVIX', X['VVIX'])
    v3 = dict(X['VIX3M']); serie('VIX/VIX3M', [(d, v / v3[d]) for d, v in X['VIX'] if v3.get(d)])
    if X['VIX'][-1][0] != s[-1][0] or s[-1][0] not in v3: LOG.append('Cboe: índices con fechas distintas')
    e = D['esc']['d']['SPX']; t = D['tv']['SPX']
    D['esc']['d']['SPX'] = [t['c'], t['m'], max(e[2], t['c']), t['p'], t['h']]; D['esc']['f']['SPX'] = s[-1][0]
    D['liq']['t']['sp'] = t['c']; D['liq']['t']['dia']['sp'] = r(t['h'], 3); D['liq']['t']['fd']['sp'] = s[-1][0]
    # racha de ruedas seguidas desde el 2000
    q = [x for x in s if x[0] >= '2000-01-01']; R = []; di = n = 0; fin = ''
    for i in range(1, len(q)):
        sg = (q[i][1] > q[i-1][1]) - (q[i][1] < q[i-1][1])
        if sg and sg == di: n += 1; fin = q[i][0]
        else:
            if n: R.append((di, n, fin))
            di, n, fin = sg, 1 if sg else 0, q[i][0]
    ig = [x for x in R if x[0] == di and x[1] >= n]; b = sorted([x for x in R + [(di, n, fin)] if x[0] == -1], key=lambda x: -x[1])[0]
    D['ex']['racha'] = {'dir': di, 'n': n, 'hasta': fin, 'desde': q[0][0], 'veces': len(ig), 'ult': ig[-1][2] if ig else '', 'fechas': [x[2] for x in ig[-6:]], 'maxBaja': [b[1], b[2]]}
    M['sesion'] = s[-1][0]
    return s[-1][0]
@grupo('sox')
def _():
    n = dict((iso(t), c) for t, c in zip(*[D['s']['SOX'][x] for x in 'tc'])); n.update({d: v for d, v in fred('NASDAQSOX', '2024-06-01') if d > '2026-12-01'})
    s = sorted(n.items()); foto('SOX', s, 'Nasdaq vía FRED'); serie('SOX', s); return s[-1][0]
@grupo('nikkei')
def _():
    n = dict((iso(t), c) for t, c in zip(*[D['s']['NI225'][x] for x in 'tc'])); n.update({d: v for d, v in fred('NIKKEI225', '2026-12-01')})
    s = sorted(n.items()); foto('NI225', s, 'Nikkei vía FRED'); serie('NI225', s); return s[-1][0]
@grupo('tesoro')
def _():
    a, b = [], []
    for y in range(now.year - 2, now.year + 1):
        try: t = get(f'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&_format=csv').decode()
        except RuntimeError:
            if y == now.year and now.month == 1: continue
            raise
        for x in csv.DictReader(io.StringIO(t)):
            d = x['Date']; d = f'{d[6:]}-{d[:2]}-{d[3:5]}'
            if x.get('10 Yr'): a.append((d, float(x['10 Yr'])))
            if x.get('2 Yr'): b.append((d, float(x['2 Yr'])))
    a.sort(); b.sort(); foto('US10Y', a, 'Tesoro de EE.UU.'); foto('US02Y', b, 'Tesoro de EE.UU.'); serie('US10Y', a)
    t = D['tv']['US10Y']; D['esc']['d']['US10Y'] = [t['c'], t['m'], max(v for _, v in a[-252:]), t['p'], t['h']]; D['esc']['f']['US10Y'] = a[-1][0]
    return a[-1][0]
@grupo('bce')
def _():
    j = J('https://api.frankfurter.dev/v1/2024-12-01..?base=USD&symbols=JPY,EUR')['rates']
    y = sorted((d, v['JPY']) for d, v in j.items()); e = sorted((d, 1 / v['EUR']) for d, v in j.items())
    foto('USDJPY', y, 'BCE, referencia diaria'); foto('EURUSD', e, 'BCE, referencia diaria'); serie('USDJPY', y); serie('EURUSD', e); return y[-1][0]
@grupo('btc')
def _():
    n = {}; fin = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)   # solo días UTC completos
    for k in range(3):
        b = fin - dt.timedelta(days=290 * k); a = b - dt.timedelta(days=290)
        for x in J(f'https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400&start={a:%Y-%m-%dT00:00:00Z}&end={b:%Y-%m-%dT00:00:00Z}'):
            t = dt.datetime.fromtimestamp(x[0], dt.timezone.utc)
            if t < fin: n[t.strftime('%Y-%m-%d')] = float(x[4])
    s = sorted(n.items()); D['tv'].pop('BTCUSD', 0); foto('BTCUSD', s, 'Coinbase, cierre 21 h'); serie('BTCUSD', [x for x in s if dt.date.fromisoformat(x[0]).weekday() < 5], 523)
    t = D['liq']['t']; t['btc'] = s[-1][1]; t['dia']['btc'] = r(D['tv']['BTCUSD']['h'], 3); t['fd']['btc'] = s[-1][0]; H['btc'] = s[-1]
    return s[-1][0]

# ---------- acciones y ADR: data912 (último operado; el cierre oficial del día anterior sale de su variación) ----------
ADR = 'GGAL YPF PAM BMA BBAR SUPV CEPU TGS EDN LOMA CRESY IRS TEO VIST'.split()
def sma(v, n): return sum(v[-n:]) / n if len(v) >= n else None
def cruces():
    F, C = H['F'], H['c']; U = D['cru']['u']; F8 = F[-8:]; X = {d: [] for d in F8[1:]}; con = 0; nu = []
    for u in U:
        t = u[0].split(':')[1]; col = C.get(t)
        if not col: nu.append(u); continue
        q = [(d, v) for d, v in zip(F, col) if v is not None]; v = [x for _, x in q]
        if len(v) < 208: nu.append(u); continue
        con += 1; m = {}
        for i in range(max(199, len(v) - 9), len(v)): m[q[i][0]] = (sum(v[i-49:i+1]) / 50, sum(v[i-199:i+1]) / 200, v[i])
        for a, d in zip(F8, F8[1:]):
            if a in m and d in m:
                s1 = (m[d][0] > m[d][1]) - (m[d][0] < m[d][1]); s0 = (m[a][0] > m[a][1]) - (m[a][0] < m[a][1])
                if s1 and s0 and s1 != s0: X[d].append((u, 'g' if s1 > 0 else 'm', m[d]))
        k = m.get(F[-1]); nu.append(u[:4] + ([r(k[0], 4), r(k[1], 4)] if k else u[4:6]))
    dias = []
    for d in reversed(F8[1:]):
        l = sorted(X[d], key=lambda x: -x[0][2])
        dias.append({'d': iso(d), 'n': len(l), 'ng': sum(x[1] == 'g' for x in l), 'prov': 1 if H['prov'] and d == F[-1] else 0,
          'top': [{'t': u[0].split(':')[1], 's': u[0], 'n': u[1], 'sec': u[3], 'cap': u[2], 'k': k, 'px': r(m[2], 2), 's50': r(m[0], 2), 's200': r(m[1], 2)} for u, k, m in l[:10]],
          'resto': [[u[0].split(':')[1], u[2], k, u[0]] for u, k, m in l[10:]]})
    D['cru'].update(asof=iso(F[-1]), conSerie=con, dias=dias, u=nu)
def derivados():
    F, C = H['F'], H['c']; f = iso(F[-1]); a = n = 0
    for t in H['sp']:
        v = [x for x in C.get(t, []) if x is not None]
        if len(v) >= 200 and C[t][-1] is not None: n += 1; a += v[-1] > sum(v[-200:]) / 200
    if n >= 400: D['pct'] = {'n': n, 'a': a, 'f': f, 'prov': H['prov']}
    for t in ADR + ['TSM', 'NVDA']:
        s = [(iso(d), v) for d, v in zip(F, C[t]) if v is not None]
        if s[-1][0] != f: continue
        foto(t, s, 'data912', H['prov'])
        if t in D['s']:
            m = dict(zip(D['s'][t]['t'], D['s'][t]['c'])); m.update({z(d): v for d, v in s[-3:]}); serie(t, sorted((iso(k), v) for k, v in m.items()))
    for t in ('TSM', 'RSP'):
        s = [(iso(d), v) for d, v in zip(F, C[t]) if v is not None]; e = D['esc']['d'][t]
        if s[-1][0] == f:
            v = [x for _, x in s]; ant = [x for d, x in s if d <= mesantes(f)]
            D['esc']['d'][t] = [v[-1], sma(v, 200), max(e[2], v[-1]), (v[-1] / ant[-1] - 1) * 100, (v[-1] / v[-2] - 1) * 100]; D['esc']['f'][t] = f
    cruces(); return f
@grupo('acciones')
def _():
    q = {x['symbol']: x for e in ('usa_stocks', 'usa_adrs') for x in J(f'https://data912.com/live/{e}') if x.get('c') and x.get('pct_change') is not None}
    if len(q) < 2000: raise RuntimeError(f'data912 devolvió solo {len(q)} acciones')
    F, C = H['F'], H['c']; Q = lambda t: q.get(t) or q.get(t.replace('.', '-')) or q.get(t.replace('.', '/'))
    ip = {t: Q(t)['c'] / (1 + Q(t)['pct_change'] / 100) for t in C if Q(t)}; cc = {t: Q(t)['c'] for t in ip}
    if not SPX: raise RuntimeError('sin calendario de ruedas (Cboe)')
    falta = [z(d) for d, _ in SPX if z(d) > int(F[-1])]
    md = lambda i: statistics.median(abs(ip[t] / C[t][i] - 1) for t in ip if C[t][i])
    if len(falta) == 0:
        if H['prov'] and md(-2) < .003 and md(-2) < md(-1):   # misma rueda: refresca el último operado
            for t in cc: C[t][-1] = cc[t]
    elif len(falta) <= 2:
        if len(falta) == 1 and not (md(-1) < .004 and md(-1) < md(-2)): raise RuntimeError('data912 todavía no pasó a la rueda nueva')
        if len(falta) == 2:   # se perdió una corrida: el cierre intermedio es el anterior implícito
            if now.astimezone(NY).strftime('%Y%m%d') != str(falta[1]) or now.astimezone(NY).hour < 16: raise RuntimeError('faltan dos ruedas y no se puede confirmar la fecha')
            for t in C: C[t].append(r(ip[t], 4) if t in ip else None)
            F.append(str(falta[0])); falta = falta[1:]
        else:
            for t in ip:
                k = ip[t] / C[t][-1] if C[t][-1] else 1
                if abs(k - 1) > .08: C[t][:] = [None if v is None else r(v * k, 4) for v in C[t]]; LOG.append(f'{t}: ajuste por desdoblamiento x{k:.4f}')
                if H['prov']: C[t][-1] = r(ip[t], 4)
        for t in C: C[t].append(cc.get(t))
        F.append(str(falta[0])); H['prov'] = 1
        while len(F) > 215:
            F.pop(0)
            for t in C: C[t].pop(0)
    else: raise RuntimeError(f'faltan {len(falta)} ruedas de historia: hay que recargar los cierres desde la PC')
    return derivados()

# ---------- FRED: repo, crédito con grado de inversión y liquidez ----------
@grupo('fred')
def _():
    S, I, E = (dict(fred(x, '2025-06-01')) for x in ('SOFR', 'IORB', 'EFFR')); d = sorted(x for x in S if x in I); sp = [round(100 * (S[x] - I[x])) for x in d]
    D['ex']['repo'] = {'d': d[-1], 'sofr': S[d[-1]], 'iorb': I[d[-1]], 'effr': E.get(d[-1]), 'spr': sp[-1], 'a5': r(sum(sp[-5:]) / 5, 1), 'arriba10': sum(x > 0 for x in sp[-10:]), 'ser': [d[-131:], sp[-131:]]}
    q = fred('BAMLC0A0CM', '2016-01-01'); d = [x for x, _ in q]; v = [round(100 * x) for _, x in q]; u = v[-252:]; mx = max(u)
    ds = next((d[i] for i in range(len(v) - 2, -1, -1) if v[i] >= v[-1]), '')
    D['ex']['ig'] = {'d': d[-1], 'v': v[-1], 'v5': v[-6], 'v21': v[-22], 'avg': r(sum(u) / 252, 1), 'max1a': mx, 'maxd': max(x for x, y in zip(d[-252:], u) if y == mx), 'desde': ds, 'ser': [d[-261:], v[-261:]]}
    return D['ex']['repo']['d']
def lastle(s, d):
    lo, hi = 0, len(s) - 1
    if not s or s[0][0] > d: return None
    while lo < hi:
        m = (lo + hi + 1) // 2
        if s[m][0] <= d: lo = m
        else: hi = m - 1
    return s[lo]
def pctl(v):
    x = sorted(a for a in v if a is not None); import bisect
    return [None if a is None else r(100 * bisect.bisect_left(x, a) / ((len(x) - 1) or 1), 1) for a in v]
@grupo('liquidez')
def _():
    S = {k: fred(k, '2015-01-01') for k in 'WALCL WTREGEN RRPONTSYD WRESBAL ECBASSETSW JPNASSETS DEXUSEU DEXJPUS'.split()}
    w = []
    for d, b in S['WALCL']:
        if d < '2016-01-01': continue
        t = lastle(S['WTREGEN'], d); rr = lastle(S['RRPONTSYD'], d); rs = lastle(S['WRESBAL'], d); rv = rr[1] * 1000 if rr else 0
        w.append((d, b / 1000, t[1] / 1000, rv / 1000, (b - t[1] - rv) / 1000, rs[1] / 1000 if rs else None))
    wd, bal, tga, rrp, net, res = (list(x) for x in zip(*w)); n = len(wd)
    chg = lambda a, i, k, e=0: None if i < k or not a[i-k] or a[i] is None else ((a[i] / a[i-k]) ** e - 1 if e else a[i] / a[i-k] - 1)
    ma = [None if i < 3 else sum(net[i-3:i+1]) / 4 for i in range(n)]; y = [chg(net, i, 52) for i in range(n)]; c13 = [chg(ma, i, 13, 4) for i in range(n)]; ix = pctl(c13)
    md, gl = [], []; Y, m = 2016, 1; ul = S['WALCL'][-1][0]; boj = ''
    while (Y, m) <= (now.year, now.month):
        nY, nm = (Y + 1, 1) if m == 12 else (Y, m + 1); end = (dt.date(nY, nm, 1) - dt.timedelta(1)).isoformat(); cap = min(end, ul)
        f, e, eu, j, jy = lastle(S['WALCL'], cap), lastle(S['ECBASSETSW'], cap), lastle(S['DEXUSEU'], cap), lastle(S['JPNASSETS'], f'{Y}-{m:02d}-01'), lastle(S['DEXJPUS'], cap)
        if f and e and eu and j and jy and (not md or cap > md[-1]): boj = j[0]; md.append(cap); gl.append(r(f[1] / 1e6 + e[1] * eu[1] / 1e6 + j[1] * 100 / jy[1] / 1e6, 4))
        Y, m = nY, nm
    k = len(md); gy = [chg(gl, i, 12) for i in range(k)]; g3 = [chg(gl, i, 3, 4) for i in range(k)]; gi = pctl(g3)
    fase = lambda x, q: '' if x[-1] is None or x[-1-q] is None else ('Calma' if x[-1] >= x[-1-q] else 'Especulación') if x[-1] >= 50 else ('Recuperación' if x[-1] >= x[-1-q] else 'Turbulencia')
    R4 = lambda a: [None if x is None else r(x, 4) for x in a]; ds = (now.date() - dt.timedelta(days=1095)).isoformat()
    cut = lambda d, *v: [[a for a in d if a >= ds]] + [[b for a, b in zip(d, x) if a >= ds] for x in v]
    L = D['liq']; YW = H['liqy']
    # S&P 500 y Bitcoin semanales: la barra de la semana lleva la fecha del lunes, como en el original
    for key, s in (('GSPC', SPX), ('BTC-USD', [H['btc']] if H.get('btc') else [])):
        sr = dict(zip(YW[key]['d'], YW[key]['v']))
        for d, v in s:
            if d < '2026-12-14': continue
            l = dt.date.fromisoformat(d); l -= dt.timedelta(l.weekday()); sr[l.isoformat()] = r(v, 4)
        o = sorted(sr.items()); YW[key] = {'d': [a for a, _ in o], 'v': [b for _, b in o]}
    gs = YW['GSPC']; gyo = [None if i < 52 else r(gs['v'][i] / gs['v'][i-52] - 1, 4) for i in range(len(gs['v']))]
    L.update(gen=now.strftime('%d/%m/%Y %H:%M'), fase={'fed': fase(ix, 4), 'gl': fase(gi, 1)}, ult={'fed': wd[-1], 'ecb': S['ECBASSETSW'][-1][0], 'boj': S['JPNASSETS'][-1][0], 'rrp': S['RRPONTSYD'][-1][0], 'fx': S['DEXUSEU'][-1][0]},
      fed={'d': wd[-1], 'net': r(net[-1], 4), 'c13': r(c13[-1], 4), 'yoy': r(y[-1], 4), 'yoy13': r(y[-14], 4), 'idx': ix[-1]}, gl={'d': md[-1], 'tot': gl[-1], 'c3': r(g3[-1], 4), 'yoy': r(gy[-1], 4), 'idx': gi[-1], 'bojLast': boj},
      wIdx=cut(wd, ix), mIdx=cut(md, gi), net=cut(wd, R4(net), R4(res)), spx=cut(gs['d'], gyo), wk={a: R4(b)[-54:] if a != 'd' else b[-54:] for a, b in (('d', wd), ('net', net), ('bal', bal), ('tga', tga), ('rrp', rrp))})
    L['t']['spMax'] = max(gs['v'][-52:]); L['t']['btcMax'] = max(YW['BTC-USD']['v'][-52:])
    return wd[-1]

# ---------- fechas oficiales de publicación: con ellas la página decide si un dato mensual o semanal está vencido ----------
PUB = {'cpi': '2027-01-13 2027-02-11 2027-03-10 2027-04-13 2027-05-12 2027-06-10 2027-07-14 2027-08-11 2027-09-14 2027-10-14 2027-11-10 2027-12-10'.split(),   # BLS
  'emp': '2027-01-08 2027-02-05 2027-03-05 2027-04-02 2027-05-07 2027-06-04 2027-07-02 2027-08-06 2027-09-03 2027-10-08 2027-11-05 2027-12-03'.split(),   # BLS
  'ismm': '2027-01-05 2027-02-01 2027-03-01 2027-04-01 2027-05-03 2027-06-01 2027-07-01 2027-08-02 2027-09-01 2027-10-01 2027-11-01 2027-12-01'.split(),   # ISM
  'isms': '2027-01-07 2027-02-03 2027-03-03 2027-04-05 2027-05-05 2027-06-03 2027-07-06 2027-08-04 2027-09-03 2027-10-05 2027-11-03 2027-12-03'.split()}   # ISM
CP = {'cpim': 'cpi', 'cpia': 'cpi', 'nfp': 'emp', 'ur': 'emp', 'ismm': 'ismm', 'isms': 'isms'}
M.setdefault('pub', {'pce': [], 'ipc': {}})
@grupo('fechas')
def _():
    p = sorted({x[:10] for x in J('https://apps.bea.gov/API/signup/release_dates.json')['Personal Income and Outlays']['release_dates']})
    if not p: raise RuntimeError('BEA sin fechas')
    M['pub']['pce'] = p; ms = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split(); n = 0
    for y, sm in ((now.year, 1 if now.month < 7 else 2), (now.year + (now.month >= 7), 2 if now.month < 7 else 1)):
        try: b = get(f'https://www.indec.gob.ar/ftp/cuadros/publicaciones/calendario_{sm}sem{y}.pdf')
        except RuntimeError: continue
        if b[:4] != b'%PDF': continue
        t = subprocess.run(['pdftotext', '-layout', '-', '-'], input=b, capture_output=True).stdout.decode()
        for d, mes, a in re.findall(r'(\d{1,2})\s+[A-ZÁÉ]{2}\s+Índice de precios al consumidor \(IPC\)\. Cobertura nacional\. (\w+) de (\d{4})', t):
            i = ms.index(mes.lower()) + 1; ny, nm = (int(a) + 1, 1) if i == 12 else (int(a), i + 1); M['pub']['ipc'][f'{a}-{i:02d}'] = f'{ny}-{nm:02d}-{int(d):02d}'; n += 1
    D['meta']['feriadosAR'] = sorted({x['fecha'] for y in range(now.year - 1, now.year + 2) for x in J(f'https://api.argentinadatos.com/v1/feriados/{y}')} if now.month > 10 else {x['fecha'] for y in range(now.year - 1, now.year + 1) for x in J(f'https://api.argentinadatos.com/v1/feriados/{y}')})
    if not n: raise RuntimeError('INDEC sin fechas del IPC')
    return hoy
def proxima(k, ult):
    if k == 'ijc':   # jueves; miércoles si el jueves es feriado federal
        d = dt.date.fromisoformat(ult) + dt.timedelta(5)
        while d.weekday() != 3: d += dt.timedelta(1)
        for x in CAL:
            if x['country'] == 'USD' and x['title'] == 'Unemployment Claims':
                e = dt.datetime.fromisoformat(x['date']).astimezone(NY).date()
                if e.isoformat() > ult and abs((e - d).days) <= 3: d = e
        return d.isoformat()
    return next((x for x in (M['pub']['pce'] if k == 'pce' else PUB[CP[k]]) if x > ult), None)

# ---------- datos macro de EE.UU. (FRED) y calendario (Forex Factory) ----------
CAL = []
@grupo('calendario')
def _():
    C = {'USD': 'US', 'EUR': 'EU', 'GBP': 'GB', 'JPY': 'JP', 'CNY': 'CN'}; PR = {'US': 0, 'EU': 1, 'GB': 3, 'JP': 4, 'CN': 5}
    T = {'Core CPI m/m': 'Inflación núcleo mensual', 'Core CPI y/y': 'Inflación núcleo anual', 'CPI m/m': 'Inflación mensual', 'CPI y/y': 'Inflación anual', 'Unemployment Claims': 'Pedidos de subsidio por desempleo', 'Non-Farm Employment Change': 'Nóminas no agrícolas', 'Unemployment Rate': 'Tasa de desempleo',
      'Average Hourly Earnings m/m': 'Salarios por hora, mensual', 'ADP Non-Farm Employment Change': 'Empleo privado (ADP)', 'JOLTS Job Openings': 'Vacantes laborales (JOLTS)', 'ISM Manufacturing PMI': 'ISM industrial', 'ISM Services PMI': 'ISM servicios', 'Core PCE Price Index m/m': 'PCE núcleo mensual', 'Core PPI m/m': 'Precios mayoristas núcleo', 'PPI m/m': 'Precios mayoristas',
      'Retail Sales m/m': 'Ventas minoristas', 'Core Retail Sales m/m': 'Ventas minoristas sin autos', 'FOMC Statement': 'Comunicado de la Fed', 'Federal Funds Rate': 'Decisión de tasa de la Fed', 'FOMC Press Conference': 'Conferencia de la Fed', 'FOMC Meeting Minutes': 'Minutas de la Fed', 'Advance GDP q/q': 'PBI, primera estimación', 'Prelim GDP q/q': 'PBI, segunda estimación', 'Final GDP q/q': 'PBI, dato final',
      'CB Consumer Confidence': 'Confianza del consumidor (Conference Board)', 'Prelim UoM Consumer Sentiment': 'Confianza del consumidor (Michigan, preliminar)', 'Revised UoM Consumer Sentiment': 'Confianza del consumidor (Michigan)', 'Chicago PMI': 'PMI de Chicago', 'Pending Home Sales m/m': 'Ventas pendientes de viviendas', 'Existing Home Sales': 'Ventas de viviendas usadas', 'New Home Sales': 'Ventas de viviendas nuevas',
      'Core Durable Goods Orders m/m': 'Pedidos de bienes durables sin transporte', 'Durable Goods Orders m/m': 'Pedidos de bienes durables', 'Flash Manufacturing PMI': 'PMI industrial (preliminar)', 'Flash Services PMI': 'PMI servicios (preliminar)', 'Final Manufacturing PMI': 'PMI industrial (final)', 'Final Services PMI': 'PMI servicios (final)', 'Main Refinancing Rate': 'Decisión de tasa del BCE', 'Official Bank Rate': 'Decisión de tasa del Banco de Inglaterra', 'BOJ Policy Rate': 'Decisión de tasa del Banco de Japón', 'Manufacturing PMI': 'PMI industrial', 'Non-Manufacturing PMI': 'PMI no industrial', 'Crude Oil Inventories': 'Inventarios de crudo (EIA)', 'Empire State Manufacturing Index': 'Índice manufacturero Empire State (NY)', 'Philly Fed Manufacturing Index': 'Índice manufacturero de la Fed de Filadelfia'}
    ev = J('https://nfs.faireconomy.media/ff_calendar_thisweek.json'); CAL[:] = ev; K = D['cal']; ya = {(e[3][:16], e[1], e[9]) for e in K['ev']}; f = lambda x: x.replace('.', ',').replace('-', '−') if x else None
    if not ev: raise RuntimeError('calendario vacío')
    for x in ev:
        c = C.get(x['country']); alto = x['impact'] == 'High'
        if not c or not (alto or (c == 'US' and x['impact'] == 'Medium')): continue
        t = dt.datetime.fromisoformat(x['date']).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:00.000Z')
        if t < K['hasta'] or (t[:16], c, x['title']) in ya: continue   # hasta esa fecha rige la foto completa de la PC
        K['ev'].append([T.get(x['title'], x['title']), c, '', t, 1 if alto else 0, None, f(x['forecast']), f(x['previous']), None, x['title'], 2 if alto else 1, PR[c]])
    a, b = (now - dt.timedelta(days=11)).strftime('%Y-%m-%d'), None
    K['ev'] = sorted([e for e in K['ev'] if e[3][:10] >= a], key=lambda e: (e[3], e[11])); K['gen'] = now.strftime('%Y-%m-%d %H:%M')
    return hoy
@grupo('macro')
def _():
    lv = lambda i: fred(i, '2025-06-01'); core = lv('CPILFESL'); pce = lv('PCEPILFE'); nf = lv('PAYEMS'); ur = lv('UNRATE'); ic = lv('ICSA')
    aa = lambda s: r((s[-1][1] / next(v for d, v in s if d == f'{int(s[-1][0][:4])-1}{s[-1][0][4:]}') - 1) * 100, 1)
    N = {'cpim': (core[-1][0], r((core[-1][1] / core[-2][1] - 1) * 100, 1)), 'cpia': (core[-1][0], aa(core)), 'pce': (pce[-1][0], aa(pce)), 'nfp': (nf[-1][0], round(nf[-1][1] - nf[-2][1])), 'ur': (ur[-1][0], ur[-1][1]), 'ijc': (ic[-1][0], round(ic[-1][1] / 1000))}
    FF = {'cpim': 'Core CPI m/m', 'cpia': 'Core CPI y/y', 'nfp': 'Non-Farm Employment Change', 'ur': 'Unemployment Rate', 'ijc': 'Unemployment Claims', 'ismm': 'ISM Manufacturing PMI', 'isms': 'ISM Services PMI'}
    TV = {'cpim': 'Core Inflation Rate MoM', 'cpia': 'Core Inflation Rate YoY', 'pce': 'Core PCE Price Index YoY', 'nfp': 'Non Farm Payrolls', 'ur': 'Unemployment Rate', 'ijc': 'Initial Jobless Claims'}
    CON = {}; num = lambda x: float(re.sub(r'[^\d.\-]', '', x)) if x and re.search(r'\d', x) else None; pr = {}
    for x in CAL:
        if x['country'] == 'USD':
            for k, t in FF.items():
                if x['title'] == t:
                    e = [dt.datetime.fromisoformat(x['date']).astimezone(NY).strftime('%Y-%m-%d'), num(x['forecast']), num(x['previous'])]
                    if e[0] <= hoy: pr[k] = e
                    CON[k] = e
    for k, (obs, v) in N.items():
        m = D['mac'][k]
        if obs > M['obs'][k]:
            e = pr.get(k) or (m.get('next') if m.get('next') and m['next'][0] <= hoy else None); f = next((x for x in reversed(M['pub']['pce'] if k == 'pce' else PUB.get(CP.get(k), [])) if x <= hoy), None) or (e[0] if e else hoy)
            if k == 'ijc': f = e[0] if e else min(proxima('ijc', m['hist'][-1][0]), hoy)
            m['hist'] = (m['hist'] + [[f, v, e[1] if e else None]])[-14:]; M['obs'][k] = obs
            for c in D['cal']['ev']:
                if c[1] == 'US' and c[9] in (TV[k], FF.get(k)) and c[3][:10] == f and c[5] is None:
                    suf = '%' if k not in ('nfp', 'ijc') else 'K'; c[5] = str(v).replace('.', ',').replace('-', '−') + suf; q = num((c[6] or '').replace(',', '.').replace('−', '-'))
                    if q is not None: c[8] = (v > q) - (v < q)
    for k, m in D['mac'].items():   # próxima publicación = primera fecha oficial posterior al último dato; si ya pasó, la página lo marca vencido
        p = proxima(k, m['hist'][-1][0]); v = m.get('next') or [None, None, None]
        if p is None: LOG.append(f'{k}: falta cargar el calendario oficial de publicación')
        c = CON.get(k); m['next'] = [p, c[1] if c and c[0] == p else v[1] if v[0] == p else None, m['hist'][-1][1]] if p else None
    return max(D['mac'][k]['hist'][-1][0] for k in N)

# ---------- Argentina ----------
AD = 'https://api.argentinadatos.com/v1/'; BC = 'https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/'
hab = lambda d: dt.date.fromisoformat(d).weekday() < 5
def bcra(i, q): return sorted((x['fecha'][:10], float(x['valor'])) for x in J(f'{BC}{i}?{q}')['results'][0]['detalle'] if x.get('valor') is not None)
@grupo('dolar')
def _():
    fer = {x['fecha'] for y in range(now.year - 1, now.year + 1) for x in J(f'{AD}feriados/{y}')}; T = []; S = {}
    for casa, nom in (('contadoconliqui', 'CCL'), ('mayorista', 'Mayorista'), ('oficial', 'Oficial'), ('bolsa', 'MEP'), ('blue', 'Blue')):
        p = sorted((x['fecha'], float(x['venta'])) for x in J(f'{AD}cotizaciones/dolares/{casa}') if x.get('venta') and x['fecha'] >= '2025-01-01' and (x['fecha'] < hoy or (x['fecha'] == hoy and now.hour >= 18)))
        s = [x for x in p if hab(x[0]) and x[0] not in fer]
        for i in range(len(s) - 1, max(len(s) - 30, 1), -1):   # un solo dólar que salta más de 8% un día (y no se sostiene) es un error de la fuente
            j = abs(s[i][1] / s[i-1][1] - 1) > .08; sig = i == len(s) - 1 or abs(s[i+1][1] / s[i-1][1] - 1) < .08; cc = dict(S.get('CCL', [])); x, y = cc.get(s[i][0]), cc.get(s[i-1][0])
            if j and sig and not (x and y and abs(x / y - 1) > .04): (LOG.append if (now.date() - dt.date.fromisoformat(s[i][0])).days <= 4 else str)(f"{nom}: se descartó {s[i][1]:.2f}".replace('.', ',') + f" del {s[i][0][8:]}/{s[i][0][5:7]}, un salto de {(s[i][1] / s[i-1][1] - 1) * 100:.0f}% en un día en la fuente; queda el dato anterior"); s.pop(i)
        S[nom] = s; l = s[-1]
        fm = [x for x in s if x[0] < l[0][:7] + '-01'][-1]; fa = [x for x in s if x[0] < l[0][:4] + '-01-01'][-1]
        T.append({'n': nom, 'f': l[0], 'u': l[1], 'd': l[1] / s[-2][1] - 1, 'm': l[1] / fm[1] - 1, 'a': l[1] / fa[1] - 1, 'fm': fm[0], 'fa': fa[0]})
    D['ar']['dol'] = T; serie('CCL', S['CCL'], 320); serie('OFICIAL', S['Oficial'], 320)
    D['tv'].pop('USDARS', 0); foto('USDARS', S['Mayorista'], 'argentinadatos.com'); return T[0]['f']
@grupo('riesgo')
def _():
    s = sorted((x['fecha'][:10], float(x['valor'])) for x in J(AD + 'finanzas/indices/riesgo-pais') if x.get('valor')); s = [x for x in s if hab(x[0]) and (x[0] < hoy or (x[0] == hoy and now.hour >= 18))]; serie('RIESGO', s, 320)
    i = sorted((x['fecha'][:10], float(x['valor'])) for x in J(AD + 'finanzas/indices/inflacion') if x.get('valor') is not None); D['ar']['infl'] = [list(x) for x in i[-13:]]
    u = i[-1][0]; y, m = int(u[:4]), int(u[5:7]); y, m = (y + 1, 1) if m == 12 else (y, m + 1); D['ar']['inflNext'] = M['pub']['ipc'].get(f'{y}-{m:02d}')
    if not D['ar']['inflNext']: LOG.append('IPC: falta la próxima fecha en el calendario del INDEC')
    return s[-1][0]
@grupo('gd30')
def _():
    s = sorted((x['date'], float(x['c'])) for x in J('https://data912.com/historical/bonds/GD30D') if x.get('c')); s = [x for x in s if hab(x[0]) and (x[0] < hoy or now.hour >= 18)]; serie('GD30D', s, 320); return s[-1][0]
@grupo('bcra')
def _():
    q = f'desde=2025-11-01&hasta={hoy}&limit=3000'; B = {}
    for k, i in {'tc': 5, 'res': 1, 'comp': 78, 'badlar': 7, 'tamar': 44, 'tm20': 8, 'adel': 13, 'pers': 14}.items(): B[k] = [[d, r(v, 4)] for d, v in bcra(i, q)]
    if any(not v for v in B.values()): raise RuntimeError('serie del BCRA vacía')
    D['am']['bcra'] = B; D['am']['gen'] = now.strftime('%Y-%m-%d %H:%M'); serie('RESERVAS', bcra(1, 'limit=400'), 320); serie('A3500', bcra(5, 'limit=400'), 320)
    T = []
    for i, n in ((150, 'Pases a 1 día entre terceros'), (12, 'Plazo fijo a 30 días'), (7, 'BADLAR bancos privados'), (44, 'TAMAR bancos privados')):
        s = bcra(i, 'limit=40'); u = s[-1]; lim = (dt.date.fromisoformat(u[0]) - dt.timedelta(30)).isoformat(); a = [x for x in s if x[0] <= lim]
        T.append({'id': i, 'n': n, 'f': u[0], 'v': u[1], 'fm': a[-1][0] if a else None, 'vm': a[-1][1] if a else None})
    D['ar']['tas'] = T; D['ar']['tamar'] = {'f': T[3]['f'], 'v': T[3]['v']}; return B['tc'][-1][0]
@grupo('indec')
def _():
    U = 'https://apis.datos.gob.ar/series/api/series/?last=40&format=json&ids='
    a = J(U + '33.2_ISAC_NIVELRAL_0_M_18_63,33.2_ISAC_SIN_EDAD_0_M_23_56')['data']; b = J(U + '151.1_AARIADOTAC_2012_M_26,151.1_TL_SIN_TAC_2012_M_15')['data']; q = lambda x, n: None if x is None else r(x, n)
    D['am']['isac'] = [[x[0][:7], q(x[1], 2), q(x[2], 2)] for x in a]; D['am']['sipa'] = [[x[0][:7], q(x[1], 1), q(x[2], 1)] for x in b if x[1] is not None]; return D['am']['isac'][-1][0]
@grupo('rem')
def _():
    h = get('https://www.bcra.gob.ar/relevamiento-expectativas-mercado-rem/').decode('utf-8', 'replace'); m = re.search(r'/archivos/Pdfs/PublicacionesEstadisticas/informes/relevamiento-expectativas-mercado-tablas-(\d{4}-\d\d)\.xlsx', h)
    if not m: raise RuntimeError('sin enlace al Excel del REM')
    if m[1] < D['am']['rem']['per']: raise RuntimeError('el REM publicado es anterior al guardado')
    try: import openpyxl
    except ImportError: subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--break-system-packages', 'openpyxl'], check=True); import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(get('https://www.bcra.gob.ar' + m[0])), data_only=True).worksheets[0]
    MAP = {'IPC nivel general': 'ipc', 'IPC núcleo': 'nuc', 'TAMAR': 'tamar', 'Tipo de cambio': 'tc', 'Exportaciones': 'expo', 'Importaciones': 'impo', 'Resultado Primario': 'prim', 'Desocupación': 'deso', 'PIB': 'pib'}
    sec = tit = None; R = {}
    for f in ws.iter_rows(min_col=2, max_col=13, values_only=True):
        b, c, d, n = f[0], f[1], f[2], f[11]
        if b is not None and c is None:
            if 'Relevamiento' in str(b): tit = tit or str(b)
            sec = next((v for k, v in MAP.items() if k in str(b)), None); continue
        if not sec or not isinstance(d, (int, float)): continue
        R.setdefault(sec, []).append({'p': b.strftime('%Y-%m') if isinstance(b, dt.datetime) else str(b), 'ref': c, 'med': r(d, 4), 'n': n or 0})
    if len(R) < 9: raise RuntimeError(f'REM incompleto ({len(R)} de 9 cuadros)')
    D['am']['rem'] = {'per': m[1], 'tit': tit, 'src': 'https://www.bcra.gob.ar' + m[0], 'r': R}; return m[1]

D['gen'] = M['sesion'] + ' 17:30' if M['sesion'] > D['gen'][:10] else D['gen']
M['corrida'] = now.strftime('%Y-%m-%d %H:%M'); M['log'] = LOG
def limpio(o):
    if isinstance(o, float) and not math.isfinite(o): return None
    if isinstance(o, dict): return {k: limpio(v) for k, v in o.items()}
    if isinstance(o, list): return [limpio(v) for v in o]
    return o
def guardar(f, o):   # un renglón por sección: el archivo se puede leer por partes
    t = '{\n' + ',\n'.join(json.dumps(k) + ':' + json.dumps(limpio(v), ensure_ascii=False, separators=(',', ':')) for k, v in o.items()) + '\n}'
    json.loads(t); open(P(f), 'w', encoding='utf-8').write(t)
def nucleo():   # lo mínimo para abrir la página; el resto se pide al abrir cada pestaña o gráfico
    n = {k: v for k, v in D.items() if k not in ('c4', 'am', 's', 'cru', 'sym')}
    n['cru'] = {k: v for k, v in D['cru'].items() if k != 'u'}; n['s'] = {k: {'t': v['t'][-261:], 'c': v['c'][-261:]} for k, v in D['s'].items()}
    guardar('nucleo.json', n)
nucleo()
# colores y puntaje de esta rueda, con el mismo código que usa la página
JSX = "const m=require(process.argv[1]),fs=require('fs');const no=new Proxy(function(){},{get:(t,k)=>k===Symbol.toPrimitive?()=>'':no,set:()=>true,apply:()=>no});globalThis.document=no;globalThis.localStorage=no;globalThis.addEventListener=()=>{};console.log(JSON.stringify(m(JSON.parse(fs.readFileSync(process.argv[2],'utf8')),null).evaluar()))"
try:
    p = subprocess.run(['node', '-e', JSX, os.path.abspath(P('motor.js')), os.path.abspath(P('nucleo.json'))], capture_output=True, env={**os.environ, 'TZ': 'America/Argentina/Buenos_Aires'}, timeout=60)
    if p.returncode: raise RuntimeError(p.stderr.decode()[-300:])
    E = json.loads(p.stdout); D['col'] = sorted([x for x in D.get('col', []) if x['ses'] != M['sesion']] + [{'ses': M['sesion'], 'us': E['us'], 'ar': E['ar']}], key=lambda x: x['ses'])[-15:]
    for a, b in (('us', 'EE.UU.'), ('ar', 'Argentina')): print('PUNTAJE', b, E[a]['e'], E[a]['s'], f"({E[a]['n']} de {E[a]['t']})", 'vencidos:', ', '.join(E[a]['venc']) or 'ninguno')
except Exception as e: LOG.append(f'no se pudieron guardar los colores de la rueda: {e}')
nucleo(); guardar('datos.json', D); guardar('hist.json', H); guardar('series.json', D['s']); guardar('argm.json', D['am'])
if not os.path.exists(P('cartera.json')): guardar('cartera.json', D['c4'])
print('CORRIDA', M['corrida'], '· última rueda de NY', M['sesion'])
for g in G.values(): print(('OK   ' if g.get('ok') else 'FIJO ' if g.get('fijo') else 'FALLO'), g['n'], '·', g['f'], g.get('err', ''))
print('FALLAS', sum(1 for g in G.values() if not g.get('ok') and not g.get('fijo')))
for l in LOG: print('AVISO', l)
