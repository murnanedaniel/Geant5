// A dense wave never needs the next navigation request from this kernel.
// Keeping that code out of the translation of the sampling call can
// reduce the register file and the number of local state copies.
struct CachedNavigation {
  const Crossing* entry;
  __device__ inline Crossing next(int,Vec,Vec) const {return *entry;}
};
template<int Blocks>
__global__ void __launch_bounds__(128,Blocks) denseCharges(Device d) {
  int j=d.c->iteration&1;
  int n=d.c->n[j].charged;
  if (d.c->failed || n<8192) return;
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=blockDim.x*gridDim.x) {
    int index=d.perm[i];
    const auto& start=d.q[j].charged[index];
    const auto& p=start.particle;
    g5c::Rng rng{unsigned(p.id.event),unsigned(p.id.track),unsigned(p.nextRandomBlock),
                 unsigned(p.step)^unsigned(p.id.track>>32),4,{},0};
    G4HepEmRandomEngine engine(&rng);
    CachedNavigation where{d.boundaries+index};
    auto r=stepWith<-1>(d.db.model,p,engine,where);
    r.draws=rng.draws;
    r.next.nextRandomBlock=rng.c0;
    unsigned zeros=r.geometric==0 && !p.atRest ? start.zero+1 : 0;
    close(d,p,r,zeros,p.position,p.placement,r.path);
  }
}
