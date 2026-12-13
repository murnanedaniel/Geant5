// Input comes from the same independently checked Geant4 rate export as
// the baseline. Bind a private copy only in the candidate graph, never
// in the reference. Permit missing or unindexable curves to search normally.
namespace lossindex {
using namespace shower;
struct Plan {
  const Knot* knots;
  int* failed;
};
std::array<Plan,4> plans{};

Plan make(Pipe& gpu) {
  std::ifstream f("loss.bin",std::ios::binary);
  const auto header=take<LossHeader>(f,1).front();
  require(header.magic==lossMagic && header.knots>0 && header.materials>0,"loss index source");
  const auto mats=take<LossMaterial>(f,header.materials);
  const auto knots=take<Knot>(f,header.knots);
  std::vector<Knot> original(knots.size());
  check(cudaMemcpy(original.data(),gpu.d.db.model.loss.knots,knots.size()*sizeof(Knot),cudaMemcpyDeviceToHost));
  require(std::memcmp(original.data(),knots.data(),knots.size()*sizeof(Knot))==0,"rate grid differs");
  auto token=[](double value) {
    U64 bits;
    std::memcpy(&bits,&value,sizeof bits);
    return int(bits>>45);
  };
  std::vector<LossBucket> byFirst(knots.size());
  std::vector<unsigned short> guesses;
  int curves=0;
  for (const auto& m:mats) for (const auto& sign:m.process) for (const auto& loss:sign) {
    const auto& v=loss.lambda;
    if (v.length<2 || v.length>65535) continue;
    require(v.first>=0 && v.first<=header.knots-v.length,"invalid loss interval");
    auto k=knots.data()+v.first;
    if (k[0].energy<=0) continue;
    for (int i=1;i<v.length;++i)
      require(k[i-1].energy<=k[i].energy && std::isfinite(k[i].energy),"unordered loss grid");
    int base=token(k[0].energy),last=token(k[v.length-1].energy);
    if (last-base>32768) continue;
    auto& index=byFirst.at(v.first);
    if (index.size) {
      require(index.length==v.length,"aliased loss vectors");
      continue;
    }
    index={int(guesses.size()),base,last-base+1,v.length};
    int lower=0;
    for (int code=base;code<=last;++code) {
      while (lower+2<v.length && token(k[lower+1].energy)<code) ++lower;
      guesses.push_back(static_cast<unsigned short>(lower));
    }
    // Recompute every proposal by binary search on the original grid
    // at the least energy represented by the bucket.
    for (int code=base;code<=last;++code) {
      U64 bits=U64(code)<<45;
      double x;
      std::memcpy(&x,&bits,sizeof x);
      auto high=std::lower_bound(k+1,k+v.length,x,[](const Knot& a,double e){return a.energy<e;});
      require(int(high-k)-1==guesses.at(index.start+code-base),"invalid rate token");
    }
    ++curves;
  }
  require(curves && !guesses.empty(),"no loss index");
  auto* copy=upload(knots);
  auto* failed=allocate<int>(1);
  check(cudaMemset(failed,0,sizeof(int)));
  LossHints hints{copy,upload(byFirst),upload(guesses),failed};
  check(cudaMemcpyToSymbol(deviceLossHints,&hints,sizeof hints));
  std::printf("loss_index rank=%d curves=%d buckets=%zu\n",gpu.rank,curves,guesses.size());
  return {copy,failed};
}
void finish(Pipe& gpu) {
  int wrong=-1;
  check(cudaMemcpy(&wrong,plans.at(gpu.rank).failed,sizeof(int),cudaMemcpyDeviceToHost));
  require(!wrong,"different charged interpolation interval");
  int* empty=nullptr;
  check(cudaMemcpyToSymbol(deviceLossHints,&empty,sizeof(empty),offsetof(LossHints,check)));
  std::printf("loss_verified rank=%d\n",gpu.rank);
}
}
