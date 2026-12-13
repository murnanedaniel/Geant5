// The independent export check runs on the host before creating the graph.
inline void verifyGrid(fs::path path) {
  std::ifstream f(path.string()+".gamma",std::ios::binary);
  auto g=take<GammaHeader>(f,1)[0];
  auto m=take<GammaMaterial>(f,g.materials);
  take<Atom>(f,g.atoms);
  take<Shell>(f,g.shells);
  auto knots=take<Knot>(f,g.knots);
  int verified=0;
  for (int i=0;i<g.materials;++i) if (m[i].atoms) {
    require(i==0 || i==1 || (i>=11 && i<=16),"unexpected photon couple");
    ++verified;
    for (int k:{0,2,6,10}) {
      auto a=m.at(0).general[k],b=m[i].general[k];
      require(a.length==b.length && b.length>1,"photon grid length");
      for (int j=0;j<a.length;++j)
        require(knots.at(a.first+j).energy==knots.at(b.first+j).energy,"photon grid energies");
    }
  }
  require(verified==8,"photon material count");
}
struct Bracket {
  int band,index;
  double fraction;
  __device__ void set(const GammaTables& t,double e) {
    band=e<t.lowBoundary ? 0 : e<t.pairBoundary ? 2 : e<t.highBoundary ? 6 : 10;
    auto v=t.materials[0].general[band];
    const auto* p=t.knots+v.first;
    int end=v.length-1;
    fraction=-1;
    if (e<=p[0].energy) { index=0; return; }
    if (e>=p[end].energy) { index=end; return; }
    index=0;
    while (index+1<end) {
      int mid=(index+end)/2;
      if (e<=p[mid].energy) end=mid;
      else index=mid;
    }
    fraction=(e-p[index].energy)/(p[end].energy-p[index].energy);
  }
  __device__ double evaluate(const GammaTables& t,int medium,double e) const {
    const auto& m=t.materials[medium];
    const auto& p=t.knots[m.general[band].first+index];
    double f=fraction;
    double value=f<0 ? p.value : p.value+f*(p.slope+f*(p.quadratic+f*p.cubic));
    double result=m.densityScale*value;
    return band ? result : t.photoRate(m,e)+result;
  }
};

struct Opacity {
  Bracket interval;
  double air=-1,si=-1,pcb=-1,plastic=-1,g10=-1,mix=-1,w=-1,steel=-1;
  __device__ double lookup(const GammaTables& t,int mc,double e,int mode) {
    if (mode&2) {
      double saved=mc==0 ? air : mc==1 ? si : mc==11 ? pcb : mc==12 ? plastic :
                   mc==13 ? g10 : mc==14 ? mix : mc==15 ? w : steel;
      if (saved>=0) return saved;
    }
    double value=(mode&1) ? interval.evaluate(t,mc,e) : rate(t,mc,e);
    if (mode&2) {
      if (mc==0) air=value;
      else if (mc==1) si=value;
      else if (mc==11) pcb=value;
      else if (mc==12) plastic=value;
      else if (mc==13) g10=value;
      else if (mc==14) mix=value;
      else if (mc==15) w=value;
      else steel=value;
    }
    return value;
  }
};
