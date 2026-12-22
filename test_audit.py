import unittest
from datetime import date,timedelta
from audit import simulate,settle,learn,rank,update,stats,COST

def day(i):return str(date(2025,1,1)+timedelta(i))
def bar(i,p=100,high=101,low=99,cl=100):
    return dict(date=day(i),open=p,min=low,max=high,close=cl,Trading_Volume=50)

class AuditTests(unittest.TestCase):
    def test_fill(self):
        self.assertEqual(simulate([bar(i) for i in range(5)],90)['status'],'未成交')
        self.assertEqual(simulate([bar(0)],105)['cost'],100)
    def test_conservative(self):
        self.assertEqual(simulate([bar(1,high=120,low=92)],100)['status'],'停損')
        self.assertEqual(simulate([bar(1,p=105,high=120)],100)['status'],'持有中')
    def test_gap(self):
        s=simulate([bar(1),bar(2,88,92,87,90)],100)
        self.assertAlmostEqual(s['net'],-.12-COST)
    def test_half(self):
        s=simulate([bar(1,high=116)],100)
        self.assertAlmostEqual(s['net'],.115-COST)
    def test_fixed_horizon(self):
        r=dict(day=day(0),entry=90)
        q={day(i):bar(i) for i in range(21)}
        bench={k:v.copy() for k,v in q.items()}
        q[day(20)]=bar(20,110,112,109,110)
        settle(r,dict(list(bench.items())[:20]),q)
        self.assertNotIn('net',r)
        settle(r,bench,q)
        self.assertTrue(r['hit'])
        self.assertAlmostEqual(r['net'],.1-COST)
        self.assertEqual(r['sim']['status'],'未成交')
    def test_missing(self):
        r=dict(day=day(0),entry=100)
        q={day(i):bar(i) for i in range(21)}
        settle(r,q,{k:v for k,v in q.items() if k!=day(7)})
        self.assertNotIn('net',r)
        self.assertIn('issue',r)
    def test_gate(self):
        a=dict(passed=True,x=[0],score=90,code='1')
        b=dict(passed=False,x=[10],score=99,code='2')
        self.assertEqual(rank([b,a],dict(weights=[1]))[0],a)
    def samples(self):
        return [dict(day=day(d),end=day(d+20),x=[float(i)],score=90-i,code=str(i),passed=False,
                net=(i-4)*.03,excess=(i-4)*.03,bench=0.,hit=i>4,selected=i<5)
                for d in range(200) for i in range(10)]
    def test_no_leak(self):
        model,m=learn(self.samples())
        self.assertTrue(m['active'])
        self.assertLess(m['train_end'],min(m['validation']))
        self.assertEqual(len(m['validation']),6)
        self.assertTrue(all(day(i+20) not in m['validation'] for i in range(200) if day(i) in m['validation']))
    def test_not_enough(self):
        self.assertIsNone(learn(self.samples()[:300])[0])
    def test_reject(self):
        rows=self.samples()
        for r in rows:
            if r['day']>=day(94):r.update(net=-.01,excess=-.01,hit=False)
        self.assertFalse(learn(rows)[1]['active'])
    def test_legacy_no_training(self):
        self.assertEqual(learn([dict(selected=True,day=day(0))])[1]['days'],0)

class IntegrationTests(unittest.TestCase):
    def test_snapshot_and_maturity(self):
        rows=[]
        results=[dict(code=str(i),name='測試',entry=100,blocked=['觀察'],score=70+i,
          parts={k:1 for k in ['品質','護城河','財務','估值','成長','動能']},
          finance=dict(fcf=2,shares=1,roic=20,wacc=10,rev=3),
          tech=dict(price=100,rsi=60,volume=1,relative=.2,ma20=100)) for i in range(7)]
        update(rows,results,{},[bar(0)],True)
        update(rows,results,{},[bar(0)],True)
        self.assertEqual(len(rows),7)
        self.assertEqual(sum(r['selected'] for r in rows),5)
        index=[bar(i) for i in range(21)]
        quotes={str(i):{b['date']:b for b in index} for i in range(7)}
        _,metrics=update(rows,results,quotes,index,False)
        self.assertEqual(metrics['all']['n'],5)
        self.assertEqual(metrics['filled_closed'],5)
        self.assertEqual(metrics['approved']['n'],0)
        self.assertEqual(len(rows),7)
        import json
        json.dumps((rows,metrics),allow_nan=False)
