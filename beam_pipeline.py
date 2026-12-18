"""Optional Apache Beam runner: bounded replay, fixed event-time windows, reject output.
Install apache-beam separately. DirectRunner or DataflowRunner via Beam options.
This is a bounded replay, not a validated live streaming deployment.
"""
import argparse,json
import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions
from apache_beam.transforms.window import FixedWindows

class Parse(beam.DoFn):
    def process(self,line):
        try:
            x=json.loads(line)
            if not isinstance(x,dict) or any(not isinstance(x.get(k),str) or not x[k] for k in ('event_id','route_id')): raise ValueError('id')
            t,a=x['event_sec'],x['ingest_sec']
            if type(t) is not int or type(a) is not int or not 0<=t<=a or x.get('provenance')!='synthetic': raise ValueError('timestamp or provenance')
            yield beam.window.TimestampedValue((x['event_id'],x),t)
        except (ValueError,KeyError,TypeError): yield beam.pvalue.TaggedOutput('rejects',line)

class FormatCount(beam.DoFn):
    def process(self, value, window=beam.DoFn.WindowParam):
        yield json.dumps({"route_id":value[0],"events":value[1],"window_start_sec":float(window.start),"window_end_sec":float(window.end)})

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);a,opts=p.parse_known_args()
    with beam.Pipeline(options=PipelineOptions(opts)) as pipeline:
        parsed=(pipeline | beam.io.ReadFromText(a.input) | beam.ParDo(Parse()).with_outputs('rejects',main='valid'))
        parsed.rejects | 'Write rejects' >> beam.io.WriteToText(a.output+'/rejects')
        (parsed.valid | beam.WindowInto(FixedWindows(300)) | 'Dedupe per window' >> beam.CombinePerKey(lambda xs:min(xs,key=lambda x:x['ingest_sec'])) | beam.Values() | beam.Map(lambda x: (x['route_id'],1)) | beam.CombinePerKey(sum) | beam.ParDo(FormatCount()) | 'Write counts' >> beam.io.WriteToText(a.output+'/counts'))
if __name__=='__main__': main()
