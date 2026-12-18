import json,unittest
from synthetic import generate,run,benchmark
class SyntheticTests(unittest.TestCase):
    def test_reproducible(self): self.assertEqual(list(generate(7,100)),list(generate(7,100)))
    def test_labels(self): self.assertTrue(all(json.loads(x)['provenance']=='synthetic' for x in generate(3,100)))
    def test_healthy(self): self.assertEqual(run(8,100,'healthy')['findings'],[])
    def test_combined(self): self.assertEqual(run(8,100,'combined')['findings'],['duplicate_events','freshness_breach','schema_or_parse_failure'])
    def test_accounting(self):
        m=run(8,200,'combined')['metrics'];self.assertEqual(m['input_lines'],m['stored_unique_total']+m['parse_errors']+m['duplicates'])
    def test_benchmark(self): self.assertEqual(benchmark(100)['exact_matches'],30)
