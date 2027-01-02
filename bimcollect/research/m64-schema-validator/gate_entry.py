"""Isolated experiment launcher for pinned unmodified acceptance gate."""
import importlib.util, pathlib, runpy, sys, hashlib
import ifcopenshell
import ifcopenshell.validate as v
if ifcopenshell.version!='0.9.0.post1' or hashlib.sha256(pathlib.Path(v.__file__).read_bytes()).hexdigest()!='9b05409415c849308d0c244a1fa5b36791f67ec7eb72e1a3dd10089e6755a19d':
    raise SystemExit('Pinned upstream validator mismatch')
lane=sys.argv.pop(1)
if lane=='B':
    candidate=pathlib.Path(__file__).with_name('validate_candidate.py')
    if hashlib.sha256(candidate.read_bytes()).hexdigest()!='02fa90d919da7ebd2b39cddb9b86f9aa971a50be1292b3f1f060a3635cfac139':
        raise SystemExit('Pinned candidate mismatch')
    spec=importlib.util.spec_from_file_location('ifcopenshell.validate',candidate)
    module=importlib.util.module_from_spec(spec)
    # Research process only. No installed dependency is edited or released.
    sys.modules[spec.name]=module;spec.loader.exec_module(module)
    ifcopenshell.validate=module
elif lane!='A':raise ValueError(lane)
gate=sys.argv.pop(1)
if hashlib.sha256(pathlib.Path(gate).read_bytes()).hexdigest()!='eb822321062e832ae9f91323f784d5feadae1b1b17dfee50ceaf36584d49f604':
    raise SystemExit('Pinned gate mismatch')
sys.argv[0]=gate
runpy.run_path(gate,run_name='__main__')
