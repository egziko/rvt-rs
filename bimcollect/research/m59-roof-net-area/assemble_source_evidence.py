#!/usr/bin/env python3
"""Aggregate exact selected public source/consumer replay and rational math.
No raw graph records, fixture identity or coordinates are emitted.
"""
import argparse,json,pathlib,re
p=argparse.ArgumentParser(description=__doc__)
for name in ('source_log','consumer_log','rational_json'):p.add_argument(name,type=pathlib.Path)
a=p.parse_args();s=a.source_log.read_text();c=a.consumer_log.read_text()
assert 'source_mutations_refused=64 ' in s and 'net_native_positive=1 net_specific_refusals=4 ' in s
assert 'consumer_positive=1 consumer_adverse_refused=19' in c and 'net_consumer_positive=1 net_specific_refusals=6 ' in c
lo,hi=json.loads(re.search(r'net_bounds_ft2=(\[[^\]]+\])',s)[1]);v=[lo*0.3048**2,hi*0.3048**2]
consumer=float(re.search(r'net_value_m2=([^\s]+)',c)[1]);assert abs(consumer-sum(v)/2)<1e-12
r=json.loads(a.rational_json.read_text());assert v[0]<=r['nominal_native_top_area_lower_m2']<r['nominal_native_top_area_upper_m2']<=v[1]
print(json.dumps({'native_source_bounds_m2':v,'native_source_interval_width_m2':v[1]-v[0],'native_source_midpoint_m2':sum(v)/2,'independent_exact_rational_native':r,'canonical_exact_authored_span_not_bottom':True,'old_source_refusals':64,'old_consumer_refusals':19,'net_specific_source_refusal_projected_retained':4,'net_specific_consumer_refusals':6},indent=2))
