#pragma once
namespace odd {
// Exercise the actual device map and the original G4HepEm path on
// the rejected daughter. Run once at startup, outside the timer.
__global__ void auditPlate(Models m,double* values) {
  constexpr double energy=6.0713175110020667e-05;
  int id=m.geometry.nodes[12764].couple;
  values[0]=id;
  if (id!=15) return;
  int mc=m.charged.mapping[m.coupleToTable[id]];
  values[1]=exact::EM::GetRestRange(m.charged.data.fTheElectronData,mc,energy,log(energy));
  values[2]=m.loss.stacking(id,energy);
}

inline void loadPlate(const fs::path& root,Models& m,const std::vector<Node>& nodes) {
  std::ifstream f(root/"geo-63109035/geometry.bin.loss.range",std::ios::binary);
  auto h=take<RangeHeader>(f,1)[0];
  require(h.magic==rangeMagic && h.materials>15 && h.knots>0,"invalid stacking table");
  auto curves=take<PlateRange>(f,h.materials);
  auto knots=take<Knot>(f,h.knots);
  require(f.peek()==EOF,"extra stacking data");
  for (auto& n:nodes) if (n.plate>=0) {
    auto& r=curves.at(n.couple);
    require(r.factor>0 && r.curve.first>=0 && r.curve.length>1 &&
            r.curve.first<=h.knots-r.curve.length,"unmapped plate");
  }
  m.loss.ranges=upload(curves);
  m.loss.rangeKnots=upload(knots);
  auto* d=allocate<double>(3);
  auditPlate<<<1,1>>>(m,d);
  double a[3]{};
  check(cudaMemcpy(a,d,sizeof a,cudaMemcpyDeviceToHost));
  check(cudaFree(d));
  std::printf("G5_DEVICE_RANGE id=%.0f previous=%.17g current=%.17g\n",a[0],a[1],a[2]);
  require(a[0]==15 && std::abs(a[2]-2.1222665000630205e-06)<1.e-16 &&
          a[2]<2.5276446649069584e-06,"Geant4 witness mismatch");
}
}
