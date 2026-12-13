#pragma once
#include "adjacent.hh"

namespace odd {
// Only the 36 and 48 daughter fans are uniform stacks. Verify every
// slab against the exported G4 transform and both bounding planes.
inline void verifyStacks(const std::vector<Node>& nodes,const std::vector<Face>& faces) {
  int stacks=0;
  for (const auto& n:nodes) {
    if (n.children<36) continue;
    ++stacks;
    int axis=n.region%2 ? 1 : 2;
    double half=faces.at(n.solid.first+axis).bound;
    double pitch=2*half/n.children;
    for (int j=0;j<n.children;++j) {
      auto& child=nodes.at(n.firstChild+j);
      Vec axisVector=axis==2 ? Vec{0,0,1} : Vec{0,1,0};
      auto a=faces.at(child.solid.first+axis);
      auto b=faces.at(child.solid.first+axis+3);
      auto da=translate(a.normal,axisVector,1.);
      auto db=translate(b.normal,axisVector,-1.);
      double center=component(n.local.offset,axis)-component(child.local.offset,axis);
      if (child.solid.outer!=6 || child.solid.inner || dot(da,da)!=0 || dot(db,db)!=0 ||
          fabs(center-a.bound+half-j*pitch)>1.e-8 || fabs(center+b.bound+half-(j+1)*pitch)>1.e-8)
        throw std::runtime_error("layer extent");
      for (int k=0;k<3;++k)
        if (component(n.local.basis[k],axis)!=component(child.local.basis[k],axis))
          throw std::runtime_error("layer frame");
    }
  }
  if (stacks!=96) throw std::runtime_error("incomplete ODD stack export");
}

struct Edge {
  Geometry g;
  // Use the stack interval only to reject distant layers. An expanded
  // range retains both sides of every boundary for directional tests.
  __device__ void range(const Node& n,Vec x,Vec d,double path,int& first,int& last) const {
    first=n.firstChild;
    last=first+n.children;
    if (n.children<36) return;
    bool y=n.region%2;
    auto p=n.local.point(x);
    auto dir=n.local.direction(d);
    double a=y ? p.y : p.z;
    double b=a+(y ? dir.y : dir.z)*path;
    double half=g.faces[n.solid.first+(y ? 1 : 2)].bound;
    double inv=n.children/(2*half);
    int lo=__double2int_rd((fmin(a,b)+half-1.e-6)*inv);
    int hi=__double2int_rd((fmax(a,b)+half+1.e-6)*inv);
    last=min(last,first+hi+1);
    first+=max(0,lo);
  }

  __device__ bool has(int id,Vec x,Vec dir) const {
    const Node& n=g.nodes[id];
    Vec p=n.local.point(x);
    const Face* f=g.faces+n.solid.first;
    double margin=farAway;
    for (int i=0;i<n.solid.outer;++i) {
      double room=f[i].bound-dot(f[i].normal,p);
      if (room< -1.e-7) return false;
      margin=fmin(margin,room);
    }
    if (n.solid.inner) {
      double hole=farAway;
      f+=n.solid.outer;
      for (int i=0;i<n.solid.inner;++i)
        hole=fmin(hole,f[i].bound-dot(f[i].normal,p));
      if (hole>1.e-7) return false;
      margin=fmin(margin,-hole);
    }
    return margin>1.e-7 || g.intersect(id,x,dir).forward(g.tolerance);
  }

  __device__ int locate(Vec x,Vec d) const {
    int current=outside,first=0,last=g.roots;
    for (;;) {
      int found=outside;
      for (int i=first;i<last;++i) if (has(i,x,d)) {
        if (found!=outside) return askHost;
        found=i;
      }
      if (found==outside) return current;
      const Node& n=g.nodes[found];
      if (n.region<0) return outside;
      if (!n.children) return found;
      current=found;
      range(n,x,d,0.,first,last);
    }
  }

  // Photon flights only need the distance and destination. A charged
  // navigator also needs safety against every child, even distant ones.
  __device__ Crossing next(int id,Vec x,Vec d) const {
    auto& v=g.nodes[id];
    auto r=g.intersect(id,x,d);
    if (r.clearance< -g.tolerance || r.far< -g.tolerance || r.empty()) return {0,0,askHost};
    double t=fmax(0.,r.far);
    int first,last;
    range(v,x,d,t,first,last);
    for (int j=first;j<last;++j) {
      auto a=g.intersect(j,x,d);
      if (!a.empty() && a.far>g.tolerance) {
        if (a.clearance>g.tolerance) return {0,0,askHost};
        t=fmin(t,fmax(0.,a.near));
      }
    }
    if (t==farAway) return {0,0,askHost};
    int target=locate(translate(x,d,t),d);
    return {t,0,target==id ? askHost : target};
  }
};

#ifdef G5_REGROUP
struct ChargedNavigator {
  const Navigator& original;
  int check;
  int* failed;
#ifdef G5_STAGE
  bool planes;
  const Crossing* saved;
  __device__ Crossing fast(int id,Vec x,Vec d) const {
    const Geometry& g=original.geo;
    Crossing direct{};
    if (planes && original.interior(id,x,d,direct)) {
      auto& v=g.nodes[id];
      auto p=v.local.point(x);
      double safety=farAway;
#pragma unroll
      for (int j=0;j<6;++j) {
        const Face& f=g.faces[v.solid.first+j];
        double room=f.bound-dot(f.normal,p);
        if (fabs(room)<=g.tolerance) room=0.;
        safety=fmin(safety,room);
      }
      if (safety>=0.) {
        direct.safety=safety;
        return direct;
      }
    }
    return full(id,x,d);
  }
  __device__ Crossing next(int id,Vec x,Vec d) const {
    if (saved) return *saved;
    auto result=fast(id,x,d);
    if (check==2) {
      auto ref=original.geo.next(id,x,d);
      if (result.distance!=ref.distance || result.safety!=ref.safety || result.destination!=ref.destination)
        atomicOr(failed,524288);
    }
    return result;
  }
  __device__ Crossing full(int id,Vec x,Vec d) const {
#else
  __device__ Crossing next(int id,Vec x,Vec d) const {
#endif
    const Geometry& g=original.geo;
    if (!check || g.nodes[id].children) return original.next(id,x,d);
    auto bounds=g.intersect(id,x,d);
    if (bounds.clearance< -g.tolerance || bounds.empty() ||
        bounds.far< -g.tolerance || bounds.far==farAway) return original.next(id,x,d);
    Crossing c{};
    if (!original.interior(id,x,d,c)) {
      c.distance=fmax(0.,bounds.far);
      c.destination=Edge{g}.locate(translate(x,d,c.distance),d);
      if (c.destination==id) c.destination=askHost;
    }
    c.safety=fmax(0.,bounds.clearance);
    if (check==2) {
      auto ref=g.next(id,x,d);
      if (c.destination!=ref.destination || c.distance!=ref.distance || c.safety!=ref.safety) {
        if (!(atomicOr(failed,524288)&524288))
          printf("charged crossing %d destination %d/%d path %.17g/%.17g safety %.17g/%.17g\n",
                 id,c.destination,ref.destination,c.distance,ref.distance,c.safety,ref.safety);
      }
    }
    return c;
  }
};
#endif
}
