#pragma once
namespace exact {
constexpr double mass = 0.51099895, light = 299.792458;
__device__ Vec operator+(Vec a,Vec b) { return {a.x+b.x,a.y+b.y,a.z+b.z}; }
__device__ Vec operator*(Vec a,double c) { return {a.x*c,a.y*c,a.z*c}; }
__device__ double norm(Vec a) { return sqrt(a.x*a.x+a.y*a.y+a.z*a.z); }
__device__ Vec rotate(Vec v, Vec d) {
  double p[] = {v.x,v.y,v.z}, n[] = {d.x,d.y,d.z};
  g5c::rotateUz(p,n);
  return {p[0],p[1],p[2]};
}
__device__ Vec polar(double cosine, G4HepEmRandomEngine& r) {
  double s, c;
  sincospi(2*r.flat(),&s,&c);
  double transverse = sqrt(fmax(0.,1-cosine*cosine));
  return {transverse*c,transverse*s,cosine};
}
__device__ Vec local(const Placement& p, Vec x) {
  return p.origin + p.axis[0]*x.x + p.axis[1]*x.y + p.axis[2]*x.z;
}
__device__ double safety(const Placement& p,Vec x) {
  auto v = local(p,x);
  double dx = (p.half.x+p.sx*v.z-fabs(v.x))*rsqrt(1+p.sx*p.sx);
  double dy = (p.half.y+p.sy*v.z-fabs(v.y))*rsqrt(1+p.sy*p.sy);
  return fmin(p.half.z-fabs(v.z),fmin(dx,dy));
}
struct Flight {
  const Input& s;
  double omega;
  Vec x,d;
  __device__ void propagate(double length) {
    x = s.pos + s.dir*length;
    d = s.dir;
    if (omega!=0) {
      double sinA, cosA;
      sincos(length*omega,&sinA,&cosA);
      double along = sinA/omega, across = (1-cosA)/omega;
      x.x = s.pos.x + s.dir.x*along - s.dir.y*across;
      x.y = s.pos.y + s.dir.y*along + s.dir.x*across;
      d.x = s.dir.x*cosA-s.dir.y*sinA;
      d.y = s.dir.y*cosA+s.dir.x*sinA;
    }
  }
  // A straight flight has exactly one candidate surface in this replay.
  // For a helix intersect the local faces again and bracket the first exit.
  __device__ double advance(const Placement& p, double proposal, bool& crossed) {
    double length = fmin(proposal,s.distance);
    crossed = s.distance <= proposal;
    if (omega!=0 && p.shape && proposal>s.isotropic) {
      crossed = false;
      double start = 0;
      double increment = fmin(0.5,0.05/fabs(omega));
      while (start<proposal) {
        double end = fmin(start+increment,proposal);
        propagate(end);
        if (safety(p,x)<-1.e-9) {
          while (end-start>1.e-9) {
            double mid = (end+start)*0.5;
            propagate(mid);
            if (safety(p,x)<0) end = mid;
            else start = mid;
          }
          crossed = true;
          length = end;
          break;
        }
        start = end;
      }
      if (!crossed) length = proposal;
    }
    propagate(length);
    return length;
  }
};
}
