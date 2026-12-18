"""Local-only demo UI. Run python app.py and open http://127.0.0.1:8001."""
from http.server import BaseHTTPRequestHandler,HTTPServer
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from pipeline import connect,fixture,ingest,replay,report
from investigator import investigate
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        with TemporaryDirectory() as d, connect(':memory:') as db:
            p=Path(d)/'fixture.zip'; fixture(p); fid=ingest(db,p,'generated fixture','synthetic_fixture'); results=[replay(db,fid,s) for s in ('healthy','outage','malformed','duplicates','lag')]; metrics=report(db)['route_metrics']; investigations=[investigate(db,r['run_id']) for r in results]
        rows=''.join(f'<tr><td>{escape(r["run_id"].split("-")[1])}</td><td>{escape(r["diagnosis"])}</td><td>{r["metrics"]["duplicates"]}</td><td>{r["metrics"]["lag_seconds"]}</td></tr>' for r in results)
        ai='Optional Gemini adapter is available in gemini.py; not invoked from this demo.'
        page=f'''<!doctype html><html><meta charset="utf-8"><title>Kochi TransitOps</title><style>body{{font:16px system-ui;max-width:900px;margin:48px auto;padding:20px;color:#173044}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:12px;border-bottom:1px solid #ddd}}small{{color:#53616c}}pre{{white-space:pre-wrap;background:#f1f5f9;padding:16px}}</style><h1>Kochi TransitOps</h1><p>Offline synthetic schedule replay — not real GPS or live transit information.</p><h2>Incident investigation baseline</h2><table><tr><th>Scenario</th><th>Diagnosis</th><th>Duplicates</th><th>Lag (sec)</th></tr>{rows}</table><h2>Read-only investigation evidence</h2><pre>{escape(json.dumps(investigations,indent=2))}</pre><h2>Route metrics</h2><pre>{escape(json.dumps(metrics,indent=2))}</pre><small>{ai}</small></html>'''
        data=page.encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(data)
if __name__=='__main__': HTTPServer(('127.0.0.1',8001),Handler).serve_forever()
