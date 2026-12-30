// Independent diagnostic exact nearest-point-to-triangle BVH. No CAD or export behavior.
// stdin: uint64 point count, uint64 triangle count, point xyz and triangle xyz doubles, little endian
// stdout: max distance in input units. Prune only using conservative AABB lower bounds.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <iomanip>
#include <limits>
#include <numeric>
#include <vector>
#include <stdexcept>
using V=std::array<double,3>;
static_assert(sizeof(V)==3*sizeof(double), "unexpected point storage");
V sub(V a,V b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
V add(V a,V b){return {a[0]+b[0],a[1]+b[1],a[2]+b[2]};}
V scale(V a,double s){return {a[0]*s,a[1]*s,a[2]*s};}
V cross(V a,V b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
double dot(V a,V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
double sq(V x){return dot(x,x);}
double seg(V p,V a,V b){V e=sub(b,a),v=sub(p,a);double dd=sq(e);
 return dd>0?sq(sub(v,scale(e,std::clamp(dot(v,e)/dd,0.0,1.0)))):sq(v);}
struct Tri{
 std::array<V,3> v;V lo,hi,mid,n;double ns;
 void setup(){
  for(int k=0;k<3;k++){lo[k]=std::min({v[0][k],v[1][k],v[2][k]});hi[k]=std::max({v[0][k],v[1][k],v[2][k]});mid[k]=(lo[k]+hi[k])/2;}
  n=cross(sub(v[1],v[0]),sub(v[2],v[0]));ns=sq(n);
 }
 double dist(V p)const{
  // Distance to the filled triangle equals its orthogonal plane distance if
  // the projection lies within all three oriented half-spaces, else the
  // minimum distance to its three finite edges. Degeneracies use edges.
  double best=std::min({seg(p,v[0],v[1]),seg(p,v[1],v[2]),seg(p,v[2],v[0])});
  if(ns>0 && std::isfinite(ns)){
   double h=dot(sub(p,v[0]),n);
   V q=sub(p,scale(n,h/ns));
   double a=dot(cross(sub(v[1],v[0]),sub(q,v[0])),n);
   double b=dot(cross(sub(v[2],v[1]),sub(q,v[1])),n);
   double c=dot(cross(sub(v[0],v[2]),sub(q,v[2])),n);
   if(a>=0 && b>=0 && c>=0) best=std::min(best,h*h/ns);
  }
  return best;
 }
};
struct Node{V lo,hi;std::size_t start,end,left=0,right=0;bool leaf=true;};
struct Tree {
 std::vector<Tri> ts;std::vector<std::size_t> ids;std::vector<Node> nodes;
 std::size_t build(std::size_t start,std::size_t end){
  Node x; x.start=start;x.end=end;
  x.lo={INFINITY,INFINITY,INFINITY};x.hi={-INFINITY,-INFINITY,-INFINITY};
  V ml=x.lo,mh=x.hi;
  for(std::size_t i=start;i<end;i++){auto&t=ts[ids[i]];
   for(int k=0;k<3;k++){x.lo[k]=std::min(x.lo[k],t.lo[k]);x.hi[k]=std::max(x.hi[k],t.hi[k]);ml[k]=std::min(ml[k],t.mid[k]);mh[k]=std::max(mh[k],t.mid[k]);}
  }
  auto index=nodes.size();nodes.push_back(x);
  if(end-start>8){
   int axis=0;for(int k=1;k<3;k++)if(mh[k]-ml[k]>mh[axis]-ml[axis])axis=k;
   auto mid=start+(end-start)/2;
   std::nth_element(ids.begin()+start,ids.begin()+mid,ids.begin()+end,[&](auto a,auto b){return ts[a].mid[axis]<ts[b].mid[axis];});
   auto l=build(start,mid),r=build(mid,end);
   nodes[index].leaf=false;nodes[index].left=l;nodes[index].right=r;
  }
  return index;
 }
 double bound(V p,std::size_t i)const{
  const auto&n=nodes[i];double d=0;
  for(int k=0;k<3;k++){double t=std::max({0.0,n.lo[k]-p[k],p[k]-n.hi[k]});d+=t*t;}
  return d;
 }
 void near(V p,std::size_t i,double&best)const{
  if(bound(p,i)>best+1e-12*(1+best))return;
  const auto&n=nodes[i];
  if(n.leaf){for(auto j=n.start;j<n.end;j++)best=std::min(best,ts[ids[j]].dist(p));return;}
  auto l=n.left,r=n.right;if(bound(p,l)>bound(p,r))std::swap(l,r);
  near(p,l,best);near(p,r,best);
 }
};
int main(){
 try{
  std::uint64_t n,m;std::cin.read(reinterpret_cast<char*>(&n),8);std::cin.read(reinterpret_cast<char*>(&m),8);
  if(!std::cin||n==0||m==0||n>2000000||m>2000000)throw std::runtime_error("invalid counts");
  std::vector<V> points(n);std::cin.read(reinterpret_cast<char*>(points.data()),n*3*sizeof(double));Tree t;t.ts.resize(m);
  for(auto &q:t.ts){std::cin.read(reinterpret_cast<char*>(q.v.data()),9*sizeof(double));for(auto v:q.v)for(double z:v)if(!std::isfinite(z))throw std::runtime_error("nonfinite triangle");q.setup();}
  if(!std::cin)throw std::runtime_error("truncated input");
  t.ids.resize(m);std::iota(t.ids.begin(),t.ids.end(),0);t.nodes.reserve(m*2);t.build(0,m);
  double worst=0;for(auto p:points){for(double z:p)if(!std::isfinite(z))throw std::runtime_error("nonfinite point");double best=INFINITY;t.near(p,0,best);if(!std::isfinite(best))throw std::runtime_error("nonfinite result");worst=std::max(worst,best);}
  std::cout<<std::setprecision(17)<<std::sqrt(worst)<<"\n";return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}
}
