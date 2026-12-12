// CPU analysis. Join by event, track and step, including secondary records.
// No resampling of individual steps. Write one row per event and stratum.
#include "record.hh"
#include <algorithm>
#include <array>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <future>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
using namespace exact;
namespace fs = std::filesystem;
using namespace std;

struct Step {
  int event, track, pdg, step, call, process, status, couple, volume, nsec, draws, planes;
  Vec x; double time; Vec end; double postTime;
  double energy, after, deposit, path, safety;
  Vec dir, finalDir;
};
struct Secondary {
  int event, parent, step, pdg, process, pad;
  double energy; Vec pos; double time; Vec dir;
};
struct GPU {
  int event, track, step, process, stopped, draws, pdg[2];
  Vec pos, dir;
  double energy, geometric, path, secondary[2];
};
static_assert(sizeof(Step)==200 && sizeof(Secondary)==88 && sizeof(GPU)==120);
static_assert(sizeof(Input)==248 && sizeof(Reference)==32);

void ensure(bool ok, const string& text) {
  if (!ok) throw runtime_error(text);
}
template<class T> void readOne(istream& f,T& x) {
  ensure(bool(f.read(reinterpret_cast<char*>(&x),sizeof x)),"truncated input");
}
template<class T> auto key(const T& t) { return make_tuple(t.event,t.track,t.step); }
int band(double e) {
  return e==0 ? 0 : e<0.1 ? 1 : e<1 ? 2 : e<10 ? 3 : e<100 ? 4 : e<1000 ? 5 : 6;
}
int safetyBin(const Input& a) {
  return a.boundary ? 0 : a.safety<0.001 ? 1 : a.safety<0.1 ? 2 : a.safety<1 ? 3 : 4;
}
int species(int pdg) { return pdg==11 ? 0 : pdg==-11 ? 1 : pdg==22 ? 2 : 3; }
using Label = tuple<int,string,int,int>;
using Values = array<double,5>;
using Deciles = array<array<double,9>,5>;
using Edges = map<Label,Deciles>;
using Sample = map<Label,array<vector<double>,5>>;
using Hist = map<int,long>;
struct Entry {
  long count{};
  // 5 continuous means, 45 cumulative fractions, 7 processes and stop,
  // followed by 4 secondary species with counts and 7 energy bins each.
  double sums[2][90]{};
  void add(int side, int process, bool stopped, const Values& v, const Deciles& thresholds) {
    double* a = sums[side];
    for (int q=0;q<5;++q) {
      a[q] += v[q];
      for (int i=0;i<9;++i) a[5+9*q+i] += v[q]<=thresholds[q][i];
    }
    a[50+process]++;
    a[57] += stopped;
  }
  void child(int side, int pdg, double e) {
    int i = 58 + 8*species(pdg);
    sums[side][i]++;
    sums[side][i+1+band(e)]++;
  }
};
struct Data {
  Sample sample;
  map<pair<Label,int>,Entry> event;
  map<tuple<int,int,int>,Hist> draws;
  map<int,long> processes;
};
Values values(const Step& step,Vec pos,Vec dir,double e,double geo,double path) {
  auto d = step.dir;
  auto transverse = [&](Vec v) {
    double a = v.y*d.z-v.z*d.y, b = v.z*d.x-v.x*d.z, c = v.x*d.y-v.y*d.x;
    return sqrt(a*a+b*b+c*c);
  };
  double theta = atan2(transverse(dir),d.x*dir.x+d.y*dir.y+d.z*dir.z);
  return {path,geo,step.energy-e,theta,transverse({pos.x-step.x.x,pos.y-step.x.y,pos.z-step.x.z})};
}
int cpuProcess(int p) {
  switch(p) {
    case 1091: case 1092: return 0;
    case 2010: return 1;
    case 2002: return 2;
    case 2003: return 3;
    case 2005: return 4;
    case 2001: return 5;
    default: return 6;
  }
}
int gpuProcess(int p) {
  switch(p) {
    case -3: return 0;
    case -2: return 1;
    case -1: case 0: return 2;
    case 1: return 3;
    case 2: return 4;
    case 4: return 5;
    default: return 6;
  }
}

