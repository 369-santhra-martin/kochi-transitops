"""Offline GTFS audit and deterministic incident baseline."""
import argparse, csv, io, json, zipfile
from collections import Counter
from pathlib import Path
from urllib.request import urlopen
URL='https://jungle-bus.github.io/KochiTransport/KochiTransport.zip'

def audit(path):
    with zipfile.ZipFile(path) as z:
        def read(name):
            matches=[n for n in z.namelist() if Path(n).name==name]
            if len(matches)!=1: raise ValueError(f'Expected one {name}, got {len(matches)}')
            return list(csv.DictReader(io.StringIO(z.read(matches[0]).decode('utf-8-sig'))))
        stops,routes,trips,times=[read(n) for n in ('stops.txt','routes.txt','trips.txt','stop_times.txt')]
    def duplicates(rows,key): return sum(n-1 for n in Counter(r[key] for r in rows).values())
    def bad_coord(r):
        try: return not (-90<=float(r['stop_lat'])<=90 and -180<=float(r['stop_lon'])<=180)
        except (ValueError,KeyError,TypeError): return True
    route_ids={r['route_id'] for r in routes}; stop_ids={r['stop_id'] for r in stops}; trip_ids={r['trip_id'] for r in trips}
    return {'counts':dict(stops=len(stops),routes=len(routes),trips=len(trips),stop_times=len(times)), 'quality':dict(duplicate_stops=duplicates(stops,'stop_id'),duplicate_routes=duplicates(routes,'route_id'),duplicate_trips=duplicates(trips,'trip_id'),invalid_coordinates=sum(bad_coord(r) for r in stops),orphan_trip_routes=sum(r['route_id'] not in route_ids for r in trips),orphan_stop_times=sum(r['stop_id'] not in stop_ids or r['trip_id'] not in trip_ids for r in times))}

def diagnose(m):
    if not m['source_ok']: return 'source_unavailable'
    if m['parse_errors']>0: return 'schema_or_parse_failure'
    if m['duplicates']>0: return 'duplicate_events'
    if m['lag_seconds']>120: return 'freshness_breach'
    return 'healthy'

def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='command',required=True)
    d=sub.add_parser('download'); d.add_argument('path',type=Path)
    a=sub.add_parser('audit'); a.add_argument('path',type=Path)
    sub.add_parser('demo'); args=p.parse_args()
    if args.command=='download':
        with urlopen(URL,timeout=30) as r: data=r.read(100*1024*1024+1)
        if len(data)>100*1024*1024: raise ValueError('Download exceeds 100 MiB limit')
        if not zipfile.is_zipfile(io.BytesIO(data)): raise ValueError('Expected ZIP')
        args.path.write_bytes(data)
    elif args.command=='audit': print(json.dumps(audit(args.path),indent=2))
    else:
        cases=[dict(source_ok=True,parse_errors=0,duplicates=0,lag_seconds=20),dict(source_ok=False,parse_errors=0,duplicates=0,lag_seconds=300),dict(source_ok=True,parse_errors=3,duplicates=0,lag_seconds=10),dict(source_ok=True,parse_errors=0,duplicates=8,lag_seconds=15),dict(source_ok=True,parse_errors=0,duplicates=0,lag_seconds=180)]
        print(json.dumps([{'synthetic_metrics':m,'baseline_diagnosis':diagnose(m)} for m in cases],indent=2))
if __name__=='__main__': main()
