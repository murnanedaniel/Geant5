#include <G4LossTableManager.hh>
// Export numerical data from the initialized photon processes. No physics
// data or external library code is stored in the repository.
#include "loss.hh"
#include <G4Electron.hh>
#include <G4Positron.hh>
#include <G4EmParameters.hh>
#include <G4VEnergyLossProcess.hh>
#include <G4Track.hh>
#include <G4Step.hh>
#include <G4UserLimits.hh>
#include <G4LogicalVolume.hh>
#include <G4ElementData.hh>
#include <G4EmDataHandler.hh>
#include <G4Gamma.hh>
#include <G4PhysicalConstants.hh>
#include <G4GammaGeneralProcess.hh>
#include <G4LivermorePhotoElectricModel.hh>
#include <G4LivermoreRayleighModel.hh>
#include <G4Material.hh>
#include <G4MaterialCutsCouple.hh>
#include <G4PhysicsFreeVector.hh>
#include <G4ProcessManager.hh>
#include <G4ProductionCutsTable.hh>
#include <G4RayleighAngularGenerator.hh>
#include <G4SystemOfUnits.hh>
#include <algorithm>
#include <fstream>
#include <set>
#include <stdexcept>
#include <vector>

namespace shower {
namespace {
// G4 11.3.2 has no public accessor for these initialized tables.
// Use the explicit-instantiation exception to access control, as for
// the read-only Urban history probe in step A.
template<class Tag,auto Data> struct Read {
  friend auto address(Tag) { return Data; }
};
#define TABLE(Owner,field) struct field { friend auto address(field); }; template struct Read<field,&Owner::field>
TABLE(G4GammaGeneralProcess,theHandler);
TABLE(G4GammaGeneralProcess,minPEEnergy);
TABLE(G4GammaGeneralProcess,minEEEnergy);
TABLE(G4GammaGeneralProcess,minMMEnergy);
TABLE(G4LivermorePhotoElectricModel,fCrossSection);
TABLE(G4LivermorePhotoElectricModel,fCrossSectionLE);
TABLE(G4LivermorePhotoElectricModel,fParamHigh);
TABLE(G4LivermorePhotoElectricModel,fParamLow);
TABLE(G4LivermorePhotoElectricModel,fNShells);
TABLE(G4LivermorePhotoElectricModel,fNShellsUsed);
TABLE(G4LivermoreRayleighModel,dataCS);
TABLE(G4RayleighAngularGenerator,PP0);
TABLE(G4RayleighAngularGenerator,PP1);
TABLE(G4RayleighAngularGenerator,PP2);
TABLE(G4RayleighAngularGenerator,PP3);
TABLE(G4RayleighAngularGenerator,PP4);
TABLE(G4RayleighAngularGenerator,PP5);
TABLE(G4RayleighAngularGenerator,PP6);
TABLE(G4RayleighAngularGenerator,PP7);
TABLE(G4RayleighAngularGenerator,PP8);
#undef TABLE

struct Density : G4GammaGeneralProcess {
  static int index(G4GammaGeneralProcess& p,int id) {
    return p.UseBaseMaterial() ? (p.*(&Density::DensityIndex))(id) : id;
  }
  static double scale(G4GammaGeneralProcess& p,int id) {
    return p.UseBaseMaterial() ? (p.*(&Density::DensityFactor))(id) : 1.;
  }
};

struct Spline : G4PhysicsVector {
  static const auto& curvature(const G4PhysicsVector& vector) {
    return vector.*(&Spline::secDerivative);
  }
};

struct Builder {
  std::vector<Knot> knots;
  std::vector<Shell> shells;
  std::vector<Atom> atoms;
  std::vector<GammaMaterial> materials;

