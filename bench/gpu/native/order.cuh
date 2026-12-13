// Only a permutation uses these keys. Neither the track state nor the
// optical depth is quantized. Output verification uses the original IDs.
__device__ inline int exponent(double x) {
  return int((unsigned(__double2hiint(x))>>20)&2047)-1023;
}
__device__ inline int materialSlot(int couple) {
  // The actual couples are verified at setup. These are grouping slots
  // only. All process lookups keep the original Geant4 index.
  return couple<2 ? couple : couple-9;
}
__device__ inline int photonBin(Device d,const Particle& p) {
  int exp=exponent(p.kineticMeV);
  if (d.order==2) return min(1023,max(0,(exp+20)*16+((__double2hiint(p.kineticMeV)>>16)&15)));
  auto& nav=d.db.nav;
  auto& n=nav.geo.nodes[p.placement];
  auto& v=nav.links[p.placement];
  Vec a=n.local.direction(p.direction);
  double incidence=v.axis==2 ? a.z : a.y;
  int sign=incidence>0;
  int medium=materialSlot(n.couple);
  int energy=min(31,max(0,exp+14));
  return medium+8*(sign+2*int(fabs(incidence)<0.35)+4*energy);
}
__device__ inline int chargeBin(Device d,const Particle& p) {
  if (d.order!=3 && d.order!=4) return kind(p,d.db.nav.geo);
  int medium=materialSlot(d.db.nav.geo.nodes[p.placement].couple);
  int band=p.atRest ? 0 : max(1,min(31,exponent(p.kineticMeV)+14));
  return medium+8*(int(p.boundary)+2*int(p.id.pdg<0)+4*band);
}
__device__ inline bool sortPhotons(Device d) { return d.order==1 || d.order==2 || d.order==4; }
__device__ inline void indexPhoton(Device d,int which,int i,const Particle& p) {
  if (!sortPhotons(d)) return;
  int group=photonBin(d,p);
  int offset=atomicAdd(d.c->n[which].light+group,1);
  d.placement[which][i]=make_int2(group,offset);
}
__device__ inline void photonPrefix(Device d,int j,int k) {
  if (!sortPhotons(d)) return;
  __shared__ int a[groups];
  auto& n=d.c->n[j];
  a[k]=n.light[k];
  d.c->n[1-j].light[k]=0;
  __syncthreads();
  for (int delta=1;delta<groups;delta*=2) {
    int previous=k>=delta ? a[k-delta] : 0;
    __syncthreads();
    a[k]+=previous;
    __syncthreads();
  }
  d.begin[k]=a[k]-n.light[k];
  if (!k && a[groups-1]!=n.photon) fail(d.c,4194304);
}
