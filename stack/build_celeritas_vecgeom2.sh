#!/usr/bin/env bash
# VecGeom 1.2.11 with CUDA, then Celeritas with the VecGeom geometry (second install).
set -eo pipefail
source "$G5_REPO/stack/env.sh"
export CUDA_HOME=${CUDA_HOME:-/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9}
export PATH=$CUDA_HOME/bin:$PATH
J=${G5_BUILD_JOBS:-24}
ML=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/math_libs/12.9
export CPATH=$ML/include:${CPATH:-} LIBRARY_PATH=$ML/lib64:${LIBRARY_PATH:-} LD_LIBRARY_PATH=$ML/lib64:$LD_LIBRARY_PATH
export CUDAFLAGS="-I$ML/include"
export LD_LIBRARY_PATH=$CUDA_HOME/lib64:$LD_LIBRARY_PATH
VI=$G5_WP5/install/vecgeom2
if [ ! -f $VI/.done ]; then
cmake -S $G5_WP5/src/VecGeom2 -B $G5_WP5/build/vecgeom2 -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=$VI \
  -DCMAKE_CXX_STANDARD=20 -DCMAKE_CUDA_STANDARD=17 -DBUILD_SHARED_LIBS=ON -DVECGEOM_ENABLE_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=80 \
  -DCMAKE_CUDA_COMPILER=$CUDA_HOME/bin/nvcc -DVECGEOM_BACKEND=Scalar -DVECGEOM_BUILTIN_VECCORE=ON -DVECGEOM_GDML=OFF \
  -DVECGEOM_ROOT=OFF -DBUILD_TESTING=OFF -DVECGEOM_USE_SURF=ON -DVECGEOM_NAV=index
nice cmake --build $G5_WP5/build/vecgeom2 -j $J
cmake --install $G5_WP5/build/vecgeom2 > $G5_WP5/build/vecgeom2/install.log
touch $VI/.done
fi
B=$G5_WP5/build/celeritas_vgs; I=$G5_WP5/install/celeritas_vgs
cmake -S $G5_WP5/src/celeritas -B $B -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$I" -DBUILD_SHARED_LIBS=ON -DCMAKE_PREFIX_PATH=$VI \
  -DCMAKE_CXX_STANDARD=20 -DCMAKE_CUDA_ARCHITECTURES=80 -DCMAKE_CUDA_COMPILER=$CUDA_HOME/bin/nvcc \
  -DCELERITAS_USE_CUDA=ON -DCELERITAS_USE_Geant4=ON -DCELERITAS_USE_DD4hep=ON -DCELERITAS_USE_covfie=ON \
  -DCELERITAS_USE_VecGeom=ON -DCELERITAS_USE_ROOT=ON -DCELERITAS_USE_HepMC3=OFF -DCELERITAS_USE_OpenMP=OFF \
  -DCELERITAS_USE_MPI=OFF -DCELERITAS_USE_PNG=OFF -DCELERITAS_USE_Perfetto=OFF -DCELERITAS_USE_LArSoft=OFF \
  -DCELERITAS_BUILD_TESTS=OFF -DCELERITAS_BUILD_DOCS=OFF -DCELERITAS_BUILD_APPS=ON \
  -DCELERITAS_CORE_GEO=VecGeom -DDD4HEP_LIBRARY_PATH="$LD_LIBRARY_PATH"
nice cmake --build $B -j $J
cmake --install $B --prefix ${G5_CELER_PREFIX:-$I} > $B/install.log
