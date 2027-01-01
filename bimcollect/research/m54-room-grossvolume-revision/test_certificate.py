import copy
import unittest
from collections import defaultdict
from certificate import FT,cert,xyz,corners

def cuboid():
    # Generic synthetic 3x4x5 foot box, not any fixture owner or geometry.
    fs=[]
    for axis,extent in enumerate((3,4,5)):
        i,j=[k for k in range(3) if k!=axis]
        for z in (0,extent):
            origin=[0,0,0];origin[axis]=z
            u=[0,0,0];u[i]=1
            v=[0,0,0];v[j]=1
            fs.append({"origin":origin,"u":u,"v":v,
                       "uv_box":[0,0,(3,4,5)[i],(3,4,5)[j]],"cylinder":False})
    sides=defaultdict(list)
    for k,f in enumerate(fs):
        c=corners(f)
        for uv,vu in zip(c,c[1:]+c[:1]):
            p,q=xyz(f,uv),xyz(f,vu)
            if q<p:p,q,uv,vu=q,p,vu,uv
            sides[(p,q)].append((k,uv,vu))
    edges=[]
    for a,b in sides.values():
        edges.append(dict(faces=[a[0],b[0]],uv=[list(a[1]),list(b[1]),list(a[2]),list(b[2])]))
    return {"owner_count":1,"channel":102,"status":"complete_bounded_graph",
            "class":"RoomElem","diagnostic":None,"source_graph_faces":2,
            "guid":"0"*22,"height":5,"solids":[{"direct_tag":True,"faces":copy.deepcopy(fs),
                     "topology":{"faces":[{"index":i,"face":f} for i,f in enumerate(fs)],"edges":edges}}]}

class Certificate(unittest.TestCase):
    def test_positive(self):
        result=cert(cuboid())
        self.assertAlmostEqual(result["volume_m3"],60*FT**3)
        self.assertEqual(result["reciprocal_endpoint_pairs"],24)
    def test_mutation_refusals(self):
        def setpath(row, path, value):
            node=row
            for key in path[:-1]:node=node[key]
            node[path[-1]]=value
        cases=[
            (["channel"],103),(["owner_count"],2),(["class"],"Wall"),
            (["status"],"partial"),(["diagnostic"],"alternate route"),
            (["source_graph_faces"],1),(["guid"],"bad"),(["height"],4.99),
            (["solids",0,"direct_tag"],False),
            (["solids",0,"faces",0,"origin"],[.5,0,0]),
            (["solids",0,"topology","faces",0,"face","cylinder"],True),
            (["solids",0,"topology","faces",0,"face","u"],[0,2,0]),
            (["solids",0,"topology","faces",0,"index"],1),
            (["solids",0,"topology","edges",0,"faces"],[1,1]),
            (["solids",0,"topology","edges",0,"uv",0],[.5,0]),
            (["solids",0,"topology","edges",0,"uv",1],[.5,.5]),
        ]
        for path,value in cases:
            with self.subTest(path=path):
                row=cuboid();setpath(row,path,value)
                with self.assertRaises(ValueError):cert(row)
        for mutation in ("drop-cap","drop-edge","duplicate-edge","duplicate-solid"):
            with self.subTest(mutation=mutation):
                row=cuboid()
                if mutation=="drop-cap":row["solids"][0]["topology"]["faces"].pop()
                if mutation=="drop-edge":row["solids"][0]["topology"]["edges"].pop()
                if mutation=="duplicate-edge":
                    row["solids"][0]["topology"]["edges"][1]=copy.deepcopy(row["solids"][0]["topology"]["edges"][0])
                if mutation=="duplicate-solid":row["solids"].append(copy.deepcopy(row["solids"][0]))
                with self.assertRaises(ValueError):cert(row)

if __name__=="__main__":
    unittest.main()
