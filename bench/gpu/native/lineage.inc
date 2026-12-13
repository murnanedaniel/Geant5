// Verify the first completed host bank outside the timed region.
// A device child is appended after its parent has entered the graph.
// Requiring each parent to exist already also rules out cycles.
void verifyLineage(const Download& x) {
#ifdef G5_FILE_STREAM
  require(currentReference==x.part,"wrong lineage control");
  std::array<std::unordered_set<U64>,5120> trees;
#elif defined(G5_EXTENDED)
  std::array<std::unordered_set<U64>,1024> trees;
#elif defined(G5_FRESH_BANK)
  std::array<std::unordered_set<U64>,512> trees;
#else
  std::array<std::unordered_set<U64>,128> trees;
#endif
  auto* starts=prepareInput(x.part);
  for (int i=0;i<n;++i) {
    const auto& id=starts[i].id;
    auto& q=trees.at(id.event+eventBase(x.part));
    if (q.empty()) q.reserve(700000);
    require(q.insert(id.track).second,"duplicate input key");
  }
  auto tree=[&](const Identity& id) -> auto& {
#ifdef G5_GROUPED
    require(id.event<trees.size(),"invalid group");
#elif defined(G5_DISTINCT)
    require(id.event/8==unsigned(4*rank+x.part),"wrong event block");
#else
    require(id.event/16==unsigned(x.part),"wrong partition");
#endif
    return trees.at(id.event);
  };
  for (int i=0;i<x.n.children;++i) {
    const auto& row=x.born->ptr[i];
    auto& q=tree(row.id);
    require(q.count(row.id.parent) && q.count(row.id.root) && q.insert(row.id.track).second,
            "missing parent or duplicate child");
    require(row.placement>=0 && row.parentStep>0 && row.ordinal>=0 && row.ordinal<2 &&
            row.energy>=0 && std::isfinite(row.energy+row.time+row.weight+dot(row.position,row.direction)),
            "invalid birth");
  }
  for (int i=0;i<x.n.hit;++i) {
    const auto& id=x.hits.ptr[i].particle;
    require(tree(id).count(id.track)==1,"unowned contribution");
  }
  for (int i=0;i<x.n.end;++i) {
    const auto& id=x.ends.ptr[i].id;
    require(tree(id).erase(id.track)==1,"unexpected track end");
  }
  for (int i=0;i<x.n.back;++i) {
    const auto& row=x.back.ptr[i];
    if (row.reason==Transfer::vacancy) continue;
    const auto& id=row.particle.id;
    require(tree(id).erase(id.track)==1,"unexpected return");
  }
  for (const auto& q:trees) require(q.empty(),"unterminated track");
  std::cout<<"ancestry "<<rank<<" children "<<x.n.children<<" birth_bytes "<<x.n.children*sizeof(Origin)
           <<" end_bytes "<<x.n.end*sizeof(End)<<" hits "<<x.n.hit<<std::endl;
}
