from stream_engine import connect,ingest,report
from synthetic import generate
from contextlib import closing
import json
from pathlib import Path

def export(directory):
    path=Path(directory);path.mkdir(parents=True,exist_ok=True)
    with closing(connect()) as db:
        ingest(db,'demo',0,generate(71,1000,'combined'))
        rows=[dict(r) for r in db.execute('SELECT event_id,route_id,event_sec,ingest_sec FROM events ORDER BY event_id')]
    fields=[('event_id','STRING'),('route_id','STRING'),('event_sec','INTEGER'),('ingest_sec','INTEGER'),('provenance','STRING')]
    for row in rows:row['provenance']='synthetic'
    expected={'row_count':len(rows),'unique_count':len({r['event_id'] for r in rows}),'lag_sum':sum(r['ingest_sec']-r['event_sec'] for r in rows)}
    (path/'data.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    (path/'schema.json').write_text(json.dumps([{'name':n,'type':t,'mode':'NULLABLE'} for n,t in fields],indent=2))
    (path/'expected.json').write_text(json.dumps(expected,indent=2))
    return expected

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('directory',nargs='?',default='cloud_sample');a=p.parse_args();print(json.dumps(export(a.directory),indent=2))
