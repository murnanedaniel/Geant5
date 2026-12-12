#pragma once
// Exercise the actual kernel twice with nonzero and NaN energy in the
// destination slots. The check also runs on each real at-rest result.
static_assert(exact::mass==kElectronMassC2);
__host__ __device__ inline bool conservedAtRest(const Input& s,const Result& y) {
  if (!s.rest) return true;
  if (s.pdg!=-11 || s.energy!=0 || y.energy!=0 || y.n!=2 || y.stopped!=1 ||
      y.deposit!=0 || y.geometric!=0 || y.path!=0 || y.fail!=0) return false;
  const auto& a=y.child[0];
  const auto& b=y.child[1];
  double norm=a.dir.x*a.dir.x+a.dir.y*a.dir.y+a.dir.z*a.dir.z;
  return a.pdg==22 && b.pdg==22 && fabs(a.energy-exact::mass)<1.e-12 &&
         fabs(b.energy-exact::mass)<1.e-12 && fabs(norm-1.)<1.e-12 &&
         fabs(a.dir.x+b.dir.x)+fabs(a.dir.y+b.dir.y)+fabs(a.dir.z+b.dir.z)<1.e-12;
}

void testAtRest() {
  constexpr int count=256;
  std::vector<Input> inputs(count);
  for (auto& s:inputs) { s.pdg=-11; s.rest=1; s.dir.z=1.; }
  auto* in=upload(inputs);
  auto* result=allocate<Result>(count);
  for (double value : {7.25, std::numeric_limits<double>::quiet_NaN()}) {
    std::vector<Result> rows(count);
    for (auto& y:rows) y.energy=value;
    check(cudaMemcpy(result,rows.data(),count*sizeof(Result),cudaMemcpyHostToDevice));
    charged<<<2,128>>>(Tables{},nullptr,in,count,0xaaaaaaaa,result);
    check(cudaMemcpy(rows.data(),result,count*sizeof(Result),cudaMemcpyDeviceToHost));
    for (int k=0;k<count;++k)
      require(conservedAtRest(inputs[k],rows[k]),"at-rest photon conservation");
  }
  check(cudaFree(in));
  check(cudaFree(result));
  std::cout<<"rest_regression rows "<<2*count<<" mass "<<std::setprecision(10)<<exact::mass
           <<" tolerance 1e-12 passed"<<std::endl;
}
