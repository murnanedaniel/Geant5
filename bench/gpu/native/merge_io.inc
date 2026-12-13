// Inside Pipe. Upload and consumption share exactly one device staging
// allocation. Never overwrite it before the previous unpack has retired.
cudaStream_t incoming{};
cudaEvent_t gathered{};
int prefetched=-1;
bool splitTail=false;
struct Progress {
  int births{},ends{},snapshots{};
};
Progress copied[2]{};

void decodePrefetch(int key) {
  require(prefetched==key && gathered,"unexpected prefetched group");
  check(cudaStreamWaitEvent(stream,gathered,0));
  unpack<<<(n+127)/128,128,0,stream>>>(staging,start,n,nullptr,nullptr);
  check(cudaGetLastError());
  prefetched=-1;
}

template<class T>
void prefixCopy(Pinned<T>& dest,const T* src,int& sent,int last) {
  require(src && sent>=0 && sent<=last && size_t(last)<=dest.size,"prefix extent");
  if (last>sent) {
    check(cudaMemcpyAsync(dest.ptr+sent,src+sent,size_t(last-sent)*sizeof(T),
                          cudaMemcpyDeviceToHost,dma));
    sent=last;
  }
}
void deliverPrefix(int j,const Counters& c) {
  auto& x=*transfers[j];
  auto& p=copied[j];
  const auto& wire=buffer[j].wire;
  prefixCopy(*x.wireBirth,wire.birth,p.births,c.children);
  prefixCopy(*x.wireEnd,wire.end,p.ends,c.end);
}

// The conditional body has finished every kernel in this wave before
// publishing the counts. Future waves can only append to these arrays.
// The next launch restores just the conditional handle, retaining queue
// state, tracking counters, random streams, partial sums and output slots.
void launchTail(int j,cudaGraphExec_t selected) {
  check(cudaMemsetAsync(&d.c->streamTail,1,sizeof(d.c->streamTail),stream));
  for (;;) {
    check(cudaGraphLaunch(selected,stream));
    stats.pull(d.c,1,stream);
    check(cudaStreamSynchronize(stream));
    const auto& c=*stats.ptr;
    require(!c.failed,"interrupted final graph");
    if (!c.streamTail) break;
    auto& p=copied[j];
    ++p.snapshots;
    require(c.iteration==p.snapshots*8 && c.iteration<=192,"tail progression");
    deliverPrefix(j,c);
  }
}
