"""Focused controls for full-graph comparison which strips only admitted leaves."""
import unittest
import ifcopenshell
from audit_m21_default_regression import canonical_graph

def model():
    m=ifcopenshell.file(schema='IFC4')
    wall=m.create_entity('IfcWall',GlobalId='1pZJ9_TkXDgfhkWkz99Q$a',Name='wall')
    door=m.create_entity('IfcDoor',GlobalId='3abL$V0BX7v9QwZ6c4M0Us',Name='door')
    width=m.create_entity('IfcQuantityLength',Name='Width',LengthValue=1.0)
    q=m.create_entity('IfcElementQuantity',GlobalId='2dHqaYpGz2UfiVNkBDdrIf',Name='Qto_DoorBaseQuantities',Quantities=(width,))
    m.create_entity('IfcRelDefinesByProperties',GlobalId='1kTkXp2WD5B9fQp10AKOWy',RelatedObjects=(door,),RelatingPropertyDefinition=q)
    return m,wall,door,q

def append(m,q):
    x=m.create_entity('IfcQuantityLength',Name='Perimeter',LengthValue=6.)
    q.Quantities=tuple(q.Quantities)+(x,)
    return x

class Graph(unittest.TestCase):
    def test_exact_only_named_leaf(self):
        m,w,d,q=model();a,n=canonical_graph(m);self.assertEqual(n,0)
        append(m,q);b,n=canonical_graph(m,{q.GlobalId});self.assertEqual(n,1);self.assertEqual(a,b)
    def test_unrelated_edit_detected(self):
        m,w,d,q=model();a,n=canonical_graph(m);append(m,q);w.Name='unrelated edit'
        b,n=canonical_graph(m,{q.GlobalId});self.assertNotEqual(a,b)
    def test_prior_quantity_change_detected(self):
        m,w,d,q=model();a,n=canonical_graph(m);append(m,q);q.Quantities[0].LengthValue=2.0
        b,n=canonical_graph(m,{q.GlobalId});self.assertNotEqual(a,b)
    def test_duplicate_refused(self):
        m,w,d,q=model();append(m,q);append(m,q)
        with self.assertRaises(ValueError):canonical_graph(m,{q.GlobalId})
    def test_shared_refused(self):
        m,w,d,q=model();x=append(m,q)
        m.create_entity('IfcElementQuantity',GlobalId='0s5QJ7zcr8fPI8hBnCVDpA',Name='Qto_WallBaseQuantities',Quantities=(x,))
        with self.assertRaises(ValueError):canonical_graph(m,{q.GlobalId})
    def test_missing_refused(self):
        m,w,d,q=model()
        with self.assertRaises(ValueError):canonical_graph(m,{q.GlobalId})
    def test_unknown_owner_refused(self):
        m,w,d,q=model();append(m,q)
        with self.assertRaises(ValueError):canonical_graph(m,{'wrong'})
if __name__=='__main__':unittest.main()
