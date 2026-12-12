#pragma once
// Mixed Wentzel transport. Use u = 1 - cos(theta). The Geant4 cross section
// tables contain the screening parameter, the split angle, the Mott ratio
// and the transport moment. Integrate over the requested angular band here.
namespace exact {
struct Row { Wentzel w; const Element* atoms; };
struct Band {
  const Row* a;
  double f;
  __device__ double interp(double x, double y) const { return x + f*(y-x); }
  __device__ double split() const { return interp(a->w.split,a[1].w.split); }
  __device__ double mfp() const { return interp(a->w.mfp,a[1].w.mfp); }
  __device__ Element atom(int i) const {
    const auto& l = a->atoms[i];
    const auto& h = a[1].atoms[i];
    Element el = l;
    el.screen = interp(l.screen,h.screen);
    el.electron = interp(l.electron,h.electron);
    el.densityFactor = interp(l.densityFactor,h.densityFactor);
    el.form = interp(l.form,h.form);
    for (int j=0;j<5;++j) el.mott[j] = interp(l.mott[j],h.mott[j]);
    return el;
  }
  __device__ double integral(double lo, double hi, double screen) const {
    return fmax(0.,hi-lo)/((lo+screen)*(hi+screen));
  }
  __device__ double moment(double u, double s) const {
    double x = u/s;
    double b = s*interp(a->w.spin,a[1].w.spin);
    if (x < 0.1)
      return x*x*(0.5 - x*((2.+b)/3. - x*(0.75+0.5*b)));
    double logx = log1p(x);
    return logx*(1+2*b) - (1+b)*x/(1+x) - b*x;
  }
  // zeroth moment between lo and hi, first moment below lo
  __device__ double rates(double lo, double hi, double& transport) const {
    transport = 0;
    double total = 0;
    for (int i=0;i<a->w.elements;++i) {
      auto el = atom(i);
      double nuclear = el.z*integral(lo,hi,el.screen);
      double electron = integral(lo,fmin(hi,el.electron),el.screen);
      total += el.densityFactor*el.bound*(nuclear+electron);
      if (lo>0 && lo<split())
        transport += el.densityFactor*(el.z*moment(lo,el.screen)+moment(fmin(lo,el.electron),el.screen));
    }
    return total;
  }
  __device__ double mott(const Element& el, double u) const {
    // Exact polynomial interpolation in sqrt(u) for each energy node.
    double x = sqrt(u)/0.375, ratio = 0;
    for (int i=0;i<5;++i) {
      double y = el.mott[i];
      for (int j=0;j<5;++j) if (j!=i) y *= (x-j)/(i-j);
      ratio += y;
    }
    return ratio;
  }
  __device__ double scatter(double lo, double hi, double total, Vec& d,
                            G4HepEmRandomEngine& r, Element& target) const {
    double choice = total*r.flat();
    for (int i=0;i<a->w.elements;++i) {
      auto el = atom(i);
      double nuclear = el.z*integral(lo,hi,el.screen);
      double electronic = integral(lo,fmin(hi,el.electron),el.screen);
      choice -= (nuclear+electronic)*el.densityFactor*el.bound;
      if (choice>0 && i+1<a->w.elements) continue;
      target = el;
      bool electron = electronic>0 && r.flat()*(nuclear+electronic)<electronic;
      double upper = electron ? fmin(hi,el.electron) : hi;
      double u = 1./((1./(lo+el.screen)) - r.flat()*integral(lo,upper,el.screen))-el.screen;
      u = fmin(2.,fmax(0.,u));
      double form = electron ? 1 : 1 + el.form*u;
      if (r.flat()*el.bound*form*form > mott(el,u)) return 0;
      d = rotate(polar(1-u,r),d);
      return u;
    }
    return 0;
  }
};

__device__ Band band(const Row* gridStart, double kinetic) {
  double x = fmin(grid-1.,fmax(0.,100*(log10(kinetic)-1)));
  int j = min(int(x),grid-2);
  return {gridStart+j,x-j};
}
struct Mixed {
  Band b;
  double path, mean, limit, rate, projected;
  bool single;
  __device__ void midpoint(const G4HepEmElectronData* losses,int mc,double energy,
                           const Row* rows,double remainingRange) {
    double end = remainingRange>0 ? G4HepEmElectronManager::GetInvRange(losses,mc,remainingRange) : 0;
    b = band(rows,(energy+end)/2);
    mean = b.mfp();
  }
  __device__ void start(Band base, double range, double safety, double proposed,
                        const G4HepEmElectronData* losses,int mc,double energy,const Row* rows) {
    b = base;
    mean = b.mfp();
    limit = fmin(range,proposed);
    if (range>=safety && limit>=1.e-6) {
      limit = fmin(limit,fmax(0.04*range,b.split()*mean));
      limit = fmin(20*b.a->w.radlen,fmax(1.e-6,limit));
    }
    double moment;
    rate = b.rates(0,b.split(),moment);
    single = limit*rate < 10;
    projected = limit;
    if (!single) {
      double t = limit/mean;
      if (t<0.1) projected *= 1 - t/2 + t*t/6;
      else {
        midpoint(losses,mc,energy,rows,range-limit);
        projected = limit<10*mean ? -expm1(-limit/mean)*mean : mean;
      }
    }
  }
  __device__ double invert(double z, double range) const {
    double t = z/mean;
    if (t<0.1) return z*(1+t/2+t*t/3);
    return t<0.999999 ? -mean*log1p(-t) : range;
  }
  double lower;
  __device__ void truncate(double z, double range, double proposed,
                           const G4HepEmElectronData* losses,int mc,double energy,const Row* rows) {
    single = single || z*rate < 10;
    if (!single && z<projected && z>=0.1*mean)
      midpoint(losses,mc,energy,rows,range-limit*z/projected);
    path = single ? z : (z<projected ? invert(z,range) : limit);
    lower = 0;
    if (!single) {
      lower = 1.05*path/mean;
      rate = 0;
      if (lower<b.split()) {
        double transport;
        rate = b.rates(lower,b.split(),transport);
        if (transport>0 && rate>0) {
          mean = 1./transport;
          path = invert(z,range);
        } else if (transport<=0) {
          single = true;
          lower = 0;
          path = z;
          rate = b.rates(0,b.split(),transport);
        }
      }
    }
    path = fmin(path,fmin(range,proposed));
  }
  __device__ Vec sample(double z, Vec& direction, G4HepEmRandomEngine& r) const {
    double variance = single ? 0 : path/(2*mean);
    int pieces = variance>0.05 && variance<30 ? 2 : 1;
    variance /= pieces;
    if (pieces==2) variance += exp(-1/variance);
    double freeFlight = rate>0 ? -log(r.flat())/rate : 2*path;
    Vec off = {0,0,-z}, d = {0,0,1};
    for (int i=0;i<pieces;++i) {
      double remaining = path/pieces;
      while (freeFlight<=remaining) {
        off = off + d*(freeFlight*z/path);
        remaining -= freeFlight;
        Element target{};
        b.scatter(lower,b.split(),rate,d,r,target);
        freeFlight = -log(r.flat())/rate;
      }
      off = off + d*(remaining*z/path);
      freeFlight -= remaining;
      if (single) continue;
      double u;
      do { u = -variance*log(r.flat()); } while (u>1);
      Vec kick = polar(1-2*u,r);
      double width = sqrt(variance/6), length = z/pieces;
      double dx = length*r.Gauss(0.5*kick.x,width);
      double dy = length*r.Gauss(0.5*kick.y,width);
      double dz2 = length*length-dx*dx-dy*dy;
      if (dz2>=0) off = off + rotate({dx,dy,sqrt(dz2)-length},d);
      d = rotate(kick,d);
    }
    off = rotate(off,direction);
    direction = rotate(d,direction);
    return off;
  }
};
}
