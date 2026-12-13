// A negative slot identifies an uploaded root. Nonnegative slots are
// in birth order. Parents always enter a wave before their daughters.
struct EncodedBirth {
  Vec position,direction;
  double time,energy;
  U64 track,parentStep;
  int parent,placement,pdg,creator,ordinal,polar;
};
struct EncodedEnd {
  Vec position,direction;
  double time,energy;
  U64 step;
  int status,source;
};
static_assert(sizeof(EncodedBirth)==104 && sizeof(EncodedEnd)==80);
constexpr int polarCapacity=maxEnds/4;
struct Wire {
  EncodedBirth* birth;
  EncodedEnd* end;
  Vec* polar;
};
inline Wire allocateWire() {
  return {allocate<EncodedBirth>(maxEnds),allocate<EncodedEnd>(maxEnds),allocate<Vec>(polarCapacity)};
}
