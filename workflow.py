from synthetic import benchmark

def evaluate():
    report=benchmark(1000)
    return {k:report[k] for k in ('cases','exact_matches','input_lines','unique_events','rejected','duplicates')}
def quality_gate(result):
    if result['cases'] != result['exact_matches'] or result['input_lines'] != result['unique_events']+result['rejected']+result['duplicates']:
        raise RuntimeError('Benchmark reconciliation or detection failed')
    return result

if __name__=='__main__':
    import json
    print(json.dumps(quality_gate(evaluate()),indent=2))
