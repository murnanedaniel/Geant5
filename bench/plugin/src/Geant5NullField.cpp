// Null field manager for subdetectors that lie where the magnetic field is zero (WP9).
//
// G4Transportation propagates a charged track with the field propagator (Runge-Kutta
// integration, chord finder, field calls) whenever the track's volume has a field manager
// with a field, whatever the value of that field. With a field manager that has no field,
// it uses the linear navigator instead. The ODD solenoid field of DD4hep is zero
// outside r = 1200 mm and |z| = 3000 mm, where the calorimeters are.
//
// G5NullFieldRunAction gives every daughter of the world whose logical volume name starts with one of
// the prefixes in the property "Prefixes" a field manager without a field, for it and all
// its daughters. Field managers of logical volumes are thread-local, so the action runs at
// the start of the run in every worker thread.
//
// Guard: before it changes a volume, the action samples "Samples" points on the surface of
// the volume's solid, places them in the world frame and reads the global field there. If
// any point has a non-zero field, the volume is left unchanged and the action prints a
// warning. The surface of an envelope is the part closest to the field, but the check is a
// sample, not a proof. A field manager belongs to a logical volume and so to all its placements.
// A volume is therefore also left unchanged if it, or any volume below it, is placed outside the
// accepted subtrees as well, or if a volume below it has a field manager of its own.
// The line "G5_NULLFIELD done" ends the list of each thread.

#include <DDG4/Factories.h>
#include <DDG4/Geant4RunAction.h>

#include <G4AffineTransform.hh>
#include <G4Field.hh>
#include <G4FieldManager.hh>
#include <G4LogicalVolume.hh>
#include <G4Navigator.hh>
#include <G4TransportationManager.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VSolid.hh>

#include <Randomize.hh>

#include <cmath>
#include <cstdio>
#include <set>
#include <string>
#include <vector>

namespace dd4hep {
  namespace sim {

    class G5NullFieldRunAction : public Geant4RunAction {
      std::vector<std::string> m_prefixes;
      int m_samples = 20000;

      using Volumes = std::set<const G4LogicalVolume*>;
      static void markAll(const G4LogicalVolume* lv, Volumes& out) {
        if (!out.insert(lv).second) return;
        for (size_t i = 0; i < lv->GetNoDaughters(); ++i) markAll(lv->GetDaughter(i)->GetLogicalVolume(), out);
      }

    public:
      G5NullFieldRunAction(Geant4Context* ctx, const std::string& name) : Geant4RunAction(ctx, name) {
        declareProperty("Prefixes", m_prefixes);
        declareProperty("Samples", m_samples);
      }

      void begin(const G4Run*) override {
        G4TransportationManager* tm = G4TransportationManager::GetTransportationManager();
        G4VPhysicalVolume* world = tm->GetNavigatorForTracking()->GetWorldVolume();
        G4FieldManager* gfm = tm->GetFieldManager();
        const G4Field* field = gfm ? gfm->GetDetectorField() : nullptr;
        if (!world || !field) {
          std::printf("G5_NULLFIELD no world or no global field; nothing changed\n");
          return;
        }
        // The surface sampling draws random numbers; the engine state is restored afterwards
        // so that the run starts from the state it would have had without this action.
        const std::vector<unsigned long> engineState = G4Random::getTheEngine()->put();
        std::vector<std::pair<G4LogicalVolume*, std::string>> accepted;  // placement by placement, with its message
        Volumes outside;                                                 // every volume placed outside the accepted ones
        size_t nset = 0, nskip = 0;
        G4LogicalVolume* wlv = world->GetLogicalVolume();
        for (size_t i = 0; i < wlv->GetNoDaughters(); ++i) {
          G4VPhysicalVolume* pv = wlv->GetDaughter(i);
          // Physical names of assembly imprints carry a prefix ("AV_3134!ECal_3#3!ECalBarrel_0#0"),
          // so the prefixes are matched against the logical volume name ("ECalBarrel").
          const std::string n = pv->GetLogicalVolume()->GetName();
          bool match = false;
          for (const auto& p : m_prefixes)
            if (n.rfind(p, 0) == 0) match = true;
          if (!match) {
            markAll(pv->GetLogicalVolume(), outside);
            continue;
          }
          G4LogicalVolume* lv = pv->GetLogicalVolume();
          const G4AffineTransform toWorld(pv->GetRotation(), pv->GetTranslation());
          int nonzero = 0;
          double maxB = 0.0, minR = 1e30, minAbsZ = 1e30;
          for (int s = 0; s < m_samples; ++s) {
            G4ThreeVector local = lv->GetSolid()->GetPointOnSurface();
            G4ThreeVector g = toWorld.TransformPoint(local);
            const double pt[4] = {g.x(), g.y(), g.z(), 0.0};
            double b[6] = {0, 0, 0, 0, 0, 0};
            field->GetFieldValue(pt, b);
            const double mag = std::sqrt(b[0] * b[0] + b[1] * b[1] + b[2] * b[2]);
            if (mag != 0.0) ++nonzero;
            if (mag > maxB) maxB = mag;
            if (g.perp() < minR) minR = g.perp();
            if (std::abs(g.z()) < minAbsZ) minAbsZ = std::abs(g.z());
          }
          if (nonzero) {
            std::printf("G5_NULLFIELD skip %s: %d of %d surface points have a field (max %.3g); left unchanged\n", n.c_str(),
                        nonzero, m_samples, maxB);
            markAll(lv, outside);
            ++nskip;
            continue;
          }
          char text[256];
          std::snprintf(text, sizeof text, "%s (logical %s): %d surface points with zero field, min r %.1f mm, min |z| %.1f mm",
                        n.c_str(), lv->GetName().c_str(), m_samples, minR, minAbsZ);
          accepted.emplace_back(lv, text);
        }
        // All checks come before the first change, since a change also reaches the other placements.
        std::vector<bool> use;
        for (const auto& a : accepted) {
          Volumes inside;
          markAll(a.first, inside);
          size_t shared = 0, managed = 0;
          for (const auto* v : inside) {
            shared += outside.count(v);
            managed += v->GetFieldManager() != nullptr;
          }
          use.push_back(!shared && !managed);
          if (!use.back())
            std::printf("G5_NULLFIELD skip %s: %zu volumes also placed outside, %zu with a field manager; left unchanged\n",
                        a.first->GetName().c_str(), shared, managed);
        }
        auto* nullFm = new G4FieldManager();  // no field: linear propagation
        for (size_t i = 0; i < accepted.size(); ++i) {
          if (!use[i]) {
            ++nskip;
            continue;
          }
          accepted[i].first->SetFieldManager(nullFm, true);
          ++nset;
          std::printf("G5_NULLFIELD set %s\n", accepted[i].second.c_str());
        }
        std::printf("G5_NULLFIELD done: %zu placements set, %zu skipped\n", nset, nskip);
        G4Random::getTheEngine()->get(engineState);
      }
    };

  }  // namespace sim
}  // namespace dd4hep

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5NullFieldRunAction)
