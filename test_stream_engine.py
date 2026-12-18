import unittest,json,tempfile
from pathlib import Path
from stream_engine import connect,ingest,report,demo
from synthetic import generate

def row(i,t):return json.dumps(dict(event_id=str(i),route_id='demo',event_sec=t,ingest_sec=t+1,provenance='synthetic'))
class StreamTests(unittest.TestCase):
 def setUp(self): self.db=connect()
 def tearDown(self): self.db.close()
 def test_retry(self):
  lines=list(generate(1,100,'combined'));ingest(self.db,'x',0,lines);before=report(self.db,'x');self.assertEqual(ingest(self.db,'x',0,lines)['replayed'],len(lines));self.assertEqual(before,report(self.db,'x'))
 def test_gap(self):
  with self.assertRaises(ValueError):ingest(self.db,'x',1,[row(1,1)])
 def test_conflict(self):
  ingest(self.db,'x',0,[row(1,1)]);
  with self.assertRaises(ValueError):ingest(self.db,'x',0,[row(2,2)])
  self.assertEqual(report(self.db,'x')['next_offset'],1)
 def test_late_across_batches(self):
  ingest(self.db,'x',0,[row(1,1000)]); self.assertEqual(ingest(self.db,'x',1,[row(2,100)])['late'],1);self.assertEqual(report(self.db,'x')['window_events'],1)
 def test_duplicate_across_batches(self):
  ingest(self.db,'x',0,[row(1,100)]);self.assertEqual(ingest(self.db,'x',1,[row(1,100)])['duplicate'],1)
 def test_invalid(self):self.assertEqual(ingest(self.db,'x',0,['bad','[]','{}'])['rejected'],3)
 def test_partial_retry(self):
  a=[row(1,100),row(2,200),row(3,300)];ingest(self.db,'x',0,a[:2]);self.assertEqual(ingest(self.db,'x',1,a[1:]),dict(accepted=1,duplicate=0,rejected=0,late=0,replayed=1));self.assertEqual(report(self.db,'x')['window_events'],3)
 def test_restart(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'stream.db';db=connect(path);ingest(db,'x',0,[row(1,1000)]);db.close();db=connect(path);self.assertEqual(ingest(db,'x',1,[row(2,100)])['late'],1);db.close()
 def test_reconciliation(self):
  a=demo(1000);self.assertEqual(a['next_offset'],a['replayed']);self.assertEqual(a['next_offset'],sum(a['counts'].values()))
