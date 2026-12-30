import unittest,struct
import numpy as np
from audit_m19_nurbs_raw import scalar,doubles,controls,Curve

def raw(b,base,mod,count=None,classes=None):
    return {"hex":b.hex(),"base":base,"modifier":mod,"count":count,"span":[12,12+len(b)],"inline_classes":classes or []}

def profile():
    p=np.array([[0.,0.,0.],[1.,2.,0.],[2.,2.,0.]])
    w=np.array([1.,2.,1.]);d=2;k=[0.,0.,0.,1.,1.,1.]
    h=np.column_stack((p*w[:,None],w))
    fields={"m_Degree":2,"m_Closed":False,"m_Knots":k,"m_ctrlPoints":[{"m_Point":q.tolist(),"m_w":z} for q,z in zip(p,w)],"m_endParams":[0.,1.]}
    c={"name":"WPoint","tag":2133,"parent_reference":{"tag":0},"fields":[{"name":"m_Point","base":7,"modifier":16,"array_count":3,"uninterpreted_flags":0},{"name":"m_w","base":7,"modifier":0,"uninterpreted_flags":0}]}
    from scipy.interpolate import BSpline
    spl=BSpline(k,h,d);t=np.array([0.,0.1,0.5,0.9,1.]);q=spl(t);dq=spl(t,nu=1);v=q[:,:3]/q[:,3,None];dv=(dq[:,:3]-v*dq[:,3,None])/q[:,3,None]
    return {"class":"GNurbSpline","fields":fields,"raw":{"m_Degree":raw(struct.pack("<I",d),5,0),"m_Closed":raw(b"\0",1,0),"m_Knots":raw(struct.pack("<I6d",6,*k),7,80),"m_ctrlPoints":raw(struct.pack("<I",3)+np.column_stack((p,w)).astype("<f8").tobytes(),14,80,classes=[c]),"m_endParams":raw(struct.pack("<2d",0.,1.),7,16,2)},"rust_witness":{"degree":d,"knots":k,"range":[0.,1.],"homogeneous_control":h.tolist(),"samples":[{"t":x,"point":a.tolist(),"derivative":b.tolist()} for x,a,b in zip(t,v,dv)]}}
class TestRaw(unittest.TestCase):
    def test_valid_rational(self):
        c=Curve(profile());self.assertTrue(c.raw_verified);self.assertEqual(c.eval_errors[0],5)
    def test_wrong_weight(self):
        p=profile();p["fields"]["m_ctrlPoints"][1]["m_w"]=3
        with self.assertRaisesRegex(ValueError,"Cartesian/weight"):Curve(p)
    def test_wrong_order(self):
        p=profile();p["raw"]["m_ctrlPoints"]["inline_classes"][0]["fields"].reverse()
        with self.assertRaisesRegex(ValueError,"Cartesian/weight|invalid raw control"):Curve(p)
    def test_wrong_count(self):
        p=profile();p["raw"]["m_ctrlPoints"]["hex"]="04000000"+p["raw"]["m_ctrlPoints"]["hex"][8:]
        with self.assertRaisesRegex(ValueError,"vector size"):Curve(p)
    def test_homogeneous_drift(self):
        p=profile();p["rust_witness"]["homogeneous_control"][1][0]+=1
        with self.assertRaisesRegex(ValueError,"homogeneous conversion"):Curve(p)
    def test_wrong_derivative(self):
        p=profile();p["rust_witness"]["samples"][0]["derivative"][0]+=1
        with self.assertRaisesRegex(ValueError,"raw evaluation mismatch"):Curve(p)
    def test_raw_hermite_continuation(self):
        # Distinct exact source endpoint tangents: extension is cubic, not clamped.
        values=np.asarray([[0.,0.,0.,0.,1.,0.,0.],[1.,1.,1.,0.,1.,2.,0.]])
        fs=[{"name":"m_iParametr","base":7,"modifier":0,"uninterpreted_flags":0}]
        fs += [{"name":n,"base":7,"modifier":16,"array_count":3,"uninterpreted_flags":0} for n in ("m_iPoint","m_iTangent")]
        schema={"name":"SplineNode","tag":2125,"parent_reference":{"tag":0},"fields":fs}
        r={"class":"GHermiteSpline","fields":{"m_Periodic":False,"m_endParams":[0.,1.],"m_NodeArray":[{"m_iParametr":x[0],"m_iPoint":x[1:4].tolist(),"m_iTangent":x[4:].tolist()} for x in values]},"raw":{"m_Periodic":raw(b"\0",1,0),"m_endParams":raw(struct.pack("<2d",0.,1.),7,16,2),"m_NodeArray":raw(struct.pack("<I",2)+values.astype("<f8").tobytes(),14,80,classes=[schema])}}
        c=Curve(r);np.testing.assert_allclose(c.spline(1.1),[1.1,1.21,0]);np.testing.assert_allclose(c.point(1.1),[1.,1.,0])
        r["fields"]["m_NodeArray"][0]["m_iTangent"][0]=2
        with self.assertRaisesRegex(ValueError,"raw Hermite node/range mismatch"):Curve(r)
if __name__=="__main__":unittest.main()
