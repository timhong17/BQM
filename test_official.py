import unittest
from unittest.mock import Mock, patch
from datetime import datetime

import main
from official import Official, INCOME, BALANCE, monthly


class OfficialTests(unittest.TestCase):
    def setUp(self):
        self.check = Official()
        self.bar = dict(stock_id='5536', date='2026-12-22', open=10, max=11,
                        min=9, close=10, Trading_Volume=1000)
        self.row = dict(SecuritiesCompanyCode='5536', Date='1151222',
                        Open='10', High='11', Low='9', Close='10', TradingShares='1,000')

    def quote(self):
        self.check.quote('5536','tpex','2026-12-22',self.bar)

    @patch('official.requests.get')
    def test_quote(self, get):
        get.return_value.json.return_value = [self.row]
        self.quote()
        self.bar['close'] = 10.01
        with self.assertRaises(ValueError): self.quote()
        self.bar['close'] = 10
        self.row['Date'] = '1151221'
        with self.assertRaises(ValueError): self.quote()
        get.assert_called_once()

    @patch('official.requests.get')
    def test_duplicate(self, get):
        get.return_value.json.return_value = [self.row, self.row]
        with self.assertRaises(ValueError): self.quote()

    @patch('official.requests.get', side_effect=TimeoutError)
    def test_outage(self, get):
        for _ in range(2):
            with self.assertRaises(ValueError): self.quote()
        get.assert_called_once()

    def test_mops(self):
        html = '上市公司115年1月份單位：千元公司代號公司名稱當月營收上月營收去年當月營收'
        html += '<table><tr>'+''.join(f'<td>{i}</td>' for i in range(11))+'</tr></table>'
        raw = html.encode('cp950')
        self.assertEqual(monthly(raw,'tpe',115,1)['0'], ('2','4'))
        with self.assertRaises(ValueError): monthly(raw,'tpe',115,2)
        with self.assertRaises(ValueError): monthly(raw,'tpex',115,1)

    def test_finance(self):
        f = dict(month='2026-01',period='2025-09-30', audit_months=[[2000,1000]]*3,
                 audit_income=[3]*3, audit_balance=[3]*4)
        row = dict(年度='114',季別='3',**dict.fromkeys(INCOME+BALANCE,3000))
        self.check.row = Mock(side_effect=lambda url,*args: ('2','1') if 't21' in url else row)
        def check(): self.check.finance('2330','tpe',f)
        check()
        self.assertIn('114_12_', self.check.row.call_args_list[1].args[0])
        for field, value in [('季別','2'),(INCOME[0],4501),(BALANCE[2],3501),(BALANCE[0],'NaN')]:
            with patch.dict(row,{field:value}), self.assertRaises(ValueError): check()
        f['audit_months'][2] = [2000,999]
        with self.assertRaises(ValueError): check()

    def test_no_score_when_finance_rejected(self):
        with patch.object(main,'read',side_effect=[{'2330':{'market':'tpe'}},{},{}]), \
             patch.object(main,'fm',side_effect=[[{'date':'2026-12-22','close':10}]*61,[self.bar]]), \
             patch.object(main,'technical'), patch.object(main,'fundamentals'), \
             patch.object(main.audit,'load',return_value=[]), \
             patch.object(main.audit,'update',return_value=([],{})) as update, \
             patch.object(main,'Official') as gate, patch.object(main,'score') as score:
            gate.return_value.finance.side_effect = ValueError('財報不符')
            msg, details = main.report(datetime(2026,12,22,18,30))
            self.assertIn('排除 2330',msg)
            self.assertEqual(details['errors']['2330'],'財報不符')
            self.assertEqual(update.call_args.args[1],[])
            score.assert_not_called()
