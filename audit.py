"""Sequential, point-in-time research ledger. Never reconstruct historical features."""
from collections import defaultdict
from statistics import mean
import csv, json, math
import numpy as np
from strategy import levels

COST=.006
TARGET=1.20**(1/12)-1
FEATURES=['品質','護城河','財務','估值','成長','動能','RSI','量比','相對強度','月線乖離','FCF殖利率','資本利差','營收年增']
TRAIN_DAYS=60
VALID_WINDOWS=6

def vector(x):
    f,t=x['finance'],x['tech']
    return [x['parts'][k] for k in FEATURES[:6]]+[
        t['rsi'],min(5,t['volume']),t['relative'],t['price']/t['ma20']-1,
        f['fcf']/f['shares']/t['price'],min(150,max(-50,f['roic']-f['wacc'])),f['rev']]

def simulate(bars,limit):
    # Five-session limit order. Stops precede targets on ambiguous daily candles.
    for i,b in enumerate(bars[:5]):
        if b['min']<=limit: break
    else: return {'status':'未成交' if len(bars)>=5 else '等候限價'}
    price=min(limit,b['open'])
    a,z,stop=levels(price)
    base={'fill':b['date'],'cost':price,'tp1':a,'tp2':z,'stop':stop}
    cash,units,peak=0.,1.,price
    for n,r in enumerate(bars[i:i+20],1):
        op,lo,hi,cl=[r[k] for k in ('open','min','max','close')]
        # On intraday entry day a high may have occurred before entry.
        if n==1 and op>limit: hi=max(price,cl)
        if lo<=stop:
            exit_price,why=min(op,stop),'停損'
        else:
            if units==1 and hi>=a:
                units=.5
                cash=.5*a
            peak=max(peak,cl)
            if hi>=z: exit_price,why=z,'第二停利'
            elif units==.5 and cl<=peak*.96: exit_price,why=cl,'回落出場'
            elif n==20: exit_price,why=cl,'到期'
            else: continue
        return dict(base,status=why,exit=r['date'],half=units==.5,exit_price=exit_price,
                    net=(cash+units*exit_price)/price-1-COST)
    return dict(base,status='已減半' if units==.5 else '持有中')

def settle(row,calendar,quotes):
    if 'net' in row and row['sim']['status'] in ('停損','第二停利','回落出場','到期','未成交'): return
    if row['day'] not in calendar:
        row['issue']='缺訊號日行情';return
    days=[d for d in calendar if d>row['day']][:24]
    bars=[]
    row.pop('issue',None)
    for d in days:
        r=quotes.get(d)
        if not r or not r.get('Trading_Volume') or not (0<r['min']<=min(r['open'],r['close'])<=max(r['open'],r['close'])<=r['max']):
            row['issue']='缺行情 '+d;break
        bars.append(r)
    row['sim']=simulate(bars,row['entry'])
    row['sessions']=len(bars)
    if len(bars)>=20 and 'net' not in row:
        p=bars[0]['open']
        bench=calendar[days[19]]['close']/calendar[days[0]]['open']-1
        ret=bars[19]['close']/p-1-COST
        row.update(end=days[19],net=ret,bench=bench,excess=ret-bench,
                   hit=ret>=TARGET and ret>bench,
                   adverse=min(b['min'] for b in bars[:20])/p-1)

def rank(rows,model=None):
    def key(r):
        edge=0 if not model else np.dot(r['x'],model['weights'])
        return (not r['passed'],-edge,-r['score'],r['code'])
    return sorted(rows,key=key)

def grouped(rows):
    groups=defaultdict(list)
    for r in rows: groups[r['day']].append(r)
    return [groups[d] for d in sorted(groups)]

def stats(rows):
    groups=grouped([r for r in rows if 'net' in r])
    if not groups: return dict(n=0,days=0)
    s=dict(n=sum(map(len,groups)),days=len(groups))
    for key in ('net','excess','hit'):
        s[key]=mean([mean([float(r[key]) for r in g]) for g in groups])
    return s

