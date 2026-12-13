// Only execution options are variable. All requests still use
// the same physics data, geometry, queues, scoring and closure tests.
const char* source=std::getenv("G5_LIVE_GENES");
const unsigned bits=source ? std::stoul(source) : 0;
require(bits<128,"unknown execution option");
if (bits&1u) {
  static_assert(sizeof(Start)==18*sizeof(uint4) && slots%32==0);
  for (auto& q:d.q) q.tile.base=reinterpret_cast<uint4*>(q.charged);
}
d.db.model.charged.placedRates=bits&2;
d.db.model.loss.clearance=bits&4;
d.db.model.loss.geometryErrors=std::getenv("G5_VALIDATE_SAFETY") ? &d.c->failed : nullptr;
d.threshold=32768<<((bits>>3)&3);
constexpr int tails[]={4,2,8,16};
d.tail=tails[(bits>>5)&3];
std::printf("G5_LIVE_GENES bits=%u threshold=%d tail=%d verify=%d\n",bits,d.threshold,d.tail,
            int(d.db.model.loss.geometryErrors!=nullptr));
