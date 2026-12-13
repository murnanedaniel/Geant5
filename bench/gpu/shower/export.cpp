#include <G4LossTableManager.hh>
#include <G4VAtomDeexcitation.hh>
// Read the placed Geant4 geometry after the production regions have been set up.
#include "scoring.hh"
#ifdef G5_SHARED_SETUP
#include "shared_setup.hh"
#endif
#ifdef G5_LIVE
#include "bridge.hh"
#endif
#include <G4Electron.hh>
#include <G4Track.hh>
#include <G4UserLimits.hh>
#include <G4Material.hh>
#include <G4ProductionCuts.hh>
#include <DD4hep/Detector.h>
#include <DD4hep/Readout.h>
#include <DD4hep/Segmentations.h>
#include <DDG4/Geant4Mapping.h>
#include <DDG4/Geant4VolumeManager.h>
#include <G4Box.hh>
#include <G4GeometryTolerance.hh>
#include <G4LogicalVolume.hh>
#include <G4MaterialCutsCouple.hh>
#include <G4NavigationHistory.hh>
#include <G4Navigator.hh>
#include <G4Polyhedra.hh>
#include <G4Region.hh>
#include <G4TransportationManager.hh>
#include <G4Trd.hh>
#include <G4TouchableHistory.hh>
#include <G4VSensitiveDetector.hh>
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <set>
#include <stdexcept>
#include <vector>

extern "C" int g5_cell_grid(const G4LogicalVolume*, double*);
int g5_plate_calo(const G4LogicalVolume*);

namespace shower {
void exportRates(const std::string&,const std::set<int>&,const std::vector<double>&);
void exportPhotons(const std::string&,const std::set<int>&);
namespace {
int regionIndex(const G4LogicalVolume* lv) {
  static constexpr const char* names[] = {"ECalBarrelRegion","ECalEndcapRegion",
    "HCalBarrelRegion","HCalEndcapRegion","G5AbsorberECal","G5AbsorberHCal"};
  if (auto* region = lv->GetRegion())
    for (int i=0;i<6;++i) if (region->GetName()==names[i]) return i;
  return -1;
}

Vec vectorOf(const G4ThreeVector& v) { return {v.x(),v.y(),v.z()}; }

#ifdef G5_SHARED_SETUP
struct Branch { std::size_t ordinal; int id,copy; };
#endif

double stepLimit(G4LogicalVolume* lv) {
  auto* limits=lv->GetUserLimits();
  if (!limits) return DBL_MAX;
  G4Track t(new G4DynamicParticle(G4Electron::Definition(),G4ThreeVector(0,0,1),1.),0.,{});
  double value=limits->GetMaxAllowedStep(t);
  t.SetKineticEnergy(1.e4);
  if (value!=limits->GetMaxAllowedStep(t)) throw std::runtime_error("dynamic step limit");
  return value;
}

Transform localTransform(const G4NavigationHistory& history) {
  const auto& transform=history.GetTopTransform();
  Transform local;
  local.offset=vectorOf(transform.NetTranslation());
  for (int i=0;i<3;++i) {
    G4ThreeVector axis;
    axis[i]=1;
    local.basis[i]=vectorOf(transform.TransformAxis(axis));
  }
  return local;
}

struct Exporter {
#ifdef G5_SHARED_SETUP
  bool detached=false,shadow=false;
  int world=-1;
  std::vector<Branch> route;
  std::vector<std::vector<Branch>> routes;
  std::vector<std::string> detectors;
#endif
  std::vector<Node> nodes;
  std::vector<Face> faces;
  std::vector<G4NavigationHistory> roots;
  std::map<std::string,int> types;
  std::map<int,int> regions;
  std::map<int,std::string> material;
  std::vector<double> maximum;
  int gridChecks = 0;
  int sensitive = 0;
  int unknown = 0;

  void face(double x,double y,double z,double b) {
    double scale = 1/std::sqrt(x*x+y*y+z*z);
    faces.push_back({{x*scale,y*scale,z*scale},b*scale});
  }

  Solid trapezoid(double x1,double x2,double y1,double y2,double z) {
    int start = int(faces.size());
    for (double sign : {-1.,1.}) {
      face(sign,0,(x1-x2)/(2*z),(x1+x2)/2);
      face(0,sign,(y1-y2)/(2*z),(y1+y2)/2);
      face(0,0,sign,z);
    }
    return {start,6,0};
  }

