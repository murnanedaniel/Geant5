// Write the ODD solenoid field (DD4hep "solenoid": inner field for r < inner radius, outer
// field up to the outer radius, zero outside, for |z| < zmax) as a covfie r-z map that the
// Celeritas DDG4 plugin reads. Units are those of a Celeritas CGS build: cm and gauss.
// The step edges are linear over one grid cell (dr, dz below).
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <covfie/core/algebra/affine.hpp>
#include <covfie/core/backend/primitive/array.hpp>
#include <covfie/core/backend/transformer/affine.hpp>
#include <covfie/core/backend/transformer/linear.hpp>
#include <covfie/core/backend/transformer/strided.hpp>
#include <covfie/core/field.hpp>
#include <covfie/core/parameter_pack.hpp>
#include <covfie/core/vector.hpp>

using field_t = covfie::field<covfie::backend::affine<covfie::backend::linear<
    covfie::backend::strided<covfie::vector::size2, covfie::backend::array<covfie::vector::float2>>>>>;

int main(int argc, char** argv)
{
    if (argc != 9) {
        std::cerr << "usage: make_odd_field out inner_T outer_T rin_cm rout_cm zmax_cm dr_cm dz_cm\n";
        return 2;
    }
    const float bin = std::atof(argv[2]) * 1e4f, bout = std::atof(argv[3]) * 1e4f;
    const float rin = std::atof(argv[4]), rout = std::atof(argv[5]), zmax = std::atof(argv[6]);
    const float dr = std::atof(argv[7]), dz = std::atof(argv[8]);
    const float rmax = rout + 10 * dr, zlim = zmax + 10 * dz;
    const std::size_t nr = static_cast<std::size_t>(std::lround(rmax / dr)) + 1;
    const std::size_t nz = static_cast<std::size_t>(std::lround(2 * zlim / dz)) + 1;
    auto translation = covfie::algebra::affine<2>::translation(0.f, zlim);
    auto scaling = covfie::algebra::affine<2>::scaling(static_cast<float>(nr - 1) / rmax,
                                                        static_cast<float>(nz - 1) / (2 * zlim));
    field_t field(covfie::make_parameter_pack(
        field_t::backend_t::configuration_t(scaling * translation),
        field_t::backend_t::backend_t::configuration_t{},
        field_t::backend_t::backend_t::backend_t::configuration_t{nr, nz}));
    field_t::view_t fv(field);
    auto& strided = fv.backend().get_backend().get_backend();
    for (std::size_t ir = 0; ir < nr; ++ir) {
        for (std::size_t iz = 0; iz < nz; ++iz) {
            const float r = ir * dr, z = -zlim + iz * dz;
            float b = 0;
            if (z > -zmax && z < zmax) b = r < rin ? bin : (r < rout ? bout : 0.f);
            auto& p = strided.at({ir, iz});
            p[0] = 0.f;
            p[1] = b;
        }
    }
    std::ofstream fs(argv[1], std::ofstream::binary);
    field.dump(fs);
    std::cout << "wrote " << argv[1] << " nr=" << nr << " nz=" << nz << " rmax=" << rmax << " zlim=" << zlim << "\n";
    return fs.good() ? 0 : 1;
}
