"""Constrained model output: select only observed categories; render vetted runbook text.
No model is needed for offline mode; optional live selection is unverified.
"""
import argparse,json
from agent_tools import make_tools
from investigator import RULES
from gemini import generate
from synthetic import FAULTS

def report(scenario='combined',seed=42,events=1000,live=False,model=generate):
    a,b,c=make_tools(scenario,seed,events); metrics,routes,runbook=a(),b(),c()
    known={r['category']:r for r in runbook['checks']}; mode='offline_deterministic'; categories=list(known)
    if live:
        mode='live_model_selection'; result=model('Return ONLY JSON {"categories":[...]} containing all and only observed categories in runbook checks. Do not invent diagnoses.',{'metrics':metrics,'routes':routes,'runbook':runbook})
        if result.get('status')!='generated_unverified':return {'status':'model_unavailable','mode':mode}
        try:
            x=json.loads(result.get('text') or '');categories=x['categories']
            if set(x)!= {'categories'} or not isinstance(categories,list) or not all(isinstance(v,str) for v in categories) or len(categories)!=len(set(categories)) or set(categories)!=set(known): raise ValueError('unsupported or incomplete findings')
        except (ValueError,KeyError,TypeError):return {'status':'rejected','mode':mode,'reason':'invalid or incomplete model selection'}
    return {'status':'verified_categories','mode':mode,'provenance':'synthetic','findings':[dict(known[k],evidence_ids=['T-METRICS','T-RUNBOOK']) for k in categories],'warning':'Observed conditions and vetted recommendations, not proof of root cause.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--scenario',choices=FAULTS,default='combined');p.add_argument('--live',action='store_true');a=p.parse_args();print(json.dumps(report(a.scenario,live=a.live),indent=2))
