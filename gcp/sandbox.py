"""Generate an isolated, bounded batch and compare query results. Never makes network calls."""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from pipelines.mobility import batch
from pipelines.store import open_store,append,encode

FIELDS={'load_day':'DATE','source_offset':'INTEGER','event_id':'STRING','route_id':'STRING','vehicle_id':'STRING','provenance':'STRING','event_sec':'INTEGER','ingest_sec':'INTEGER','lat':'FLOAT','lon':'FLOAT','passengers':'INTEGER','capacity':'INTEGER','delay':'INTEGER'}
KEYS=('route_id','events','lag_sum','delay_sum','delayed','peak_lag')
def normal(rows):
    return sorted(tuple([x['route_id']]+[int(x[k]) for k in KEYS[1:]]) for x in rows)
def compare(expected,actual):
    if normal(expected)!=normal(actual):raise ValueError("Sandbox totals differ from local facts")

def generate(folder,ticks=40):
    if not 1<=ticks<=120:raise ValueError('limit export to one hour')
    folder.mkdir(parents=True,exist_ok=True)
    day=datetime.now(timezone.utc).date().isoformat()
    events=[x for t in range(ticks) for x in batch(t)]
    rows=[{k:dict(e,load_day=day,source_offset=i)[k] for k in FIELDS} for i,e in enumerate(events)]
    with closing(open_store()) as db:
        with db: counts=append(db,0,map(encode,events))
        expected=[dict(r) for r in db.execute("""select route route_id,count(*) events,sum(lag) lag_sum,sum(delay) delay_sum,
              sum(delay>180) delayed,max(lag) peak_lag from silver group by route order by route""")]
        query=Path(__file__).with_name('sandbox_read.sql').read_text().replace('LOAD_DATE',day)
        db.execute('create table validation_batch('+','.join(FIELDS)+')')
        db.executemany('insert into validation_batch values('+','.join('?' for _ in FIELDS)+')',[list(r.values()) for r in rows])
        local=query.replace('`transitops_check.validation_batch`','validation_batch').replace("DATE '","'")
        compare(expected,[dict(r) for r in db.execute(local)])
    payload=''.join(encode(r)+'\n' for r in rows)
    (folder/'batch.jsonl').write_text(payload)
    (folder/'schema.json').write_text(json.dumps([{'name':k,'type':v} for k,v in FIELDS.items()],indent=2))
    (folder/'expected.json').write_text(json.dumps(expected,indent=2))
    (folder/'check.sql').write_text(query)
    return dict(load_day=day,rows=len(rows),upload_bytes=len(payload.encode()),counts=counts)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,default=Path('work/sandbox'))
    p.add_argument('--ticks',type=int,default=40)
    p.add_argument('--compare',type=Path)
    args=p.parse_args()
    if args.compare:
        compare(json.loads((args.output/'expected.json').read_text()),json.loads(args.compare.read_text()))
        print("Per-route results match")
    else: print(generate(args.output,args.ticks))
if __name__=='__main__': main()
