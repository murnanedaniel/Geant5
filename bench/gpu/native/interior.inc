// Only fresh, already transported daughters with a proven leaf interior
// may reuse the touchable saved by their parent. A track on a face,
// in a parent solid or at rest always goes through SetInitialStep.
bool knownBirth(Worker& w,G4Track* t,int id) {
  if (t->GetCurrentStepNumber()!=0 || t->GetTrackStatus()!=fAlive ||
      t->GetParentID()<=0 || t->GetUserInformation() || t->GetKineticEnergy()<=0 ||
      id<0 || id>=int(w.nodes.size()) || t->GetTouchable()!=w.touch.at(id)()) return false;
  const auto& v=w.nodes[id];
  if (v.children || v.solid.outer!=6 || v.solid.inner) return false;
  auto x=t->GetPosition()/CLHEP::mm;
  Vec local=v.local.point({x.x(),x.y(),x.z()});
  for (int i=0;i<6;++i) {
    auto& face=w.faces[v.solid.first+i];
    if (!(face.bound-dot(face.normal,local)>1.e-5)) return false;
  }
  return true;
}
bool interior(Worker& w,G4Track* t,int id) {
  if (!knownBirth(w,t,id)) return false;
  ++w.stats.interior;
  if (w.verifyBirth) {
    if (w.birth.track) fail("unsettled birth check");
    w.birth={t,id,t->GetPosition(),t->GetMomentumDirection(),t->GetKineticEnergy()};
    return false;
  }
  t->SetVertexPosition(t->GetPosition());
  t->SetVertexMomentumDirection(t->GetMomentumDirection());
  t->SetVertexKineticEnergy(t->GetKineticEnergy());
  t->SetLogicalVolumeAtVertex(t->GetVolume()->GetLogicalVolume());
  t->SetNextTouchableHandle(t->GetTouchableHandle());
  if (!consume(w,t)) fail("interior child not consumed");
  return true;
}

void checkBirth(Worker& w,G4Track* t) {
  auto& b=w.birth;
  if (!b.track) return;
  if (t!=b.track || b.id!=w.placement(t->GetTouchable()) ||
      b.id!=w.placement(t->GetNextTouchable()) || b.pos!=t->GetVertexPosition() ||
      b.dir!=t->GetVertexMomentumDirection() || b.energy!=t->GetVertexKineticEnergy() ||
      t->GetLogicalVolumeAtVertex()!=t->GetVolume()->GetLogicalVolume() ||
      b.pos!=t->GetPosition() || b.dir!=t->GetMomentumDirection() ||
      b.energy!=t->GetKineticEnergy() || t->GetTrackStatus()!=fAlive)
    fail("interior differs from Geant4");
  b.track=nullptr;
}
