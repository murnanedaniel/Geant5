// Only the common recorded EM steps are candidates. The named readouts
// have the checked Cartesian XY or XZ grid, a zero offset, and two signed
// 16-bit coordinates. Every new receiver is primed using DDG4 itself.
struct HitRoute {
  odd::hitroute::Receipt* slot=nullptr;
  int mode=0;

  void open() {
    auto* setting=std::getenv("G5_HIT_ROUTE_MODE");
    if (setting && !std::strcmp(setting,"check")) mode=2;
    else if (setting && !std::strcmp(setting,"use")) mode=1;
    else if (setting) fail("invalid cell lookup mode");
    auto lookup=reinterpret_cast<odd::hitroute::Lookup>(dlsym(RTLD_DEFAULT,"g5_cell_lease"));
    if (bool(lookup)!=bool(mode)) fail("cell lookup preload and mode differ");
    if (lookup) slot=lookup();
    if (mode && (!slot || slot->step)) fail("busy cell lookup");
  }

  static bool inside(double local,double pitch,unsigned bits) {
    int bin=int(bits&65535u);
    if (bin>=32768) bin-=65536;
    // Compare coordinates using Geant4's actual pre-step transform.
    // Restrict to ODD scales. Stay well away from a cell face where
    // converting the grid and midpoint between mm and cm could change
    // the integer bin. The fallback has no tolerance or snapping.
    return pitch>=0.01 && pitch<=1000. && std::abs(local)<1.e5 &&
           std::abs(local-bin*pitch)<0.5*pitch-1.e-6;
  }

  bool eligible(G4Step& step,const Node& n,const Contribution& hit) const {
    auto* pre=step.GetPreStepPoint();
    auto* post=step.GetPostStepPoint();
    auto* t=pre->GetTouchable();
    auto& grid=n.readout;
    if (!t || !t->GetHistory() || hit.collection<0 || hit.collection>=4 ||
        hit.collection!=grid.collection || !hit.cell || (hit.cell&0xffffffffull)!=grid.volume ||
        (grid.axis!=1 && grid.axis!=2)) return false;
    auto point=(pre->GetPosition()+post->GetPosition())*0.5;
    auto local=t->GetHistory()->GetTopTransform().TransformPoint(point);
    return inside(local.x(),grid.pitchX,unsigned(hit.cell>>32)) &&
           inside(grid.axis==1 ? local.y() : local.z(),grid.pitchV,unsigned(hit.cell>>48));
  }

  void deliver(G4VSensitiveDetector* sd,G4Step& step,const Node& n,
               const Contribution& hit,Summary& stats,bool same) {
    if (!slot || !same || !eligible(step,n,hit)) {
      ++stats.delegated;
      sd->Hit(&step);
      return;
    }
    if (slot->step) fail("nested cell callback");
    *slot={&step,sd,hit.cell,hit.collection,mode==2,false,false,false};
    try {
      sd->Hit(&step);
    } catch (...) {
      slot->step=nullptr;
      throw;
    }
    slot->step=nullptr;
    if (slot->different || (mode==2 && slot->used && !slot->checked))
      fail("DDG4 disagrees with routed cell");
    // A DDG4 filter may legitimately decline a deposit before cell lookup.
    if (!slot->used) ++stats.delegated;
    else {
      ++stats.routed;
      if (slot->checked) ++stats.compared;
      auto track=std::uint64_t(unsigned(step.GetTrack()->GetTrackID()));
      stats.routeOrder=(stats.routeOrder^hit.cell^track^(hit.step<<32))*0x9e3779b97f4a7c15ull;
    }
  }
};
