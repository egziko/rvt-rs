import copy,math,unittest
from arc_certificate import certify,Refusal

def synthetic():
    def obj(cls,tag,token,fields):return {'class':cls,'class_tag':tag,'token':token,'fields':fields}
    def ptr(tag,off,token):return {'class_tag':tag,'offset':off,'pointer_token':token}
    def edge(src,off,token,dst,tag):return {'source_object_index':src,'pointer_offset':off,'pointer_token':token,'target_object_index':dst,'target_class_tag':tag}
    anonymous=2**32-1
    root=obj('ArcWall',1,0,{'m_id':{'m_id':{'m_id64':101}},'m_moribund':False,'m_locLineOffset':0.,'m_wallKeyRef':0,'m_WallAttributesId':{'m_id':{'m_id64':102}},'m_pCurveDriver':ptr(2,1,anonymous)})
    driver=obj('VWallDriver',2,anonymous,{'m_pCrv':ptr(3,2,10)})
    arc=obj('GArc',3,10,{'m_bFilled':False,'m_center':[0.,0.,0.],'m_xVec':[1.,0.,0.],'m_yVec':[0.,1.,0.],'m_radius':2.,'m_endParams':[-1.,1.]})
    grid_driver=obj('ArcWallCGDriver',4,anonymous,{'m_pCurtainGrid':ptr(5,3,anonymous)})
    grid=obj('CurtainGrid',5,anonymous,{});axis_step=obj('ArcWallAxisGStep',6,anonymous,{})
    return {'class':'ArcWall','id':101,'channel':102,'status':'complete_bounded_graph','objects':[root,driver,arc,grid_driver,grid,axis_step],'edges':[edge(0,1,anonymous,1,2),edge(1,2,10,2,3),edge(3,3,anonymous,4,5)]}

class ArcCertificate(unittest.TestCase):
    def test_analytic_arc(self):
        self.assertEqual(certify(synthetic()),4*.3048)
    def test_declined_domains_and_frames(self):
        variants=[{'m_radius':0.},{'m_radius':-1.},{'m_radius':math.nan},{'m_endParams':[0.,0.]},{'m_endParams':[1.,0.]},{'m_endParams':[0.,math.tau]},{'m_endParams':[0.,8.]},{'m_xVec':[2.,0.,0.]},{'m_yVec':[1.,0.,0.]},{'m_yVec':[0.,0.,1.]},{'m_bFilled':True}]
        for change in variants:
            with self.subTest(change=change):
                r=synthetic();r['objects'][2]['fields'].update(change)
                with self.assertRaises(Refusal):certify(r)
    def test_declined_owners(self):
        for change in [{'class':'SWall'},{'id':102},{'channel':103},{'status':'unsupported_graph'}]:
            with self.subTest(change=change):
                r=synthetic();r.update(change)
                with self.assertRaises(Refusal):certify(r)
        for change in [{'m_locLineOffset':.1},{'m_wallKeyRef':1},{'m_moribund':True}]:
            with self.subTest(change=change):
                r=synthetic();r['objects'][0]['fields'].update(change)
                with self.assertRaises(Refusal):certify(r)
    def test_declined_pointer_or_class(self):
        r=synthetic();r['edges'].pop(1)
        with self.assertRaises(Refusal):certify(r)
        r=synthetic();r['edges'].append(copy.deepcopy(r['edges'][1]))
        with self.assertRaises(Refusal):certify(r)
        r=synthetic();r['edges'][1]['target_class_tag']=4
        with self.assertRaises(Refusal):certify(r)
        r=synthetic();r['objects'].append(copy.deepcopy(r['objects'][2]))
        with self.assertRaises(Refusal):certify(r)
        r=synthetic();r['objects'][3]['class']='OtherDriver'
        with self.assertRaises(Refusal):certify(r)
        r=synthetic();r['objects'].append({'class':'HostPanelInfo'})
        with self.assertRaises(Refusal):certify(r)

if __name__=='__main__':unittest.main()
