cmake_minimum_required(VERSION 3.16)
project(Geant5Bench CXX)

find_package(DD4hep REQUIRED COMPONENTS DDG4)
find_package(Geant4 REQUIRED)

set(CMAKE_CXX_STANDARD 20)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

dd4hep_set_compiler_flags()
dd4hep_add_plugin(Geant5Bench NOINSTALL
  SOURCES src/Geant5BenchPlugin.cpp src/Geant5Telemetry.cpp src/Geant5CaloTruth.cpp src/Geant5SlabTrace.cpp
          src/Geant5Window.cpp src/Geant5HitRecord.cpp src/Geant5Readout.cpp src/Geant5SlabWalk.cpp src/Geant5ElectronManager.cpp src/Geant5RangeCensus.cpp
          src/Geant5FieldCensus.cpp src/Geant5NullField.cpp src/Geant5EmSettings.cpp src/Geant5DropCensus.cpp src/Geant5InvisibleCensus.cpp src/Geant5UniformField.cpp
          src/Geant5ZeroFieldStudy.cpp src/Geant5ZeroFieldDriver.cpp
          src/Geant5EmBank.cpp src/Geant5StepDump.cpp src/Geant5Cells.cpp src/Geant5StepRecord.cpp
  USES DD4hep::DDG4 ${Geant4_LIBRARIES}
)
