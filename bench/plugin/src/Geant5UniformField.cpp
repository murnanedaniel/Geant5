// Uniform field manager for subdetectors inside the constant part of the solenoid field (WP9).
//
// DD4hep answers every field call through its overlay of field objects. In the ODD tracker
// the result is one constant vector. G5UniformFieldRunAction gives every daughter of the
// world whose logical volume name starts with one of the prefixes in "Prefixes" a field
// manager of its own, for it and all its daughters, with a G4UniformMagField of that vector
// and the stepper named by "Stepper":
//   rk4    G4ClassicalRK4, the stepper of the production configuration: same algorithm,
//          cheaper field
//   helix  G4ExactHelixStepper: the analytic solution in a uniform field, with the chord
//          distance of G5HelixStepper below
//   dopri  G4DormandPrince745: embedded fifth-order method, fewer field calls per step
// The accuracy parameters are copied from the global field manager. The minimum step and the
// chord distance are properties, with the ddsim defaults.
//
// Guard: the action samples "Samples" points on the surface of the volume's solid and reads
// the global field there. If every point gives exactly the same non-zero vector, the volume is
// taken; otherwise its daughters are tried (a tenth of the points each), down to "MaxDepth"
// levels. A subtree that shares a logical volume with a part outside is refused. Field managers are
// thread-local, so the action runs at the start of the run in every worker thread.

#include <DDG4/Factories.h>
#include <DDG4/Geant4RunAction.h>

