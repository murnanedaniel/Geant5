// One index per placement. A zero code forces the existing full query.
// Identical six-face sets share storage only on exact bit agreement.
struct Shape {
  Face face[6];
};
struct View {
  photonwarp::GeometryView placement;
  const int* id;
  const Shape* solids;
};
static_assert(sizeof(Shape)==24*sizeof(U64));
std::array<View,4> shapes{};

void make(const Device& d,int rank,photonwarp::GeometryView view) {
  const auto n=d.db.nodeBytes/sizeof(Node);
  std::vector<Node> nodes(n);
  std::vector<photonwarp::Slab> slabs(n);
  auto& g=d.db.nav.geo;
  check(cudaMemcpy(nodes.data(),g.nodes,d.db.nodeBytes,cudaMemcpyDeviceToHost));
  check(cudaMemcpy(slabs.data(),view.faces,n*sizeof(slabs[0]),cudaMemcpyDeviceToHost));
  int count=0;
  for (size_t i=0;i<n;++i) if (slabs[i].tag&3) {
    const auto& v=nodes[i];
    require(!v.children && v.solid.outer==6 && !v.solid.inner &&
            v.solid.first>=0 && v.solid.first<10000000,"unexpected linked placement");
    count=std::max(count,v.solid.first+6);
  }
  require(count>0,"empty face export");
  std::vector<Face> faces(count);
  check(cudaMemcpy(faces.data(),g.faces,count*sizeof(Face),cudaMemcpyDeviceToHost));
  using Key=std::array<U64,24>;
  std::map<Key,int> index;
  std::vector<int> ids(n,-1);
  std::vector<Shape> records;
  for (size_t i=0;i<n;++i) if (slabs[i].tag&3) {
    const auto* ptr=faces.data()+nodes[i].solid.first;
    Key key;
    std::memcpy(key.data(),ptr,sizeof(Shape));
    auto match=index.emplace(key,int(records.size()));
    if (match.second) {
      Shape record;
      std::memcpy(&record,ptr,sizeof(Shape));
      records.push_back(record);
    }
    ids[i]=match.first->second;
  }
  View data{view,upload(ids),upload(records)};
  std::vector<Shape> test(records.size());
  std::vector<int> back(n);
  check(cudaMemcpy(test.data(),data.solids,test.size()*sizeof(Shape),cudaMemcpyDeviceToHost));
  check(cudaMemcpy(back.data(),data.id,n*sizeof(int),cudaMemcpyDeviceToHost));
  require(ids==back,"placement index upload");
  for (size_t i=0;i<n;++i) if (back[i]>=0) {
    const auto* original=faces.data()+nodes[i].solid.first;
    require(!std::memcmp(&test.at(back[i]),original,sizeof(Shape)),"different placed solid");
  }
  shapes.at(rank)=data;
  std::printf("charge_solids rank=%d indexed=%zu distinct=%zu\n",rank,
              size_t(std::count_if(ids.begin(),ids.end(),[](int k){return k>=0;})),records.size());
}

__device__ inline bool interior(View v,const Particle& p,double tolerance,Crossing& result) {
  const int id=p.placement;
  const auto& a=v.placement.faces[id];
  if (!(a.tag&3u)) return false;
  const auto& basis=v.placement.frames[a.frame];
  const Vec x=translate(a.offset,basis.direction(p.position),1.);
  const Vec u=basis.direction(p.direction);
  const bool z=a.tag&4u;
  const double w=z ? x.z : x.y, dw=z ? u.z : u.y;
  const bool forward=dw>0;
  if (!(a.tag&(1u<<forward)) || fabs(dw)<1.e-5 || fabs(w)>a.half+tolerance) return false;
  int to=id+(forward ? 1 : -1);
  const auto& b=v.placement.faces[to];
  double room=a.half-(forward ? w : -w);
  if (fabs(room)<=tolerance) room=0;
  const auto path=room/fabs(dw);
  const auto end=translate(x,u,path);
  if (fabs(end.x)>fmin(a.width+a.slope*end.z,b.width+b.slope*end.z)-1.e-6 ||
      fabs(z ? end.y : end.z)>fmin(a.span,b.span)-1.e-6) return false;
  double safety=farAway;
  const auto& solid=v.solids[v.id[id]];
#pragma unroll
  for (int k=0;k<6;++k) {
    const auto& f=solid.face[k];
    double distance=f.bound-dot(f.normal,x);
    if (fabs(distance)<=tolerance) distance=0.;
    safety=fmin(safety,distance);
  }
  if (!(safety>=0)) return false;
  result={path,safety,to};
  return true;
}
