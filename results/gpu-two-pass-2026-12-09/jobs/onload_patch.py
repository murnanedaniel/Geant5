"""Photonuclear hand-back for Celeritas 0.7.1: the device samples the interaction, Geant4 makes the final state."""
import sys
r = sys.argv[1] + '/src/celeritas/'


def edit(name, pairs):
    s = open(r + name).read()
    for a, b in pairs:
        assert s.count(a) == 1, (name, s.count(a), a[:80])
        s = s.replace(a, b)
    open(r + name, 'w').write(s)


# 1. Build the process when asked for
edit('setup/Problem.cc', [('''    CELER_VALIDATE(!result.empty(),
                   << "no supported physics processes were found");
''', '''    // Geant5 patch: gamma-nuclear interactions, finished by Geant4 on the host
    if (char const* v = std::getenv("G5_CELER_GAMMA_NUCLEAR"); v && *v == '1')
    {
        result.push_back(build_process(ImportProcessClass::gamma_nuclear));
    }

    CELER_VALIDATE(!result.empty(),
                   << "no supported physics processes were found");
'''), ('#include "Problem.hh"\n', '#include "Problem.hh"\n\n#include <cstdlib>\n')])

# 2. The photon ends at the interaction point and keeps its energy and direction
edit('phys/InteractionApplier.hh', [('''    else if (!result.changed())
    {
        return;
    }
''', '''    else if (!result.changed())
    {
        return;
    }
    else if (result.action == Interaction::Action::onloaded)
    {
        // Geant5 patch: the step gatherer sends the track to the host
        sim.status(TrackStatus::killed);
        return;
    }
''')])

# 3. The step gatherer sends it under a reserved detector ID, from any volume
edit('user/StepData.hh', [('''    //! Per-state volume instance size if volume_instance_ids selected
    size_type num_volume_levels{0};

    //// METHODS ////

    //! Whether the data is assigned
    explicit CELER_FUNCTION operator bool() const
    {
        return static_cast<bool>(selection);
''', '''    //! Per-state volume instance size if volume_instance_ids selected
    size_type num_volume_levels{0};

    //! Geant5 patch: interaction that Geant4 finishes, and its reserved ID
    ActionId onload_action;
    DetectorId onload_detector;

    //// METHODS ////

    //! Whether the data is assigned
    explicit CELER_FUNCTION operator bool() const
    {
        return static_cast<bool>(selection);
'''), ('''        num_volume_levels = other.num_volume_levels;
        return *this;
    }
};
''', '''        num_volume_levels = other.num_volume_levels;
        onload_action = other.onload_action;
        onload_detector = other.onload_detector;
        return *this;
    }
};
''')])
edit('user/detail/StepGatherExecutor.hh', [('''    if (!this->params.detector.empty())
    {
        // Apply detector filter at beginning''', '''    if constexpr (P == StepPoint::post)
    {
        // Geant5 patch: a track that Geant4 finishes, in any volume
        auto const sim = track.sim();
        if (this->params.onload_action && this->params.onload_detector
            && sim.status() == TrackStatus::killed
            && sim.post_step_action() == this->params.onload_action)
        {
            this->state.data.detector_id[track.track_slot_id()]
                = this->params.onload_detector;
            this->fill(track);
            return;
        }
    }

    if (!this->params.detector.empty())
    {
        // Apply detector filter at beginning''')])
edit('user/detail/StepParams.hh', [('''               VecInterface const& interfaces);
''', '''               VecInterface const& interfaces,
               ActionId onload_action = {});
''')])
edit('user/detail/StepParams.cc', [('''                       VecInterface const& callbacks)
''', '''                       VecInterface const& callbacks,
                       ActionId onload_action)
'''), ('''            CELER_ASSERT(!host_data.detector.empty());
''', '''            CELER_ASSERT(!host_data.detector.empty());
            if (onload_action)
            {
                host_data.onload_action = onload_action;
                host_data.onload_detector = id_cast<DetectorId>(detector_map.size());
            }
''')])
edit('user/StepCollector.cc', [('''        aux_registry->next_id(), *geo, *volume, callbacks);
''', '''        aux_registry->next_id(),
        *geo,
        *volume,
        callbacks,
        action_registry->find_action("gamma-nuclear"));
''')])

# 4. The data the host needs
edit('ext/GeantSd.cc', [('''    // Map detector volumes
    this->setup_volumes(setup);
''', '''    if (char const* v = std::getenv("G5_CELER_GAMMA_NUCLEAR"); v && *v == '1')
    {
        // Geant5 patch: state of the photon at a gamma-nuclear interaction
        auto& post = selection_.points[StepPoint::post];
        post.time = post.pos = post.dir = post.energy = true;
    }
    // Map detector volumes
    this->setup_volumes(setup);
'''), ('#include "GeantSd.hh"\n', '#include "GeantSd.hh"\n\n#include <cstdlib>\n')])