  Vector store(const G4PhysicsVector* source) {
    if (!source || !source->GetVectorLength()) throw std::runtime_error("empty physics vector");
    Vector span{int(knots.size()),int(source->GetVectorLength())};
    for (int i=0;i<span.length;++i) {
      double x=source->Energy(i), y=(*source)[i];
      Knot knot{x,y,0,0,0};
      if (i+1<span.length) {
        double width=source->Energy(i+1)-x;
        double diff=(*source)[i+1]-y;
        knot.slope=diff;
        if (source->GetSpline() && width>0) {
          // In normalized interval coordinates the curvature is linear.
          // Integrate twice with the two endpoint values as constraints.
          const auto& curvature=Spline::curvature(*source);
          double left=width*width*curvature.at(i);
          double right=width*width*curvature.at(i+1);
          knot.quadratic=left/2;
          knot.cubic=(right-left)/6;
          knot.slope=diff-knot.quadratic-knot.cubic;
        }
      }
      knots.push_back(knot);
    }
    for (int i=1;i<span.length;++i) {
      double e=(source->Energy(i-1)+source->Energy(i))*0.5;
      double desired=source->Value(e);
      double got=span.evaluate(knots.data(),e);
      if (!std::isfinite(got) || std::abs(got-desired)>1.e-10*std::max(1.e-20,std::abs(desired))) {
        std::fprintf(stderr,"vector first=%d length=%d bin=%d E=%.17g reference=%.17g export=%.17g\n",
                     span.first,span.length,i,e,desired,got);
        throw std::runtime_error("physics vector interpolation");
      }
    }
    return span;
  }

  void addAtom(int z,double density) {
    auto* standard=*address(fCrossSection{});
    auto* below=*address(fCrossSectionLE{});
    auto* upper=(*address(fParamHigh{}))[z];
    auto* lower=(*address(fParamLow{}))[z];
    auto* elastic=(*address(dataCS{}))[z];
    if (!upper || !lower || !elastic || !standard) throw std::runtime_error("missing Livermore element");
    Atom a{};
    a.z=z;
    a.density=density;
    a.lowEdge=lower->at(0);
    a.highEdge=upper->at(0);
    a.aboveK=store(standard->GetElementData(z));
    if (below && below->GetElementData(z)) a.belowK=store(below->GetElementData(z));
    else a.belowK=a.aboveK;
    a.rayleigh=store(elastic);
    a.firstShell=int(shells.size());
    a.shells=(*address(fNShells{}))[z];
    a.active=(*address(fNShellsUsed{}))[z];
    if (a.active<1 || a.active>a.shells) throw std::runtime_error("invalid shell count");
    for (int i=0;i<a.shells;++i) {
      Shell shell{};
      int offset=1+7*i;
      shell.binding=upper->at(offset);
      for (int j=0;j<6;++j) {
        shell.high[j]=upper->at(offset+1+j);
        shell.low[j]=lower->at(offset+1+j);
      }
      if (i<a.active && a.active>1) {
        shell.id=standard->GetComponentID(z,i);
        if (shell.id<0 || shell.id>=a.shells) throw std::runtime_error("invalid shell index");
        shell.partial=store(standard->GetComponentDataByIndex(z,i));
      }
      shells.push_back(shell);
    }
    const double* rows[]={*address(PP0{}),*address(PP1{}),*address(PP2{}),
                          *address(PP3{}),*address(PP4{}),*address(PP5{}),
                          *address(PP6{}),*address(PP7{}),*address(PP8{})};
    double wave=CLHEP::cm/(CLHEP::h_Planck*CLHEP::c_light);
    for (int k=0;k<3;++k) {
      a.amplitude[k]=rows[k][z];
      a.scale[k]=0.5*wave*wave*rows[3+k][z];
      a.exponent[k]=rows[6+k][z]-1;
    }
    atoms.push_back(a);
  }

