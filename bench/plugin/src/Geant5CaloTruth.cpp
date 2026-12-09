// User particle handler with a truth record that stops at the calorimeter entry (PI decision 0009).
//
// The keep rule is that of Geant4FullTruthParticleHandler of the colliderml DD4hep fork, with one more rule in
// front for particles that Geant4 made outside the entry cylinder (r <= CaloEntry_Rmax, |z| <= CaloEntry_Zmax):
//   CaloBorn = "all"          no further rule: the record of the fork's handler
//   CaloBorn = "backscatter"  kept only if it left a hit in a tracker-type detector and ended inside the cylinder
//                             (the rule of DD4hep's Geant4TCUserParticleHandler for back-scattered particles)
//   CaloBorn = "none"         not kept
// The hits of a particle that is not kept go to its nearest kept ancestor (Geant4ParticleHandler does this).
// Particles of the generator record are always kept.
#include <DD4hep/Primitives.h>
#include <DDG4/Factories.h>
#include <DDG4/Geant4Particle.h>
#include <DDG4/Geant4UserParticleHandler.h>

#include <G4Event.hh>
#include <G4Track.hh>

#include <cmath>
#include <string>

namespace dd4hep::sim {

class G5CaloTruthHandler : public Geant4UserParticleHandler {
  double m_zMin{-1e100}, m_zMax{1e100}, m_r{1e100};
  double m_entryR{1250.}, m_entryZ{3200.};
  std::string m_caloBorn{"none"};
  int m_mode{-1};

  bool inTracker(double r, double z) const {
    const double zmin = (m_zMin == -1e100) ? -m_zMax : m_zMin;
    return r <= m_r && z >= zmin && z <= m_zMax;
  }
  bool beforeCalo(double r, double z) const { return r <= m_entryR && std::abs(z) <= m_entryZ; }

public:
  G5CaloTruthHandler(Geant4Context* c, const std::string& n) : Geant4UserParticleHandler(c, n) {
    declareProperty("TrackingVolume_Zmin", m_zMin);
    declareProperty("TrackingVolume_Zmax", m_zMax);
    declareProperty("TrackingVolume_Rmax", m_r);
    declareProperty("CaloEntry_Rmax", m_entryR);
    declareProperty("CaloEntry_Zmax", m_entryZ);
    declareProperty("CaloBorn", m_caloBorn);
  }

  void begin(const G4Event*) override {
    if (m_mode >= 0) return;
    if (m_caloBorn == "all") m_mode = 0;
    else if (m_caloBorn == "backscatter") m_mode = 1;
    else if (m_caloBorn == "none") m_mode = 2;
    else except("CaloBorn must be all, backscatter or none, not '%s'", m_caloBorn.c_str());
    always("CaloBorn=%s, entry cylinder r %g mm, |z| %g mm", m_caloBorn.c_str(), m_entryR, m_entryZ);
  }
  void begin(const G4Track* t, Particle& p) override { Geant4UserParticleHandler::begin(t, p); }
  void end(const G4Event*) override {}

  void end(const G4Track*, Particle& p) override {
    dd4hep::detail::ReferenceBitMask<int> reason(p.reason), status(p.status);
    if (reason.isSet(G4PARTICLE_PRIMARY) || reason.isSet(G4PARTICLE_KEEP_ALWAYS)) return;

    const double rp = std::sqrt(p.vsx * p.vsx + p.vsy * p.vsy), re = std::sqrt(p.vex * p.vex + p.vey * p.vey);
    const bool born = inTracker(rp, p.vsz), ended = inTracker(re, p.vez);
    const bool endedInCalo = !ended && !status.isSet(G4PARTICLE_SIM_LEFT_DETECTOR);
    const bool trackerHit = reason.isSet(G4PARTICLE_CREATED_TRACKER_HIT);
    const bool caloHit = reason.isSet(G4PARTICLE_CREATED_CALORIMETER_HIT);
    const bool energetic = reason.isSet(G4PARTICLE_ABOVE_ENERGY_THRESHOLD);

    bool keep;
    if (born) keep = trackerHit || caloHit || energetic;
    else if (endedInCalo) keep = (energetic && caloHit) || trackerHit;
    else keep = trackerHit;
    if (keep && m_mode > 0 && !beforeCalo(rp, p.vsz))
      keep = m_mode == 1 && trackerHit && beforeCalo(re, p.vez);
    if (!keep) p.reason = 0;

    // Status bits as in setSimulatorStatus of DD4hep's Geant4UserParticleHandlerHelper.
    if (ended) status.set(G4PARTICLE_SIM_DECAY_TRACKER);
    else if (!status.isSet(G4PARTICLE_SIM_LEFT_DETECTOR)) status.set(G4PARTICLE_SIM_DECAY_CALO);
    if (!born && ended) status.set(G4PARTICLE_SIM_BACKSCATTER);
  }
};

}  // namespace dd4hep::sim

DECLARE_GEANT4ACTION_NS(dd4hep::sim, G5CaloTruthHandler)
