struct Assignment {
  int id;
  double energy;
  std::size_t begin,end;
};
using Sets=std::array<std::vector<Particle>,8>;
Sets arrangeInputs(fs::path source,bool sorted) {
  Sets data;
  std::vector<Particle> raw;
  raw.reserve(5181324);
  for (int j=0;j<16;++j) {
    auto input=bank(source,j);
    raw.insert(raw.end(),input.begin(),input.end());
  }
  require(raw.size()==5181324,"initial population");
  auto start=Clock::now();
  std::vector<Assignment> events;
  std::size_t i=0;
  for (int e=0;e<128;++e) {
    auto begin=i;
    double incident=0.;
    while (i<raw.size() && raw[i].id.event==unsigned(e)) {
      incident+=raw[i].kineticMeV+rest(raw[i].id.pdg);
      ++i;
    }
    require(i>begin && incident>0,"invalid source");
    events.push_back({e,incident,begin,i});
  }
  require(i==raw.size(),"missing root");
  if (sorted) std::stable_sort(events.begin(),events.end(),[](auto& a,auto& b){return a.energy>b.energy;});
  double sum[8]{};
  int count[8]{};
  std::size_t sizes[8]{};
  std::array<int,128> dest{};
  for (auto& e:events) {
    int k=e.id/16;
    if (sorted) {
      k=-1;
      for (int j=0;j<8;++j)
        if (count[j]<16 && (k<0 || sum[j]<sum[k])) k=j;
    }
    require(k>=0,"group capacity");
    dest[e.id]=k;
    ++count[k];
    sizes[k]+=e.end-e.begin;
    sum[k]+=e.energy;
  }
  double assign=ms(start);
  for (int j=0;j<8;++j) {
    require(count[j]==16,"event count");
    data[j].reserve(sizes[j]);
  }
  for (auto& p:raw) data[dest[p.id.event]].push_back(p);
  std::cout<<"assignment_ms "<<assign<<" assignment_and_pack_ms "<<ms(start)<<std::endl;
  std::ofstream out("assignment.csv");
  out<<"event,incident_mev,roots,group\n"<<std::setprecision(17);
  for (auto& e:events) out<<e.id<<','<<e.energy<<','<<e.end-e.begin<<','<<dest[e.id]<<'\n';
  out.close(); require(bool(out),"assignment");
  return data;
}

void compareContributions(const Download& x) {
  const char* dir=std::getenv("G5_CROSSCHECK");
  require(dir,"missing compare directory");
  int begin=0;
  while (begin<x.n.hit) {
    auto e=x.hits.ptr[begin].particle.event;
    int end=begin+1;
    while (end<x.n.hit && x.hits.ptr[end].particle.event==e) ++end;
    auto file=fs::path(dir)/(std::to_string(e)+".bin");
    auto bytes=(end-begin)*sizeof(Contribution);
    const char* p=reinterpret_cast<const char*>(x.hits.ptr+begin);
    if (!std::getenv("G5_BALANCE")) {
      require(!fs::exists(file),"duplicate event");
      std::ofstream f(file,std::ios::binary);
      f.write(p,bytes); f.close(); require(bool(f),"cross-check write");
    } else {
      std::ifstream f(file,std::ios::binary);
      std::vector<char> stored(bytes);
      require(fs::file_size(file)==bytes && f.read(stored.data(),bytes) &&
              !std::memcmp(stored.data(),p,bytes),"grouping changed a hit");
    }
    std::cout<<"checked_event "<<e<<" "<<end-begin<<std::endl;
    begin=end;
  }
}
