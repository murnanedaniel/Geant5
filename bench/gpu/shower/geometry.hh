#pragma once
#include <cmath>
#include <cstdint>
#include <limits>
#include "../exact/record.hh"

#ifdef __CUDACC__
#define SHOWER_HD __host__ __device__
#else
#define SHOWER_HD
#endif

namespace shower {
using exact::Vec;
constexpr double farAway = 1.e30;
constexpr int outside = -1;
constexpr int askHost = -2;

SHOWER_HD inline Vec translate(Vec x, Vec d, double length) {
  return {x.x + d.x*length, x.y + d.y*length, x.z + d.z*length};
}
SHOWER_HD inline double dot(Vec a, Vec b) {
  return a.x*b.x + a.y*b.y + a.z*b.z;
}
struct Transform {
  Vec offset, basis[3];
  SHOWER_HD Vec direction(Vec v) const {
    Vec a = translate({},basis[0],v.x);
    a = translate(a,basis[1],v.y);
    return translate(a,basis[2],v.z);
  }
  SHOWER_HD Vec point(Vec v) const { return translate(offset,direction(v),1); }
  SHOWER_HD Vec world(Vec local) const {
    Vec v = translate(local,offset,-1);
    return {dot(v,basis[0]),dot(v,basis[1]),dot(v,basis[2])};
  }
};

// A convex prism or trapezoid is the intersection of its half-spaces.
// An annular polyhedron also has a hole bounded by inward radial faces.
// All equations are in the frame of the placement, in mm.
struct Face { Vec normal; double bound; };
struct Solid { int first, outer, inner; };
struct Readout {
  std::uint64_t volume;
  int collection;
  int axis; // 1 for local y, 2 for local z
  double pitchX, pitchV;
};
struct Node {
  Transform local;
  Solid solid;
  Readout readout;
  int parent, firstChild, children, physicalId, copy;
  int region, couple, plate;
};
struct Header {
  std::uint64_t magic;
  int nodes, roots, faces;
  double tolerance;
};
constexpr std::uint64_t magic = 0x473543414c4f0001ull;

struct Interval {
  double near = -farAway;
  double far = farAway;
  // Positive inside. This is a conservative lower bound on the
  // distance from an exterior point to a convex solid.
  double clearance = farAway;
  SHOWER_HD bool empty() const { return near>=far; }
  SHOWER_HD bool forward(double tol) const {
    return !empty() && near<=tol && far>tol;
  }
};
struct Crossing {
  double distance, safety;
  int destination;
};
struct Geometry {
  const Node* nodes;
  const Face* faces;
  int roots;
  double tolerance;

  SHOWER_HD Interval clip(int first, int count, Vec pos, Vec dir) const {
    Interval r;
    for (int j=0; j<count; ++j) {
      const Face& f = faces[first+j];
      double room = f.bound-dot(f.normal,pos);
      // The surface tolerance is a perpendicular distance. At grazing
      // incidence, division by a small cosine amplifies roundoff. Decide
      // whether the point is on the surface before forming the ray length.
      if (fabs(room)<=tolerance) room=0.;
      double slope = dot(f.normal,dir);
      r.clearance = fmin(r.clearance,room);
      if (slope>0) r.far = fmin(r.far,room/slope);
      else if (slope<0) r.near = fmax(r.near,room/slope);
      else if (room<0) r.far = -farAway;
    }
    return r;
  }

  SHOWER_HD Interval intersect(int index, Vec pos, Vec dir) const {
    const Node& n = nodes[index];
    const Solid& shape = n.solid;
    Vec p = n.local.point(pos);
    Vec d = n.local.direction(dir);
    Interval result = clip(shape.first,shape.outer,p,d);
    if (!shape.inner) return result;
    Interval bore = clip(shape.first+shape.outer,shape.inner,p,d);
    result.clearance = fmin(result.clearance,-bore.clearance);
    if (bore.empty() || bore.far<=result.near || bore.near>=result.far) return result;
    // Retain the first material interval ahead. In particular a ray
    // travelling through the bore must re-enter at the opposite face.
    if (bore.near>fmax(result.near,tolerance)) result.far = bore.near;
    else result.near = fmax(result.near,bore.far);
    return result;
  }

  SHOWER_HD int containing(int first, int count, Vec x, Vec d) const {
    int found = outside;
    for (int j=0;j<count;++j) {
      int id = first+j;
      if (!nodes[id].solid.outer) return askHost;
      if (intersect(id,x,d).forward(tolerance)) {
        if (found!=outside) return askHost;
        found = id;
      }
    }
    return found;
  }

  SHOWER_HD int locate(Vec x, Vec d) const {
    int current = containing(0,roots,x,d);
    while (current>=0) {
      const Node& v = nodes[current];
      if (v.region<0) return outside;
      int child = containing(v.firstChild,v.children,x,d);
      if (child==outside) break;
      current = child;
    }
    return current;
  }

  SHOWER_HD Crossing next(int current, Vec x, Vec d) const {
    const Node& v = nodes[current];
    if (!v.solid.outer || v.region<0) return {0,0,askHost};
    auto bounds = intersect(current,x,d);
    if (bounds.clearance < -tolerance || bounds.far < -tolerance || bounds.empty())
      return {0,0,askHost};
    double distance = fmax(0.,bounds.far);
    double safety = bounds.clearance;
    for (int k=0;k<v.children;++k) {
      int child = v.firstChild+k;
      if (!nodes[child].solid.outer) return {0,0,askHost};
      auto entry = intersect(child,x,d);
      safety = fmin(safety,-entry.clearance);
      if (!entry.empty() && entry.far>tolerance) {
        if (entry.clearance>tolerance) return {0,0,askHost};
        distance = fmin(distance,fmax(0.,entry.near));
      }
    }
    if (distance==farAway) return {0,0,askHost};
    Vec end = translate(x,d,distance);
    int target = locate(end,d);
    if (target==current) target = askHost;
    return {distance,fmax(0.,safety),target};
  }
};
}
