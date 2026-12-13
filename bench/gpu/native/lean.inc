// Run an additional, complete preflight with the uncompressed output
// pointers null. Decode from the delivered bytes and compare by key with
// the opposite buffer, whose records came from the regular control.
void encodedOnly() {
  select();
  require(d.wire.birth && d.wire.end,"missing encoded storage");
  for (int j=0;j<2;++j) {
    auto& b=buffer[j];
    auto& other=buffer[1-j];
    auto thin=d;
    thin.ends=nullptr;
    thin.born=nullptr;
    thin.back=b.back;
    thin.wire=b.wire;
    auto prior=baseline;
    prior.hits=other.hits;
    prior.ends=other.ends;
    prior.born=other.born;
    prior.backs=other.back;
    prior.ref=transfers[1-j]->n;
    require(prior.ends!=b.ends && prior.born!=b.born && prior.hits!=b.hits &&
            prior.backs!=b.back,"control aliases test");
    for (int score:{1,0}) {
      check(cudaGraphExecDestroy(b.exec[score]));
      thin.hits=score ? d.hits : nullptr;
      b.exec[score]=graph(thin,stream);
    }
    issue(j,j,1,true);
    scoreBank(j);
    copyBank(j,1);
    drainCopies();
    auto& x=*transfers[j];
    checkWire(j,true);
    verifyLineage(x);
    check(cudaMemcpyAsync(b.born,x.born->ptr,x.n.children*sizeof(Origin),cudaMemcpyHostToDevice,stream));
    check(cudaMemcpyAsync(b.ends,x.ends.ptr,x.n.end*sizeof(End),cudaMemcpyHostToDevice,stream));
    check(cudaStreamSynchronize(stream));
    thin.born=b.born;
    thin.ends=b.ends;
    prior.test(false,thin,x.n,out);
    std::cout<<"wire_only "<<rank<<" "<<j<<" "<<x.n.children<<" "<<x.n.end<<std::endl;
  }
}
