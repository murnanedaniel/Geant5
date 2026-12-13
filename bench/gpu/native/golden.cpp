#include "input.hh"
#include <algorithm>
#include <array>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <future>
#include <iostream>
#include <map>
#include <sstream>
#include <tuple>
#include <unordered_set>
#include <vector>

namespace odd {
namespace fs=std::filesystem;
void need(bool ok,const char* reason) {
  if (!ok) throw std::runtime_error(reason);
}
template<class T> bool get(std::istream& f,T& x) {
  if (f.read(reinterpret_cast<char*>(&x),sizeof x)) return true;
  need(f.eof() && !f.gcount(),"short input");
  return false;
}
struct Reader {
  std::vector<char> buffer;
  std::ifstream file;
  explicit Reader(fs::path path):buffer(4<<20) {
    file.rdbuf()->pubsetbuf(buffer.data(),buffer.size());
    file.open(path,std::ios::binary);
    need(file.good(),"open");
  }
};
using Key=std::tuple<int,int,int>;
struct Block { std::vector<Bank> rows; std::vector<std::int64_t> edges; };
Block extract(fs::path a,int job,int events,int born,int entered,Geometry geo) {
  auto folder=a/("cpu-"+std::to_string(job))/"record";
  std::map<int,int> material;
  std::ifstream map(a/"align-63089643.out");
  std::string line;
  while (std::getline(map,line)) {
    std::istringstream f(line);
    int from,to,source;
    std::string name;
    long count;
    if ((f>>source>>name>>from>>to>>count) && source==job) material[from]=to;
  }
  need(material.size()==8,"material table");
  std::array<std::future<std::vector<Track>>,16> tracks;
  for (int i=0;i<16;++i) tracks[i]=std::async(std::launch::async,[&,i]{
    Reader f(folder/("tracks_116_"+std::to_string(i)+".bin"));
    Track t;
    std::vector<Track> rows;
    while (get(f.file,t)) if (t.kind==1 || t.kind==2) rows.push_back(t);
    return rows;
  });
  Block out;
  out.rows.reserve(born+entered);
  std::map<Key,int> targets;
  int newTracks=0;
  for (auto& source:tracks) for (const auto& t:source.get()) {
    need(t.event>=0 && t.event<events && t.track>0 && t.energy>0 &&
         (t.pdg==22 || std::abs(t.pdg)==11),"invalid track");
    if (t.kind==1) ++newTracks;
    if (t.pdg==22 && t.kind==2)
      need(targets.emplace(Key{t.event,t.track,t.steps},out.rows.size()).second,"duplicate entrance");
    out.rows.push_back({t.event,t.track,t.parent,t.pdg,short(t.process<0 ? -1 : t.process/1000),
                        short(t.process<0 ? -1 : t.process%1000),t.kind-1,t.position,t.time,t.energy,
                        float(t.direction.x),float(t.direction.y),float(t.direction.z),1.f});
  }
  need(int(out.rows.size())==born+entered && newTracks==born,"Geant4 counters");
  std::array<std::future<std::map<int,exact::Walk>>,16> walks;
  for (int i=0;i<16;++i) walks[i]=std::async(std::launch::async,[&,i]{
    Reader data(folder/(std::to_string(i)+".walk"));
    std::map<int,exact::Walk> changes;
    exact::Walk first{},w{};
    bool start=true;
    while (get(data.file,w)) {
      if (start) first=w;
      start=w.reason!=-1;
      if (!start) continue;
      auto target=targets.find({w.event,w.track,w.step+1});
      if (target==targets.end()) continue;
      need(first.event==w.event && first.track==w.track && first.step<w.step,"walk code");
      const auto& r=out.rows.at(target->second);
      need(r.time==w.finalTime && r.energy==w.energy && !std::memcmp(&r.pos,&w.end,sizeof(Vec)),"walk join");
      int id=geo.locate(first.start,first.dir);
      need(id>=0 && geo.nodes[id].couple==material.at(first.from),"entry location");
      need(changes.emplace(target->second,first).second,"duplicate correction");
    }
    need(start,"incomplete walk");
    return changes;
  });
  std::map<int,exact::Walk> changes;
  for (auto& task:walks) {
    auto local=task.get();
    changes.merge(local);
    need(local.empty(),"cross-worker duplicate");
  }
  for (auto& [k,w]:changes) {
    auto& r=out.rows.at(k);
    r.time=w.time;
    r.pos=w.start;
  }
  std::stable_sort(out.rows.begin(),out.rows.end(),[](const auto& a,const auto& b){return a.event<b.event;});
  std::size_t at=0;
  for (int e=0;e<events;++e) {
    out.edges.push_back(at);
    std::unordered_set<int> unique;
    while (at<out.rows.size() && out.rows[at].event==e)
      need(unique.insert(out.rows[at++].track).second,"duplicate track key");
    need(!unique.empty(),"missing event");
  }
  out.edges.push_back(at);
  need(at==out.rows.size(),"coverage");
  std::cout<<"job "<<job<<" events "<<events<<" born "<<born<<" entered "<<entered
           <<" restored "<<changes.size()<<" roots "<<at<<std::endl;
  return out;
}
void write(const Block& block,std::string path) {
  std::ofstream file(path,std::ios::binary);
  std::int64_t size=block.edges.size()-1;
  file.write(reinterpret_cast<char*>(&size),8);
  file.write(reinterpret_cast<const char*>(block.edges.data()),block.edges.size()*8);
  file.write(reinterpret_cast<const char*>(block.rows.data()),block.rows.size()*sizeof(Bank));
  file.close();
  need(bool(file),"write");
}
void run(fs::path a) {
  Reader in(a/"geo-63090933/geometry.bin");
  Header h{};
  need(get(in.file,h) && h.magic==magic,"geometry");
  std::vector<Node> nodes(h.nodes);
  std::vector<Face> faces(h.faces);
  in.file.read(reinterpret_cast<char*>(nodes.data()),nodes.size()*sizeof(Node));
  in.file.read(reinterpret_cast<char*>(faces.data()),faces.size()*sizeof(Face));
  need(bool(in.file),"truncated geometry");
  Geometry geo{nodes.data(),faces.data(),h.roots,h.tolerance/2};
  Block all=extract(a,63085096,16,547355,29175,geo);
  write(all,"initial.bin");
  Reader ref(a/"p3-input-63103922/roots.bin"),test("initial.bin");
  std::array<char,4096> x,y;
  do {
    ref.file.read(x.data(),x.size()); test.file.read(y.data(),y.size());
    need(ref.file.gcount()==test.file.gcount() && !std::memcmp(x.data(),y.data(),ref.file.gcount()),"bank bytes");
  } while (ref.file);
  need(ref.file.eof() && test.file.eof(),"bank comparison");
  auto tail=extract(a,63087865,112,4346493,258301,geo);
  for (std::size_t i=1;i<tail.edges.size();++i) all.edges.push_back(all.rows.size()+tail.edges[i]);
  for (auto& r:tail.rows) r.event+=16;
  all.rows.insert(all.rows.end(),tail.rows.begin(),tail.rows.end());
  need(all.edges.size()==129 && all.edges.back()==5181324 && all.rows.size()==5181324,"combined roots");
  write(all,"roots.bin");
  std::ofstream counts("events.csv");
  counts<<"event,roots\n";
  for (int e=0;e<128;++e) counts<<e<<','<<all.edges[e+1]-all.edges[e]<<'\n';
}
}
int main(int argc,char** argv) {
  odd::need(argc==2,"golden ASTRA");
  odd::run(argv[1]);
}
