import unittest,tempfile,json
from pathlib import Path
from cloud_export import export
class ExportTests(unittest.TestCase):
 def test_schema_matches(self):
  with tempfile.TemporaryDirectory() as d:
   expected=export(d);p=Path(d);rows=[json.loads(s) for s in (p/'data.jsonl').read_text().splitlines()];fields={x['name'] for x in json.loads((p/'schema.json').read_text())}
   self.assertTrue(rows);self.assertTrue(all(set(r)==fields and r['provenance']=='synthetic' for r in rows));self.assertEqual(expected,json.loads((p/'expected.json').read_text()))
