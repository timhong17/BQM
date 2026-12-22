import unittest, tempfile, json, os
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch,Mock
from strategy import score,technical,levels,holding,dcf
import main

class Tests(unittest.TestCase):
    def setUp(self):
        self.day=date(2026,12,23)
        self.t=dict(price=100,ma5=99,ma20=98,ma60=95,rsi=58,volume=2,relative=.05,turnover=2e8,change5=.03)
        self.f=dict(roe=[20]*5,roic3=[22]*3,roic=22,wacc=8,margin=30,eps5=[5]*5,
          eps=8,eps_growth=20,gm5=[45]*5,debt=.3,current=2,fcf3=[5]*3,coverage=30,ocf=50,profit=30,
          pe5=[18]*5,shares=10,fcf=100,fcff=110,net=10,minority=0,rev=20,rev3=18,eps_yoy=19,op_yoy=20,gm_change=2)
        self.r=dict(review_date=str(self.day),governance_ok='1',event_date='2027-01-05',event='測試',
                    source='https://example.org',top3='1',technology='1',switching='1',pricing='1')
    def evaluate(self):
        return score(self.t,self.f,self.r,self.day,True)
    def test_perfect(self):
        a=self.evaluate()
        self.assertEqual(a['score'],100)
        self.assertFalse(a['blocked'])
        self.assertLess(dcf(self.f,1),a['dcf'])
    def test_gate(self):
        for k,v in [('change5',.16),('turnover',1e7),('ma20',85)]:
            self.assertTrue(score(dict(self.t,**{k:v}),self.f,self.r,self.day,True)['blocked'])
        self.assertTrue(score(self.t,self.f,self.r,self.day,False)['blocked'])
        self.f['fcf']=-1
        self.assertIn('FCF非正',self.evaluate()['blocked'])
    def test_no_review(self):
        self.r={}
        self.assertIn('催化劑待查',self.evaluate()['blocked'])
        self.assertIn('治理待查',self.evaluate()['blocked'])
    def test_levels(self):
        self.assertEqual(levels(670),[724,771,637])
        self.assertEqual(levels(45.6),[49.25,52.5,43.35])
    def test_holdings(self):
        h=dict(code='0000',cost=100,date='2026-12-01')
        bars=[dict(date=str(date(2026,12,1)+timedelta(i)),close=100) for i in range(20)]
        self.assertIn('滿20日',holding(h,bars))
        bars[1]['close']=110
        self.assertIn('回落',holding(h,bars[:3]))
        bars[2]['close']=94
        self.assertIn('停損',holding(h,bars[:3]))
    def test_missing_price(self):
        with self.assertRaises(ValueError): technical([],[])
    def test_missing_secret(self):
        with patch.dict(os.environ, DISCORD_WEBHOOK_URL=''):
            with self.assertRaises(ValueError): main.webhook()
    def test_preview_has_no_side_effect(self):
        with tempfile.TemporaryDirectory() as d,patch.object(main,'STATE',Path(d)),patch('sys.argv',['main.py']),patch.object(main,'report',return_value=('preview',{'results':[{}]})),patch.object(main,'send') as send:
            main.main()
            send.assert_not_called()
            self.assertFalse(list(Path(d).rglob('*.sent')))
    def test_delivery_failure(self):
        with tempfile.TemporaryDirectory() as d,patch.object(main,'STATE',Path(d)),patch('sys.argv',['main.py','--send']),patch.object(main,'webhook'),patch.object(main,'report',return_value=('report',{'results':[{}]})),patch.object(main,'send',side_effect=RuntimeError('offline')):
            with self.assertRaises(RuntimeError): main.main()
            self.assertFalse(list(Path(d).rglob('*.sent')))
    def test_webhook(self):
        with patch.dict(os.environ,DISCORD_WEBHOOK_URL='https://discord.com/api/webhooks/123/fake'),patch('main.requests.post',return_value=Mock(status_code=200)) as post:
            main.send('demo')
            self.assertEqual(post.call_args.kwargs['json']['allowed_mentions'],{'parse':[]})
            self.assertTrue(post.call_args.kwargs['params']['wait'])
    def test_once(self):
        with tempfile.TemporaryDirectory() as d,patch.object(main,'STATE',Path(d)),patch('sys.argv',['main.py','--send']),patch.object(main,'webhook'),patch.object(main,'report',return_value=('測試',{'results':[{}]})),patch.object(main,'send') as send:
            main.main()
            main.main()
            send.assert_called_once()
    def test_no_data(self):
        with patch.object(main,'fm',return_value=[]):
            with self.assertRaises(ValueError): main.report(main.datetime.now(main.TW))
if __name__=='__main__': unittest.main()
