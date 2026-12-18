import json,unittest,sqlite3
from unittest.mock import patch
from investigator import investigate
from pipeline import connect
from event_ingest import consume
class InvestigationTests(unittest.TestCase):
    def setUp(self): self.db=connect(':memory:')
    def tearDown(self): self.db.close()
    def add(self,m): self.db.execute('INSERT INTO incidents VALUES(?,?,?,?,?)',('r',json.dumps(m),'ignored','DO NOT READ','synthetic'))
    def test_missing(self): self.assertEqual(investigate(self.db,'absent')['status'],'insufficient_evidence')
    def test_multiple_signals(self):
        self.add(dict(source_ok=False,parse_errors=4,duplicates=2,lag_seconds=180)); r=investigate(self.db,'r'); self.assertEqual(len(r['findings']),4); self.assertEqual(r['primary'],'source_unavailable'); self.assertNotIn('DO NOT READ',str(r))
    @patch('investigator.generate',return_value={'status':'generated_unverified','text':'E0'})
    def test_optional_model(self,model):
        self.add(dict(source_ok=True,parse_errors=0,duplicates=0,lag_seconds=3)); self.assertEqual(investigate(self.db,'r',True)['ai']['status'],'generated_unverified'); model.assert_called_once()
    def test_consumer(self):
        e=lambda i,t:json.dumps(dict(event_id=i,route_id='r',event_sec=t,ingest_sec=t+10))
        r=consume(self.db,'s',[e('a',300),e('a',300),'bad',e('b',100)]); self.assertEqual((r['stored_unique_total'],r['duplicates'],r['parse_errors'],r['out_of_order_beyond_120s']),(2,1,1,1))
    def test_replay_idempotent(self):
        e=json.dumps(dict(event_id='a',route_id='r',event_sec=0,ingest_sec=10)); consume(self.db,'s',[e]); r=consume(self.db,'s',[e]);self.assertEqual(r['stored_unique_total'],1);self.assertEqual(r['duplicates'],1)
