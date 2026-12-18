"""Versioned GTFS ingestion, simulated event replay, SQL metrics and baseline RCA."""
import argparse,csv,hashlib,io,json,sqlite3,zipfile
from collections import defaultdict
from pathlib import Path
from urllib.request import urlopen
from transit import audit,diagnose
SOURCES={'historical':'https://jungle-bus.github.io/KochiTransport/KochiTransport.zip','metro':'https://kochimetro.org/opendata/KMRLOpenData.zip'}
SCHEMA='''CREATE TABLE IF NOT EXISTS feeds(feed_id TEXT PRIMARY KEY, source TEXT NOT NULL, mode TEXT NOT NULL, audit_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS schedule(feed_id TEXT,trip_id TEXT,route_id TEXT,stop_id TEXT,seq INTEGER,arrival_sec INTEGER,PRIMARY KEY(feed_id,trip_id,seq));
CREATE TABLE IF NOT EXISTS events(run_id TEXT,event_id TEXT,route_id TEXT,trip_id TEXT,stop_id TEXT,event_sec INTEGER,ingest_sec INTEGER,PRIMARY KEY(run_id,event_id));
CREATE TABLE IF NOT EXISTS incidents(run_id TEXT PRIMARY KEY, metrics TEXT, diagnosis TEXT, expected TEXT, mode TEXT);
CREATE VIEW IF NOT EXISTS route_metrics AS SELECT run_id,route_id,COUNT(*) events,AVG(ingest_sec-event_sec) avg_lag_seconds,MAX(ingest_sec-event_sec) max_lag_seconds FROM events GROUP BY run_id,route_id;'''
def connect(path):
    db=sqlite3.connect(path); db.row_factory=sqlite3.Row; db.executescript(SCHEMA); return db

def read(z,name):
    paths=[p for p in z.namelist() if Path(p).name==name]
    if len(paths)!=1: raise ValueError(f'Expected exactly one {name}')
    info=z.getinfo(paths[0]);
    if info.file_size>200*1024*1024: raise ValueError('Uncompressed file exceeds limit')
    return list(csv.DictReader(io.StringIO(z.read(info).decode('utf-8-sig'))))
def seconds(t):
    h,m,s=map(int,t.split(':'))
    if not (0<=h<=99 and 0<=m<60 and 0<=s<60): raise ValueError('Invalid GTFS time')
    return h*3600+m*60+s

def ingest(db,path,source,mode):
    if mode not in ('historical_schedule','synthetic_fixture','unverified_schedule'): raise ValueError('Invalid mode')
    if path.stat().st_size>100*1024*1024: raise ValueError('ZIP too large')
    with zipfile.ZipFile(path) as z:
        for n in ('stops.txt','routes.txt','trips.txt','stop_times.txt'): read(z,n)
        q=audit(path); trips={r['trip_id']:r['route_id'] for r in read(z,'trips.txt')}; times=read(z,'stop_times.txt')
    if any(q['quality'].values()): raise ValueError(f'Feed failed quality checks: {q}')
    fid=hashlib.sha256(path.read_bytes()).hexdigest(); rows=[]
    for r in times:
        if not r.get('arrival_time'): continue
        rows.append((fid,r['trip_id'],trips[r['trip_id']],r['stop_id'],int(r['stop_sequence']),seconds(r['arrival_time'])))
    if not rows: raise ValueError('No timed schedule rows')
    with db:
        db.execute('INSERT OR IGNORE INTO feeds VALUES(?,?,?,?)',(fid,source,mode,json.dumps(q)))
        db.executemany('INSERT OR IGNORE INTO schedule VALUES(?,?,?,?,?,?)',rows)
    return fid

