// This file is included inside the geometry exporter's private namespace.
// Retain only integer routes and ordinary data. In particular no histories,
// physical volume pointers or Geant4 allocation can cross a worker boundary.
struct GeometryPlan {
  int world=-1;
  std::vector<std::vector<Branch>> routes;
  std::vector<Node> nodes;
  std::vector<Face> faces;
  std::vector<double> limits;
  std::vector<std::string> detectors;

  void build() {
    Exporter source;
    source.detached=true;
    source.save(nullptr);
    world=source.world;
    routes=std::move(source.routes);
    nodes=std::move(source.nodes);
    faces=std::move(source.faces);
    limits=std::move(source.maximum);
    detectors=std::move(source.detectors);
    if (routes.size()!=source.roots.size() || limits.size()!=nodes.size() || detectors.size()!=nodes.size())
      throw std::runtime_error("incomplete geometry plan");
  }

  // Keep all thread-local checks of geometry, material cuts, user limits,
  // detector identity, pitch, detector volume number and physical route.
  // The first export already proved the segmentation for this detector.
  void visit(G4NavigationHistory& history,int parent,int index,Exporter& shapes) const {
    auto* volume=history.GetTopVolume();
    auto* lv=volume->GetLogicalVolume();
    const auto& node=nodes.at(index);
    auto* couple=lv->GetMaterialCutsCouple();
    if (node.parent!=parent || node.physicalId!=volume->GetInstanceID() ||
        node.copy!=volume->GetCopyNo() || node.region!=regionIndex(lv) ||
        node.couple!=(couple ? couple->GetIndex() : -1) || node.plate!=g5_plate_calo(lv) ||
        node.children!=int(lv->GetNoDaughters()))
      throw std::runtime_error("changed worker placement");
    if (node.region>=0) {
      if (!couple) throw std::runtime_error("missing worker couple");
      for (int i=0;i<4;++i)
        if (std::abs(couple->GetProductionCuts()->GetProductionCut(i)-0.7)>1.e-12)
          throw std::runtime_error("unexpected worker cut");
    }
    if (stepLimit(lv)!=limits.at(index)) throw std::runtime_error("changed worker step limit");
    auto transform=localTransform(history);
    if (std::memcmp(&transform,&node.local,sizeof transform)) throw std::runtime_error("changed transform");
    const auto solid=shapes.shape(lv->GetSolid());
    if (solid.first!=node.solid.first || solid.outer!=node.solid.outer || solid.inner!=node.solid.inner)
      throw std::runtime_error("changed worker shape");
    auto* sd=node.region>=0 ? lv->GetSensitiveDetector() : nullptr;
    if (bool(sd)!=(node.readout.collection>=0)) throw std::runtime_error("changed detector coverage");
    if (sd) {
      double pitch[2]{};
      int axis=g5_cell_grid(lv,pitch);
      G4TouchableHistory touch(history);
      auto manager=dd4hep::sim::Geant4Mapping::instance().volumeManager();
      if (detectors.at(index)!=sd->GetName() || axis!=node.readout.axis ||
          10*pitch[0]!=node.readout.pitchX || 10*pitch[1]!=node.readout.pitchV ||
          std::uint64_t(manager.volumeID(&touch))!=node.readout.volume)
        throw std::runtime_error("changed worker readout");
    }
    registerPath(index,history);
    for (int i=0;i<node.children;++i) {
      auto* child=lv->GetDaughter(i);
      if (child->IsReplicated()) throw std::runtime_error("replicated worker placement");
      history.NewLevel(child,kNormal,child->GetCopyNo());
      visit(history,index,node.firstChild+i,shapes);
      history.BackLevel();
    }
  }

  void replay() const {
    auto* tm=G4TransportationManager::GetTransportationManager();
    auto* top=tm->GetNavigatorForTracking()->GetWorldVolume();
    if (!top || top->GetInstanceID()!=world) throw std::runtime_error("different worker world");
    Exporter shapes;
    shapes.faces.reserve(faces.size());
    for (int k=0;k<int(routes.size());++k) {
      G4NavigationHistory history;
      history.SetFirstEntry(top);
      for (const auto& part:routes[k]) {
        auto* mother=history.GetTopVolume()->GetLogicalVolume();
        if (regionIndex(mother)>=0 || part.ordinal>=mother->GetNoDaughters())
          throw std::runtime_error("changed worker root");
        auto* v=mother->GetDaughter(part.ordinal);
        if (v->IsReplicated() || v->GetInstanceID()!=part.id || v->GetCopyNo()!=part.copy)
          throw std::runtime_error("changed worker ancestor");
        history.NewLevel(v,kNormal,v->GetCopyNo());
      }
      visit(history,outside,k,shapes);
    }
    if (shapes.faces.size()!=faces.size() ||
        std::memcmp(shapes.faces.data(),faces.data(),faces.size()*sizeof(Face)))
      throw std::runtime_error("changed worker surfaces");
  }

  void shadow() const {
    Exporter full;
    full.detached=true;
    full.shadow=true;
    full.save(nullptr);
    if (full.nodes.size()!=nodes.size() || full.roots.size()!=routes.size() ||
        full.maximum!=limits || full.detectors!=detectors || full.faces.size()!=faces.size() ||
        std::memcmp(full.faces.data(),faces.data(),faces.size()*sizeof(Face)))
      throw std::runtime_error("inconsistent independent geometry export");
    for (std::size_t i=0;i<nodes.size();++i) {
      const auto& a=nodes[i];
      const auto& b=full.nodes[i];
      if (std::memcmp(&a.local,&b.local,sizeof a.local) ||
          a.solid.first!=b.solid.first || a.solid.outer!=b.solid.outer || a.solid.inner!=b.solid.inner ||
          a.readout.volume!=b.readout.volume || a.readout.collection!=b.readout.collection ||
          a.readout.axis!=b.readout.axis || a.readout.pitchX!=b.readout.pitchX ||
          a.readout.pitchV!=b.readout.pitchV || a.parent!=b.parent || a.firstChild!=b.firstChild ||
          a.children!=b.children || a.physicalId!=b.physicalId || a.copy!=b.copy ||
          a.region!=b.region || a.couple!=b.couple || a.plate!=b.plate)
        throw std::runtime_error("worker node mismatch "+std::to_string(i));
    }
  }
};

void reuseGeometry(const char* file) {
  static std::once_flag once;
  static GeometryPlan plan;
  auto begin=setup::Clock::now();
  if (setup::mode()==setup::Mode::ordinary) {
    Exporter full;
    full.save(file);
    std::printf("G5_SETUP_EXPORT mode=ordinary owner=0 nodes=%zu total_ms=%.6f\n",
                full.nodes.size(),setup::ms(begin));
    return;
  }
  bool owner=false;
  std::call_once(once,[&] { plan.build(); owner=true; });
  double wait=setup::ms(begin);
  if (!owner) plan.replay();
  double ready=setup::ms(begin);
  if (setup::mode()==setup::Mode::shadow) plan.shadow();
  double checked=setup::ms(begin);
  attach(plan.nodes,plan.faces);
  std::printf("G5_SETUP_EXPORT mode=%s owner=%d nodes=%zu plan_ms=%.6f replay_ms=%.6f shadow_ms=%.6f total_ms=%.6f\n",
              setup::label(),int(owner),plan.nodes.size(),wait,ready-wait,checked-ready,setup::ms(begin));
}
