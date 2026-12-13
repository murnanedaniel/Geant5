// Use the same range as the production stacking action. Check the
// separate extrapolation below the first grid point with the manager.
void exportRanges(const std::string& file,G4VEnergyLossProcess* ion,
                  const std::set<int>& used) {
  Builder storage;
  auto* cuts=G4ProductionCutsTable::GetProductionCutsTable();
  auto* manager=G4LossTableManager::Instance();
  std::vector<PlateRange> curves(cuts->GetTableSize());
  int checks=0;
  double worst=0;
  for (int id:used) {
    auto* c=cuts->GetMaterialCutsCouple(id);
    ion->GetLambda(2.,c);
    int base=int(ion->*address(BaseIndex{}));
    auto& r=curves.at(id);
    r.curve=storage.store((*ion->RangeTableForLoss())[base]);
    r.factor=1./(ion->*address(ScaleFactor{}));
    auto test=[&](double e) {
      double wanted=manager->GetRange(G4Electron::Definition(),e,c);
      double got=r.length(storage.knots.data(),e);
      double error=std::abs(wanted-got)/std::max(wanted,1.e-30);
      if (!(error<1.e-10)) {
        std::fprintf(stderr,"range mismatch id=%d base=%d factor=%.17g energy=%.17g truth=%.17g got=%.17g\n",
                     id,base,r.factor,e,wanted,got);
        throw std::runtime_error("electron stacking range");
      }
      ++checks;
      worst=std::max(worst,error);
      return wanted;
    };
    for (int j=0;j<=8192;++j) test(0.3*std::pow(10.,-12.*j/8192));
    for (int j=0;j<r.curve.length;++j) {
      double e=storage.knots[r.curve.first+j].energy;
      if (e<=0.3) { test(e); test(std::nextafter(e,0.)); test(std::nextafter(e,1.)); }
    }
    test(0.);
    double witness=test(6.0713175110020667e-05);
    const auto& edge=storage.knots[r.curve.first];
    std::printf("G5_RANGE id=%d base=%d minimum=%.17g first=%.17g witness=%.17g\n",
                id,base,edge.energy,edge.value*r.factor,witness);
    if (id==15 && std::abs(witness-2.1222665000630205e-06)>1.e-16)
      throw std::runtime_error("unexpected witness couple");
  }
  if (!used.count(15)) throw std::runtime_error("missing witness couple");
  RangeHeader header{rangeMagic,int(curves.size()),int(storage.knots.size())};
  std::ofstream f(file,std::ios::binary);
  f.write(reinterpret_cast<const char*>(&header),sizeof header);
  f.write(reinterpret_cast<const char*>(curves.data()),curves.size()*sizeof(PlateRange));
  f.write(reinterpret_cast<const char*>(storage.knots.data()),storage.knots.size()*sizeof(Knot));
  f.close();
  if (!f) throw std::runtime_error("stacking range write");
  std::printf("G5_RANGE checked=%d worst=%.17g\n",checks,worst);
}