# 5. The host calls the Geant4 process and stacks the products in the same event
edit('ext/detail/HitProcessor.hh', [('''    void operator()(DetectorStepOutput const& out, size_type i) const;
''', '''    void operator()(DetectorStepOutput const& out, size_type i) const;

    // Geant5 patch: finish a gamma-nuclear interaction with Geant4
    void finish_gamma_nuclear(DetectorStepOutput const& out, size_type i) const;
''')])
edit('ext/detail/HitProcessor.cc', [('''    CELER_EXPECT(!out.detector_id.empty());
    CELER_EXPECT(i < out.size());

''', '''    CELER_EXPECT(!out.detector_id.empty());
    CELER_EXPECT(i < out.size());

    if (out.detector_id[i].unchecked_get() == detectors_.size())
    {
        this->finish_gamma_nuclear(out, i);
        return;
    }

'''), ('''//---------------------------------------------------------------------------//
// EXPLICIT INSTANTIATION
''', '''//---------------------------------------------------------------------------//
/*!
 * Geant5 patch: make the final state of a gamma-nuclear interaction.
 *
 * The device sampled the interaction and stopped the photon. The products go on
 * the Geant4 stack of the current event, as children of the offloaded track.
 */
void HitProcessor::finish_gamma_nuclear(DetectorStepOutput const& out,
                                        size_type i) const
{
    // The store finds it inside G4GammaGeneralProcess too
    static thread_local G4HadronicProcess* process
        = G4HadronicProcessStore::Instance()->FindProcess(G4Gamma::Gamma(),
                                                          fHadronInelastic);
    CELER_VALIDATE(process && process->GetProcessName() == "photonNuclear",
                   << "Geant4 has no photonNuclear process");
    static thread_local std::unique_ptr<G4Navigator> navigator = [] {
        auto nav = std::make_unique<G4Navigator>();
        nav->SetWorldVolume(G4TransportationManager::GetTransportationManager()
                                ->GetNavigatorForTracking()
                                ->GetWorldVolume());
        return nav;
    }();

    auto const& post = out.points[StepPoint::post];
    auto length = [](real_type v) {
        return double(native_value_to<GeantStepPointView::Length>(v).value());
    };
    auto const& p = post.pos[i];
    auto const& d = post.dir[i];
    G4ThreeVector const pos(length(p[0]), length(p[1]), length(p[2]));
    G4ThreeVector const dir = G4ThreeVector(d[0], d[1], d[2]).unit();
    double const time
        = native_value_to<GeantStepPointView::Time>(post.time[i]).value();

    navigator->LocateGlobalPointAndSetup(pos, &dir, false, false);
    G4TouchableHandle touchable = navigator->CreateTouchableHistory();
    if (!touchable->GetVolume())
    {
        return;
    }
    int const parent_id
        = track_reconstruction_
              ->view(out.particle_id[i],
                     out.primary_id[i],
                     out.track_id[i],
                     out.parent_id[i],
                     out.generation[i])
              .GetTrackID();

    G4Track track(new G4DynamicParticle(
                      G4Gamma::Gamma(), dir, post.energy[i].value() * CLHEP::MeV),
                  time,
                  pos);
    track.SetTouchableHandle(touchable);
    track.SetTrackID(parent_id);
    G4Step step;
    track.SetStep(&step);
    step.InitializeStep(&track);

    // Fills the per-element cross sections that choose the target nucleus
    process->GetCrossSectionDataStore()->ComputeCrossSection(
        track.GetDynamicParticle(), track.GetMaterial());
    auto* change = dynamic_cast<G4ParticleChange*>(
        process->PostStepDoIt(track, step));
    CELER_ASSERT(change);

    G4TrackVector products;
    auto add = [&](G4Track* t) {
        t->SetParentID(parent_id);
        t->SetCreatorProcess(process);
        t->SetTouchableHandle(touchable);
        products.push_back(t);
    };
    for (int j = 0; j < change->GetNumberOfSecondaries(); ++j)
    {
        add(change->GetSecondary(j));
    }
    if (change->GetTrackStatus() == fAlive && change->GetEnergy() > 0)
    {
        // The model left the photon unchanged
        add(new G4Track(new G4DynamicParticle(G4Gamma::Gamma(),
                                              *change->GetMomentumDirection(),
                                              change->GetEnergy()),
                        time,
                        pos));
    }
    change->Clear();
    G4EventManager::GetEventManager()->StackTracks(&products);
}

//---------------------------------------------------------------------------//
// EXPLICIT INSTANTIATION
'''), ('#include "HitProcessor.hh"\n', '''#include "HitProcessor.hh"

#include <G4CrossSectionDataStore.hh>
#include <G4DynamicParticle.hh>
#include <G4EventManager.hh>
#include <G4Gamma.hh>
#include <G4HadronicProcess.hh>
#include <G4HadronicProcessStore.hh>
#include <G4HadronicProcessType.hh>
#include <G4Navigator.hh>
#include <G4ParticleChange.hh>
#include <G4SystemOfUnits.hh>
#include <G4TransportationManager.hh>
''')])

