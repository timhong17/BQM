import audit
import argparse, csv, json, os, re, time, sys, fcntl
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import requests
from data import TW, STATE, ROOT, fm, fundamentals
from official import Official
from strategy import technical, score, holding

def read(name):
    with (STATE/name).open(encoding='utf-8-sig',newline='') as stream:
        return {x['code'].strip():x for x in csv.DictReader(stream) if x.get('code','').strip()}

def webhook():
    url=os.getenv('DISCORD_WEBHOOK_URL','').strip()
    if not re.fullmatch(r'https://discord\.com/api/(?:v\d+/)?webhooks/\d+/[\w.-]+',url):
        raise ValueError('請設定 GitHub Actions Secret DISCORD_WEBHOOK_URL')
    return url

def send(content):
    url=webhook()
    if len(content.encode('utf-16-le'))>4000: raise ValueError('訊息過長')
    for i in range(3):
        try:
            response=requests.post(url,params={'wait':'true'},json={'content':content,
                'allowed_mentions':{'parse':[]}},timeout=20,allow_redirects=False)
        except requests.RequestException:
            raise RuntimeError('Discord 連線失敗，請檢查頻道後再嘗試') from None
        if response.status_code==429 and i<2:
            time.sleep(min(60,max(1,float(response.json().get('retry_after',3)))))
            continue
        if response.status_code not in (200,204):
            raise RuntimeError(f'Discord HTTP {response.status_code}')
        return

def report(now,limit=None):
    day=now.date()
    watch=read('watch.csv')
    reviews=read('review.csv')
    held=read('holdings.csv')
    codes=list(watch)[:limit]
    if not codes: raise ValueError('觀察清單空白')
    index=fm('TAIEX',day)
    if len(index)<61: raise ValueError('加權指數資料不足')
    last=index[-1]['date']
    fresh=last==str(day) and now.hour>=14
    history=audit.load(STATE)
    official=Official()
    quotes={}
    pending={r['code'] for r in history if 'net' not in r or r['sim']['status'] in ('等候限價','已減半','持有中')}
    results=[]
    errors={}
    notes=[]
    def scan(c):
        try:
            if not re.fullmatch(r'\d{4}',c): raise ValueError('股票代碼格式')
            bars=fm(c,day)
            if c in codes:
                if len({r['date'] for r in bars})!=len(bars): raise ValueError('重複行情')
                m=watch[c]['market'].strip().lower()
                official.quote(c,m,last,bars[-1])
            quotes[c]={r['date']:r for r in bars}
            if c not in codes and c not in held: return
            t=technical(bars,index)
            if c in held:
                try: notes.append(holding(held[c],bars))
                except Exception: notes.append(c+' 持股資料需檢查')
            if c not in codes: return
            f=fundamentals(c,m,day)
            official.finance(c,m,f)
            a=score(t,f,reviews.get(c,{}),day,fresh)
            results.append(dict(code=c,name=watch[c]['name'][:10].replace('*',''),sector=watch[c].get('sector','')[:8],tech=t,finance=f,**a))
        except Exception as e:
            errors[c]=str(e)[:80] if isinstance(e,(KeyError,ValueError)) else type(e).__name__
            if c in held and not any(n.startswith(c) for n in notes):
                notes.append(c+' 持股行情無法確認')
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(scan,list(dict.fromkeys(codes+list(held)+sorted(pending)))))
    results.sort(key=lambda x:(bool(x['blocked']),-x['score'],x['code']))
    checks,metrics=audit.update(history,results,quotes,index,fresh)
    passed=sum(not x['blocked'] for x in results)
    lines=[f"**BQM-20 科技股日報｜{day}**",f"行情 {last}｜加權 {index[-1]['close']:,.2f}（{index[-1]['close']/index[-2]['close']-1:+.2%}）",
           f"清單 {len(codes)} 檔｜價量、營收及財報核對通過 {len(results)}｜符合 {passed}"]
    excluded=sorted(set(codes).intersection(errors))
    if excluded: lines.append('資料未通過，排除 '+'、'.join(excluded)+'（原因見報告 JSON）')
    lines.extend(checks)
    if results:
        above=sum(x['tech']['price']>x['tech']['ma20'] for x in results)
        leader=max(results,key=lambda x:x['tech']['relative'])
        lines.append(f"站上月線 {above}/{len(results)}｜20日相對大盤最佳 {leader['name']} {leader['tech']['relative']*100:+.1f} 個百分點")
    if not fresh: lines.append('休市、尚未收盤或資料延遲，僅供回顧。')
    if not results: lines.append('資料不足，無法排名。請檢查資料來源及額度。')
    elif not passed: lines.append('今日無符合全部條件的標的，維持觀察。')
    if notes:
        lines.append('**持股收盤檢查**'+('（歷史）' if not fresh else ''))
        lines.extend(sorted(notes)[:6])
        if len(notes)>6: lines.append('其餘持股請見報告 JSON')
    for i,x in enumerate(results[:5],1):
        t,f=x['tech'],x['finance']
        a,b,s=x['targets']
        status='觀察' if x['blocked'] else '條件通過'
        lines.extend([f"**{i}. {x['code']} {x['name']} {x['sector']}｜{x['score']}/100 · {status}**",
            f"收 {t['price']:g}｜{f['month']} 營收 {f['rev']:+.1f}%｜RSI {t['rsi']:.1f}",
            f"ROIC {f['roic']:.1f}%｜WACC {f['wacc']:.1f}%｜動能 {x['parts']['動能']}/10",
            f"月線試算 {x['entry']:g} → 停利 {a:g} / {b:g}｜停損 {s:g}",
            '、'.join(x['blocked']) if x['blocked'] else '事件 '+x['event'][:36]])
    lines.append('月線價僅供試算，成交後依成本重算。盤後追蹤，未含稅費，不自動下單。')
    message='\n'.join(lines)
    if len(message.encode('utf-16-le'))>4000:
        message=message.encode('utf-16-le')[:3840].decode('utf-16-le','ignore').rsplit('\n',1)[0]+'\n內容較長，完整明細請見報告 JSON。'
    return message,dict(date=str(day),asof=last,results=results,errors=errors,holdings=notes,audit=metrics,_ledger=history)