#include <G4AffineTransform.hh>
#include <G4ChordFinder.hh>
#include <G4ClassicalRK4.hh>
#include <G4DormandPrince745.hh>
#include <G4ExactHelixStepper.hh>
#include <G4Field.hh>
#include <G4FieldManager.hh>
#include <G4LogicalVolume.hh>
#include <G4Mag_UsualEqRhs.hh>
#include <G4Navigator.hh>
#include <G4TransportationManager.hh>
#include <G4UniformMagField.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VSolid.hh>
#include <Randomize.hh>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace dd4hep {
  namespace sim {

    // For a step of more than one turn G4ExactHelixStepper gives the helix diameter as chord
    // distance, whatever the step. If the diameter is just above the allowed chord distance, the
    // chord search then shortens the step by about 2% per trial, ends after 75 trials without a
    // valid step, and Geant4 aborts in G4PropagatorInField (GeomNav0003). Here the distance grows
    // with the square of the angle beyond one turn, so the search reaches one turn in a few
    // trials. A helix whose diameter is within the allowed distance is not changed.
    class G5HelixStepper : public G4ExactHelixStepper {
      double m_deltaChord;

    public:
      G5HelixStepper(G4Mag_EqRhs* eq, double deltaChord) : G4ExactHelixStepper(eq), m_deltaChord(deltaChord) {}
      G4double DistChord() const override {
        const double d = G4ExactHelixStepper::DistChord();
        const double turns = GetAngCurve() / CLHEP::twopi;
        return (turns > 1.0 && d >= m_deltaChord) ? d * turns * turns : d;
      }
    };

    class G5UniformFieldRunAction : public Geant4RunAction {
      std::vector<std::string> m_prefixes;
      std::string m_stepper = "rk4";
      int m_samples = 20000;
      int m_maxDepth = 2;
      double m_minStep = 0.01;     // mm
      double m_deltaChord = 0.25;  // mm

      G4FieldManager* makeManager(const G4ThreeVector& b, const G4FieldManager* global) const {
        auto* field = new G4UniformMagField(b);
        auto* eq = new G4Mag_UsualEqRhs(field);
        G4MagIntegratorStepper* st = nullptr;
        if (m_stepper == "rk4") st = new G4ClassicalRK4(eq);
        else if (m_stepper == "helix") st = new G5HelixStepper(eq, m_deltaChord);
        else if (m_stepper == "dopri") st = new G4DormandPrince745(eq);
        else throw std::runtime_error("G5UniformFieldRunAction: unknown Stepper " + m_stepper);
        auto* chord = new G4ChordFinder(field, m_minStep, st);
        chord->SetDeltaChord(m_deltaChord);
        auto* fm = new G4FieldManager(field, chord);
        fm->SetDeltaOneStep(global->GetDeltaOneStep());
        fm->SetDeltaIntersection(global->GetDeltaIntersection());
        fm->SetMaximumEpsilonStep(global->GetMaximumEpsilonStep());
        fm->SetMinimumEpsilonStep(global->GetMinimumEpsilonStep());
        return fm;
      }

      struct Survey {
        const G4Field* field = nullptr;
        G4ThreeVector value;
        bool haveValue = false;
        std::map<G4LogicalVolume*, std::pair<double, double>> accepted;  // subtree root: max r, max |z|
        std::set<const G4LogicalVolume*> excluded;                      // placed outside every accepted subtree
        std::set<const G4LogicalVolume*> closed;                        // excluded with everything below
        size_t rejected = 0;
      };

      // Excludes a whole subtree. A volume can be in "excluded" without its daughters, so the subtrees that are done
      // have a set of their own.
      static void markAll(const G4LogicalVolume* lv, Survey& sv) {
        if (!sv.closed.insert(lv).second) return;
        sv.excluded.insert(lv);
        for (size_t i = 0; i < lv->GetNoDaughters(); ++i) markAll(lv->GetDaughter(i)->GetLogicalVolume(), sv);
      }
      static bool anyExcluded(const G4LogicalVolume* lv, const std::set<const G4LogicalVolume*>& ex) {
        if (ex.count(lv)) return true;
        for (size_t i = 0; i < lv->GetNoDaughters(); ++i)
          if (anyExcluded(lv->GetDaughter(i)->GetLogicalVolume(), ex)) return true;
        return false;
      }

      // Accepts a placement if all sampled surface points see the same non-zero field; otherwise
      // tries its daughters, down to MaxDepth levels.
      void survey(G4VPhysicalVolume* pv, const G4AffineTransform& motherToWorld, int depth, Survey& sv) const {
        G4LogicalVolume* lv = pv->GetLogicalVolume();
        const G4AffineTransform toWorld = G4AffineTransform(pv->GetRotation(), pv->GetTranslation()) * motherToWorld;
        bool uniform = true;
        double maxR = 0.0, maxAbsZ = 0.0;
        for (int s = 0; s < (depth ? m_samples / 10 : m_samples) && uniform; ++s) {
          const G4ThreeVector g = toWorld.TransformPoint(lv->GetSolid()->GetPointOnSurface());
          const double pt[4] = {g.x(), g.y(), g.z(), 0.0};
          double b[6] = {0, 0, 0, 0, 0, 0};
          sv.field->GetFieldValue(pt, b);
          const G4ThreeVector v(b[0], b[1], b[2]);
          if (v.mag2() == 0.0) uniform = false;
          else if (!sv.haveValue) { sv.value = v; sv.haveValue = true; }
          else if (v != sv.value) uniform = false;
          maxR = std::max(maxR, g.perp());
          maxAbsZ = std::max(maxAbsZ, std::abs(g.z()));
        }
        if (uniform) {
          auto& e = sv.accepted[lv];
          e.first = std::max(e.first, maxR);
          e.second = std::max(e.second, maxAbsZ);
          return;
        }
        ++sv.rejected;
        sv.excluded.insert(lv);
        if (depth >= m_maxDepth) { markAll(lv, sv); return; }
        for (size_t i = 0; i < lv->GetNoDaughters(); ++i) survey(lv->GetDaughter(i), toWorld, depth + 1, sv);
      }

    public:
      G5UniformFieldRunAction(Geant4Context* ctx, const std::string& name) : Geant4RunAction(ctx, name) {
        declareProperty("Prefixes", m_prefixes);
        declareProperty("Stepper", m_stepper);
        declareProperty("Samples", m_samples);
        declareProperty("MaxDepth", m_maxDepth);
        declareProperty("MinStep", m_minStep);
        declareProperty("DeltaChord", m_deltaChord);
      }

      void begin(const G4Run*) override {
        G4TransportationManager* tm = G4TransportationManager::GetTransportationManager();
        G4VPhysicalVolume* world = tm->GetNavigatorForTracking()->GetWorldVolume();
        G4FieldManager* gfm = tm->GetFieldManager();
        const G4Field* field = gfm ? gfm->GetDetectorField() : nullptr;
        if (!world || !field) {
          std::printf("G5_UNIFORM no world or no global field; nothing changed\n");
          return;
        }
        const std::vector<unsigned long> engineState = G4Random::getTheEngine()->put();
        Survey sv;
        sv.field = field;
        G4LogicalVolume* wlv = world->GetLogicalVolume();
        for (size_t i = 0; i < wlv->GetNoDaughters(); ++i) {
          G4VPhysicalVolume* pv = wlv->GetDaughter(i);
          const std::string n = pv->GetLogicalVolume()->GetName();
          bool match = false;
          for (const auto& p : m_prefixes)
            if (n.rfind(p, 0) == 0) match = true;
          if (match) survey(pv, G4AffineTransform(), 0, sv);
          else markAll(pv->GetLogicalVolume(), sv);
        }
        // A logical volume can be placed both inside and outside the uniform part. A subtree is
        // used only if none of its logical volumes is also placed outside an accepted subtree.
        G4FieldManager* fm = nullptr;
        size_t nset = 0, nshared = 0;
        double maxR = 0.0, maxAbsZ = 0.0;
        for (auto& [lv, ext] : sv.accepted) {
          if (sv.excluded.count(lv) || anyExcluded(lv, sv.excluded)) {
            ++nshared;
            continue;
          }
          if (!fm) fm = makeManager(sv.value, gfm);
          lv->SetFieldManager(fm, true);
          ++nset;
          maxR = std::max(maxR, ext.first);
          maxAbsZ = std::max(maxAbsZ, ext.second);
        }
        std::printf("G5_UNIFORM set %zu subtrees, stepper %s, B (%.9g %.9g %.9g) T, max r %.1f mm, max |z| %.1f mm; "
                    "%zu subtrees refused (shared with volumes outside), %zu placements not uniform\n",
                    nset, m_stepper.c_str(), sv.value.x() * 1e3, sv.value.y() * 1e3, sv.value.z() * 1e3, maxR, maxAbsZ,
                    nshared, sv.rejected);
        G4Random::getTheEngine()->get(engineState);
      }
    };

  }  // namespace sim
}  // namespace dd4hep

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5UniformFieldRunAction)
