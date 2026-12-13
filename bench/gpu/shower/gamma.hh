#pragma once
#include "geometry.hh"

namespace shower {
// Store the value and shape of each original linear or cubic interpolation
// interval. This preserves absorption edges and the physics vector grid.
struct Knot {
  double energy, value, slope, quadratic, cubic;
};
#ifdef G5_LOSS_INDEX
struct LossBucket { int start,base,size,length; };
struct LossHints {
  const Knot* knots;
  const LossBucket* curve;
  const unsigned short* bucket;
  int* check;
};
__device__ __constant__ LossHints deviceLossHints;
#endif
struct Vector {
  int first, length;
  SHOWER_HD double evaluate(const Knot* storage, double energy) const {
    const Knot* knots = storage+first;
    if (energy<=knots[0].energy) return knots[0].value;
    // Use the lower interval at repeated absorption-edge energies.
    int low=0, high=length-1;
    if (energy>=knots[high].energy) return knots[high].value;
#if defined(G5_LOSS_INDEX) && defined(__CUDA_ARCH__)
    if (storage==deviceLossHints.knots) {
      const auto hint=deviceLossHints.curve[first];
      const int which=int(__double_as_longlong(energy)>>45)-hint.base;
      if (hint.length==length && unsigned(which)<unsigned(hint.size)) {
        int i=deviceLossHints.bucket[hint.start+which];
        // Never substitute a neighboring interval at an absorption edge.
        if (i+2<length && energy>knots[i+1].energy) ++i;
        if (i+1<length && knots[i].energy<energy && energy<=knots[i+1].energy) {
          low=i; high=i+1;
        }
      }
      if (deviceLossHints.check && high==low+1) {
        int a=0,b=length-1;
        while (a+1<b) {
          int j=(a+b)/2;
          if (energy<=knots[j].energy) b=j;
          else a=j;
        }
        if (a!=low || b!=high) atomicAdd(deviceLossHints.check,1);
      }
    }
#endif
    while (low+1<high) {
      int mid=(low+high)/2;
      if (energy<=knots[mid].energy) high=mid;
      else low=mid;
    }
    const auto& k=knots[low];
    double t=(energy-k.energy)/(knots[high].energy-k.energy);
    return k.value + t*(k.slope+t*(k.quadratic+t*k.cubic));
  }
};
struct Shell {
  double binding;
  double high[6], low[6];
  Vector partial;
  int id;
  SHOWER_HD double fitted(double energy,bool upper) const {
    const double* p = upper ? high : low;
    double acc=p[5];
    for (int i=4;i>=0;--i) acc=acc/energy+p[i];
    return acc/energy;
  }
};
struct Atom {
  int z, firstShell, shells, active;
  double density, lowEdge, highEdge;
  Vector belowK, aboveK, rayleigh;
  double amplitude[3], scale[3], exponent[3];
};
struct GammaMaterial {
  Vector general[15];
  int firstAtom, atoms;
  double densityScale;
};
enum class Process { transportation, photoelectric, rayleigh, compton, pair, nuclear, muonPair };
struct Interaction {
  Process process;
  int atom, vacancy;
};
struct Flight {
  double distance;
  double opacity;
  Process choice[5];
  double cumulative[4];
  SHOWER_HD Process choose(double uniform) const {
    for (int i=0;i<4;++i) if (uniform<=cumulative[i]) return choice[i];
    return choice[4];
  }
};
constexpr std::uint64_t gammaMagic=0x473550484f540001ull;
struct GammaHeader {
  std::uint64_t magic;
  int materials, atoms, shells, knots;
  double lowBoundary, pairBoundary, highBoundary;
};
struct GammaTables {
  const GammaMaterial* materials;
  const Atom* atoms;
  const Shell* shells;
  const Knot* knots;
  double lowBoundary, pairBoundary, highBoundary;

  SHOWER_HD double photo(const Atom& atom,double energy) const {
    const auto* s=shells+atom.firstShell;
    const auto& total=s[atom.shells-1];
    energy=fmax(energy,total.binding);
    if (energy>=atom.lowEdge) return total.fitted(energy,energy>=atom.highEdge);
    auto xs=energy>=s->binding ? atom.aboveK : atom.belowK;
    return xs.evaluate(knots,energy)/(energy*energy*energy);
  }

