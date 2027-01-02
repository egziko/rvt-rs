#!/usr/bin/env python3
"""Research-only stage timings around the exact, unmodified acceptance gate."""
import importlib.util
import json
from pathlib import Path
import sys
import time
from collections import defaultdict

# python -I profile_gate.py ABSOLUTE/acceptance_gate.py [exact gate args]
gate_path = Path(sys.argv.pop(1)).resolve(strict=True)
spec = importlib.util.spec_from_file_location('pinned_gate', gate_path)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
metrics = defaultdict(lambda: [0,0.0,0.0])

def wrap(module, name, *, emit=False):
    inner = getattr(module, name)
    def timed(*args, **kwargs):
        wall, cpu = time.perf_counter(), time.process_time()
        try:
            return inner(*args, **kwargs)
        finally:
            row = metrics[module.__name__+'.'+name]
            row[0]+=1
            row[1]+=time.perf_counter()-wall
            row[2]+=time.process_time()-cpu
            if emit:
                # No parser text, paths or raw IDs in profile telemetry.
                print(json.dumps({'stage':module.__name__+'.'+name, 'calls':row[0], 'wall_s':row[1], 'cpu_s':row[2]}), file=sys.stderr, flush=True)
    setattr(module, name, timed)

for name in ('read_policy','check_diagnostics','check_coverage','check_profile_scope','check_ifc_occurrence_evidence','evaluate','atomic_json'):
    wrap(gate,name,emit=True)
wrap(gate,'sha256')
q=gate.quality
for name in ('step_preflight','audit','quantity_inventory','geometry_inventory','geometry_topology','check_takeoff','diagnostic_summary','attribute_validation'):
    wrap(q,name,emit=True)
for name in ('read_strict_json','audit_triangles'):
    wrap(q,name)
for name in ('validate_report','compare_elements'):
    wrap(gate.verify_colors,name,emit=True)
# IfcOpenShell open in gate.evaluate normally imports the module at this
# point in time; import early only for the probe, and report this separately.
t=time.perf_counter(); c=time.process_time()
import ifcopenshell
print(json.dumps({'stage':'ifcopenshell_import','calls':1,'wall_s':time.perf_counter()-t,'cpu_s':time.process_time()-c}),file=sys.stderr,flush=True)
wrap(ifcopenshell,'open',emit=True)
try:
    code=gate.main()
finally:
    print(json.dumps({'complete_profile': {k:{'calls':v[0],'wall_s':v[1],'cpu_s':v[2]} for k,v in metrics.items()}}),file=sys.stderr,flush=True)
raise SystemExit(code)
