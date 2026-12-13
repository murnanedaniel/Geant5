#pragma once
#include "input.hh"
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>
namespace odd {
// A ray to a common face strictly inside both cross sections cannot
// encounter a side first. The two volumes must share the same frame
// up to translation along their local stack axis.
struct Link {
  double half,width,span,slope;
  int next[2];
  int axis;
};
struct Navigator {
  Geometry geo;
  const Link* links;
  SHOWER_HD Crossing next(int id,Vec pos,Vec dir) const {
    Crossing r{};
    if (!interior(id,pos,dir,r)) return geo.next(id,pos,dir);
    auto bounds=geo.intersect(id,pos,dir);
    if (bounds.clearance< -geo.tolerance || bounds.empty()) return geo.next(id,pos,dir);
    r.safety=fmax(0.,bounds.clearance);
    return r;
  }
  SHOWER_HD bool interior(int id,Vec pos,Vec dir,Crossing& c) const {
    const auto& v=links[id];
    if (!v.axis) return false;
    const auto& t=geo.nodes[id].local;
    Vec x=t.point(pos), d=t.direction(dir);
    double w=v.axis==2 ? x.z : x.y;
    double dw=v.axis==2 ? d.z : d.y;
    int j=v.next[dw>0];
    if (j<0 || fabs(dw)<1.e-5 || fabs(w)>v.half+geo.tolerance) return false;
    double room=v.half-(dw>0 ? w : -w);
    if (fabs(room)<=geo.tolerance) room=0;
    double path=room/fabs(dw);
    Vec end=translate(x,d,path);
    auto& other=links[j];
    double span=fmin(v.span,other.span)-1.e-6;
    double width=fmin(v.width+v.slope*end.z,other.width+other.slope*end.z)-1.e-6;
    if (fabs(end.x)>width || fabs(v.axis==2 ? end.y : end.z)>span) return false;
    c={path,0,j};
    return true;
  }
};
inline double component(Vec p,int axis) { return axis==2 ? p.z : p.y; }
inline std::vector<Link> neighbors(const std::vector<Node>& nodes,const std::vector<Face>& faces,double tol) {
  std::vector<Link> map(nodes.size());
  for (int i=0;i<int(nodes.size());++i) {
    const auto& n=nodes[i];
    auto& link=map[i];
    link.next[0]=link.next[1]=outside;
    if (n.children || n.parent<0 || n.solid.outer!=6 || n.solid.inner) continue;
    auto& layer=nodes[n.parent];
    if (layer.parent<0 || layer.children<2) continue;
    int axis=layer.region==0 || layer.region==2 ? 2 : 1;
    auto* f=&faces[n.solid.first];
    if (component(f[axis].normal,axis)!=-1 || component(f[axis+3].normal,axis)!=1 ||
        f[axis].bound!=f[axis+3].bound) continue;
    // An ODD endcap has x limits linear in the local z coordinate.
    // Adjacent endcap slices have the same z origin. Barrel boxes
    // instead have constant x limits. Guard all four side equations.
    if (f[0].normal.y!=0 || f[3].normal.y!=0 || f[0].normal.x!=-f[3].normal.x ||
        f[3].normal.x<=0 || f[0].normal.z!=f[3].normal.z || f[0].bound!=f[3].bound ||
        (axis==2 && f[3].normal.z!=0) || f[1].normal.y!=-1 || f[4].normal.y!=1 ||
        f[2].normal.z!=-1 || f[5].normal.z!=1) continue;
    double span=std::min(f[3-axis].bound,f[6-axis].bound);
    double width=f[3].bound/f[3].normal.x;
    if (!(span>0 && width>0)) throw std::runtime_error("invalid slab");
    link={f[axis].bound,width,span,-f[3].normal.z/f[3].normal.x,{-1,-1},axis};
  }
  for (int i=0;i<int(nodes.size());++i) {
    auto& l=map[i];
    if (!l.axis) continue;
    const auto& n=nodes[i];
    for (int k=0;k<2;++k) {
      int j=i+2*k-1;
      if (j<0 || j>=int(nodes.size()) || map[j].axis!=l.axis) continue;
      auto& b=nodes[j];
      if (nodes[n.parent].parent!=nodes[b.parent].parent) continue;
      Vec delta=translate(n.local.offset,b.local.offset,-1);
      if (fabs(delta.x)>tol || fabs(component(delta,3-l.axis))>tol ||
          fabs(component(delta,l.axis)-(2*k-1)*(l.half+map[j].half))>tol/2) continue;
      bool aligned=true;
      for (int a=0;a<3;++a) {
        auto diff=translate(n.local.basis[a],b.local.basis[a],-1);
        if (dot(diff,diff)>1.e-30) aligned=false;
      }
      if (aligned) l.next[k]=j;
    }
  }
  return map;
}
}
