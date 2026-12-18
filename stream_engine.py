"""Durable local event-time replay, transactional checkpoints and window aggregates.
Synthetic only. SQLite reference implementation, not distributed exactly-once delivery.
"""
import argparse, hashlib, json, sqlite3, time
from contextlib import closing
from pathlib import Path
from synthetic import generate, FAULTS

DDL='''CREATE TABLE IF NOT EXISTS streams(stream TEXT PRIMARY KEY,next_offset INTEGER NOT NULL,max_event INTEGER);
CREATE TABLE IF NOT EXISTS messages(stream TEXT,offset INTEGER,digest TEXT,status TEXT,PRIMARY KEY(stream,offset));
CREATE TABLE IF NOT EXISTS events(stream TEXT,event_id TEXT,route_id TEXT,event_sec INTEGER,ingest_sec INTEGER,PRIMARY KEY(stream,event_id));
CREATE TABLE IF NOT EXISTS windows(stream TEXT,route_id TEXT,start_sec INTEGER,n INTEGER,lag_sum INTEGER,max_lag INTEGER,PRIMARY KEY(stream,route_id,start_sec));'''

def connect(path=':memory:'):
    db=sqlite3.connect(path); db.row_factory=sqlite3.Row; db.executescript(DDL); return db

def parse(line):
    x=json.loads(line)
    if not isinstance(x,dict) or x.get('provenance')!='synthetic': raise ValueError('provenance')
    for k in ('event_id','route_id'):
        if not isinstance(x.get(k),str) or not x[k].strip(): raise ValueError('identifier')
    t,a=x['event_sec'],x['ingest_sec']
    if type(t) is not int or type(a) is not int or not 0<=t<=a<=253402300799: raise ValueError('timestamp')
    return x

def ingest(db,stream,offset,lines):
    if not stream or offset<0: raise ValueError('invalid checkpoint')
    stats=dict(accepted=0,duplicate=0,rejected=0,late=0,replayed=0)
    with db:
        db.execute('INSERT OR IGNORE INTO streams VALUES(?,0,NULL)',(stream,))
        checkpoint,max_event=db.execute('SELECT next_offset,max_event FROM streams WHERE stream=?',(stream,)).fetchone()
        if offset>checkpoint: raise ValueError('offset gap')
        for i,line in enumerate(lines,offset):
            digest=hashlib.sha256(line.encode()).hexdigest()
            if i<checkpoint:
                prior=db.execute('SELECT digest FROM messages WHERE stream=? AND offset=?',(stream,i)).fetchone()
                if not prior or prior[0]!=digest: raise ValueError('checkpoint payload conflict')
                stats['replayed']+=1; continue
            try: x=parse(line)
            except (ValueError,KeyError,TypeError): status='rejected'
            else:
                t,a=x['event_sec'],x['ingest_sec']; eid=x['event_id']; route=x['route_id']
                if db.execute('SELECT 1 FROM events WHERE stream=? AND event_id=?',(stream,eid)).fetchone(): status='duplicate'
                else:
                    db.execute('INSERT INTO events VALUES(?,?,?,?,?)',(stream,eid,route,t,a))
                    # Five-minute tumbling windows; watermark=max previously seen event time-120s.
                    start=t//300*300; lag=a-t
                    if max_event is not None and start+300<=max_event-120: status='late'
                    else:
                        status='accepted'; db.execute('''INSERT INTO windows VALUES(?,?,?,?,?,?) ON CONFLICT(stream,route_id,start_sec) DO UPDATE SET n=n+1,lag_sum=lag_sum+excluded.lag_sum,max_lag=MAX(max_lag,excluded.max_lag)''',(stream,route,start,1,lag,lag))
                    max_event=t if max_event is None else max(t,max_event)
            stats[status]+=1; db.execute('INSERT INTO messages VALUES(?,?,?,?)',(stream,i,digest,status)); checkpoint=i+1
        db.execute('UPDATE streams SET next_offset=?,max_event=? WHERE stream=?',(checkpoint,max_event,stream))
    return stats

def report(db,stream):
    state=db.execute('SELECT next_offset,max_event FROM streams WHERE stream=?',(stream,)).fetchone()
    if not state: raise ValueError('unknown stream')
    counts=dict(db.execute('SELECT status,COUNT(*) FROM messages WHERE stream=? GROUP BY status',(stream,)))
    wins=[dict(r) for r in db.execute('SELECT route_id,start_sec,n,lag_sum,max_lag FROM windows WHERE stream=? ORDER BY start_sec,route_id',(stream,))]
    return {'provenance':'synthetic','next_offset':state[0],'watermark':None if state[1] is None else state[1]-120,'counts':counts,'window_events':sum(w['n'] for w in wins),'windows':wins}

def demo(n=10000,scenario='combined',path=':memory:'):
    lines=list(generate(71,n,scenario)); start=time.perf_counter()
    with closing(connect(path)) as db:
        for i in range(0,len(lines),500): ingest(db,'demo',i,lines[i:i+500])
        if not lines: ingest(db,'demo',0,[])
        before=report(db,'demo'); retry=ingest(db,'demo',0,lines); after=report(db,'demo')
        assert before==after and before['next_offset']==sum(before['counts'].values()) and before['window_events']==before['counts'].get('accepted',0)
    return {**after,'replayed':retry['replayed'],'elapsed_s':round(time.perf_counter()-start,4),'scenario':scenario}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--events',type=int,default=10000);p.add_argument('--scenario',choices=FAULTS,default='combined');p.add_argument('--db',default=':memory:');a=p.parse_args(); print(json.dumps(demo(a.events,a.scenario,a.db),indent=2))
