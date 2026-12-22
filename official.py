"""Per-report official snapshots. No fallback to a previous run."""
import calendar
from datetime import date
from decimal import Decimal, InvalidOperation
from threading import Lock

import requests
from bs4 import BeautifulSoup

TWSE = 'https://openapi.twse.com.tw/v1/opendata/'
TPEX = 'https://www.tpex.org.tw/openapi/v1/'
MOPS = 'https://mopsov.twse.com.tw/nas/t21/'
INCOME = ('營業收入', '營業毛利（毛損）淨額', '營業利益（損失）')
BALANCE = ('資產總計', '負債總計', '流動資產', '流動負債')


def number(x):
    try:
        n = Decimal(str(x).replace(',', '').strip())
    except InvalidOperation:
        raise ValueError('非數字') from None
    if not n.is_finite():
        raise ValueError('非有限數值')
    return n


def index_rows(pairs):
    out = {}
    for code, row in pairs:
        if code in out:
            out[code] = None
        else:
            out[code] = row
    return out


def monthly(raw, market, year, month):
    html = raw.decode('cp950', 'replace')
    soup = BeautifulSoup(html, 'html.parser')
    title = ('上市' if market == 'tpe' else '上櫃') + f'公司{year}年{month}月份'
    header = ''.join(soup.get_text(strip=True).split())[:1200]
    if '單位：千元' not in header or '公司代號公司名稱當月營收上月營收去年當月營收' not in header:
        raise ValueError('營收欄位或單位不符')
    if title not in header[:100]:
        raise ValueError('營收月份不符')
    def rows():
        for tr in soup.find_all('tr'):
            cells = tr.find_all('td', recursive=False)
            if len(cells) == 11:
                yield cells[0].get_text(strip=True), tuple(cells[i].get_text(strip=True) for i in (2, 4))
    return index_rows(rows())


def listed(response, stamp):
    doc = response.json()
    if doc['date'] != stamp or doc['stat'] != 'OK':
        raise ValueError('行情日期不符')
    table, = [t for t in doc['tables'] if '證券代號' in t.get('fields', []) and '收盤價' in t['fields']]
    rows = (dict(zip(table['fields'], row, strict=True)) for row in table['data'])
    return index_rows((r['證券代號'], r) for r in rows)


def companies(response):
    return index_rows((r.get('公司代號') or r.get('SecuritiesCompanyCode'), r) for r in response.json())


class Official:
    def __init__(self):
        self.cache = {}
        self.lock = Lock()

    def row(self, url, parse, code, label):
        # Share even failed downloads across scanner threads, only for this report.
        with self.lock:
            if url not in self.cache:
                try:
                    response = requests.get(url, timeout=(8, 45))
                    response.raise_for_status()
                    self.cache[url] = parse(response)
                except Exception:
                    self.cache[url] = None
            rows = self.cache[url]
        if not rows:
            raise ValueError(label + '官方來源無法確認')
        if rows.get(code) is None:
            raise ValueError(label + '官方紀錄缺漏或重複')
        return rows[code]

    def quote(self, code, market, last, bar):
        day = date.fromisoformat(last)
        if bar['date'] != last or bar['stock_id'] != code:
            raise ValueError('行情代號或日期不符')
        if market == 'tpe':
            stamp = day.strftime('%Y%m%d')
            url = f'https://www.twse.com.tw/exchangeReport/MI_INDEX?response=json&date={stamp}&type=ALLBUT0999'
            row = self.row(url, lambda r: listed(r, stamp), code, 'TWSE行情')
            fields = ('開盤價','最高價','最低價','收盤價','成交股數')
        elif market == 'tpex':
            row = self.row(TPEX+'tpex_mainboard_daily_close_quotes', companies, code, 'TPEx行情')
            if row['Date'] != f'{day.year-1911}{day:%m%d}':
                raise ValueError('TPEx行情日期不符')
            fields = ('Open','High','Low','Close','TradingShares')
        else:
            raise ValueError('市場代號錯誤')
        for key, field in zip(('open','max','min','close','Trading_Volume'), fields):
            if number(bar[key]) <= 0 or number(bar[key]) != number(row[field]):
                raise ValueError('行情不符 '+field)

    def finance(self, code, market, f):
        board = 'sii' if market == 'tpe' else 'otc'
        year, month = map(int, f['month'].split('-'))
        for i in range(3):
            y, m = divmod((year-1911)*12+month-1-i, 12)
            m += 1
            url = MOPS+f'{board}/t21sc03_{y}_{m}_0.html'
            pair = self.row(url, lambda r: monthly(r.content, market, y, m), code, f'MOPS {y}/{m}營收')
            for actual, official in zip(f['audit_months'][i], pair, strict=True):
                if number(actual) != number(official)*1000:
                    raise ValueError(f'MOPS {y}/{m}營收或去年同期不符')

        end = date.fromisoformat(f['period'])
        q = end.month//3
        if end.month%3 or end.day != calendar.monthrange(end.year, end.month)[1]:
            raise ValueError('非季末財報')
        for kind, fields, values, count in (
            ('06', INCOME, f['audit_income'], q), ('07', BALANCE, f['audit_balance'], 1)
        ):
            url = (TWSE+f't187ap{kind}_L_ci' if market == 'tpe'
                   else TPEX+f'mopsfin_t187ap{kind}_O_ci')
            row = self.row(url, companies, code, '季報'+kind)
            if (int(row.get('年度') or row.get('Year')) != end.year-1911 or
                    int(row.get('季別') or row.get('Season')) != q):
                raise ValueError('財報年季不符')
            # Provider rounds each quarter to millions; official figures in thousands.
            for field, value in zip(fields, values, strict=True):
                if abs(number(value)*1000-number(row[field])) > 500*count:
                    raise ValueError('財報不符 '+field)