# 6. Time limit: a track ends after the step that takes it past the limit in retarded time
edit('user/StepData.hh', [('''    //! Geant5 patch: interaction that Geant4 finishes, and its reserved ID
''', '''    //! Geant5 patch: limit on t - r/c in native units of time (zero: none)
    real_type late_limit{0};

    //! Geant5 patch: interaction that Geant4 finishes, and its reserved ID
'''), ('''        onload_action = other.onload_action;
''', '''        late_limit = other.late_limit;
        onload_action = other.onload_action;
''')])
edit('user/detail/StepParams.cc', [('''        host_data.selection = selection;
''', '''        host_data.selection = selection;
        if (char const* v = std::getenv("G5_CELER_LATE_LIMIT"))
        {
            host_data.late_limit = std::stod(v) * units::nanosecond;
        }
'''), ('#include "StepParams.hh"\n', '#include "StepParams.hh"\n\n#include <cstdlib>\n#include <string>\n\n#include "celeritas/UnitTypes.hh"\n#include "celeritas/Units.hh"\n')])
edit('user/detail/StepGatherExecutor.hh', [('''            this->fill(track);
            return;
        }
    }
''', '''            this->fill(track);
            return;
        }
        if (this->params.late_limit > 0 && sim.status() == TrackStatus::alive)
        {
            auto const pos = track.geometry().pos();
            real_type const r = std::sqrt(pos[0] * pos[0] + pos[1] * pos[1]
                                          + pos[2] * pos[2]);
            if (sim.time() - r / constants::c_light > this->params.late_limit)
            {
                // The status is changed after the interaction of this step
                track.sim().status(TrackStatus::killed);
            }
        }
    }
'''), ('#include "celeritas/global/CoreTrackView.hh"\n', '#include "celeritas/Constants.hh"\n#include "celeritas/global/CoreTrackView.hh"\n'), ('#pragma once\n', '#pragma once\n\n#include <cmath>\n')])

# 7. Test switch: no multiple scattering on the device
edit('em/params/UrbanMscParams.cc', [('''    if (!has_msc_model(data, ImportModelClass::urban_msc))
''', '''    if (std::getenv("G5_CELER_NO_MSC")
        || !has_msc_model(data, ImportModelClass::urban_msc))
'''), ('#include "UrbanMscParams.hh"\n', '#include "UrbanMscParams.hh"\n\n#include <cstdlib>\n')])

# 8. Spline interpolation of the Geant4 tables, as Geant4 does (Celeritas reads them linearly by default)
edit('../accel/SetupOptions.cc', [('''    result.physics_import.data_selection.interpolation = so.interpolation;
''', '''    result.physics_import.data_selection.interpolation = so.interpolation;
    if (char const* v = std::getenv("G5_CELER_SPLINE"); v && *v == '1')
    {
        result.physics_import.data_selection.interpolation.type
            = InterpolationType::cubic_spline;
    }
'''), ('#include "SetupOptions.hh"\n', '#include "SetupOptions.hh"\n\n#include <cstdlib>\n')])

# 9. Photonuclear cross section as in G4GammaNuclearXS (Geant4 11.3): CHIPS in place of the data file for some elements
edit('em/model/GammaNuclearModel.cc', [('''        insert_xs_iaea(load_data(z));
''', '''        inp::Grid low = load_data(z);
        {
            int const zi = z.unchecked_get();
            double const data_max = low.x.back();
            double limit = data_max;
            if (zi == 1 || zi == 40 || zi == 74)
            {
                // The hydrogen file starts at zero, which a logarithmic grid cannot
                low = this->calc_chips_xs(
                    z, low.x.front() > 0 ? low.x.front() : 1.0, emax);
            }
            else if (zi == 24 || zi == 39)
            {
                limit = 25;
            }
            else if (zi == 50 || zi == 64)
            {
                limit = 16;
            }
            while (low.x.size() > 2 && low.x.back() > limit)
            {
                low.x.pop_back();
                low.y.pop_back();
            }
        }
        insert_xs_iaea(low);
''')])