  SHOWER_HD double photoRate(const GammaMaterial& mat,double energy) const {
    double rate=0;
    for (int k=0;k<mat.atoms;++k) {
      auto& a=atoms[mat.firstAtom+k];
      rate+=a.density*photo(a,energy);
    }
    return rate;
  }

  // Match the energy bands and cumulative selection probabilities of
  // the initialized general gamma process. Low-energy photoelectric
  // absorption has element-specific edges between regular grid points.
  SHOWER_HD Flight flight(int couple,double energy,double depth) const {
    using P=Process;
    const auto& mat=materials[couple];
    const auto* v=mat.general;
    Flight r{};
    if (energy<lowBoundary) {
      double pe=photoRate(mat,energy);
      double rest=mat.densityScale*v[0].evaluate(knots,energy);
      r.opacity=pe+rest;
      r.choice[0]=P::photoelectric;
      r.choice[1]=P::rayleigh;
      r.choice[2]=P::compton;
      if (r.opacity>0) {
        r.cumulative[0]=pe/r.opacity;
        r.cumulative[1]=(pe+rest*v[1].evaluate(knots,energy))/r.opacity;
      }
      r.cumulative[2]=1;
    } else if (energy<pairBoundary) {
      r.opacity=mat.densityScale*v[2].evaluate(knots,energy);
      r.choice[0]=P::photoelectric;
      r.choice[1]=P::compton;
      r.choice[2]=P::rayleigh;
      r.cumulative[0]=v[3].evaluate(knots,energy);
      r.cumulative[1]=v[4].evaluate(knots,energy);
      r.cumulative[2]=1;
    } else {
      bool high=energy>=highBoundary;
      int first=high ? 10 : 6;
      r.opacity=mat.densityScale*v[first].evaluate(knots,energy);
      r.choice[0]=P::pair;
      r.choice[1]=P::compton;
      r.choice[2]=P::photoelectric;
      r.choice[3]=P::nuclear;
      r.choice[4]=P::muonPair;
      for (int i=0;i<(high ? 4 : 3);++i) {
        double c=v[first+i+1].evaluate(knots,energy);
        r.cumulative[i]=high ? 1-c : c;
      }
      if (!high) r.cumulative[3]=1;
    }
    r.distance=r.opacity>0 ? depth/r.opacity : farAway;
    return r;
  }

  SHOWER_HD int selectAtom(int couple,double energy,bool elastic,double u) const {
    auto& m=materials[couple];
    double sum=0;
    for (int k=0;k<m.atoms;++k) {
      auto& a=atoms[m.firstAtom+k];
      sum+=a.density*(elastic ? a.rayleigh.evaluate(knots,energy) : photo(a,energy));
    }
    if (!(sum>0)) return askHost;
    double left=u*sum;
    for (int k=0;k<m.atoms;++k) {
      auto& a=atoms[m.firstAtom+k];
      left-=a.density*(elastic ? a.rayleigh.evaluate(knots,energy) : photo(a,energy));
      if (left<=0) return m.firstAtom+k;
    }
    return m.firstAtom+m.atoms-1;
  }

  SHOWER_HD int vacancy(const Atom& atom,double energy,double u) const {
    const auto* s=shells+atom.firstShell;
    if (atom.active==1) return 0;
    bool upper=energy>=atom.highEdge;
    if (energy>=atom.lowEdge) {
      double threshold=u*s[atom.active-1].fitted(energy,upper);
      for (int k=0;k<atom.active-1;++k)
        if (energy>s[k].binding && s[k].fitted(energy,upper)>=threshold) return k;
      return atom.active-1;
    }
    Vector total=energy>=s->binding ? atom.aboveK : atom.belowK;
    double left=u*total.evaluate(knots,energy);
    for (int k=0;k<atom.active;++k) {
      int id=s[k].id;
      if (energy>s[id].binding) left-=s[k].partial.evaluate(knots,energy);
      if (left<=0 || k+1==atom.active) return id;
    }
    return askHost;
  }
};
}