  Solid shape(G4VSolid* solid) {
    ++types[solid->GetEntityType()];
    if (auto* box=dynamic_cast<G4Box*>(solid)) {
      double x=box->GetXHalfLength(),y=box->GetYHalfLength();
      return trapezoid(x,x,y,y,box->GetZHalfLength());
    }
    if (auto* t=dynamic_cast<G4Trd*>(solid))
      return trapezoid(t->GetXHalfLength1(),t->GetXHalfLength2(),
                       t->GetYHalfLength1(),t->GetYHalfLength2(),t->GetZHalfLength());
    if (auto* p=dynamic_cast<G4Polyhedra*>(solid)) {
      if (!p->IsOpen() && p->GetNumRZCorner()==4) {
        auto c=p->GetCorner(0);
        double lo=c.r,hi=c.r,bottom=c.z,top=c.z;
        for (int i=1;i<4;++i) {
          auto v=p->GetCorner(i);
          lo=std::min(lo,v.r); hi=std::max(hi,v.r);
          bottom=std::min(bottom,v.z); top=std::max(top,v.z);
        }
        for (int i=0;i<4;++i) {
          auto v=p->GetCorner(i);
          if ((v.r!=lo && v.r!=hi) || (v.z!=bottom && v.z!=top)) return {};
        }
        int start = int(faces.size()), n=p->GetNumSide();
        face(0,0,1,top);
        face(0,0,-1,-bottom);
        const double halfAngle=std::acos(-1.)/n;
        for (double radius : {hi,lo}) {
          if (radius==0) continue;
          for (int i=0;i<n;++i) {
            double phi=p->GetStartPhi()+(2*i+1)*halfAngle;
            face(std::cos(phi),std::sin(phi),0.,radius*std::cos(halfAngle));
          }
        }
        return {start,n+2,lo>0 ? n : 0};
      }
    }
    return {};
  }

  void findRoots(G4NavigationHistory& h) {
    auto* lv=h.GetTopVolume()->GetLogicalVolume();
    if (regionIndex(lv)>=0) {
#ifdef G5_SHARED_SETUP
      if (detached) routes.push_back(route);
#endif
      roots.push_back(h);
      return;
    }
    for (std::size_t i=0;i<lv->GetNoDaughters();++i) {
      auto* v=lv->GetDaughter(i);
      if (v->IsReplicated()) throw std::runtime_error("replicated ancestor in world traversal");
      h.NewLevel(v,kNormal,v->GetCopyNo());
#ifdef G5_SHARED_SETUP
      if (detached) route.push_back({i,int(v->GetInstanceID()),int(v->GetCopyNo())});
#endif
      findRoots(h);
#ifdef G5_SHARED_SETUP
      if (detached) route.pop_back();
#endif
      h.BackLevel();
    }
  }

  void emit(G4NavigationHistory& history,int parent,int index) {
    auto* volume=history.GetTopVolume();
    auto* lv=volume->GetLogicalVolume();
    Node node{};
    node.parent=parent;
    node.physicalId=volume->GetInstanceID();
    node.copy=volume->GetCopyNo();
    node.region=regionIndex(lv);
    ++regions[node.region];
    auto* couple=lv->GetMaterialCutsCouple();
    node.couple=couple ? couple->GetIndex() : -1;
    node.plate=g5_plate_calo(lv);
    maximum.resize(nodes.size(),DBL_MAX);
    maximum[index]=stepLimit(lv);
    if (node.region>=0) {
      if (!couple) throw std::runtime_error("missing couple");
      for (int i=0;i<4;++i) {
        if (std::abs(couple->GetProductionCuts()->GetProductionCut(i)-0.7)>1.e-12)
          throw std::runtime_error("unexpected production cut");
      }
      material[node.couple]=couple->GetMaterial()->GetName();
    }
    node.solid=shape(lv->GetSolid());
    if (!node.solid.outer) ++unknown;
    node.local=localTransform(history);
#ifdef G5_SHARED_SETUP
    if (detached) detectors.resize(nodes.size());
#endif
    node.readout.collection=-1;
    if (node.region>=0 && lv->GetSensitiveDetector()) {
      G4TouchableHistory touch(history);
      auto manager=dd4hep::sim::Geant4Mapping::instance().volumeManager();
      auto id=std::uint64_t(manager.volumeID(&touch));
      double pitch[2]{};
      int axis=g5_cell_grid(lv,pitch);
      if (node.region>=4 || !axis || (id>>32)!=0 || pitch[0]<=0 || pitch[1]<=0)
        throw std::runtime_error("unsupported sensitive volume");
      node.readout={id,node.region,axis,10*pitch[0],10*pitch[1]};
#ifdef G5_SHARED_SETUP
      if (detached) detectors[index]=lv->GetSensitiveDetector()->GetName();
#endif
      auto sd = dd4hep::Detector::getInstance().sensitiveDetector(lv->GetSensitiveDetector()->GetName());
      auto segmentation = sd.readout().segmentation();
      for (int i=-1;i<=1;++i) {
        const double u = (i+0.1)*pitch[0], v = (0.25-i)*pitch[1];
        dd4hep::Position local(u,axis==1 ? v : 0.,axis==2 ? v : 0.);
        Vec global = node.local.world({10*local.x(),10*local.y(),10*local.z()});
        Step trial{{7,9,2,1,11,2},3,global,global,0.,0.125};
        Contribution out{};
        if (score(node,trial,out)!=Score::recorded ||
            out.cell!=std::uint64_t(segmentation.cellID(local,local,id)))
          throw std::runtime_error("cell mismatch");
        ++gridChecks;
      }
      ++sensitive;
    }
    node.firstChild=int(nodes.size());
    node.children=int(lv->GetNoDaughters());
    nodes[index]=node;
#ifdef G5_LIVE
#ifdef G5_SHARED_SETUP
    if (shadow) verifyPath(index,history);
    else
#endif
    registerPath(index,history);
#endif
    nodes.resize(nodes.size()+node.children);
    for (int i=0;i<node.children;++i) {
      auto* child=lv->GetDaughter(i);
      if (child->IsReplicated()) throw std::runtime_error("replicated calorimeter placement");
      history.NewLevel(child,kNormal,child->GetCopyNo());
      emit(history,index,node.firstChild+i);
      history.BackLevel();
    }
  }