# 10. Steps in tracker-type detectors reach the sensitive detector track by track, at the end of the flush. The DD4hep
#     tracker action keeps one open hit and closes it when a step of another track arrives.
edit('ext/detail/HitProcessor.hh', [('''    //! Whether device-generated hit data is pending
''', '''    // Geant5 patch: deliver the steps held back for tracker-type detectors
    void deliver_held_steps();

    //! Whether device-generated hit data is pending
'''), ('''    //! Accumulated number of hits
''', '''    //! Geant5 patch: detectors that need the steps of a track together
    std::vector<bool> by_track_;
    //! Geant5 patch: steps in those detectors since the last flush
    mutable DetectorStepOutput held_;

    //! Accumulated number of hits
''')])
edit('ext/detail/HitProcessor.cc', [('''    for (auto i : range(out.size()))
    {
        (*this)(out, i);
    }
}
''', '''    for (auto i : range(out.size()))
    {
        auto const det = out.detector_id[i].unchecked_get();
        if (det < by_track_.size() && by_track_[det])
        {
            hold_step(out, i, held_);
            continue;
        }
        (*this)(out, i);
    }
}

//---------------------------------------------------------------------------//
/*!
 * Geant5 patch: deliver the held steps track by track, in the order of steps.
 */
void HitProcessor::deliver_held_steps()
{
    if (!held_)
    {
        return;
    }
    std::vector<size_type> order(held_.size());
    std::iota(order.begin(), order.end(), size_type{0});
    std::stable_sort(
        order.begin(), order.end(), [this](size_type a, size_type b) {
            return held_.track_id[a].unchecked_get()
                   < held_.track_id[b].unchecked_get();
        });
    for (auto i : order)
    {
        (*this)(held_, i);
    }
    held_ = {};
}
'''), ('''    CELER_ENSURE(!detectors_.empty());
}
''', '''    if (char const* names = std::getenv("G5_CELER_BY_TRACK"))
    {
        // Comma-separated parts of the names of the detectors
        std::istringstream is{names};
        by_track_.assign(detectors_.size(), false);
        for (std::string part; std::getline(is, part, ',');)
        {
            for (auto i : range(detectors_.size()))
            {
                if (detectors_[i]->GetName().find(part) != std::string::npos)
                {
                    by_track_[i] = true;
                }
            }
        }
        CELER_LOG(info) << "Steps of "
                        << std::count(by_track_.begin(), by_track_.end(), true)
                        << " of " << by_track_.size()
                        << " detector volumes are delivered track by track";
    }

    CELER_ENSURE(!detectors_.empty());
}
'''), ('''//---------------------------------------------------------------------------//
/*!
 * Construct local navigator''', '''//---------------------------------------------------------------------------//
// Geant5 patch: append one step of an output to another output
void hold_step(DetectorStepOutput const& out,
               size_type i,
               DetectorStepOutput& held)
{
    auto add = [i](auto const& src, auto& dst, size_type n = 1) {
        if (!src.empty())
        {
            dst.insert(dst.end(), src.begin() + i * n, src.begin() + (i + 1) * n);
        }
    };
    held.num_volume_levels = out.num_volume_levels;
    for (auto sp : range(StepPoint::size_))
    {
        auto const& src = out.points[sp];
        auto& dst = held.points[sp];
        add(src.time, dst.time);
        add(src.pos, dst.pos);
        add(src.dir, dst.dir);
        add(src.energy, dst.energy);
        add(src.volume_instance_ids,
            dst.volume_instance_ids,
            out.num_volume_levels);
    }
    add(out.track_id, held.track_id);
    add(out.detector_id, held.detector_id);
    add(out.event_id, held.event_id);
    add(out.parent_id, held.parent_id);
    add(out.generation, held.generation);
    add(out.primary_id, held.primary_id);
    add(out.post_step_action_id, held.post_step_action_id);
    add(out.track_step_count, held.track_step_count);
    add(out.step_length, held.step_length);
    add(out.weight, held.weight);
    add(out.particle_id, held.particle_id);
    add(out.energy_deposition, held.energy_deposition);
}

//---------------------------------------------------------------------------//
/*!
 * Construct local navigator'''), ('#include "HitProcessor.hh"\n', '#include "HitProcessor.hh"\n\n#include <algorithm>\n#include <cstdlib>\n#include <numeric>\n#include <sstream>\n')])
edit('../accel/LocalTransporter.cc', [('''        hit_processor_->process_copied_steps();
        auto num_hits = hit_processor_->exchange_hits();
''', '''        hit_processor_->process_copied_steps();
        hit_processor_->deliver_held_steps();
        auto num_hits = hit_processor_->exchange_hits();
''')])