def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--send',action='store_true')
    mode.add_argument('--test',action='store_true')
    parser.add_argument('--limit',type=int)
    args=parser.parse_args()
    if args.test:
        send('BQM-20｜Discord 連線測試成功。這是測試訊息。')
        print('測試已送達'); return
    with (STATE/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(args)

def run(args):
    now=datetime.now(TW)
    folder=STATE/'reports'
    folder.mkdir(exist_ok=True)
    stem=folder/str(now.date())
    marker=stem.with_suffix('.sent')
    if args.send:
        if args.limit is not None: raise ValueError('限量試跑只可預覽')
        sent_day=STATE/'.sent-day'
        if marker.exists() or (sent_day.exists() and sent_day.read_text().strip()==str(now.date())): print('今日已送出'); return
        webhook()
    try:
        msg,details=report(now,args.limit)
    except Exception as exc:
        msg=f'BQM-20｜{now.date()} 報告無法產生，請檢查網路、資料來源或 CSV。未發出交易訊號。'
        details={'error':type(exc).__name__,'message':str(exc)[:90]}
    if not args.send: stem=folder/(str(now.date())+'-preview')
    ledger=details.pop('_ledger',None)
    if ledger:
        audit.export(ledger,stem.with_suffix('.csv'))
        stem.with_suffix('.ledger.json').write_text(json.dumps(ledger,ensure_ascii=False,allow_nan=False),encoding='utf8')
    stem.with_suffix('.json').write_text(json.dumps(details,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    stem.with_suffix('.txt').write_text(msg,encoding='utf8')
    print('已完成評分',len(details.get('results',[])),'檔，資料缺漏',len(details.get('errors',{})),'檔',flush=True)
    if not os.getenv('GITHUB_ACTIONS'):
        print(msg,flush=True)
    if args.send:
        send(msg)
        if details.get('results'):
            if ledger:
                tmp=STATE/'ledger.tmp'
                tmp.write_bytes(stem.with_suffix('.ledger.json').read_bytes())
                tmp.replace(STATE/'ledger.json')
                sent_day.write_text(str(now.date()))
            marker.write_text(now.isoformat())
            print('Discord 日報已送出')
    if not details.get('results'): sys.exit(2)

if __name__=='__main__':
    try: main()
    except (RuntimeError,ValueError,BlockingIOError) as e:
        print(str(e),file=sys.stderr)
        sys.exit(1)
