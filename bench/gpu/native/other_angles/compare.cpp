#include "../../shower/check_host.cpp"
#include "../input.hh"
#include <iomanip>
double geant4(double,double,const double*,double*,const double*,double (*)(void*),void*);

namespace odd {
double draw(void* state) {return static_cast<g5c::Rng*>(state)->u();}
struct Errors {
  long total=0,skipped=0,draws=0,vectors=0,large=0,stops=0;
  double maximum=0,sum=0,energy=0;
  void compare(const double* x,const double* y) {
    double delta=0;
    for (int i=0;i<3;++i) delta=std::max(delta,std::abs(x[i]-y[i]));
    require(std::isfinite(delta),"direction");
    maximum=std::max(maximum,delta);
    sum+=delta;
    ++vectors;
    large+=delta>1.e-7;
  }
};
void run(fs::path root) {
  auto model=importModels(root/"cpu-63085096",root/"geo-63090933/geometry.bin",root/"align-63089643.out");
  auto& charged=model.charged;
  auto dir=root/"p3-input-63103922";
  Errors stats[16][2]{};
  for (int j=0;j<16;++j) {
    auto stem=std::to_string(j);
    std::ifstream rays(dir/(stem+".ray"),std::ios::binary),labels(dir/(stem+".ref"),std::ios::binary);
    Ray r;
    Label y;
    while (rays.read(reinterpret_cast<char*>(&r),sizeof r)) {
      require(bool(labels.read(reinterpret_cast<char*>(&y),sizeof y)),"pairing");
      if (y.process!=2013 && y.process!=2014) continue;
      bool pair=y.process==2014;
      require(r.event>=0 && r.event<16 && r.energy>0 && y.endMaterial>=0,"input");
      auto& s=stats[r.event][pair];
      ++s.total;
      g5c::Rng generator{unsigned(r.event),unsigned(r.track),1,unsigned(r.serial),4,{},0};
      G4HepEmRandomEngine rng(&generator);
      double axis[]{r.dir.x,r.dir.y,r.dir.z},gpu[6]{},cpu[6]{};
      if (pair) {
        using Pair=G4HepEmGammaInteractionConversion;
        const int imc=charged.mapping[model.coupleToTable[y.endMaterial]];
        double kinetic[2]{};
        Pair::SampleKinEnergies(&charged.data,r.energy,std::log(r.energy),imc,kinetic[0],kinetic[1],&rng);
        auto copy=generator;
        Pair::SampleDirections(axis,gpu,gpu+3,kinetic[0],kinetic[1],&rng);
        geant4(r.energy,exact::mass,axis,cpu,kinetic,draw,&copy);
        s.draws+=copy.draws!=generator.draws;
        s.compare(cpu,gpu);
        s.compare(cpu+3,gpu+3);
      } else {
        auto copy=generator;
        double e=G4HepEmGammaInteractionCompton::SamplePhotonEnergyAndDirection(r.energy,gpu,axis,&rng);
        double ref=geant4(r.energy,exact::mass,axis,cpu,nullptr,draw,&copy);
        if (ref<0.) {++s.skipped;continue;}
        s.draws+=copy.draws!=generator.draws;
        if (e<=0.0001) e=0;
        s.energy=std::max(s.energy,std::abs(e-ref)/r.energy);
        s.stops+=(e==0)!=(ref==0);
        if (e*ref>0) s.compare(cpu,gpu);
      }
    }
    require(rays.eof() && labels.peek()==EOF,"counts");
  }
  std::ofstream out("directions.csv");
  out<<"event,process,n,skipped,different_draws,vectors,above_1e_7,stop_difference,max_component,sum_max_component,max_fraction\n"<<std::setprecision(16);
  for (int i=0;i<16;++i) for (int k=0;k<2;++k) {
    const auto& s=stats[i][k];
    out<<i<<','<<2013+k<<','<<s.total<<','<<s.skipped<<','<<s.draws<<','<<s.vectors<<','<<s.large<<','
       <<s.stops<<','<<s.maximum<<','<<s.sum<<','<<s.energy<<'\n';
  }
  out.close(); require(bool(out),"directions");
}
}
int main(int argc,char** argv) {
  require(argc==2,"compare ASTRA");
  odd::run(argv[1]);
}
