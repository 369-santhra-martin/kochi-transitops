import tempfile,unittest
from pathlib import Path
from pipeline import connect,fixture,ingest,replay,seconds,report
class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.p=Path(self.tmp.name)/'f.zip'; fixture(self.p); self.db=connect(':memory:'); self.fid=ingest(self.db,self.p,'test','synthetic_fixture')
    def tearDown(self): self.db.close(); self.tmp.cleanup()
    def test_ingest_idempotent(self):
        self.assertEqual(ingest(self.db,self.p,'test','synthetic_fixture'),self.fid); self.assertEqual(self.db.execute('select count(*) from schedule').fetchone()[0],4)
    def test_scenarios(self):
        for s in ('healthy','outage','malformed','duplicates','lag'):
            with self.subTest(s=s):
                r=replay(self.db,self.fid,s); self.assertEqual(r['expected'],r['diagnosis'])
    def test_dedupe(self):
        r=replay(self.db,self.fid,'duplicates'); replay(self.db,self.fid,'duplicates'); self.assertEqual(self.db.execute('select count(*) from events where run_id=?',(r['run_id'],)).fetchone()[0],4)
    def test_gtfs_time(self):
        self.assertEqual(seconds('25:01:00'),90060)
        with self.assertRaises(ValueError): seconds('12:61:00')
    def test_report_labels(self):
        replay(self.db,self.fid); self.assertIn('simulated',report(self.db)['warning'])
