import math
import unittest
from fractions import Fraction as F
from certificate import certify, Refused, Limits, CHORD_LIMIT_SQ, Budget, positive_bound, product, derivative, split


LINE=dict(pole=(0.,0.,0.),kind='GLine',active=(0.,1.),periodic=False,
          endpoints=((0.,(1.,0.,0.)),(1.,(1.,1.,0.))))
# Exact C(t)=(1,t,t^2), dC/dt=(0,1,2t): all native knots exact binary64.
HERMITE=dict(pole=(0.,0.,0.),kind='GHermiteSpline',active=(0.,1.),periodic=False,
  knots=((0.,(1.,0.,0.),(0.,1.,0.)),(.5,(1.,.5,.25),(0.,1.,1.)),(1.,(1.,1.,1.),(0.,1.,2.))))

class CertificateTests(unittest.TestCase):
    def bad(self,args,**change):
        with self.assertRaises(Refused):certify(**(args|change))

    def test_exact_line_and_radial_stations(self):
        r=certify(**LINE,profile_stations=(.25,.75),radial_start=(.125,.5),radial_end=(.25,.75))
        self.assertEqual(r.profile_stations,(F(0),F(1,4),F(3,4),F(1)))
        self.assertEqual(r.profile_points,tuple((F(1),t,F(0)) for t in r.profile_stations))
        self.assertEqual(r.radial_start_points,tuple((t,F(0),F(0)) for t in r.radial_start_stations))
        self.assertEqual(r.radial_end_points,tuple((t,t,F(0)) for t in r.radial_end_stations))
        self.assertEqual(r.max_chord_bound_sq,0);self.assertTrue(r.review_only);self.assertFalse(r.production_eligible)
        self.assertGreater(r.min_D,0);self.assertGreater(r.min_abs_W,0)

    def test_cubic_exact_bound_and_all_station_retention(self):
        saved=(.125,.25,.5,.875)
        r=certify(**HERMITE,profile_stations=saved)
        self.assertLessEqual(r.max_chord_bound_sq,CHORD_LIMIT_SQ)
        self.assertGreater(r.max_chord_bound_sq,0)
        self.assertTrue(set(map(F,saved))<=set(r.profile_stations))
        self.assertIn(F(1,2),r.profile_stations)
        self.assertEqual(r.profile_points,tuple((F(1),t,t*t) for t in r.profile_stations))
        self.assertEqual(r,certify(**HERMITE,profile_stations=saved))

    def test_active_partial_nonuniform_knots(self):
        r=certify(**(HERMITE|dict(active=(.125,.875))),profile_stations=(.375,.625))
        self.assertEqual((r.profile_stations[0],r.profile_stations[-1]),(F(1,8),F(7,8)))
        self.assertTrue({F(3,8),F(1,2),F(5,8)}<=set(r.profile_stations))
        self.assertEqual(r.profile_points,tuple((F(1),t,t*t) for t in r.profile_stations))

    def test_exact_native_uv_mapping_does_not_round_to_float(self):
        r=certify(**(HERMITE|dict(active=(.1,.9))),profile_u=(.2,),
                   radial_v_start=(.1,.2),radial_v_end=(.25,),point_profile=2)
        t=F(.1)+F(.2)*(F(.9)-F(.1));self.assertIn(t,r.profile_stations)
        self.assertNotEqual(t,F(float(t)))
        self.assertIn(F(1)-F(.1),r.radial_start_stations)
        self.assertEqual(r.profile_points,tuple((F(1),t,t*t) for t in r.profile_stations))
        self.bad(HERMITE,profile_stations=(.25,),profile_u=(.5,))
        self.bad(HERMITE,radial_v_start=(.5,))
        self.bad(HERMITE,radial_v_start=(.5,),point_profile=True)
        self.bad(HERMITE,radial_start=(.25,),radial_v_start=(.5,),point_profile=1)

    def test_normalized_subinterval_exact_profile_only(self):
        args=HERMITE|dict(active=(.1,.9),active_u_interval=(.2,.8),profile_only=True)
        r=certify(**args,profile_u=(.25,.5,.75))
        lo,hi=F(.1),F(.9);dt=hi-lo
        self.assertEqual(r.active,(lo+F(.2)*dt,lo+F(.8)*dt))
        self.assertNotEqual(r.active[0],F(float(r.active[0])))
        self.assertTrue({lo+F(u)*dt for u in (.25,.5,.75)}<=set(r.profile_stations))
        self.assertIn(F(1,2),r.profile_stations)
        self.assertEqual(r.profile_points,tuple((F(1),t,t*t) for t in r.profile_stations))
        self.assertTrue(r.profile_only);self.assertFalse(r.radial_start_points);self.assertFalse(r.radial_end_points)
        self.bad(args,profile_u=(.1,));self.bad(args,profile_stations=(.1,))
        self.bad(args,active_u_interval=(-.1,.8));self.bad(args,active_u_interval=(.1,1.1))
        self.bad(args,active_u_interval=(.8,.2));self.bad(args,profile_only=False)
        self.bad(args,radial_start=(.5,));self.bad(args,profile_only=1)
        self.bad(HERMITE,profile_only=True,radial_v_start=(.5,),point_profile=2)

    def test_reverse_direction_admitted_not_same_direction(self):
        r=certify(**(LINE|dict(endpoints=((0.,(1.,1.,0.)),(1.,(1.,0.,0.))))))
        self.assertEqual(r.monotone_sign,-1)
        self.assertEqual(r.profile_points,((F(1),F(1),F(0)),(F(1),F(0),F(0))))

    def test_both_input_streams_merge_no_silent_saved_duplicate(self):
        r=certify(**HERMITE,profile_stations=(0.,.5,1.))
        self.assertEqual(sum(t==F(1,2) for t in r.profile_stations),1)
        self.bad(HERMITE,profile_stations=(.5,.5))
        self.bad(HERMITE,profile_stations=(.75,.25))
        self.bad(HERMITE,radial_start=(.1,.1))
        self.bad(HERMITE,radial_end=(1.1,))

    def test_reversal_and_direction_duplicate_refuse(self):
        # C(t)=(1,(t-1/2)^2,0) has duplicate directions and a turning point.
        self.bad(HERMITE,knots=((0.,(1.,.25,0.),(0.,-1.,0.)),(1.,(1.,.25,0.),(0.,1.,0.))))
        self.bad(LINE,endpoints=((0.,(1.,0.,0.)),(1.,(2.,0.,0.))))
        # A nonconstant speed profile with zero derivative at interior knot.
        self.bad(HERMITE,knots=((0.,(1.,0.,0.),(0.,1.,0.)),(.5,(1.,.5,0.),(0.,0.,0.)),(1.,(1.,1.,0.),(0.,1.,0.))))

    def test_pole_intersection_antipodal_and_degenerate_refuse(self):
        self.bad(LINE,endpoints=((0.,(-1.,0.,0.)),(1.,(1.,0.,0.))))
        self.bad(LINE,endpoints=((0.,(0.,0.,0.)),(1.,(1.,1.,0.))))
        self.bad(LINE,endpoints=((0.,(1.,1.,0.)),(1.,(1.,1.,0.))))

    def test_periodic_invalid_types_and_bounds(self):
        self.bad(HERMITE,periodic=True);self.bad(HERMITE,periodic=None)
        self.bad(HERMITE,knots=HERMITE['knots'][:1]);self.bad(HERMITE,knots=[HERMITE['knots'][0]]*2)
        self.bad(HERMITE,knots=((0.,(1.,0.,0.),(0.,math.nan,0.)),HERMITE['knots'][-1]))
        self.bad(HERMITE,pole=(math.inf,0.,0.));self.bad(HERMITE,pole=(True,0.,0.))
        self.bad(HERMITE,pole=(2**54,0.,0.));self.bad(HERMITE,pole=('0',0.,0.))
        self.bad(HERMITE,active=(-.1,.8));self.bad(HERMITE,active=(.8,.8));self.bad(HERMITE,active=(.8,.5))
        self.bad(HERMITE,active=(0.,1.1));self.bad(HERMITE,profile_stations=(1.5,))
        self.bad(HERMITE,kind='SurfRev');self.bad(HERMITE,endpoints=LINE['endpoints'])
        self.bad(HERMITE,profile_u=None);self.bad(HERMITE,radial_v_start=0);self.bad(HERMITE,radial_v_end='')

    def test_caps_refuse(self):
        self.bad(HERMITE,limits=Limits(max_depth=1))
        self.bad(HERMITE,limits=Limits(max_knots=2))
        self.bad(HERMITE,limits=Limits(max_stations=3))
        self.bad(HERMITE,limits=Limits(max_work=10))
        self.bad(HERMITE,limits=Limits(max_bits=2))
        self.bad(HERMITE,limits=Limits(max_candidates=1))
        self.bad(HERMITE,limits=Limits(max_depth=17))  # no cap relaxation

    def test_bernstein_subdivision_and_product_exact(self):
        b=Budget(Limits())
        # (t-1/2)^2+1/16 >0, some negative Bernstein coeffs; subdivision is required.
        c=(F(5,16),F(-3,16),F(5,16))
        self.assertEqual(positive_bound(b,c),F(1,16))
        self.assertIsNone(positive_bound(b,(F(1,4),F(-1,4),F(1,4))))
        self.assertEqual(product(b,(F(0),F(1)),(F(0),F(1))),(F(0),F(0),F(1)))
        l,r=split(b,c,F(1,2));self.assertEqual(l[-1],r[0]);self.assertEqual(l[-1],F(1,16))
        self.assertEqual(derivative(b,(F(0),F(0),F(1))),(F(0),F(2)))

if __name__=='__main__':unittest.main()