// The DDG4 writer and input probes have independent file numbering. Join
// files by the event of the first charged step, then verify every key.
Data scan(fs::path dir,fs::path gpu,int tid,const Edges* thresholds) {
  string id = to_string(tid);
  // Sequential multi-GB reads from CFS. Buffers outlive the file streams.
  vector<char> inputBuffer(4<<20), referenceBuffer(4<<20), deviceBuffer(4<<20);
  ifstream states, refs, device;
  states.rdbuf()->pubsetbuf(inputBuffer.data(),inputBuffer.size());
  refs.rdbuf()->pubsetbuf(referenceBuffer.data(),referenceBuffer.size());
  device.rdbuf()->pubsetbuf(deviceBuffer.data(),deviceBuffer.size());
  states.open(dir/(id+".input"),ios::binary);
  refs.open(dir/(id+".ref"),ios::binary);
  if (thresholds) device.open(gpu/(id+".gpu"),ios::binary);
  Input s;
  readOne(states,s);
  states.seekg(0);
  string suffix;
  for (const auto& file : fs::directory_iterator(dir)) {
    string name = file.path().filename().string();
    if (name.rfind("steps_",0)!=0) continue;
    ifstream stream(file.path(),ios::binary);
    Step step;
    do { readOne(stream,step); } while (step.pdg==22);
    if (key(step)==key(s)) {
      ensure(suffix.empty(),"ambiguous event");
      suffix = file.path().stem().string().substr(6);
    }
  }
  ensure(!suffix.empty(),"no matching event");
  ifstream names(dir/("names_"+suffix+".txt"));
  map<int,string> material;
  string marker, volume, mat, region;
  int index;
  while (names>>marker>>index>>volume>>mat>>region) material[index]=mat;
  vector<char> stepBuffer(4<<20), secondaryBuffer(4<<20);
  ifstream steps, secondaries;
  steps.rdbuf()->pubsetbuf(stepBuffer.data(),stepBuffer.size());
  secondaries.rdbuf()->pubsetbuf(secondaryBuffer.data(),secondaryBuffer.size());
  steps.open(dir/("steps_"+suffix+".bin"),ios::binary);
  secondaries.open(dir/("secs_"+suffix+".bin"),ios::binary);
  Data result;
  Step a;
  Reference ref;
  GPU g;
  Label prev{};
  int lastEvent=-1;
  Entry* row=nullptr;
  const Deciles* limits=nullptr;
  Deciles empty{};
  array<vector<double>,5>* cal=nullptr;
  Hist *h0=nullptr,*h1=nullptr;
  while (steps.read(reinterpret_cast<char*>(&a),sizeof a)) {
    if (a.pdg==22) {
      secondaries.ignore(sizeof(Secondary)*a.nsec);
      continue;
    }
    readOne(states,s);
    readOne(refs,ref);
    ensure(key(a)==key(s) && key(s)==key(ref) && a.energy==s.energy && a.pdg==s.pdg,"CPU key");
    const Label label{s.pdg,material.at(a.volume),band(s.energy),safetyBin(s)};
    auto v = values(a,a.end,a.finalDir,a.after,ref.geometric,ref.physical);
    if (!thresholds) {
      for (int j=0;j<a.nsec;++j) {
        Secondary child;
        readOne(secondaries,child);
        ensure(make_tuple(child.event,child.parent,child.step)==key(a),"calibration secondary key");
      }
      if (!cal || label!=prev) { cal=&result.sample[label]; prev=label; }
      for (int k=0;k<5;++k) (*cal)[k].push_back(v[k]);
      continue;
    }
    if (!row || label!=prev || s.event!=lastEvent) {
      row = &result.event[{label,s.event}];
      auto it = thresholds->find(label);
      limits = it==thresholds->end() ? &empty : &it->second;
      h0 = &result.draws[{s.pdg,s.event,0}];
      h1 = &result.draws[{s.pdg,s.event,1}];
      prev=label;
      lastEvent=s.event;
    }
    readOne(device,g);
    ensure(key(g)==key(s) && g.draws>=0 && a.draws>=0,"GPU key or invalid step");
    ++result.processes[a.process];
    ++row->count;
    row->add(0,cpuProcess(a.process),ref.status>=1 && ref.status<=3,v,*limits);
    row->add(1,gpuProcess(g.process),g.stopped==1 || g.stopped==2,
             values(a,g.pos,g.dir,g.energy,g.geometric,g.path),*limits);
    ++(*h0)[a.draws];
    ++(*h1)[g.draws];
    for (int j=0;j<a.nsec;++j) {
      Secondary child;
      readOne(secondaries,child);
      ensure(make_tuple(child.event,child.parent,child.step)==key(a),"secondary key");
      row->child(0,child.pdg,child.energy);
    }
    for (int j=0;j<2;++j) if (g.pdg[j]) row->child(1,g.pdg[j],g.secondary[j]);
  }
  ensure(steps.eof() && states.peek()==EOF && refs.peek()==EOF,"unpaired CPU rows");
  if (thresholds) ensure(secondaries.peek()==EOF && device.peek()==EOF,"unpaired GPU rows");
  return result;
}
void writeLabel(ostream& os,const Label& label) {
  auto& [pdg,mat,e,s] = label;
  os << pdg << ' ' << mat << ' ' << e << ' ' << s;
}
int main(int argc,char** argv) {
  ensure(argc==2 || argc==4,"compare calibration_record validation_record gpu_dir");
  vector<future<Data>> jobs;
  for (int j=0;j<16;++j) jobs.push_back(async(launch::async,scan,argv[1],"",j,nullptr));
  Sample sample;
  for (auto& job : jobs) {
    auto data = job.get();
    for (auto& [label,series] : data.sample) {
      auto& dest=sample[label];
      for (int q=0;q<5;++q)
        dest[q].insert(dest[q].end(),series[q].begin(),series[q].end());
    }
  }
  Edges edges;
  ofstream cuts("deciles.txt");
  cuts << setprecision(17);
  for (auto& [label,series] : sample) {
    writeLabel(cuts,label);
    cuts << ' ' << series[0].size();
    for (int q=0;q<5;++q) {
      auto& a=series[q];
      sort(a.begin(),a.end());
      for (int k=1;k<10;++k) {
        auto value=a[(k*a.size()-1)/10];
        edges[label][q][k-1]=value;
        cuts << ' ' << value;
      }
    }
    cuts << '\n';
  }
  sample.clear();
  cuts.close();
  ensure(bool(cuts),"write edges");
  cout << "calibrated " << edges.size() << " strata" << endl;
  if (argc==2) return 0;
  jobs.clear();
  for (int j=0;j<16;++j) jobs.push_back(async(launch::async,scan,argv[2],argv[3],j,&edges));
  ofstream sums("sums.txt"), draws("draws.txt");
  sums << setprecision(17);
  map<int,long> processes;
  for (auto& job : jobs) {
    auto data = job.get();
    for (auto& [labelEvent,a] : data.event) {
      writeLabel(sums,labelEvent.first);
      sums << ' ' << labelEvent.second << ' ' << a.count;
      for (auto& side : a.sums) for (double value : side) sums << ' ' << value;
      sums << '\n';
    }
    for (auto& [index,hist] : data.draws) {
      auto [pdg,event,side] = index;
      for (auto [n,count] : hist)
        draws << pdg << ' ' << event << ' ' << side << ' ' << n << ' ' << count << '\n';
    }
    for (auto [id,n] : data.processes) processes[id]+=n;
  }
  for (auto [id,n] : processes) cout << "CPU process " << id << " count " << n << endl;
  sums.close();
  draws.close();
  ensure(sums && draws,"write event tables");
}
