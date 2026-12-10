cmake_minimum_required(VERSION 3.16)
project(Geant5HepEm CXX)

find_package(DD4hep REQUIRED COMPONENTS DDG4)
find_package(Geant4 REQUIRED)
find_package(G4HepEm REQUIRED)

set(CMAKE_CXX_STANDARD 20)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

dd4hep_set_compiler_flags()
dd4hep_add_plugin(Geant5HepEm NOINSTALL
  SOURCES src/G5HepEmPhysics.cpp
  USES DD4hep::DDG4 ${Geant4_LIBRARIES} ${G4HepEm_LIBRARIES}
)
