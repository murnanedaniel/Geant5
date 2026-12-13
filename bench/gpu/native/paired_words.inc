// Each card has a private selector. Do not modify a constant while
// a kernel on that card could be reading it.
void selectWords(int mode) {
  check(cudaDeviceSynchronize());
  int mismatch=0;
  check(cudaMemcpyFromSymbol(&mismatch,g5c::invalidPair,sizeof(mismatch)));
  require(!mismatch,"Philox value or word selection differs");
  check(cudaMemcpyToSymbol(g5c::pairedWords,&mode,sizeof(mode)));
  int readback=-1;
  check(cudaMemcpyFromSymbol(&readback,g5c::pairedWords,sizeof(readback)));
  require(mode==readback,"Philox pairing selector");
}

// Include the carry from rounding the midpoint above the largest
// 53-bit integer. The output interval must match the old conversion.
__global__ void edgeWords() {
  constexpr unsigned endpoint[]={0u,31u,32u,63u,64u,0x7fffff80u,0x7fffffffu,
                                 0x80000000u,0x80000040u,0xffffffbfu,0xffffffffu};
  constexpr unsigned count=sizeof(endpoint)/sizeof(*endpoint);
  unsigned i=threadIdx.x;
  if (i>=count*count) return;
  unsigned x=endpoint[i/count],y=endpoint[i%count];
  auto a=g5c::pairValue(x,y);
  auto b=g5c::indexedValue(0,x,y,0,0);
  auto c=g5c::indexedValue(2,0,0,x,y);
  if (__double_as_longlong(a)!=__double_as_longlong(b) ||
      __double_as_longlong(a)!=__double_as_longlong(c)) atomicOr(&g5c::invalidPair,1);
}
