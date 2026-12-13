// Included in the private Geant4 exporter, with the numerical vector writer.
struct PreviousIndex { friend auto address(PreviousIndex); };
template struct Read<PreviousIndex,&G4VEnergyLossProcess::currentCoupleIndex>;
struct BaseIndex { friend auto address(BaseIndex); };
struct ScaleFactor { friend auto address(ScaleFactor); };
struct IntegralEnergy { friend auto address(IntegralEnergy); };
template struct Read<BaseIndex,&G4VEnergyLossProcess::basedCoupleIndex>;
template struct Read<ScaleFactor,&G4VEnergyLossProcess::fFactor>;
template struct Read<IntegralEnergy,&G4VEnergyLossProcess::mfpKinEnergy>;

#include "export_range.inc"
struct Audit {
  Builder bank;
  std::vector<LossMaterial> materials;
  std::set<int> active;
  G4VEnergyLossProcess* processes[2][2]{};
  unsigned long checks{}, changed{}, failed{}, limits{};
  double maxError{};

  void start(const std::string& file,const std::set<int>& used,const std::vector<double>& maxStep) {
    active=used;
    auto* cuts=G4ProductionCutsTable::GetProductionCutsTable();
    materials.resize(cuts->GetTableSize());
    const G4ParticleDefinition* lepton[2]={G4Electron::Definition(),G4Positron::Definition()};
    for (int sign=0;sign<2;++sign) {
      auto* list=lepton[sign]->GetProcessManager()->GetProcessList();
      for (int i=0;i<int(list->size());++i) {
        auto* p=dynamic_cast<G4VEnergyLossProcess*>((*list)[i]);
        if (!p) continue;
        int k=p->GetProcessName()=="eBrem" ? 1 : p->GetProcessName()=="eIoni" ? 0 : -1;
        if (k<0) continue;
        processes[sign][k]=p;
        for (int id:active) {
          const auto* c=cuts->GetMaterialCutsCouple(id);
          auto& table=materials[id].process[sign][k];
          p->GetLambda(2.,c);
          int base=int(p->*address(BaseIndex{}));
          table.scale=p->*address(ScaleFactor{});
          table.lambda=bank.store((*p->LambdaTable())[base]);
          double upperEnergy=(*p->LambdaTable())[base]->GetMaxEnergy();
          table.logUpper=std::max(0.,p->GetLambda(upperEnergy,c,std::log(upperEnergy)));
          table.type=int(p->CrossSectionType());
          table.fraction=G4EmParameters::Instance()->LambdaFactor();
          if (table.type==int(fEmOnePeak))
            table.landmarks[0]=p->EnergyOfCrossSectionMax()->at(base);
          else if (table.type==int(fEmTwoPeaks)) {
            auto* xs=p->TwoPeaksXS()->at(base);
            table.landmarks[0]=xs->e1peak;
            table.landmarks[1]=xs->e1deep;
            table.landmarks[2]=xs->e2peak;
            table.landmarks[3]=xs->e2deep;
            table.landmarks[4]=xs->e3peak;
          }
          for (int sample=0;sample<768;++sample) {
            double energy=std::pow(10.,-4.+12.*sample/767.);
            double truth=std::max(0.,p->GetLambda(energy,c,std::log(energy)));
            double actual=table.rate(bank.knots.data(),energy);
            if (!std::isfinite(actual) || std::abs(actual-truth)>1.e-10*std::max(1.,truth)) {
              std::fprintf(stderr,"loss mismatch id=%d energy=%.17g index=%d sign=%d truth=%.17g actual=%.17g upper=%.17g\n",id,energy,k,sign,truth,actual,upperEnergy);
              throw std::runtime_error("loss cross section mismatch");
            }
          }
        }
      }
      if (!processes[sign][0] || !processes[sign][1]) throw std::runtime_error("loss processes missing");
    }
    if (const char* v=std::getenv("G5_EXPORT_RANGE"); v && *v) exportRanges(file+".range",processes[0][0],active);
    LossHeader h{lossMagic,int(materials.size()),int(bank.knots.size()),int(maxStep.size()),
                 lepton[0]->GetPDGMass()/CLHEP::MeV};
    if (h.mass!=exact::electronMassMeV || lepton[1]->GetPDGMass()!=lepton[0]->GetPDGMass())
      throw std::runtime_error("electron mass mismatch");
    std::ofstream out(file,std::ios::binary);
    out.write(reinterpret_cast<const char*>(&h),sizeof h);
    auto put=[&](const auto& data) {
      out.write(reinterpret_cast<const char*>(data.data()),data.size()*sizeof(data[0]));
    };
    put(materials); put(bank.knots); put(maxStep);
    out.close();
    if (!out) throw std::runtime_error("cannot save loss tables");
    std::printf("G5_LOSS materials=%zu samples_per_rate=768 mass=%.12g limited_placements=%zu\n",
                active.size(),h.mass,std::count_if(maxStep.begin(),maxStep.end(),[](double x){return x<farAway;}));
  }
};
Audit audit;
