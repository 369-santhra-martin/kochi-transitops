import tempfile, unittest, zipfile
from pathlib import Path
from transit import audit, diagnose
class Tests(unittest.TestCase):
    def test_audit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fixture.zip'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('stops.txt','stop_id,stop_lat,stop_lon\ns1,10,76\ns1,100,76\n')
                z.writestr('routes.txt','route_id\nr1\n')
                z.writestr('trips.txt','trip_id,route_id\nt1,r2\n')
                z.writestr('stop_times.txt','trip_id,stop_id\nt1,s2\n')
            q=audit(p)['quality']; self.assertEqual(q['duplicate_stops'],1); self.assertEqual(q['invalid_coordinates'],1); self.assertEqual(q['orphan_trip_routes'],1); self.assertEqual(q['orphan_stop_times'],1)
    def test_baseline(self):
        base=dict(source_ok=True,parse_errors=0,duplicates=0,lag_seconds=20)
        for change,expected in [({},'healthy'),({'source_ok':False},'source_unavailable'),({'parse_errors':1},'schema_or_parse_failure'),({'duplicates':2},'duplicate_events'),({'lag_seconds':121},'freshness_breach')]:
            with self.subTest(expected=expected): self.assertEqual(diagnose(base|change),expected)
if __name__=='__main__': unittest.main()
