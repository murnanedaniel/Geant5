#pragma once
namespace exact {
constexpr double mass = electronMassMeV, light = 299.792458;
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
// ODD calorimeters are outside the solenoid. The loader rejects any
// nonzero field. The independent navigator supplies the first boundary
// and the candidate placement, including lateral exits and supports.
__device__ int relocate(const Input& s, bool crossed) {
  return crossed ? s.neighbor : s.volume;
}
}