def replay(db,fid,scenario='healthy',limit=10000):
    if scenario not in ('healthy','outage','malformed','duplicates','lag'): raise ValueError('Unknown scenario')
    rows=db.execute('SELECT * FROM schedule WHERE feed_id=? ORDER BY arrival_sec,trip_id,seq LIMIT ?',(fid,limit)).fetchall()
    if not rows: raise ValueError('Unknown feed or no rows')
    run=f'{fid[:16]}-{scenario}-{limit}'; events=[]; errors=duplicates=0
    for i,r in enumerate(rows):
        if scenario=='outage': break
        if scenario=='malformed' and i%5==0: errors+=1; continue
        lag=180 if scenario=='lag' else 10
        event=(run,f'{r["trip_id"]}:{r["seq"]}',r['route_id'],r['trip_id'],r['stop_id'],r['arrival_sec'],r['arrival_sec']+lag)
        events.append(event)
        if scenario=='duplicates' and i%5==0: duplicates+=1; events.append(event)
    metrics=dict(source_ok=scenario!='outage',parse_errors=errors,duplicates=duplicates,lag_seconds=max((r[-1]-r[-2] for r in events),default=0))
    expected={'healthy':'healthy','outage':'source_unavailable','malformed':'schema_or_parse_failure','duplicates':'duplicate_events','lag':'freshness_breach'}[scenario]
    result=dict(run_id=run,mode='simulated_schedule_replay',metrics=metrics,diagnosis=diagnose(metrics),expected=expected)
    with db:
        db.execute('DELETE FROM events WHERE run_id=?',(run,)); db.executemany('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?)',events)
        db.execute('INSERT OR REPLACE INTO incidents VALUES(?,?,?,?,?)',(run,json.dumps(metrics),result['diagnosis'],expected,result['mode']))
    return result

def fixture(path):
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('stops.txt','stop_id,stop_name,stop_lat,stop_lon\ns1,Demo stop A,10.01,76.30\ns2,Demo stop B,10.02,76.31\n')
        z.writestr('routes.txt','route_id\nr1\n'); z.writestr('trips.txt','route_id,trip_id\nr1,t1\nr1,t2\n')
        z.writestr('stop_times.txt','trip_id,arrival_time,stop_id,stop_sequence\nt1,08:00:00,s1,1\nt1,08:05:00,s2,2\nt2,08:10:00,s1,1\nt2,08:15:00,s2,2\n')

def report(db):
    return {'feeds':[dict(r) for r in db.execute('SELECT * FROM feeds')], 'route_metrics':[dict(r) for r in db.execute('SELECT * FROM route_metrics')], 'incidents':[dict(r) for r in db.execute('SELECT * FROM incidents')], 'warning':'All replay events are simulated, not actual GPS observations.'}
def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',default='transit.db'); s=p.add_subparsers(dest='cmd',required=True)
    f=s.add_parser('download'); f.add_argument('source',choices=SOURCES); f.add_argument('path',type=Path)
    i=s.add_parser('ingest'); i.add_argument('path',type=Path); i.add_argument('--source',required=True); i.add_argument('--mode',choices=['historical_schedule','unverified_schedule'],required=True)
    r=s.add_parser('replay'); r.add_argument('feed_id'); r.add_argument('--scenario',default='healthy'); s.add_parser('demo'); s.add_parser('report'); a=p.parse_args()
    if a.cmd=='download':
        with urlopen(SOURCES[a.source],timeout=30) as res: data=res.read(100*1024*1024+1)
        if len(data)>100*1024*1024 or not zipfile.is_zipfile(io.BytesIO(data)): raise ValueError('Invalid or oversized ZIP')
        a.path.write_bytes(data); return
    with connect(a.db) as db:
        if a.cmd=='ingest': out={'feed_id':ingest(db,a.path,a.source,a.mode)}
        elif a.cmd=='replay': out=replay(db,a.feed_id,a.scenario)
        elif a.cmd=='demo':
            path=Path('demo_fixture.zip'); fixture(path); fid=ingest(db,path,'generated fixture','synthetic_fixture'); out=[replay(db,fid,x) for x in ('healthy','outage','malformed','duplicates','lag')]
        else: out=report(db)
        print(json.dumps(out,indent=2))
if __name__=='__main__': main()
