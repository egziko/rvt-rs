#!/usr/bin/env python3
"""Differential lexical preflight: exact original results/error codes."""
import importlib.util, json, random, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
base=ROOT/'m60-perf/source/bimcollect/rvt_ifc_quality.py'
candidate=ROOT/'m62-gate/candidate/bimcollect/rvt_ifc_quality.py'
def load(path,name):
    sys.path.insert(0,str(path.parent))
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod);return mod
A=load(base,'old_quality');B=load(candidate,'new_quality')
HEADER=b"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('x'),'2;1');\nFILE_NAME('x','x',('x'),('x'),'','','');\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n#1=IFCEXAMPLE("
TAIL=b");\nENDSEC;\nEND-ISO-10303-21;\n"
def run(m,data):
    try:return ('ok',m._StepPreflight(data).run())
    except m.StepEnvelopeError as e:return ('refuse',e.code)
def check(payload):
    a=run(A,HEADER+payload+TAIL);b=run(B,HEADER+payload+TAIL)
    assert a==b,(payload,a,b)
    return a[0]

def main():
    r=random.Random(6201); counts={'ok':0,'refuse':0}; groups={}
    def test(p):counts[check(p)]+=1
    tokens=[b'0',b'-123',b'+3.',b'1.e-2',b'1.0000E+9',b'0.0',b'0004',b'42',b'+'+b'1'*32,b'9'*33,b'1.'+b'9'*33,b'1.E-12345',b'1E2',b'+',b'.5',b'1.E+',b'NaN',b'1e-2',b'1.2.3',b'\xff',b'1 /*comment*/',b'#1',b'$',b'*',b"'x,(y,z)'",b'.T.',b'IFCREAL(1.2)']
    for _ in range(10000):
        row=b'('+b','.join(r.choice(tokens) for _ in range(3))+b')'
        for p in (row,b'('+row+b','+row+b')',b'IFCEXAMPLE('+row+b')'):
            test(p)
    groups['mixed triples and typed/list nesting']=dict(counts)
    # Mutate every position against separator, grouping, sign, decimal,
    # typed, comment/quote and reference interpretation.
    mutations=[b'',b'(',b')',b',',b' ',b'\n',b'#',b'$',b'0',b'+',b'-',b'.',b'E',b"'",b'/*',b'*/',b'_']
    for row in (b'(1.,-2.3E+4,+003)',b'((1,2,3),(4,5,6))',b'IFCREAL((1,2,3))',b'(1,2,3),#1'):
        for i in range(len(row)+1):
            for m in mutations:
                test(row[:i]+m+row[i:]);test(row[:i]+m+row[i+1:])
    groups['mutated compact subtrees']=dict(counts)
    for n in range(247,262):
        for row in (b'(1,2,3)',b'(1,2,3,4)',b'IFCEXAMPLE((1,2,3))',b'((1,2,3),(4,5,6))',b'(1,2,3)junk'):
            test(b'('*n+row+b')'*n)
    # Explicit fast-boundary acceptance plus fallback to arbitrary valid
    # original lexical numeric token lengths. Never truncate a long token.
    for k in (31,32,33,34):
        for v in (b'7'*k,b'1.'+b'0'*k):
            test(b'('+v+b',2,3)')
            test(b'('+v+b'junk,2,3)')
    for k in (3,4,5,6):
        test(b'(1.E-'+b'7'*k+b',2,3)')
    assert check(b'('*254+b'(1,2,3)'+b')'*254)=='ok'
    assert check(b'('*255+b'(1,2,3)'+b')'*255)=='refuse'
    for p in (b'(1,2,3)junk',b'(1,2,3)(4,5,6)',b'(1,2,3',b'((1,2,3),)',b'IFCREAL((1,2,3),4)'):
        assert check(p)=='refuse'
    # ID budget and result shape under triple fast route.
    for n in (0,1,2):
        A._STEP_MAX_LOCAL_IDS=B._STEP_MAX_LOCAL_IDS=n
        for row in (b'(1,2,3),#1',b'(1,2,3),#1,#2',b'(1,2,3)'):
            test(row)
    groups['nesting and ID budget']=dict(counts)
    print(json.dumps({'totals':counts,'cumulative_groups':groups,'all_exact':True},indent=2))
if __name__=='__main__':main()
