import unittest,json
from grounded_report import report
class ReportTests(unittest.TestCase):
 def test_offline(self):self.assertEqual(len(report()['findings']),3)
 def test_healthy(self):self.assertEqual(report('healthy')['findings'],[])
 def test_valid(self):
  def model(task,evidence):return {'status':'generated_unverified','text':json.dumps({'categories':[x['category'] for x in evidence['runbook']['checks']]})}
  self.assertEqual(report(live=True,model=model)['status'],'verified_categories')
 def test_invented(self):self.assertEqual(report(live=True,model=lambda *a:{'status':'generated_unverified','text':'{"categories":["invented"]}'})['status'],'rejected')
 def test_missing(self):self.assertEqual(report(live=True,model=lambda *a:{'status':'generated_unverified','text':'{"categories":[]}'})['status'],'rejected')
 def test_invalid(self):self.assertEqual(report(live=True,model=lambda *a:{'status':'generated_unverified','text':'no JSON'})['status'],'rejected')
