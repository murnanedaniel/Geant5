#pragma once
#include "../shower/geometry.hh"
namespace odd {
using namespace shower;
struct Track {
  int event,track,parent,pdg,kind,process,couple,volume,steps,status;
  double energy;
  Vec position;
  double time;
  Vec direction;
};
struct Ray {
  Vec pos,dir;
  double time,energy;
  int placement,event,track,serial;
};
static_assert(sizeof(Ray)==80);
struct Label {
  double length,energy,deposit;
  int process,steps,planes,endMaterial;
};
struct Bank {
  int event,track,parent,pdg;
  short type,subtype;
  int flag;
  Vec pos;
  double time,energy;
  float x,y,z,weight;
};
static_assert(sizeof(Bank)==80);
}
