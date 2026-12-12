// Jets, tops and charged particles of showered ttbar events, for the comparison of generator versions.
// Reads HepMC2 ASCII (as MadGraph writes it) from stdin and writes one line per event:
//   w  n_jets  pt1 pt2 pt3 pt4  ht  dr_min  n_add  add_pt1 add_pt2 add_pt3  add_dr_min  pt_t pt_tbar pt_tt m_tt  n_ch  n_ch_all
// Jets: anti-kt R = 0.4, all stable particles except neutrinos, pT > 25 GeV, |eta| < 2.5. A missing jet has pT 0, and
// dr_min (the closest pair of jets) is -1 with fewer than two jets.
// Additional jets (add): jets without a b quark or a W decay product (quark or charged lepton) of a top decay within R = 0.4.
// Tops: last copies. n_ch: charged particles with pT > 0.5 GeV and |eta| < 2.5; n_ch_all: without a cut.
#include <HepMC3/GenEvent.h>
#include <HepMC3/GenParticle.h>
#include <HepMC3/GenVertex.h>
#include <HepMC3/ReaderAsciiHepMC2.h>
#include <cmath>
#include <cstdio>
#include <fastjet/ClusterSequence.hh>
#include <iostream>
#include <vector>
using P = HepMC3::ConstGenParticlePtr;

static P last(P p) {   // follow the copies of a particle to the last one
    while (p->end_vertex()) {
        P next;
        for (const auto& c : p->end_vertex()->particles_out())
            if (c->pid() == p->pid()) next = c;
        if (!next) break;
        p = next;
    }
    return p;
}
static bool charged(int a) {
    for (int c : {11, 13, 211, 321, 2212, 3112, 3222, 3312, 3334}) if (a == c) return true;
    return false;
}
static double closest(const std::vector<fastjet::PseudoJet>& j) {
    double m = -1;
    for (size_t i = 0; i < j.size(); ++i)
        for (size_t k = 0; k < i; ++k) { double d = j[i].delta_R(j[k]); if (m < 0 || d < m) m = d; }
    return m;
}

int main() {
    HepMC3::ReaderAsciiHepMC2 reader(std::cin);
    fastjet::JetDefinition def(fastjet::antikt_algorithm, 0.4);
    while (true) {
        HepMC3::GenEvent evt;
        reader.read_event(evt);
        if (reader.failed()) break;
        evt.set_units(HepMC3::Units::GEV, HepMC3::Units::MM);
        std::vector<fastjet::PseudoJet> in;
        std::vector<P> decay;
        P top, atop;
        int nch = 0, nall = 0;
        for (const auto& p : evt.particles()) {
            int a = std::abs(p->pid());
            const auto& m = p->momentum();
            if (p->status() == 1) {
                if (a != 12 && a != 14 && a != 16) in.emplace_back(m.px(), m.py(), m.pz(), m.e());
                if (charged(a)) { ++nall; if (m.pt() > 0.5 && std::fabs(m.eta()) < 2.5) ++nch; }
            }
            if (a == 6 && last(p) == p) (p->pid() > 0 ? top : atop) = p;
        }
        for (const P& t : {top, atop}) {
            if (!t || !t->end_vertex()) continue;
            for (const auto& c : t->end_vertex()->particles_out()) {
                int a = std::abs(c->pid());
                if (a <= 5) decay.push_back(c);
                if (a == 24) {
                    P w = last(c);
                    if (w->end_vertex())
                        for (const auto& d : w->end_vertex()->particles_out()) {
                            int b = std::abs(d->pid());
                            if (b <= 5 || b == 11 || b == 13 || b == 15) decay.push_back(d);
                        }
                }
            }
        }
        fastjet::ClusterSequence cs(in, def);
        std::vector<fastjet::PseudoJet> jets, add;
        double ht = 0;
        for (const auto& j : fastjet::sorted_by_pt(cs.inclusive_jets(25.0))) {
            if (std::fabs(j.eta()) >= 2.5) continue;
            jets.push_back(j);
            ht += j.pt();
            bool own = false;
            for (const auto& d : decay) {
                const auto& m = d->momentum();
                if (j.delta_R(fastjet::PseudoJet(m.px(), m.py(), m.pz(), m.e())) < 0.4) own = true;
            }
            if (!own) add.push_back(j);
        }
        auto pt = [](const std::vector<fastjet::PseudoJet>& v, size_t i) { return i < v.size() ? v[i].pt() : 0.0; };
        double tt = -1, mtt = -1;
        if (top && atop) { auto s = top->momentum() + atop->momentum(); tt = s.pt(); mtt = s.m(); }
        double w = evt.weights().empty() ? 1.0 : evt.weights()[0];
        std::printf("%.6g %zu %.2f %.2f %.2f %.2f %.2f %.4f %zu %.2f %.2f %.2f %.4f %.2f %.2f %.2f %.2f %d %d\n", w, jets.size(), pt(jets, 0), pt(jets, 1),
                    pt(jets, 2), pt(jets, 3), ht, closest(jets), add.size(), pt(add, 0), pt(add, 1), pt(add, 2), closest(add),
                    top ? top->momentum().pt() : -1, atop ? atop->momentum().pt() : -1, tt, mtt, nch, nall);
    }
    return 0;
}
