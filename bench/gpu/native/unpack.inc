// Executed before timing, and again during the warm-up. The compact
// arrays alone provide the reconstructed fields. The full arrays are
// an independent comparison target and are copied only for the audit.
void checkWire(int j,bool reconstruct=false) {
  auto& x=*transfers[j];
  auto& b=buffer[j&1];
  const auto& c=x.n;
  auto* incoming=prepareInput(x.part);
  if (!reconstruct) {
    x.born->pull(b.born,c.children,dma);
    x.ends.pull(b.ends,c.end,dma);
    drainCopies();
  }
  std::vector<Origin> decoded;
  decoded.reserve(c.children);
  std::vector<unsigned char> used(c.polarized);
  const auto read=[&](int index) {
    if (index<0) {
      require(index>=-n,"root reference");
      auto& p=incoming[-1-index];
      return std::make_tuple(p.id,p.weight,p.polarization);
    }
    const auto& p=decoded.at(index);
    return std::make_tuple(p.id,p.weight,p.polarization);
  };
  auto begin=Clock::now();
  for (int k=0;k<c.children;++k) {
    const auto& packed=x.wireBirth->ptr[k];
    auto [parent,w,unused]=read(packed.parent);
    Identity id{parent.event,packed.track,parent.track,parent.root,packed.pdg,packed.creator};
    Vec pol{};
    if (packed.polar>=0) {
      require(!used.at(packed.polar)++,"duplicate polarization");
      pol=x.wirePolar->ptr[packed.polar];
    }
    decoded.push_back({id,packed.time,packed.energy,w,packed.position,packed.direction,
                       pol,packed.parentStep,packed.placement,packed.ordinal});
    if (reconstruct) x.born->ptr[k]=decoded.back();
    else require(cost::bits(decoded.back(),x.born->ptr[k]),"birth round trip");
  }
  for (auto x:used) require(x==1,"unused polarization");
  for (int k=0;k<c.end;++k) {
    const auto& packed=x.wireEnd->ptr[k];
    auto [id,w,pol]=read(packed.source);
    if (reconstruct) {
      x.ends.ptr[k]={id,packed.position,packed.time,packed.energy,packed.step,packed.status,
                     packed.direction,pol};
      continue;
    }
    const auto& ref=x.ends.ptr[k];
    using cost::bits;
    require(bits(id,ref.id) && bits(pol,ref.polarization) && bits(packed.position,ref.position) &&
            bits(packed.direction,ref.direction) && bits(packed.time,ref.timeNs) &&
            bits(packed.energy,ref.kineticMeV) && packed.step==ref.step && packed.status==ref.status,"end round trip");
  }
  auto full=c.children*sizeof(Origin)+c.end*sizeof(End);
  auto compact=c.children*sizeof(EncodedBirth)+c.end*sizeof(EncodedEnd)+c.polarized*sizeof(Vec);
  std::printf("roundtrip rank=%d part=%d births=%d ends=%d polar=%d full=%lu compact=%lu verify_ms=%.6f\n",
              rank,x.part,c.children,c.end,c.polarized,(unsigned long)full,(unsigned long)compact,ms(begin));
}