def fit(rows):
    X=np.asarray([r['x'] for r in rows],float)
    y=np.clip([r['excess'] for r in rows],-.4,.4)
    scale=X.std(axis=0)
    scale[scale<1e-8]=1
    Z=(X-X.mean(axis=0))/scale
    w=np.linalg.solve(Z.T@Z+len(y)*.15*np.eye(Z.shape[1]),Z.T@(y-y.mean()))/scale
    return dict(weights=w.tolist(),features=FEATURES,train_n=len(rows),last_label=max(r['end'] for r in rows))

def learn(rows):
    # Only use complete cross-sections. Exclude manually entered legacy picks.
    groups=[g for g in grouped([r for r in rows if r.get('x')]) if len(g)>=6 and all('net' in r for r in g)]
    recent=stats([r for g in groups[-20:] for r in g if r['selected']])
    meta=dict(days=len(groups),recent=recent,active=False)
    if not recent['n'] or len(groups)<20: return None,dict(meta,reason='累積完整樣本')
    if recent['net']>=TARGET and recent['excess']>0:
        return None,dict(meta,reason='近期達標，沿用原評分')
    # Latest non-overlapping validation windows. Purge labels crossing the first split.
    windows=[]
    for g in reversed(groups):
        if not windows or g[0]['end']<windows[-1][0]['day']: windows.append(g)
        if len(windows)==VALID_WINDOWS: break
    windows.reverse()
    train=[g for g in groups if g[0]['end']<windows[0][0]['day']]
    if len(train)<TRAIN_DAYS or len(windows)<VALID_WINDOWS:
        return None,dict(meta,reason='未達標，等待足夠訓練與驗證期')
    model=fit([r for g in train for r in g])
    def perf(m): return [mean(r['net'] for r in rank(g,m)[:5]) for g in windows]
    base,new=perf(None),perf(model)
    market=[g[0]['bench'] for g in windows]
    meta.update(baseline=mean(base),candidate=mean(new),market=mean(market),train_end=model['last_label'],
                validation=[g[0]['day'] for g in windows],wins=sum(a>b for a,b in zip(new,base)))
    if (mean(new)-mean(base)>=.005 and mean(new)>=TARGET and mean(new)>mean(market)
        and min(new)>=min(base) and meta['wins']>=4):
        return model,dict(meta,active=True,reason='驗證通過，啟用 Ridge 排名',model=model)
    return None,dict(meta,reason='驗證未通過，保留原評分')

def warm(history,asof):
    """Use only matured historical cohorts. Validation and final holdout are separate."""
    from pathlib import Path
    path=Path(__file__).with_name('seed.json')
    if not path.exists(): return learn(history)
    seed=json.loads(path.read_text(encoding='utf8'))
    if asof<seed['cutoff']: return learn(history)
    hist=[r for r in seed['rows'] if r['end']<=asof]
    groups=grouped(hist)
    live=[g for g in grouped([r for r in history if r.get('x') and r['day']>seed['cutoff']])
          if len(g)>=6 and all('net' in r and r['end']<=asof for r in g)]
    groups.extend(live)
    windows=[]
    for g in groups[::-1]:
        if not windows or g[0]['end']<=windows[-1][0]['day']: windows.append(g)
        if len(windows)==24:break
    if len(windows)<24:return learn(history)
    windows.reverse()
    train=[r for g in groups if g[0]['end']<windows[0][0]['day'] for r in g]
    if len(grouped(train))<TRAIN_DAYS:return learn(history)
    candidate=fit(train)
    meta=dict(days=len(groups),live_days=len(live),seed_n=len(hist),active=False,
              candidate=candidate,reason='歷史驗證未過，僅平行觀察')
    def check(batch):
        b,m=[ [mean(r['net'] for r in rank(g,model)[:5]) for g in batch] for model in (None,candidate)]
        k=mean(g[0]['bench'] for g in batch)
        wins=sum(x>y for x,y in zip(m,b))
        return dict(start=batch[0][0]['day'],end=batch[-1][0]['end'],base=mean(b),ridge=mean(m),
                    wins=wins,passed=mean(m)-mean(b)>=.005 and mean(m)>=TARGET and mean(m)>k
                    and wins>=8 and min(m)>=min(b))
    meta['validation']=check(windows[:12])
    meta['test']=check(windows[12:])
    meta['recent']=stats([r for g in groups[-20:] for r in g if r['selected']])
    # Keep historical use separate from actual Discord performance statistics.
    if meta['validation']['passed'] and meta['test']['passed']:
        recent=meta['recent']
        if recent['net']<TARGET or recent['excess']<=0:
            meta.update(active=True,reason='兩段驗證通過，啟用 Ridge 排名',model=candidate)
            return candidate,meta
        meta['reason']='原排名近期達標，保留原版'
    return None,meta