  void save(const char* file) {
    G4NavigationHistory history;
    auto* tm=G4TransportationManager::GetTransportationManager();
    history.SetFirstEntry(tm->GetNavigatorForTracking()->GetWorldVolume());
#ifdef G5_SHARED_SETUP
    if (detached) world=history.GetTopVolume()->GetInstanceID();
#endif
    findRoots(history);
    nodes.resize(roots.size());
    for (std::size_t i=0;i<roots.size();++i) emit(roots[i],outside,int(i));
    for (int i=0;i<6;++i)
      if (!regions[i]) throw std::runtime_error("missing calorimeter region");
    if (sensitive==0) throw std::runtime_error("missing readout");
#ifdef G5_LIVE
    if (unknown) throw std::runtime_error("unsupported placement");
#ifdef G5_SHARED_SETUP
    if (detached) return;
#endif
    attach(nodes,faces);
    return;
#endif
    double tolerance=G4GeometryTolerance::GetInstance()->GetSurfaceTolerance();
    Header header{magic,int(nodes.size()),int(roots.size()),int(faces.size()),tolerance};
    std::ofstream stream(file,std::ios::binary);
    stream.write(reinterpret_cast<const char*>(&header),sizeof header);
    stream.write(reinterpret_cast<const char*>(nodes.data()),nodes.size()*sizeof(Node));
    stream.write(reinterpret_cast<const char*>(faces.data()),faces.size()*sizeof(Face));
    stream.close();
    if (!stream) throw std::runtime_error("geometry export failed");
    std::printf("G5_SHOWER roots=%d nodes=%d sensitive=%d unknown=%d tolerance=%.12g\n",
                header.roots,header.nodes,sensitive,unknown,tolerance);
    std::ofstream names(std::string(file)+".materials");
    for (const auto& [id,name]:material) names << id << ' ' << name << '\n';
    names.close();
    if (!names) throw std::runtime_error("material export");
    std::printf("G5_SHOWER cell_checks=%d\n",gridChecks);
    for (auto& [type,n] : types) std::printf("G5_SHOWER shape=%s count=%d\n",type.c_str(),n);
    for (auto& [id,n] : regions) std::printf("G5_SHOWER region=%d count=%d\n",id,n);
    std::set<int> active;
    for (const auto& item:material) active.insert(item.first);
    auto* deexcitation=G4LossTableManager::Instance()->AtomDeexcitation();
    std::ofstream activation(std::string(file)+".active");
    for (int mc:active) {
      bool present=deexcitation!=nullptr;
      bool fluo=present && deexcitation->IsFluoActive();
      bool enabled=present && deexcitation->CheckDeexcitationActiveRegion(mc);
      activation<<mc<<" "<<material.at(mc)<<" "<<present<<" "<<fluo<<" "<<enabled<<"\n";
    }
    activation.close();
    if (!activation) throw std::runtime_error("atomic activation");
    exportPhotons(std::string(file)+".gamma",active);
    exportRates(std::string(file)+".loss",active,maximum);
  }
};
#ifdef G5_SHARED_SETUP
#include "replay_geometry.inc"
#endif
}
void exportGeometry() {
  if (auto* name=std::getenv("G5_SHOWER_GEOMETRY")) {
#ifdef G5_SHARED_SETUP
    reuseGeometry(name);
#else
    Exporter{}.save(name);
#endif
  }
}
}
