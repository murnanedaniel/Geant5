// Untimed replay of the validation sample. Same charged kernel, no shower
// advance. Keep the row keys so the analysis can check the pairing.
struct Response {
  int event, track, step, process, stopped, draws, pdg[2];
  Vec pos, dir;
  double energy, geometric, path, secondary[2];
};
static_assert(sizeof(Response)==120);

__global__ void collect(const Input* s, const Result* output, Response* rows, int n) {
  int i = blockIdx.x*blockDim.x + threadIdx.x;
  if (i>=n) return;
  const Result& y = output[i];
  Response g{};
  g.event = s[i].event;
  g.track = s[i].track;
  g.step = s[i].step;
  int k = y.process;
  // A rejected discrete sample still limited the Geant4 step. Its
  // interaction length was reset before CheckDelta.
  if (k==-4) for (int j=0;j<4;++j) if (y.left[j]==-1) k=j;
  g.process = k;
  g.stopped = y.stopped;
  g.draws = y.draws;
  g.pos = y.pos;
  g.dir = y.dir;
  g.energy = y.energy;
  g.geometric = y.geometric;
  g.path = y.path;
  if (!conservedAtRest(s[i],y) || y.fail || y.n>2) g.draws = -1;
  for (int j=0;j<y.n && j<2;++j) {
    g.pdg[j] = y.child[j].pdg;
    g.secondary[j] = y.child[j].energy;
  }
  rows[i] = g;
}

void validate(fs::path dir, int part) {
  // Bound device memory independently of shower size. Use a new stream
  // key for each file and chunk, disjoint from the cost run.
  constexpr int batch = 1<<20;
  auto* in = allocate<Input>(batch);
  auto* result = allocate<Result>(batch);
  auto* summary = allocate<Response>(batch);
  std::vector<Response> host(batch);
  std::vector<Input> buffer(batch);
  std::vector<Placement> places;
  std::array<int,16> base{};
  for (int j=part;j<16;j+=4) {
    base[j] = places.size();
    append(places,dir/"record"/(std::to_string(j)+".places"));
  }
  auto* volumes = upload(places);
  auto tab = load(dir,places);
  for (int j=part;j<16;j+=4) {
    auto name = std::to_string(j);
    fs::path path = dir/"record"/(name+".input");
    auto bytes = fs::file_size(path);
    require(bytes>0 && bytes%sizeof(Input)==0,"invalid input size");
    std::ifstream stream(path,std::ios::binary);
    std::ofstream saved(name+".gpu",std::ios::binary);
    size_t total = bytes/sizeof(Input);
    size_t rests = 0;
    unsigned seq = 0;
    for (size_t off=0;off<total;off+=batch) {
      int n = std::min<size_t>(batch,total-off);
      require(bool(stream.read(reinterpret_cast<char*>(buffer.data()),sizeof(Input)*n)),"short input");
      require(seq<65536,"stream id");
      unsigned streamId = 0x80000000u | (j<<16) | seq++;
      check(cudaMemcpy(in,buffer.data(),sizeof(Input)*n,cudaMemcpyHostToDevice));
      charged<<<(n+127)/128,128>>>(tab,volumes+base[j],in,n,streamId,result);
      check(cudaGetLastError());
      collect<<<(n+127)/128,128>>>(in,result,summary,n);
      check(cudaMemcpy(host.data(),summary,n*sizeof(Response),cudaMemcpyDeviceToHost));
      for (int i=0;i<n;++i) {
        require(host[i].draws>=0,"invalid step or at-rest conservation failure");
        rests += buffer[i].rest;
      }
      require(bool(saved.write(reinterpret_cast<char*>(host.data()),n*sizeof(Response))),"short output");
    }
    saved.close();
    require(bool(saved),"close output");
    std::cout << "file " << j << " inputs " << total << " checked_rest " << rests << std::endl;
  }
}
