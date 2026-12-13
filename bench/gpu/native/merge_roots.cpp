// Preserve the source order of the track records within each event.
#include "input.hh"
#include <iostream>
#include <fstream>
#include <filesystem>
#include <vector>
#include <algorithm>
#include <unordered_set>
#include <stdexcept>
#include <cmath>

namespace fs=std::filesystem;
using namespace odd;
void check(bool pass) { if (!pass) throw std::runtime_error("invalid root bank"); }
int main(int argc,char** argv) {
  check(argc>=4);
  const int n=std::stoi(argv[2]);
  std::vector<std::int64_t> header{n*(argc-3),0};
  std::ofstream out(argv[1],std::ios::binary);
  out.seekp((header[0]+2)*8);
  for (int k=3;k<argc;++k) {
    std::vector<std::vector<Bank>> groups(n);
    for (auto& path:fs::directory_iterator(argv[k])) {
      if (path.path().filename().string().find("tracks_")!=0) continue;
      std::ifstream in(path.path(),std::ios::binary);
      Track t;
      while (in.read(reinterpret_cast<char*>(&t),sizeof t)) {
        check(t.event>=0 && t.event<n && t.track>0 && (t.kind==1 || t.kind==2));
        check((t.pdg==22 || std::abs(t.pdg)==11) && t.energy>0 && std::isfinite(t.time+t.energy));
        groups[t.event].push_back({(k-3)*n+t.event,t.track,t.parent,t.pdg,
          short(t.process<0 ? -1 : t.process/1000),short(t.process<0 ? -1 : t.process%1000),
          t.kind-1,t.position,t.time,t.energy,float(t.direction.x),float(t.direction.y),float(t.direction.z),1.f});
      }
      check(in.eof() && !in.gcount());
    }
    for (const auto& group:groups) {
      std::unordered_set<int> tracks;
      check(!group.empty());
      for (auto& row:group) check(tracks.insert(row.track).second);
      out.write(reinterpret_cast<const char*>(group.data()),group.size()*sizeof(Bank));
      std::cout<<group[0].event<<","<<group.size()<<"\n";
      header.push_back(header.back()+group.size());
    }
  }
  check(header.size()==std::size_t(header[0]+2));
  out.seekp(0);
  out.write(reinterpret_cast<const char*>(header.data()),header.size()*8);
  out.close();
  check(out && fs::file_size(argv[1])==header.size()*8+header.back()*sizeof(Bank));
}