  void write(const std::string& path,const std::set<int>& active) {
    auto* manager=G4Gamma::Definition()->GetProcessManager();
    auto* list=manager->GetProcessList();
    G4GammaGeneralProcess* process=nullptr;
    for (int k=0;k<int(list->size());++k)
      if (auto* g=dynamic_cast<G4GammaGeneralProcess*>((*list)[k])) process=g;
    auto* handler=*address(theHandler{});
    if (!process || !handler)
      throw std::runtime_error("missing general gamma process");
    auto* cuts=G4ProductionCutsTable::GetProductionCutsTable();
    materials.resize(cuts->GetTableSize());
    for (int index:active) {
      auto* couple=cuts->GetMaterialCutsCouple(index);
      auto* mat=couple->GetMaterial();
      auto& m=materials.at(index);
      m.densityScale=Density::scale(*process,index);
      int baseIndex=Density::index(*process,index);
      for (int k=0;k<15;++k) {
        if (k==5) continue;
        if (!handler->GetTable(k)) throw std::runtime_error("general process table absent");
        m.general[k]=store(handler->GetVector(k,baseIndex));
      }
      m.atoms=int(mat->GetNumberOfElements());
      m.firstAtom=int(atoms.size());
      for (int i=0;i<m.atoms;++i)
        addAtom(mat->GetElement(i)->GetZasInt(),mat->GetVecNbOfAtomsPerVolume()[i]);
    }
    GammaTables view{materials.data(),atoms.data(),shells.data(),knots.data(),
                     process->*address(minPEEnergy{}),process->*address(minEEEnergy{}),
                     process->*address(minMMEnergy{})};
    auto* photo=process->GetEmProcess("phot");
    if (!photo) throw std::runtime_error("missing photoelectric process");
    double maxError=0;
    for (int index:active) {
      auto* c=cuts->GetMaterialCutsCouple(index);
      for (int i=0;i<512;++i) {
        double e=0.0001*std::pow(view.lowBoundary/0.0001,i/512.);
        double reference=photo->GetLambda(e,c,std::log(e));
        double device=view.photoRate(materials[index],e);
        double error=std::abs(device-reference)/std::max(1.e-30,reference);
        if (!std::isfinite(error)) throw std::runtime_error("invalid absorption rate");
        maxError=std::max(maxError,error);
      }
    }
    std::printf("G5_GAMMA materials=%zu atoms=%zu shells=%zu knots=%zu max_pe_relative=%.9g\n",
                active.size(),atoms.size(),shells.size(),knots.size(),maxError);
    if (maxError>1.e-8) throw std::runtime_error("absorption rate mismatch");
    GammaHeader header{gammaMagic,int(materials.size()),int(atoms.size()),int(shells.size()),
                       int(knots.size()),view.lowBoundary,view.pairBoundary,view.highBoundary};
    std::ofstream out(path,std::ios::binary);
    out.write(reinterpret_cast<const char*>(&header),sizeof header);
    auto save=[&](const auto& values) {
      out.write(reinterpret_cast<const char*>(values.data()),values.size()*sizeof(values[0]));
    };
    save(materials);
    save(atoms);
    save(shells);
    save(knots);
    out.close();
    if (!out) throw std::runtime_error("gamma tables write failure");
  }
};
#include "export_loss.inc"
}

void exportRates(const std::string& path,const std::set<int>& active,const std::vector<double>& limits) {
  audit.start(path,active,limits);
}

void auditLength(const G4Track& t,G4VProcess& process,double previousBound,double previousRate,
                 int previousCouple,double step) {
  auto* c=t.GetMaterialCutsCouple();
  if (!c || !audit.active.count(c->GetIndex())) return;
  int which=t.GetDefinition()==G4Electron::Definition() ? 0 : 1;
  int k=&process==audit.processes[which][0] ? 0 : &process==audit.processes[which][1] ? 1 : -1;
  if (k<0) {
    if (process.GetProcessName()=="StepLimiter") {
      auto* limits=t.GetVolume()->GetLogicalVolume()->GetUserLimits();
      if (limits && step!=limits->GetMaxAllowedStep(t)) ++audit.failed;
      ++audit.limits;
    }
    return;
  }
  int id=c->GetIndex();
  Bound bound{previousBound,previousRate,previousCouple};
  double xs=audit.materials[id].process[which][k].update(audit.bank.knots.data(),id,t.GetKineticEnergy(),bound);
  double length=process.GetCurrentInteractionLength();
  double ref=length<DBL_MAX && length>0 ? 1./length : 0.;
  double error=std::abs(xs-ref)/std::max(1.,ref);
  audit.maxError=std::max(audit.maxError,error);
  ++audit.checks;
  if (previousRate!=ref) ++audit.changed;
  if (!std::isfinite(error) || error>1.e-9) {
    if (audit.failed<4) std::printf("G5_RATE_DIFF couple=%d proc=%d energy=%.15g bound=%.15g rate=%.15g expected=%.15g actual=%.15g\n",
                                  id,k,t.GetKineticEnergy(),previousBound,previousRate,ref,xs);
    ++audit.failed;
  }
}

void beforeLength(G4VProcess& p,double& bound,double& rate,int& previousCouple) {
  if (auto* x=dynamic_cast<G4VEnergyLossProcess*>(&p)) {
    bound=x->*address(IntegralEnergy{});
    previousCouple=int(x->*address(PreviousIndex{}));
    double mfp=x->GetCurrentInteractionLength();
    if (mfp<DBL_MAX && mfp>0) rate=1./mfp;
  }
}

void reportRates() {
  std::printf("G5_RATE_AUDIT checks=%lu changed=%lu limits=%lu failed=%lu max_error=%.12g\n",
              audit.checks,audit.changed,audit.limits,audit.failed,audit.maxError);
}
void exportPhotons(const std::string& path,const std::set<int>& active) {
  Builder{}.write(path,active);
}
}
