// Calorimeter cells that Celeritas summed on the device (docs/benchmarks/gpu_two_pass.md), host side.
//
// Celeritas calls these functions by name when G5_CELER_CELLS is set:
//   g5_cell_grid       grid of the detector of a volume, 0 if the detector keeps its steps
//   g5_owner_code      truth owner of a bank particle (Geant5EmBank.cpp)
//   g5_cell_place      DD4hep volume ID of a placement, once per thread and placement
//   g5_cells_deliver   cells of one batch
// Output: cells_<pid>_<n>.bin in the working directory, one file per thread. Record (48 bytes, little endian):
// int32 event of the bank, int32 truth owner (index in MCParticles of the first pass, -1: none); uint64 cell ID;
// double energy (MeV); float earliest time (ns); uint32 number of steps; float cell centre x, y, z (mm);
// int32 collection (0, 1: ECal barrel, endcap; 2, 3: HCal barrel, endcap), plus 4 if past the readout window,
// plus 8 if inside it but past the time cut of the calorimeter digitisation (10 ns). DDCaloDigi compares every
// contribution with that cut, so a sum over it would add late energy to the digitised cell.
// The records of a batch are sorted by event, collection, cell, time class and owner.
#include <DD4hep/Detector.h>
#include <DD4hep/Readout.h>
#include <DD4hep/Segmentations.h>
#include <DD4hep/detail/SegmentationsInterna.h>
#include <DDG4/Geant4Mapping.h>
#include <DDG4/Geant4VolumeManager.h>
#include <DDSegmentation/SegmentationParameter.h>

#include <G4AffineTransform.hh>
#include <G4LogicalVolume.hh>
#include <G4NavigationHistory.hh>
#include <G4ThreeVector.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VSensitiveDetector.hh>
#include <G4VTouchable.hh>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>
#include <unistd.h>

int g5_bank_event(int g4event);  // Geant5EmBank.cpp: first event of the bank in a Geant4 event

namespace {
  struct Entry {  // celeritas::CellEntry
    uint64_t place;
    uint32_t owner, steps;
    double energy;
    float time, unused;
  };
  static_assert(sizeof(Entry) == 32);
  struct Record {
    int32_t event, owner;
    uint64_t cell;
    double energy;
    float time;
    uint32_t steps;
    float x, y, z;
    int32_t collection;
  };
  static_assert(sizeof(Record) == 48);

  struct Grid {
    int type{0}, collection{-1};
    double size[2]{0, 0};  // cm
    dd4hep::Segmentation segmentation;
  };
  struct Place {
    const Grid* grid;
    dd4hep::VolumeID volume;
    G4AffineTransform toGlobal;
  };
  std::vector<Place>& places() { static thread_local std::vector<Place> p; return p; }

  [[noreturn]] void stop(const std::string& what) {
    std::printf("G5_CELLS %s\n", what.c_str());
    std::fflush(stdout);
    std::abort();
  }

  const Grid& gridOf(const G4LogicalVolume* lv) {
    static thread_local std::unordered_map<const G4LogicalVolume*, Grid> known;
    auto [it, isNew] = known.try_emplace(lv);
    Grid& g = it->second;
    const G4VSensitiveDetector* sd = isNew ? lv->GetSensitiveDetector() : nullptr;
    if (!sd) return g;
    static const char* names[] = {"ECalBarrelCollection", "ECalEndcapCollection", "HCalBarrelCollection", "HCalEndcapCollection"};
    auto& det = dd4hep::Detector::getInstance();
    dd4hep::Readout ro = det.sensitiveDetector(sd->GetName()).readout();
    for (int i = 0; i < 4; ++i) {
      if (!ro.isValid() || std::strcmp(ro.name(), names[i]) != 0) continue;
      g.collection = i;
      g.segmentation = ro.segmentation();
      const std::string type = g.segmentation.type();
      g.type = type == "CartesianGridXY" ? 1 : type == "CartesianGridXZ" ? 2 : 0;
      const std::string second = g.type == 1 ? "y" : "z";
      if (!g.type) stop("no rule for a segmentation of type " + type);
      auto value = [&](const std::string& n) { return std::stod(g.segmentation.segmentation()->parameter(n)->value()); };
      if (value("offset_x") != 0 || value("offset_" + second) != 0) stop("grid with an offset");
      g.size[0] = value("grid_size_x");
      g.size[1] = value("grid_size_" + second);
    }
    return g;
  }
}  // namespace

extern "C" int g5_cell_grid(const G4LogicalVolume* lv, double* size) {
  const Grid& g = gridOf(lv);
  size[0] = g.size[0];
  size[1] = g.size[1];
  return g.type;
}

extern "C" int g5_cell_place(const G4VTouchable* t) {
  const Grid& g = gridOf(t->GetVolume()->GetLogicalVolume());
  if (!g.type) stop("cell in a volume without a grid: " + std::string(t->GetVolume()->GetName()));
  const auto volume = dd4hep::sim::Geant4Mapping::instance().volumeManager().volumeID(t);
  places().push_back({&g, dd4hep::VolumeID(volume), t->GetHistory()->GetTopTransform().Inverse()});
  return int(places().size()) - 1;
}

extern "C" void g5_cells_deliver(int g4event, const void* data, std::size_t n, const int* handle) {
  static thread_local std::FILE* file = nullptr;
  static thread_local std::vector<Record> out;
  if (!file) {
    static std::atomic<int> serial{0};
    const std::string name = "cells_" + std::to_string(::getpid()) + "_" + std::to_string(serial++) + ".bin";
    file = std::fopen(name.c_str(), "wb");
    if (!file) { std::perror(name.c_str()); std::abort(); }
  }
  const int first = g5_bank_event(g4event);
  const Entry* in = static_cast<const Entry*>(data);
  out.resize(n);
  for (std::size_t i = 0; i < n; ++i) {
    const Entry& e = in[i];
    const Place& p = places()[handle[i]];
    const int a = int16_t(e.place >> 16), b = int16_t(e.place);
    const double u = a * p.grid->size[0], v = b * p.grid->size[1];
    const dd4hep::Position local(u, p.grid->type == 1 ? v : 0, p.grid->type == 1 ? 0 : v);
    const G4ThreeVector at = p.toGlobal.TransformPoint(G4ThreeVector(10 * local.x(), 10 * local.y(), 10 * local.z()));
    const uint32_t code = e.owner >> 2, when = e.owner & 3;
    Record& r = out[i];
    r.event = first + int(code >> 20);
    r.owner = int(code & 0xfffff);
    r.cell = p.grid->segmentation.cellID(local, local, p.volume);
    r.energy = e.energy;
    r.time = e.time;
    r.steps = e.steps;
    r.x = float(at.x());
    r.y = float(at.y());
    r.z = float(at.z());
    r.collection = p.grid->collection + (when == 2 ? 4 : when == 1 ? 8 : 0);
  }
  std::sort(out.begin(), out.end(), [](const Record& a, const Record& b) {
    if (a.event != b.event) return a.event < b.event;
    if ((a.collection & 3) != (b.collection & 3)) return (a.collection & 3) < (b.collection & 3);
    if (a.cell != b.cell) return a.cell < b.cell;
    return a.collection != b.collection ? a.collection < b.collection : a.owner < b.owner;
  });
  if (std::fwrite(out.data(), sizeof(Record), n, file) != n || std::fflush(file) != 0) { std::perror("G5_CELLS"); std::abort(); }
}
