import os, json, re, time, hashlib
from pathlib import Path
from datetime import date, timedelta, datetime, timezone
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
STATE = Path(os.getenv("BQM_HOME", ROOT))
STATE.mkdir(exist_ok=True, parents=True)
CACHE = STATE / "cache"
CACHE.mkdir(exist_ok=True)
TW = timezone(timedelta(hours=8))

def fetch(url, auth=False, ttl=1800):
    key = CACHE / hashlib.sha256(url.encode()).hexdigest()
    if key.exists() and time.time()-key.stat().st_mtime < ttl:
        return key.read_text(encoding="utf8")
    headers = {}
    if auth and os.getenv("FINMIND_TOKEN"):
        headers["Authorization"] = "Bearer "+os.environ["FINMIND_TOKEN"]
    for i in range(2):
        try:
            response = requests.get(url, headers=headers, timeout=(6,20))
            response.raise_for_status()
            body = response.content.decode("utf8")
            if auth and not json.loads(body).get("data"):
                raise ValueError("FinMind 無資料或額度不足")
            if not auth and "<table" not in body:
                raise ValueError("財報來源無表格")
            key.write_text(body, encoding="utf8")
            return body
        except requests.RequestException as exc:
            status = getattr(exc.response,"status_code",0)
            if i or status in (401,403,429):
                raise ValueError(("FinMind" if auth else "StockAnalysis")+f" HTTP {status or '連線失敗'}") from None
            time.sleep(2)

def fm(code, day, revenue=False):
    dataset = "TaiwanStockMonthRevenue" if revenue else "TaiwanStockPrice"
    start = (day-timedelta(days=550 if revenue else 200)).replace(day=1)
    url = f"https://api.finmindtrade.com/api/v4/data?dataset={dataset}&data_id={code}&start_date={start}"
    rows = json.loads(fetch(url,True,21600 if revenue else 1200))["data"]
    return sorted([x for x in rows if x["stock_id"]==code and x["date"]<=str(day)
                   and (not revenue or (x.get("create_time") or "")<=str(day))],key=lambda x:x["date"])

def table(url):
    soup = BeautifulSoup(fetch(url,ttl=43200),"html.parser")
    result = {}
    for row in soup.select("tr"):
        a=[x.get_text(" ",strip=True) for x in row.select("th,td")]
        if len(a)>1:
            result.setdefault(a[0],a[1:])
    return result

def num(x):
    return float(x.replace(",","").replace("%","").replace("−","-"))

def fundamentals(code,market,day):
    base=f"https://stockanalysis.com/quote/{market}/{code}/"
    annual,quarter,ratio,cash,bal,stats = [table(base+s) for s in [
        "financials/","financials/?p=quarterly","financials/ratios/",
        "financials/cash-flow-statement/","financials/balance-sheet/","statistics/"]]
    period=annual["Period Ending"][0]
    if any(t["Period Ending"][0]!=period for t in [quarter,cash,bal]):
        raise ValueError("季報日期不同步")
    m=re.search(r"([A-Z][a-z]{2}) (\d+), (\d{4})",period)
    if not m: raise ValueError("季報日期格式")
    end=date(int(m[3]),"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(m[1])+1,int(m[2]))
    if not 0 <= (day-end).days <= 190: raise ValueError("季報過期")
    if quarter["Fiscal Quarter"][0][0:2]!=quarter["Fiscal Quarter"][4][0:2] or int(quarter["Fiscal Quarter"][0][-4:])-int(quarter["Fiscal Quarter"][4][-4:])!=1:
        raise ValueError("缺同期季報")
    def series(t,k,n):
        return [num(t[k][i]) for i in range(1,n+1)]
    def v(t,k,i=0): return num(t[k][i])
    def yoy(k):
        old=v(quarter,k,4)
        return (v(quarter,k)/old-1)*100 if old>0 else None
    monthly=fm(code,day,True)
    rev={int(r["revenue_year"])*12+int(r["revenue_month"]):float(r["revenue"]) for r in monthly}
    if len(rev)!=len(monthly): raise ValueError("月營收重複")
    j=max(rev)
    if day.year*12+day.month-j not in ([1,2] if day.day<=10 else [1]):
        raise ValueError("營收尚未更新")
    def growth(n):
        total=lambda a:sum(rev[j-a-i] for i in range(n))
        return (total(0)/total(12)-1)*100
    pe5=[]
    for x in ratio["PE Ratio"][1:6]:
        try:
            if num(x)>0: pe5.append(num(x))
        except ValueError: pass
    q=end.month//3
    if quarter["Fiscal Quarter"][:q] != [f"Q{i} {end.year}" for i in range(q,0,-1)]:
        raise ValueError("年初至今季報缺漏")
    income=["Revenue Revenue Growth","Gross Profit Gross Profit Growth","Operating Income Operating Income Growth"]
    balance=["Total Assets","Total Liabilities","Total Current Assets","Total Current Liabilities"]
    return dict(audit_months=[[rev[j-i],rev[j-i-12]] for i in range(3)],
        audit_income=[sum(v(quarter,k,i) for i in range(q)) for k in income],
        audit_balance=[v(bal,k) for k in balance],period=str(end),month=f"{(j-1)//12}-{(j-1)%12+1:02}",rev=growth(1),rev3=growth(3),
        eps_yoy=yoy("Earnings Per Share EPS Growth"),op_yoy=yoy("Operating Income Operating Income Growth"),
        gm_change=v(quarter,"Gross Margin")-v(quarter,"Gross Margin",4),
        roe=series(ratio,"Return on Equity (ROE)",5),roic3=series(ratio,"Return on Invested Capital (ROIC)",3),
        roic=v(ratio,"Return on Invested Capital (ROIC)"),wacc=v(stats,"Weighted Average Cost of Capital (WACC)"),
        margin=v(annual,"Operating Margin"),eps5=series(annual,"Earnings Per Share EPS Growth",5),
        eps=v(annual,"Earnings Per Share EPS Growth"),eps_growth=v(annual,"EPS Growth") if annual["EPS Growth"][0]!="-" else 0,
        gm5=series(annual,"Gross Margin",5),debt=v(bal,"Total Liabilities")/v(bal,"Total Assets"),
        current=v(ratio,"Current Ratio"),fcf3=series(cash,"Free Cash Flow",3),
        coverage=v(stats,"Interest Coverage") if stats["Interest Coverage"][0]!="-" else 0,
        ocf=sum(series(cash,"Operating Cash Flow",3)),profit=sum(series(annual,"Net Income Net Income Growth",3)),
        fcf=v(cash,"Free Cash Flow"),fcff=v(cash,"Unlevered Free Cash Flow"),
        shares=v(bal,"Total Common Shares Outstanding"),net=v(bal,"Net Cash (Debt)"),
        minority=v(bal,"Minority Interest") if "Minority Interest" in bal and bal["Minority Interest"][0]!="-" else 0,pe5=pe5)
