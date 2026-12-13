cmake_minimum_required(VERSION 3.16)
project(G5Balance CXX)
find_package(DD4hep REQUIRED COMPONENTS DDG4)
find_package(Geant4 REQUIRED)
set(CMAKE_CXX_STANDARD 20)
dd4hep_set_compiler_flags()
dd4hep_add_plugin(G5Balance NOINSTALL SOURCES Balance.cpp
                  USES DD4hep::DDG4 ${Geant4_LIBRARIES})
