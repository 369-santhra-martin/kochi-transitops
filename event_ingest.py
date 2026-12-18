"""Local event consumer; independent observation of malformed, duplicate and late events."""
import argparse,json,math,sqlite3
SCHEMA='''CREATE TABLE IF NOT EXISTS stream_events(run_id TEXT,event_id TEXT,route_id TEXT,event_sec INTEGER,ingest_sec INTEGER,PRIMARY KEY(run_id,event_id));
CREATE TABLE IF NOT EXISTS stream_rejects(run_id TEXT,line_no INTEGER,reason TEXT,PRIMARY KEY(run_id,line_no));'''
def consume(db,run_id,lines):
    db.executescript(SCHEMA)
    seen=duplicates=invalid=late=0; max_event=None
    with db:
        for line_no,line in enumerate(lines,1):
            seen+=1
            try:
                x=json.loads(line)
                if not isinstance(x,dict): raise ValueError('object required')
                eid,route=x['event_id'],x['route_id']; event,arrival=x['event_sec'],x['ingest_sec']
                if not all(isinstance(v,str) and v.strip() for v in (eid,route)): raise ValueError('missing ID')
                if any(type(v) is not int or not 0<=v<=2**63-1 for v in (event,arrival)) or arrival<event: raise ValueError('invalid timestamps')
            except (ValueError,KeyError,TypeError):
                invalid+=1; db.execute('INSERT OR IGNORE INTO stream_rejects VALUES(?,?,?)',(run_id,line_no,'invalid event')); continue
            cursor=db.execute('INSERT OR IGNORE INTO stream_events VALUES(?,?,?,?,?)',(run_id,eid,route,event,arrival))
            if not cursor.rowcount: duplicates+=1; continue
            if max_event is not None and event<max_event-120: late+=1
            max_event=event if max_event is None else max(max_event,event)
    n,lag=db.execute('SELECT COUNT(*),COALESCE(MAX(ingest_sec-event_sec),0) FROM stream_events WHERE run_id=?',(run_id,)).fetchone()
    return {'run_id':run_id,'input_lines':seen,'stored_unique_total':n,'parse_errors':invalid,'duplicates':duplicates,'out_of_order_beyond_120s':late,'max_lag_seconds':lag,'mode':'local_ndjson_consumer'}
def main():
    p=argparse.ArgumentParser();p.add_argument('file');p.add_argument('--run-id',required=True);p.add_argument('--db',default='transit.db');a=p.parse_args()
    with sqlite3.connect(a.db) as db,open(a.file,encoding='utf8') as f: print(json.dumps(consume(db,a.run_id,f),indent=2))
if __name__=='__main__':main()
