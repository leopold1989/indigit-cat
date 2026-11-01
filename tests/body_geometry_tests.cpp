#include "vehicle/neutral_body.hpp"
#include "vehicle/studio_geometry.hpp"
#include "vehicle/studio_assembly.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>

int main(int argc, char** argv) {
    namespace d = vehicle::display;
    try {
        std::size_t quads = 0, windows = 0;
        d::visitNeutralBodyPatches([&](const char*, int rows, int columns, auto surface, bool window = false, bool = false) {
            quads += rows * columns;
            if (window)
                windows += rows * columns;
            for (int i = 0; i <= rows; ++i)
                for (int j = 0; j <= columns; ++j) {
                    const auto p = surface(double(i) / rows, double(j) / columns);
                    if (!std::isfinite(p.x + p.y + p.z) || std::abs(p.x) > 2.4 || std::abs(p.y) > 1.1 || p.z < .24 || p.z > 1.5)
                        throw std::runtime_error("master patch scale or finite invariant");
                }
        });
        // Independently count the pre-extraction Qt patch schedule.
        if (quads != 48 * (40 + 48) + 32 * 96 + 44 * 28 + 2 * 26 * 28 + 4 * 28 * 18 + 2 * 16 * 48 || windows != 2 * 26 * 28 + 4 * 28 * 18)
            throw std::runtime_error("Qt baseline patch schedule changed");
        std::cout << quads << " shell quads; " << windows << " glass quads\n";
        if (argc == 2) {
            // Given an actual CLI export; when compared with native authority;
            // then every canonical byte and the frozen mechanism state roundtrips.
            namespace s = vehicle::studio;
            const std::filesystem::path directory = argv[1];
            auto expected = s::studioGeometryPayloads(s::studioGeometry());
            expected["manifest.json"] = s::studioGeometryManifest(s::studioGeometry());
            expected["geometry.float64.json"] = s::studioGeometryCoordinates(s::studioGeometry());
            s::AssemblyRequest request;
            request.kind = s::AssemblyKind::Engineering;
            const auto assembly = s::makeStudioAssembly(request);
            s::requireEngineeringAssembly(assembly);
            expected["assembly-manifest.json"] = s::studioAssemblyManifest(assembly);
            for (const auto& [name, bytes] : expected) {
                std::ifstream stream(directory / name, std::ios::binary);
                const std::string actual{std::istreambuf_iterator<char>(stream), std::istreambuf_iterator<char>()};
                if (!stream || actual != bytes)
                    throw std::runtime_error("CLI canonical artifact differs from native authority: " + name);
            }
            request.hoodDegrees = 10;
            bool refused = false;
            try {
                s::requireEngineeringAssembly(s::makeStudioAssembly(request));
            } catch (const std::invalid_argument&) {
                refused = true;
            }
            if (!refused)
                throw std::runtime_error("open hood admitted by export authority");
            std::cout << "{\"canonicalFilesMatched\":" << expected.size()
                      << ",\"openHoodRejected\":true,\"solverReady\":false,\"mapEligible\":false}\n";
        }
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
