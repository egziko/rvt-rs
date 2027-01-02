if not __debug__:raise SystemExit("Do not run verification with Python optimization")
from pathlib import Path
import json, importlib.util, sys, itertools, math, hashlib
import ifcopenshell
import ifcopenshell.validate as upstream
p=Path(__file__).with_name('validate_candidate.py')
spec=importlib.util.spec_from_file_location('research_ifc_validate',p)
candidate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=candidate;spec.loader.exec_module(candidate)
schemas=['IFC4','IFC4X3_ADD2','IFC2X3']
def result(fn,*args,**kwargs):
    try: return ('value',fn(*args,**kwargs))
    except Exception as e:return ('error',type(e).__name__,str(e),getattr(e,'attribute',None))
def normalize(statements):
    return [{k:str(v) if isinstance(v,ifcopenshell.entity_instance) else v for k,v in x.items()} for x in statements]
def run(v,content):
    f=ifcopenshell.file.from_string(content)
    l=v.json_logger()
    # Baseline restores global derived feature only on successful validation.
    before=ifcopenshell.ifcopenshell_wrapper.get_feature('use_attribute_value_derived')
    try:
        r=result(v.validate,f,l,False)
        return (r,normalize(l.statements),ifcopenshell.ifcopenshell_wrapper.get_feature('use_attribute_value_derived'))
    finally:ifcopenshell.ifcopenshell_wrapper.set_feature('use_attribute_value_derived',before)
def step(schema,body):
    return "ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('test'),'2;1');\nFILE_NAME('test.ifc','2024-01-01T00:00:00',('author'),('org'),'app','system','');\nFILE_SCHEMA(('"+schema+"'));\nENDSEC;\nDATA;\n"+body+"\nENDSEC;\nEND-ISO-10303-21;\n"
counts={}
for schema_name in schemas:
    s=ifcopenshell.ifcopenshell_wrapper.schema_by_name(schema_name)
    f=ifcopenshell.file(schema=schema_name)
    vals=[None, True, False, -1,0,1,2,3.0,0.0,-0.9, float('inf'),float('nan'),'','a','1','UNKNOWN','NOTDEFINED','WALL','MODEL','T','F',(),(1,),(1,2,3),(1.0,),(1.0,2.0),(1.0,2.0,3.0),(1.0,2.0,3.0,4.0),(1.0,'x'),((1.0,2.0),(3.0,4.0)),(True,False),[1.0],{'x':1}]
    for name in ['IfcWall','IfcCartesianPoint','IfcDirection','IfcPropertySingleValue','IfcLocalPlacement','IfcLengthMeasure','IfcLabel','IfcBoolean','IfcLogical','IfcInteger','IfcReal']:
        try:
            val=f.create_entity(name)
            vals+=[val,(val,), (val,val)]
        except Exception:pass
    stats={'attributes':0,'positive_compiled':0,'candidate_predicate_calls':0,'candidate_accepts_checked':0,'fallback_cases':0,'full_model_cases':0,'diagnostics':0,'errors':0}
    seen=set()
    for decl in s.declarations():
        if not isinstance(decl,upstream.entity_type):continue
        for attr in decl.all_attributes():
            ty=attr.type_of_attribute()
            # identical declarations repeated in inherited attributes
            key=str(ty)
            if key in seen: continue
            seen.add(key); stats['attributes']+=1
            check=candidate._compile_positive_check(ty)
            if check is None:continue
            stats['positive_compiled']+=1
            # Add all enumeration literals, recursively up to aggregate element.
            more=[]
            u=ty
            while isinstance(u,(upstream.named_type,upstream.type_declaration,upstream.aggregation_type)):
                u=u.type_of_element() if isinstance(u,upstream.aggregation_type) else u.declared_type()
            if isinstance(u,upstream.enumeration_type):
                for v in u.enumeration_items():more.extend([v,(v,)])
            for val in vals+more:
                stats['candidate_predicate_calls']+=1
                p=result(check,val)
                if p==('value',True):
                    assert result(upstream.assert_valid,ty,val,s,attr=attr)==('value',True),(schema_name,key,type(val).__name__,p)
                    stats['candidate_accepts_checked']+=1
                else:stats['fallback_cases']+=1
    # Inverse lower/upper, optional/derived, wrong type, select, enum,
    # bad GUID, duplicate GUID, invalid aggregate and abstract entity.
    bodies=[
      "#1=IFCCARTESIANPOINT((1.,2.,3.));",
      "#1=IFCCARTESIANPOINT(());", "#1=IFCCARTESIANPOINT((1.,2.,3.,4.));",
      "#1=IFCCARTESIANPOINT((1.,'x'));", "#1=IFCCARTESIANPOINT($);",
      "#1=IFCCARTESIANPOINT(*);", "#1=IFCDIRECTION((1.,2.,3.));",
      "#1=IFCDIRECTION((1.,2.,3.,4.));", "#1=IFCDIRECTION((1.));",
      "#1=IFCPROPERTYSINGLEVALUE('a',$,IFCLABEL('x'),$);",
      "#1=IFCPROPERTYSINGLEVALUE('a',$,IFCLENGTHMEASURE(3.),$);",
      "#1=IFCPROPERTYSINGLEVALUE('a',$,IFCINTEGER(2),$);",
      "#1=IFCPROPERTYSINGLEVALUE('a',$,IFCBOOLEAN(.T.),$);",
      "#1=IFCPROPERTYSINGLEVALUE('a',$,IFCLOGICAL(.U.),$);",
      "#1=IFCPROPERTYSINGLEVALUE($,$,IFCLABEL('x'),$);",
      "#1=IFCPROPERTYSINGLEVALUE('a',$,'x',$);",
      "#1=IFCCARTESIANPOINT((1.,2.,3.));#2=IFCPROPERTYSINGLEVALUE('a',$,#1,$);",
      "#1=IFCAXIS2PLACEMENT3D($,$,$);",
      "#1=IFCCARTESIANPOINT((1.,2.,3.));#2=IFCAXIS2PLACEMENT3D(#1,$,$);#3=IFCLOCALPLACEMENT($,#2);",
      "#1=IFCDIRECTION((1.,2.,3.));#2=IFCAXIS2PLACEMENT3D(#1,$,$);",
      "#1=IFCROOT('bad',$,$,$);",
      "#1=IFCROOT('0000000000000000000000',$,$,$);#2=IFCROOT('0000000000000000000000',$,$,$);",
      "#1=IFCCARTESIANPOINT((1.,2.,3.));#2=IFCSTYLEDITEM(#1,(),'x');#3=IFCSTYLEDITEM(#1,(),'y');",
      "#1=IFCUNITASSIGNMENT(());",
      "#1=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);",
      "#1=IFCSIUNIT($,.LENGTHUNIT.,$,.METRE.);",
      "#1=IFCSIUNIT(*,.INVALID.,$,.METRE.);",
      "#1=IFCAPPLICATION($,'1','A','ID');#2=IFCAPPLICATION($,'2','B','ID');",
      "#1=IFCREPRESENTATIONITEM();",
      "#1=IFCPROPERTYSINGLEVALUE('a',$,IFCLABEL('x'),$);#2=IFCPROPERTYSET('0000000000000000000000',$,'P',$,(#1));",
    ]
    for body in bodies:
        content=step(schema_name,body)
        a=run(upstream,content);b=run(candidate,content)
        assert a==b,(schema_name,body,a,b)
        stats['full_model_cases']+=1;stats['diagnostics']+=len(a[1]);stats['errors']+=sum(x['level']=='error' for x in a[1])
    counts[schema_name]=stats
print(json.dumps(counts,indent=2))
