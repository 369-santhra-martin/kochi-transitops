"""Read-only investigation tools; deterministic baseline plus optional Gemini explanation."""
import argparse,json
from pathlib import Path
from tempfile import TemporaryDirectory
from pipeline import connect,fixture,ingest,replay
from gemini import generate
RULES=(('source_unavailable','Source availability check failed.','Check upstream feed health and credentials.'),('schema_or_parse_failure','Parser rejected records.','Inspect quarantined messages and schema changes.'),('duplicate_events','Duplicate event identifiers observed.','Check producer retries and deduplication keys.'),('freshness_breach','Event lag exceeded 120 seconds.','Inspect ingestion lag and worker backlog.'))
def investigate(db,run_id,ai=False):
    row=db.execute('SELECT * FROM incidents WHERE run_id=?',(run_id,)).fetchone()
    if row is None: return {'status':'insufficient_evidence','run_id':run_id,'findings':[]}
    m=json.loads(row['metrics']); checks=[not m['source_ok'],m['parse_errors']>0,m['duplicates']>0,m['lag_seconds']>120]
    metrics=[dict(x) for x in db.execute('SELECT * FROM route_metrics WHERE run_id=? ORDER BY route_id',(run_id,))]
    findings=[{'id':f'E{i+1}','category':r[0],'observation':r[1],'recommendation':r[2]} for i,(r,active) in enumerate(zip(RULES,checks)) if active]
    result={'status':'investigated','run_id':run_id,'mode':row['mode'],'findings':findings,'primary':findings[0]['category'] if findings else 'healthy','evidence':{'E0':m,'route_metrics':metrics},'warning':'Rule-based diagnosis, not a proven root cause. No automatic repairs.'}
    if ai:
        result['ai']=generate('Explain the observed signals, cite finding IDs or E0, distinguish hypotheses from proven facts, and recommend human-reviewed checks.',result)
    return result

def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',default='transit.db'); p.add_argument('--run-id'); p.add_argument('--demo',action='store_true'); p.add_argument('--ai',action='store_true'); a=p.parse_args()
    if not a.demo and not a.run_id: p.error('Provide --demo or --run-id')
    with connect(a.db) as db:
        if a.demo:
            with TemporaryDirectory() as d:
                path=Path(d)/'fixture.zip'; fixture(path); fid=ingest(db,path,'generated fixture','synthetic_fixture'); runs=[replay(db,fid,s)['run_id'] for s in ('healthy','outage','malformed','duplicates','lag')]; out=[investigate(db,r,a.ai) for r in runs]
        else: out=investigate(db,a.run_id,a.ai)
        print(json.dumps(out,indent=2))
if __name__=='__main__':main()
