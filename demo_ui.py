"""Local v0.4 interactive synthetic scenario explorer; no network or API calls."""
from http.server import HTTPServer,BaseHTTPRequestHandler
from urllib.parse import parse_qs,urlsplit
from html import escape
from synthetic import run,FAULTS
import json
from stream_engine import demo as stream_demo
from grounded_report import report as grounded
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        args=parse_qs(urlsplit(self.path).query); scenario=args.get('scenario',['combined'])[0]
        if scenario not in FAULTS:scenario='combined'
        out=run(42,1000,scenario); m=out['metrics']; opts=''.join(f'<option {"selected" if x==scenario else ""}>{x}</option>' for x in FAULTS)
        cards=''.join(f'<div><small>{escape(k)}</small><h2>{v:,}</h2></div>' for k,v in [('Input records',m['input_lines']),('Unique records',m['stored_unique_total']),('Rejected',m['parse_errors']),('Duplicates',m['duplicates']),('Max lag (sec)',m['max_lag_seconds'])])
        stream=stream_demo(1000,scenario); checked=grounded(scenario); evidence=''.join(f'<li>{escape(x["observation"])} {escape(x["recommendation"])} [T-METRICS / T-RUNBOOK]</li>' for x in checked['findings']) or '<li>No observed anomalies.</li>'
        rows=''.join(f'<tr><td>{escape(r["route"])}</td><td>{r["events"]}</td><td>{r["mean_lag_seconds"]}</td></tr>' for r in out['route_metrics'])
        page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Kochi TransitOps | Simulation</title><style>body{{font:16px system-ui;background:#f5f7fa;color:#173044;max-width:1000px;margin:40px auto;padding:20px}}section{{display:flex;flex-wrap:wrap;gap:12px}}section div,article{{background:white;border:1px solid #dce4ed;padding:18px;border-radius:10px}}section div{{flex:1;min-width:120px}}h2{{margin:8px 0}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:10px;border-bottom:1px solid #ddd}}select,button{{font:inherit;padding:8px}}small{{color:#52677a}}</style><h1>Kochi TransitOps</h1><p><strong>SYNTHETIC SIMULATION — not live transit data</strong></p><form><label>Incident scenario <select name="scenario">{opts}</select></label> <button>Run simulation</button></form><p>Seed 42 · 1,000 planned events · Metro, Water Metro and bus</p><section>{cards}</section><h2>Observed findings</h2><article>{escape(', '.join(out['findings']) or 'No anomalies observed')}<p>Rule-based detector; findings are not proven root causes.</p></article><h2>Verified offline investigation</h2><article><ul>{evidence}</ul><p>Checkpoint: {stream["next_offset"]:,} offsets · Retry: {stream["replayed"]:,} verified without double-counting · Window events: {stream["window_events"]:,}</p></article><h2>Route metrics</h2><table><tr><th>Fictional route</th><th>Unique events</th><th>Mean lag (sec)</th></tr>{rows}</table></html>'''
        self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(page.encode())
if __name__=='__main__':
    import os
    HTTPServer((os.getenv('HOST','127.0.0.1'),int(os.getenv('PORT','8001'))),Handler).serve_forever()
