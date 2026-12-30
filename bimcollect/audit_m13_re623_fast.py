#!/usr/bin/env python3
"""Independent nearest-distance comparison for same complete sample arrays."""
import pathlib, subprocess, struct, os, numpy as np
import audit_m13_re623_lab as audit
exe=pathlib.Path(os.environ['RVT_M13_DISTANCE_BVH']).resolve()
def bv(points,triangles):
 p=np.asarray(points,dtype='<f8',order='C');t=np.asarray(triangles,dtype='<f8',order='C')
 assert p.ndim==2 and p.shape[1]==3 and t.ndim==3 and t.shape[1:]==(3,3)
 s=subprocess.run([str(exe)],input=struct.pack('<QQ',len(p),len(t))+p.tobytes()+t.tobytes(),capture_output=True,check=True)
 x=float(s.stdout);assert np.isfinite(x)
 return x
if __name__=='__main__':
 audit.surface_distance=bv
 audit.main()
