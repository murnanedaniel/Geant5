// Observables of showered ttbar events for the physics check of generation changes.
// Reads HepMC3 ASCII from stdin (HepMC2 ASCII, as MadGraph writes it, with the argument 2), writes one line per event:
//   weight  n_jets  pt_top  pt_antitop  pt_ttbar  ht_jets  n_jets_30_4p5
// Jets: anti-kt R = 0.4 on all stable particles except neutrinos, pT > 25 GeV, |eta| < 2.5
// (n_jets_30_4p5: pT > 30 GeV, |eta| < 4.5). Tops: the last copy of the top and the antitop
// in the record (no daughter with the same PDG id). Weight: the first event weight.
//
// Build inside the image: g++ -O2 -std=c++17 gen_observables.cc -o gen_observables \
//   $(fastjet-config --cxxflags --libs) -lHepMC3   (include and library paths of the image)
#include <HepMC3/GenEvent.h>
#include <HepMC3/GenParticle.h>
#include <HepMC3/GenVertex.h>
#include <HepMC3/ReaderAscii.h>
#include <HepMC3/ReaderAsciiHepMC2.h>
#include <memory>
#include <string>
#include <fastjet/ClusterSequence.hh>
#include <cmath>
#include <cstdio>
#include <iostream>

int main(int argc, char** argv) {
    std::unique_ptr<HepMC3::Reader> rd;
    if (argc > 1 && std::string(argv[1]) == "2") rd.reset(new HepMC3::ReaderAsciiHepMC2(std::cin));
    else rd.reset(new HepMC3::ReaderAscii(std::cin));
    HepMC3::Reader& reader = *rd;
    fastjet::JetDefinition def(fastjet::antikt_algorithm, 0.4);
    while (true) {
        HepMC3::GenEvent evt;
        reader.read_event(evt);
        if (reader.failed()) break;
        evt.set_units(HepMC3::Units::GEV, HepMC3::Units::MM);
        std::vector<fastjet::PseudoJet> in;
        HepMC3::ConstGenParticlePtr top, atop;
        for (const auto& p : evt.particles()) {
            int id = p->pid(), a = std::abs(id);
            const auto& m = p->momentum();
            if (p->status() == 1 && a != 12 && a != 14 && a != 16)
                in.emplace_back(m.px(), m.py(), m.pz(), m.e());
            if (a == 6) {
                bool last = true;
                if (p->end_vertex())
                    for (const auto& c : p->end_vertex()->particles_out())
                        if (c->pid() == id) last = false;
                if (last) (id > 0 ? top : atop) = p;
            }
        }
        fastjet::ClusterSequence cs(in, def);
        int nj = 0, nj2 = 0;
        double ht = 0;
        for (const auto& j : cs.inclusive_jets(25.0)) {
            if (std::fabs(j.eta()) < 2.5) { ++nj; ht += j.pt(); }
            if (j.pt() > 30.0 && std::fabs(j.eta()) < 4.5) ++nj2;
        }
        double pt_t = top ? top->momentum().pt() : -1, pt_a = atop ? atop->momentum().pt() : -1, pt_tt = -1;
        if (top && atop) {
            auto s = top->momentum() + atop->momentum();
            pt_tt = s.pt();
        }
        double w = evt.weights().empty() ? 1.0 : evt.weights()[0];
        std::printf("%.6g %d %.4f %.4f %.4f %.4f %d\n", w, nj, pt_t, pt_a, pt_tt, ht, nj2);
    }
    return 0;
}
