// Independent validation query over M13 BVH, unchanged distance primitive.
// stdin: uint64 point and triangle counts then binary64 points/triangles.
// stdout: (point index, closest triangle index, distance) per point whose
// distance exceeds threshold (feet); header count + max distance and index.
// No source generation or reference-fitted transforms.
#define main m13_distance_bvh_main
#if __has_include("m13_surface_distance_bvh.cpp")
#include "m13_surface_distance_bvh.cpp"
#else
#include "../m20-base/bimcollect/research/m13_surface_distance_bvh.cpp"
#endif
#undef main
#include <cstdlib>
struct Hit{uint64_t point,triangle; double distance;};
static_assert(sizeof(Hit)==24);
void near_index(const Tree& tree,V p,std::size_t i,double&best,std::size_t& idx){
 if(tree.bound(p,i)>best+1e-12*(1+best))return;
 const auto& n=tree.nodes[i];
 if(n.leaf){for(auto j=n.start;j<n.end;j++){
  auto k=tree.ids[j];double d=tree.ts[k].dist(p);
  if(d<best || (d==best && k<idx)){best=d;idx=k;}
 }return;}
 auto l=n.left,r=n.right;if(tree.bound(p,l)>tree.bound(p,r))std::swap(l,r);
 near_index(tree,p,l,best,idx);near_index(tree,p,r,best,idx);
}
int main(int argc,char**argv){
 try{
  if(argc!=2)throw std::runtime_error("threshold (feet) required");
  char* end=nullptr; double threshold=strtod(argv[1],&end);
  if(*end||!std::isfinite(threshold)||threshold<0)throw std::runtime_error("invalid threshold");
  uint64_t n,m;std::cin.read(reinterpret_cast<char*>(&n),8);std::cin.read(reinterpret_cast<char*>(&m),8);
  if(!std::cin||n==0||m==0||n>2000000||m>2000000)throw std::runtime_error("invalid counts");
  std::vector<V>points(n);std::cin.read(reinterpret_cast<char*>(points.data()),n*3*sizeof(double));
  Tree t;t.ts.resize(m);for(auto&q:t.ts){
    std::cin.read(reinterpret_cast<char*>(q.v.data()),9*sizeof(double));
    for(auto v:q.v)for(double z:v)if(!std::isfinite(z))throw std::runtime_error("nonfinite triangle");
    q.setup();
  }
  if(!std::cin||std::cin.peek()!=EOF)throw std::runtime_error("truncated or trailing input");
  t.ids.resize(m);std::iota(t.ids.begin(),t.ids.end(),0);t.nodes.reserve(m*2);t.build(0,m);
  std::vector<Hit>hits;Hit worst{0,0,-1};
  for(uint64_t i=0;i<n;i++){
    for(auto z:points[i])if(!std::isfinite(z))throw std::runtime_error("nonfinite point");
    double d=INFINITY;std::size_t k=m;near_index(t,points[i],0,d,k);
    if(!std::isfinite(d)||d<0||k>=m)throw std::runtime_error("invalid nearest result");
    Hit h{i,k,std::sqrt(d)};
    if(h.distance>worst.distance)worst=h;
    if(h.distance>threshold)hits.push_back(h);
  }
  uint64_t count=hits.size();std::cout.write(reinterpret_cast<const char*>(&count),8);
  std::cout.write(reinterpret_cast<const char*>(&worst),sizeof(Hit));
  std::cout.write(reinterpret_cast<const char*>(hits.data()),hits.size()*sizeof(Hit));
  if(!std::cout)throw std::runtime_error("write failure");
  return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}
}
