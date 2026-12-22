from statistics import mean, median
from datetime import date
from decimal import Decimal, ROUND_CEILING
import math

def tick(x):
    step=next(s for bound,s in [(10,.01),(50,.05),(100,.1),(500,.5),(1000,1),(math.inf,5)] if x<bound)
    unit=Decimal(str(step))
    return float((Decimal(str(round(x,7)))/unit).to_integral_value(rounding=ROUND_CEILING)*unit)

def levels(cost):
    return [tick(cost*k) for k in (1.08,1.15,.95)]

def technical(rows,index):
    if len(rows)<61 or [r['date'] for r in rows[-61:]]!=[r['date'] for r in index[-61:]]:
        raise ValueError('行情不足或未與大盤同步')
    p=[float(r['close']) for r in rows]
    if min(p)<=0: raise ValueError('價格異常')
    ma5,ma20,ma60=[mean(p[-n:]) for n in (5,20,60)]
    diffs=[b-a for a,b in zip(p,p[1:])]
    gain=mean(max(d,0) for d in diffs[:14])
    loss=mean(max(-d,0) for d in diffs[:14])
    for d in diffs[14:]:
        gain=(gain*13+max(0,d))/14
        loss=(loss*13+max(0,-d))/14
    rsi=100*gain/(gain+loss) if gain+loss else 50
    volume=rows[-1]['Trading_Volume']/mean(r['Trading_Volume'] for r in rows[-21:-1])
    relative=p[-1]/p[-21]-index[-1]['close']/index[-21]['close']
    return dict(price=p[-1],ma5=ma5,ma20=ma20,ma60=ma60,rsi=rsi,volume=volume,
                relative=relative,change5=p[-1]/p[-6]-1,
                turnover=mean(r['Trading_money'] for r in rows[-20:]),
                breakout=p[-1]>max(p[-21:-1]) and volume>=1.5)

def dcf(f,extra=0):
    w=(f['wacc']+extra)/100
    if w<=.02 or f['fcff']<=0 or f['shares']<=0: return 0
    a=1.05/(1+w)
    ev=f['fcff']*(sum(a**i for i in range(1,6))+a**5*1.02/(w-.02))
    return max(0,(ev+f['net']-f['minority'])/f['shares'])

def score(t,f,r,day,fresh):
    p=t['price']
    value=dcf(f)
    pe=p/f['eps'] if f['eps']>0 else None
    spread=f['roic']-f['wacc']
    def gap(k):
        try: return (date.fromisoformat(r[k])-day).days
        except (KeyError,ValueError): return -999
    checked=-30<=gap('review_date')<=0 and r.get('source','').startswith('https://')
    event=checked and 0<=gap('event_date')<=28 and bool(r.get('event','').strip())
    rules={
    '品質':(5,{'ROE':mean(f['roe'])>=15,'ROIC':mean(f['roic3'])>=15,'資本利差':spread>=5,
              '營益率':f['margin']>=15,'EPS':min(f['eps5'])>0}),
    '護城河':(3,{'市占':checked and r.get('top3')=='1','定價':checked and r.get('pricing')=='1',
              '技術':checked and r.get('technology')=='1','黏著':checked and r.get('switching')=='1',
              '毛利穩定':max(f['gm5'])-min(f['gm5'])<=5}),
    '財務':(3,{'負債':f['debt']<=.5,'流動':f['current']>=1.5,'FCF連正':min(f['fcf3'])>0,
             '利息保障':f['coverage']>=10,'現金轉換':f['ocf']>=f['profit']>0}),
    '估值':(5,{'PE':pe is not None and len(f['pe5'])==5 and pe<median(f['pe5']),
             'PEG':pe is not None and f['eps_growth']>0 and pe/f['eps_growth']<=1.5,
             'FCF殖利率':f['fcf']/f['shares']/p>=.05,'DCF':p<=.8*value}),
    '成長':(3,{'月營收':f['rev']>=15,'三月營收':f['rev3']>=10,'季EPS':(f['eps_yoy'] or 0)>=15,
             '季營益':(f['op_yoy'] or 0)>=10,'毛利改善':f['gm_change']>=1}),
    '動能':(2,{'均線':t['ma5']>t['ma20']>t['ma60'],'月線':p>t['ma20'],'RSI':50<=t['rsi']<=70,
             '放量':t['volume']>=1.5,'強於大盤':t['relative']>0})}
    pts={k:w*sum(bool(x) for x in tests.values()) for k,(w,tests) in rules.items()}
    total=sum(pts.values())
    gates={'行情非今日收盤':fresh,'低於85分':total>=85,'資本利差不足':spread>0,'FCF非正':f['fcf']>0,
           '安全邊際不足':p<=.8*value,'月營收未成長':f['rev']>0,'動能不足':pts['動能']>=6,
           '催化劑待查':event,'治理待查':checked and r.get('governance_ok')=='1',
           '量能不足':t['turnover']>=1e8,'月線乖離過高':p<=t['ma20']*1.1,'5日漲幅過高':t['change5']<=.150000001}
    entry=tick(t['ma20'])
    return dict(score=total,parts=pts,checks={k:v for k,(_,v) in rules.items()},
                blocked=[k for k,v in gates.items() if not v],dcf=value,stress=dcf(f,1),
                pe=pe,entry=entry,targets=levels(entry),event=r.get('event','') if event else '')

def holding(h,rows):
    bars=[x for x in rows if x['date']>=h['date']]
    if not bars or bars[0]['date']!=h['date']: raise ValueError('持股日期超出行情')
    cost=float(h['cost'])
    if cost<=0: raise ValueError('成本無效')
    p=bars[-1]['close']
    peak=max(r['close'] for r in bars)
    a,b,s=levels(cost)
    s=max(s,float(h.get('original_stop') or 0))
    if p<=s: action='停損'
    elif len(bars)>=20: action='滿20日出場'
    elif p>=b: action='第二停利'
    elif peak>=a and p<=peak*.96: action='回落4%出場'
    elif p>=a and h.get('half_sold')!='1': action='第一停利減半'
    else: action='續追蹤'
    return f"{h['code']} 第{len(bars)}日 {p/cost-1:+.1%} {action}｜停損{s:g} 停利{a:g}/{b:g}"