def update(history,results,quotes,index,fresh):
    calendar={r['date']:r for r in index}
    day=index[-1]['date']
    for r in history:
        settle(r,calendar,quotes.get(r['code'],{}))
    model,meta=warm(history,day)
    rows=[dict(day=day,code=x['code'],name=x['name'],entry=x['entry'],x=vector(x),
               score=x['score'],passed=not x['blocked'],sim={'status':'等候限價'}) for x in results]
    if meta.get('candidate'):
        meta['shadow']=[r['code'] for r in rank(rows,meta['candidate'])[:5]]
    ranked=rank(rows,model)
    order={r['code']:i for i,r in enumerate(ranked,1)}
    results.sort(key=lambda x:order[x['code']])
    if fresh and not any(r['day']==day and r.get('x') for r in history):
        for i,r in enumerate(ranked,1):
            r.update(position=i,selected=i<=5,method='ridge' if model else 'score')
        history.extend(ranked)
    picks=[r for r in history if r['selected']]
    summary={'all':stats(picks),'approved':stats([r for r in picks if r['passed']]),
             'watch':stats([r for r in picks if not r['passed']]),'ml':meta}
    closed=[r for r in picks if 'net' in r['sim']]
    summary.update(filled_closed=len(closed),trade_mean=mean([r['sim']['net'] for r in closed]) if closed else None,
                   unfilled=sum(r['sim']['status']=='未成交' for r in picks),
                   missing=sum(bool(r.get('issue')) for r in picks))
    s=summary['all']
    info=f"20日到期 {s['n']} 筆"
    if s['n']: info+=f"｜平均 {s['net']:+.2%}｜對大盤 {s['excess']*100:+.2f} 個百分點｜達標 {s['hit']:.0%}"
    lines=[info,f"限價結案 {len(closed)}｜未成交 {summary['unfilled']}｜缺資料 {summary['missing']}"]
    today=[f"{r['code']} {r['net']:+.1%}{'✓' if r['hit'] else '✗'}" for r in picks if r.get('end')==day]
    if today: lines.append('本期到期 '+ '、'.join(today[:5]))
    lines.append(f"ML｜{meta['reason']}（完整訊號日 {meta['days']}）")
    if 'shadow' in meta:
        lines.append(f"Ridge 驗證贏 {meta['validation']['wins']}/12，測試贏 {meta['test']['wins']}/12｜比較組 "+' '.join(meta['shadow']))
    return lines,summary

def load(root):
    path=root/'ledger.json'
    if path.exists():
        rows=json.loads(path.read_text(encoding='utf8'))
        if not isinstance(rows,list) or not rows: raise ValueError('追蹤紀錄格式錯誤')
        return rows
    # Original picks are external observations, never a training set.
    with (root/'legacy.csv').open(encoding='utf-8-sig') as stream:
        return [dict(day=r['day'],name=r['name'],code=r['code'],entry=float(r['entry']),passed=False,
                     selected=True,method='legacy',sim={'status':'等候限價'}) for r in csv.DictReader(stream)]

def export(rows,path):
    fields=['day','code','name','passed','position','method','entry','sessions','end','net','bench','excess','hit','adverse','issue',
            'status','fill','cost','tp1','tp2','stop','half','exit','exit_price','trade_net']
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore')
        w.writeheader()
        for r in rows:
            if not r['selected']:continue
            sim=r['sim'].copy()
            sim['trade_net']=sim.pop('net',None)
            w.writerow(dict(r,**sim))
