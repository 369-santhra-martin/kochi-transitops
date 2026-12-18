"""Reproducible fictional Kochi-area transport events, never actual service data."""
import argparse,json,random,sqlite3,time
from contextlib import closing
from pathlib import Path
from event_ingest import consume
MODES=('metro','water_metro','bus')
FAULTS=('healthy','outage','malformed','duplicates','lag','combined')
BASE=1797465600

def generate(seed=42,n=10000,scenario='healthy'):
    if n<100 or scenario not in FAULTS: raise ValueError('n >= 100 and known scenario required')
    rng=random.Random(seed)
    for i in range(n):
        if scenario=='outage': break
        mode=MODES[i%3]; route=f'DEMO-{mode}-{i%12:02d}'
        ts=BASE+i*3
        lag=rng.randint(1,20)
        if scenario in ('lag','combined') and i%7==0: lag=rng.randint(150,300)
        x={'event_id':f'{seed}-{i}','route_id':route,'event_sec':ts,'ingest_sec':ts+lag,'mode':mode,'vehicle_id':f'DEMO-{mode}-{i%90:03d}', 'lat':round(9.97+rng.uniform(-.04,.04),6),'lon':round(76.29+rng.uniform(-.04,.04),6),'provenance':'synthetic'}
        if scenario in ('malformed','combined') and i%23==0: x.pop('event_id')
        yield json.dumps(x,separators=(',',':'))
        if scenario in ('duplicates','combined') and i%31==1: yield json.dumps(x,separators=(',',':'))

def findings(metrics,source_heartbeat):
    # A missing heartbeat is separate from missing data; it does not prove the source is down.
    checks={'source_unavailable':not source_heartbeat,'schema_or_parse_failure':metrics['parse_errors']>0,'duplicate_events':metrics['duplicates']>0,'freshness_breach':metrics['max_lag_seconds']>120}
    return sorted(k for k,v in checks.items() if v)

def run(seed,n,scenario):
    with closing(sqlite3.connect(':memory:')) as db:
        t=time.perf_counter(); m=consume(db,'demo',generate(seed,n,scenario)); elapsed=time.perf_counter()-t
        routes=[{'route':r,'events':c,'mean_lag_seconds':round(avg,2)} for r,c,avg in db.execute('SELECT route_id,COUNT(*),AVG(ingest_sec-event_sec) FROM stream_events GROUP BY route_id ORDER BY route_id')]
    return {'provenance':'synthetic','scenario':scenario,'seed':seed,'metrics':m,'source_heartbeat':scenario!='outage','findings':findings(m,scenario!='outage'),'route_metrics':routes,'elapsed_seconds':round(elapsed,6),'input_lines_per_second':round(m['input_lines']/max(elapsed,1e-9))}

def benchmark(n=10000):
    expected={'healthy':[],'outage':['source_unavailable'],'malformed':['schema_or_parse_failure'],'duplicates':['duplicate_events'],'lag':['freshness_breach'],'combined':['duplicate_events','freshness_breach','schema_or_parse_failure']}
    cases=[run(seed,n,s) for seed in (101,211,389,503,887) for s in FAULTS]
    correct=sum(c['findings']==expected[c['scenario']] for c in cases)
    return {'provenance':'synthetic','evaluation':'deterministic detector on generator-authored scenarios, not an independent or AI benchmark','cases':len(cases),'exact_matches':correct,'input_lines':sum(c['metrics']['input_lines'] for c in cases),'unique_events':sum(c['metrics']['stored_unique_total'] for c in cases),'rejected':sum(c['metrics']['parse_errors'] for c in cases),'duplicates':sum(c['metrics']['duplicates'] for c in cases),'results':cases}

def main():
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=42);p.add_argument('--events',type=int,default=10000);p.add_argument('--scenario',choices=FAULTS,default='healthy');p.add_argument('--output',type=Path);p.add_argument('--benchmark',action='store_true');a=p.parse_args()
    if a.output:
        with a.output.open('w') as f:
            for line in generate(a.seed,a.events,a.scenario): f.write(line+'\n')
    else: print(json.dumps(benchmark(a.events) if a.benchmark else run(a.seed,a.events,a.scenario),indent=2))
if __name__=='__main__': main()
