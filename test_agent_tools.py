import unittest
from agent_tools import make_tools,offline_report
from workflow import evaluate,quality_gate
class ToolTests(unittest.TestCase):
    def test_combined(self):
        t=make_tools('combined'); m=t[0](); self.assertGreater(m['metrics']['duplicates'],0); self.assertEqual(len(t[2]() ['checks']),3)
    def test_healthy(self): self.assertEqual(make_tools('healthy')[2]() ['checks'],[])
    def test_outage(self): self.assertFalse(make_tools('outage')[0]() ['source_heartbeat'])
    def test_bounded(self):
        with self.assertRaises(ValueError): make_tools(events=100001)
    def test_trace(self): self.assertEqual(len(offline_report()['trace']),3)
    def test_quality(self): self.assertEqual(quality_gate(evaluate())['cases'],30)
    def test_bad_quality(self):
        with self.assertRaises(RuntimeError): quality_gate({'cases':2,'exact_matches':1})
