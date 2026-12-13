// Rewind first entry and re-entry to the pre-walk state. Match both
// endpoints and the step number. Never change a recorded interaction.
#include "input.hh"
#include <filesystem>
#include <fstream>
#include <future>
#include <map>
#include <tuple>
#include <iostream>
#include <sstream>
#include <vector>
namespace odd {
namespace fs=std::filesystem;
void test(bool v,const char* why) { if (!v) throw std::runtime_error(why); }
template<class T> bool read(std::istream& s,T& a) {
  if (s.read((char*)&a,sizeof a)) return true;
  test(!s.gcount() && s.eof(),"partial read"); return false;
}
template<class T> void put(std::ostream& s,const T& a) {
  test(bool(s.write((char*)&a,sizeof a)),"write failed");
}
struct Marker {
  int event,track,step;
  bool operator<(Marker b) const {return std::tie(event,track,step)<std::tie(b.event,b.track,b.step);}
};
using Entries=std::map<Marker,exact::Walk>;
struct Log {
  int n{},first{},back{};
  double path{};
};
int mainTask(fs::path root) {
  auto source=root/"cpu-63085096/record";
  auto packed=root/"p3-input-63101747";
  std::ifstream f(root/"geo-63090933/geometry.bin",std::ios::binary);
  Header h{}; test(read(f,h) && h.magic==magic,"header");
  std::vector<Node> nodes(h.nodes);
  std::vector<Face> faces(h.faces);
  test(bool(f.read((char*)nodes.data(),nodes.size()*sizeof(Node))),"nodes");
  test(bool(f.read((char*)faces.data(),faces.size()*sizeof(Face))),"faces");
  Geometry geo{nodes.data(),faces.data(),h.roots,h.tolerance/2};
  std::ifstream mapping(root/"align-63089643.out");
  std::map<int,int> byRecorded;
  std::string line;
  while (std::getline(mapping,line)) {
    int job,a,b; std::string mat; long n;
    std::istringstream s(line);
    if ((s>>job>>mat>>a>>b>>n) && job==63085096) byRecorded[a]=b;
  }
  std::map<Marker,int> targets;
  for (int i=0;i<16;++i) {
    std::ifstream file(source/("tracks_116_"+std::to_string(i)+".bin"),std::ios::binary);
    Track t{};
    while (read(file,t))
      if (t.pdg==22 && (t.kind==2 || t.kind==4))
        test(targets.emplace(Marker{t.event,t.track,t.steps},t.kind).second,"duplicate visit");
  }
  test(targets.size()==174388,"visit count");
  auto load=[&](int i) {
    Entries entries;
    std::vector<char> buffer(4<<20);
    std::ifstream data;
    data.rdbuf()->pubsetbuf(buffer.data(),buffer.size());
    data.open(source/(std::to_string(i)+".walk"),std::ios::binary);
    exact::Walk first{},w{};
    bool start=true;
    while (read(data,w)) {
      if (start) first=w;
      start=w.reason!=-1;
      if (!start) continue;
      Marker m{w.event,w.track,w.step+1};
      if (!targets.count(m)) continue;
      test(first.event==w.event && first.track==w.track && first.step<w.step,"walk sequence");
      first.end=w.end;
      first.finalTime=w.finalTime;
      test(entries.emplace(m,first).second,"repeated walk");
    }
    test(start,"unterminated walk");
    return entries;
  };
  std::vector<std::future<Entries>> saved;
  for (int i=0;i<16;++i) saved.push_back(std::async(std::launch::async,load,i));
  Entries entries;
  for (auto& fut:saved) {
    auto a=fut.get(); entries.merge(a);
    test(a.empty(),"duplicate files");
  }
  std::cout<<"visits "<<targets.size()<<" with walk "<<entries.size()<<std::endl;
  auto fix=[&](int i) {
    Log log;
    auto stem=std::to_string(i);
    std::ifstream in(packed/(stem+".ray"),std::ios::binary),labels(packed/(stem+".ref"),std::ios::binary);
    std::ofstream out(stem+".ray",std::ios::binary),truth(stem+".ref",std::ios::binary);
    Ray r; Label b;
    while (read(in,r)) {
      test(read(labels,b),"label");
      ++log.n;
      Marker m{r.event,r.track,r.serial};
      auto it=entries.find(m);
      if (it!=entries.end()) {
        const auto& w=it->second;
        test(w.finalTime==r.time && w.end.x==r.pos.x && w.end.y==r.pos.y && w.end.z==r.pos.z &&
             w.energy==r.energy && w.dir.x==r.dir.x && w.dir.y==r.dir.y && w.dir.z==r.dir.z,"walk endpoint");
        r.placement=geo.locate(w.start,r.dir);
        test(r.placement>=0 && nodes[r.placement].couple==byRecorded.at(w.from),"entry material");
        Vec delta=translate(r.pos,w.start,-1);
        double path=dot(delta,r.dir);
        test(path>=0 && std::abs(path-(r.time-w.time)*299.792458)<1.e-6,"walk clock");
        r.pos=w.start; r.time=w.time;
        b.length+=path;
        log.path+=path;
        (targets.at(m)==2 ? log.first : log.back)++;
      }
      put(out,r); put(truth,b);
    }
    out.close(); truth.close(); test(truth && out,"write");
    return log;
  };
  std::vector<std::future<Log>> done;
  for (int i=0;i<16;++i) done.push_back(std::async(std::launch::async,fix,i));
  Log all;
  for (auto& job:done) {
    auto a=job.get();
    all.n+=a.n; all.first+=a.first; all.back+=a.back; all.path+=a.path;
  }
  test(all.first+all.back==int(entries.size()) && all.n==11340140,"unmatched");
  std::ifstream input(packed/"roots.bin",std::ios::binary);
  std::ofstream output("roots.bin",std::ios::binary);
  std::int64_t header[18];
  test(read(input,header) && header[17]==576530,"bank");
  put(output,header);
  std::map<std::pair<int,int>,exact::Walk> patch;
  for (auto& [m,w]:entries) if (targets.at(m)==2) patch[{w.event,w.track}]=w;
  Bank a;
  int changed=0,n=0;
  while (read(input,a)) {
    auto it=patch.find({a.event,a.track});
    if (it!=patch.end()) {
      const auto& w=it->second;
      test(a.pdg==22 && a.time==w.finalTime && a.energy==w.energy,"bank match");
      a.pos=w.start; a.time=w.time;
      ++changed;
    }
    put(output,a); ++n;
  }
  output.close();
  test(output && n==576530 && changed==all.first,"bank count");
  std::cout<<"rays "<<all.n<<" first "<<all.first<<" back "<<all.back<<" restored_mm "<<all.path<<std::endl;
  return 0;
}
}
int main(int argc,char** argv) {return argc==2 ? odd::mainTask(argv[1]) : 2;}
