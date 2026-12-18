"""Read-only tools over a single reproducible simulation, not live transit."""
from synthetic import run
from investigator import RULES

def make_tools(scenario='combined',seed=42,events=1000):
    if not 100 <= events <= 100000: raise ValueError('events outside demo bounds')
    report=run(seed,events,scenario)
    def get_pipeline_metrics() -> dict:
        """Return observed pipeline metrics and synthetic source heartbeat."""
        return {'evidence_id':'T-METRICS','provenance':'synthetic','metrics':dict(report['metrics']),'source_heartbeat':report['source_heartbeat']}
    def get_route_metrics() -> dict:
        """Return route-level counts and average ingest lag for this run."""
        return {'evidence_id':'T-ROUTES','provenance':'synthetic','routes':[dict(r) for r in report['route_metrics']]}
    def get_runbook() -> dict:
        """Return recommended checks for observed categories, not proven causes."""
        return {'evidence_id':'T-RUNBOOK','checks':[{'category':r[0],'observation':r[1],'recommendation':r[2]} for r in RULES if r[0] in report['findings']]}
    return [get_pipeline_metrics,get_route_metrics,get_runbook]

def offline_report(scenario='combined',seed=42,events=1000):
    tools=make_tools(scenario,seed,events)
    return {'mode':'deterministic_tools','warning':'Synthetic evidence; no proven root cause or automatic repairs.','trace':[{'tool':t.__name__,'result':t()} for t in tools]}
