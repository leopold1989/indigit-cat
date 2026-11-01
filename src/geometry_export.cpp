#include "vehicle/neutral_body.hpp"
#include "vehicle/studio_geometry.hpp"
#include "vehicle/studio_assembly.hpp"
#include "vehicle/common/sha256.hpp"
#include <bit>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>

namespace {
namespace s = vehicle::studio;
namespace fs = std::filesystem;
constexpr std::array<const char*, 8> patchNames{"paint", "glass", "hood", "side", "end", "floor", "wheelwell", "tyre"};
void writeBytes(const fs::path& path, const std::string& bytes) {
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(path, std::ios::binary);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    out.close();
}
std::string readBytes(const fs::path& path) {
    const auto length = fs::file_size(path);
    if (length > 64 * 1024 * 1024)
        throw std::invalid_argument("studio buffer exceeds 64MiB input limit");
    std::string bytes(length, '\0');
    std::ifstream in;
    in.exceptions(std::ios::failbit | std::ios::badbit);
    in.open(path, std::ios::binary);
    in.read(bytes.data(), static_cast<std::streamsize>(length));
    return bytes;
}
std::uint64_t littleEndian(const std::string& bytes, std::size_t offset, int width) {
    std::uint64_t value = 0;
    for (int i = 0; i < width; ++i)
        value |= std::uint64_t(static_cast<unsigned char>(bytes.at(offset + i))) << (8 * i);
    return value;
}
void auditBuffers(const fs::path& directory) {
    const auto vertices = readBytes(directory / "vertices.f64le"), triangles = readBytes(directory / "triangles.u32le");
    const auto count = [&](const std::string& bytes, std::size_t stride) {
        if (bytes.size() < 8)
            throw std::invalid_argument("truncated studio buffer count");
        const auto n = littleEndian(bytes, 0, 8);
        if (n > (bytes.size() - 8) / stride || bytes.size() != 8 + n * stride)
            throw std::invalid_argument("studio buffer count/byteLength mismatch");
        return n;
    };
    auto g = s::makeStudioGeometry(); // Component transforms remain the native canonical assembly.
    g.vertices.clear();
    g.faces.clear();
    for (std::size_t i = 0, n = count(vertices, 24); i < n; ++i) {
        const auto value = [&](int k) { return std::bit_cast<double>(littleEndian(vertices, 8 + 24 * i + 8 * k, 8)); };
        g.vertices.push_back({value(0), value(1), value(2)});
    }
    for (std::size_t i = 0, n = count(triangles, 20); i < n; ++i) {
        const auto value = [&](int k) { return static_cast<std::uint32_t>(littleEndian(triangles, 8 + 20 * i + 4 * k, 4)); };
        g.faces.push_back({{value(0), value(1), value(2)}, value(3), static_cast<s::BodyPatch>(value(4))});
    }
    std::cout << "{\"scope\":\"actual supplied buffers; native canonical component transforms\",\"verticesSha256\":\""
              << vehicle::common::sha256(vertices) << "\",\"trianglesSha256\":\"" << vehicle::common::sha256(triangles)
              << "\",\"audit\":" << s::studioGeometryAuditJson(s::auditStudioGeometry(g)) << "}\n";
}
s::StudioAssembly engineeringAssembly(double hoodDegrees = 0) {
    s::AssemblyRequest request;
    request.kind = s::AssemblyKind::Engineering;
    request.hoodDegrees = hoodDegrees;
    const auto assembly = s::makeStudioAssembly(request);
    s::requireEngineeringAssembly(assembly);
    return assembly;
}
void exportStudio(int argc, char** argv) {
    if (argc < 3 || (argc - 3) % 2)
        throw std::invalid_argument("usage: --studio-export NEW_DIRECTORY [--appearance PROFILE] [--hood-degrees 0]");
    std::string appearance = "studio-default";
    double hood = 0;
    for (int i = 3; i < argc; i += 2) {
        const std::string option = argv[i];
        if (option == "--appearance")
            appearance = argv[i + 1];
        else if (option == "--hood-degrees") {
            std::size_t consumed = 0;
            hood = std::stod(argv[i + 1], &consumed);
            if (consumed != std::string(argv[i + 1]).size())
                throw std::invalid_argument("invalid hood angle");
        } else
            throw std::invalid_argument("unknown studio export option");
    }
    const auto assembly = engineeringAssembly(hood);
    const auto& g = s::studioGeometry();
    const auto payloads = s::studioGeometryPayloads(g, appearance);
    const fs::path directory = argv[2];
    if (!fs::create_directory(directory))
        throw std::invalid_argument("studio output already exists");
    for (const auto& [name, bytes] : payloads)
        writeBytes(directory / name, bytes);
    writeBytes(directory / "manifest.json", s::studioGeometryManifest(g, appearance));
    writeBytes(directory / "geometry.float64.json", s::studioGeometryCoordinates(g));
    writeBytes(directory / "assembly-manifest.json", s::studioAssemblyManifest(assembly));
    writeBytes(directory / "audit.json", s::studioGeometryAuditJson(s::auditStudioGeometry(g)));
    std::ofstream obj(directory / "surface.obj", std::ios::binary), stl(directory / "surface-candidate.stl", std::ios::binary);
    obj.exceptions(std::ios::failbit | std::ios::badbit);
    stl.exceptions(std::ios::failbit | std::ios::badbit);
    obj.imbue(std::locale::classic());
    stl.imbue(std::locale::classic());
    obj << std::setprecision(17) << "# native canonical studio surface; assumed; SI m; body X-forward Y-left Z-up\n";
    stl << std::setprecision(17) << "solid studio_surface_not_volume_mesh\n";
    std::vector<std::uint32_t> owner(g.vertices.size());
    for (const auto& f : g.faces)
        for (auto i : f.vertex)
            owner[i] = f.component;
    for (std::size_t i = 0; i < g.vertices.size(); ++i) {
        const auto p = g.vertices[i] + g.components[owner[i]].translation;
        obj << "v " << p.x << ' ' << p.y << ' ' << p.z << '\n';
    }
    std::array<std::size_t, 8> patchCounts{};
    std::string previous;
    for (const auto& f : g.faces) {
        const auto patch = static_cast<std::size_t>(f.patch);
        const auto group = g.components.at(f.component).name + "_" + patchNames.at(patch);
        ++patchCounts.at(patch);
        if (group != previous) {
            obj << "g " << group << '\n';
            previous = group;
        }
        obj << "f " << f.vertex[0] + 1 << ' ' << f.vertex[1] + 1 << ' ' << f.vertex[2] + 1 << '\n';
        const auto a = s::studioWorldVertex(g, f, f.vertex[0]), b = s::studioWorldVertex(g, f, f.vertex[1]), c = s::studioWorldVertex(g, f, f.vertex[2]);
        const auto cross = s::cross(b - a, c - a);
        const auto n = cross * (1 / std::sqrt(s::dot(cross, cross)));
        stl << " facet normal " << n.x << ' ' << n.y << ' ' << n.z << "\n  outer loop\n";
        for (auto p : {a, b, c})
            stl << "   vertex " << p.x << ' ' << p.y << ' ' << p.z << '\n';
        stl << "  endloop\n endfacet\n";
    }
    stl << "endsolid studio_surface_not_volume_mesh\n";
    obj.close();
    stl.close();
    std::ostringstream patches;
    patches << "{\"schema\":\"studio-patches-1\",\"faceMapping\":\"triangles.u32le [a,b,c,component,patch]\",\"patches\":[";
    for (std::size_t i = 0; i < patchNames.size(); ++i)
        patches << (i ? "," : "") << "{\"id\":" << i << ",\"name\":\"" << patchNames[i] << "\",\"faces\":" << patchCounts[i] << '}';
    patches << "],\"volumeMesh\":false}";
    writeBytes(directory / "patch-manifest.json", patches.str());
    std::cout << s::studioGeometryManifest(g, appearance) << '\n';
}
} // namespace

// Inspection export only. Deliberately no CFD/force/Qt dependency.
int main(int argc, char** argv) {
    namespace d = vehicle::display;
    try {
        if (argc >= 2 && std::string(argv[1]) == "--studio-export") {
            exportStudio(argc, argv);
            return 0;
        }
        if (argc == 3 && std::string(argv[1]) == "--studio-audit") {
            auditBuffers(fs::path(argv[2]));
            return 0;
        }
        if (argc == 2 && std::string(argv[1]) == "--studio-identity") {
            std::cout << "{\"sourceFingerprint\":\"" << VEHICLE_GEOMETRY_SOURCE_FINGERPRINT
                      << "\",\"geometry\":" << s::studioGeometryManifest(s::studioGeometry())
                      << ",\"assembly\":" << s::studioAssemblyManifest(engineeringAssembly()) << "}\n";
            return 0;
        }
        if (argc == 2 && std::string(argv[1]) == "--identity") {
            double radius = 0;
            for (const auto& row : d::wheelProfile)
                radius = std::max(radius, row[0]);
            std::cout << std::setprecision(17) << "{\"sourceFingerprint\":\"" << VEHICLE_GEOMETRY_SOURCE_FINGERPRINT
                      << "\",\"archRadius_m\":" << d::sedanArchRadius << ",\"tireRadius_m\":" << radius << ",\"wheelCenters_m\":[";
            bool first = true;
            for (bool front : {true, false})
                for (bool left : {true, false}) {
                    std::cout << (first ? "" : ",") << '[' << (front ? d::neutralWheelX : -d::neutralWheelX) << ',' << (left ? d::neutralWheelY : -d::neutralWheelY) << ',' << d::neutralWheelZ << ']';
                    first = false;
                }
            std::cout << "]}\n";
            return 0;
        }
        const bool engineering = argc == 4 && std::string(argv[3]) == "--engineering-input";
        if (argc != 3 && !engineering)
            throw std::invalid_argument("usage: vehicle_geometry_export coupe|fastback|track NEW.obj [--engineering-input]");
        const std::string name = argv[1];
        const auto profile = name == "coupe" ? d::BodyProfile::Coupe : name == "fastback" ? d::BodyProfile::Fastback
                                                                   : name == "track"      ? d::BodyProfile::Track
                                                                                          : throw std::invalid_argument("unknown profile");
        if (std::ifstream(argv[2]).good())
            throw std::invalid_argument("output already exists");
        std::ofstream out(argv[2]);
        out.exceptions(std::ios::failbit | std::ios::badbit);
        out << std::setprecision(17) << "# " << d::neutralBodyContract << " " << d::bodyProfileSpec(profile).id << "\n# assumed; m; body X-forward Y-left Z-up; unsealed inspection surface\n";
        std::size_t count = 0;
        double maximumDisplacement = 0;
        const auto triangle = [&](d::Point a, d::Point b, d::Point c) {
            for (const auto p : {a, b, c}) {
                if (!std::isfinite(p.x) || !std::isfinite(p.y) || !std::isfinite(p.z))
                    throw std::runtime_error("nonfinite authored surface");
                out << "v " << p.x << ' ' << p.y << ' ' << p.z << '\n';
            }
            out << "f " << count + 1 << ' ' << count + 2 << ' ' << count + 3 << '\n';
            count += 3;
        };
        const auto quad = [&](std::array<d::Point, 4> p, bool reverse) {
            if (reverse)
                std::reverse(p.begin(), p.end());
            triangle(p[0], p[1], p[2]);
            triangle(p[0], p[2], p[3]);
        };
        d::visitNeutralBodyPatches([&](const char* group, int rows, int columns, auto surface, bool = false, bool reverse = false) {
            const std::string part = group;
            if (engineering && (part == "front_cap" || part == "rear_cap"))
                return; // Rebuilt from the original body perimeter, never generic hole filling.
            out << "g " << group << '\n';
            const auto point = [&](double u, double v) {
                const auto original = d::profilePoint(surface(u, v), profile);
                auto p = original;
                if (engineering && part.starts_with("window_"))
                    p = d::profilePoint(surface(u, v) + d::Point{0, 0, .0125 * (1 - v)}, profile);
                if (engineering && (part == "windshield" || part == "backlight")) {
                    const auto rail = [&](int segments, auto curve) {
                        const double t = v * segments;
                        const int j = std::min(static_cast<int>(t), segments - 1);
                        return curve(double(j) / segments) * (1 - (t - j)) + curve(double(j + 1) / segments) * (t - j);
                    };
                    const bool front = part == "windshield";
                    const auto roof = rail(28, [&](double w) { return d::profilePoint(d::sedanRoofPatch(front ? 1 : 0, w), profile); });
                    // Preserve the original glass lateral coordinate. Match its
                    // lower edge to the existing body polyline at the SAME Y,
                    // rather than moving points tangentially along that curve.
                    const double targetY = d::profilePoint(surface(front ? 1 : 0, v), profile).y;
                    std::array<d::Point, 17> bodyRail;
                    for (int k = 0; k <= 16; ++k)
                        bodyRail[k] = d::profilePoint(d::sedanBodySurface(front ? 1.02 : -1.35, (1 + double(k) / 16) / 3), profile);
                    int segment = 0;
                    while (segment < 15 && bodyRail[segment + 1].y < targetY)
                        ++segment;
                    if (targetY < bodyRail.front().y || targetY > bodyRail.back().y)
                        throw std::runtime_error("glass outside authored body rail");
                    const double weight = (targetY - bodyRail[segment].y) / (bodyRail[segment + 1].y - bodyRail[segment].y);
                    const auto body = bodyRail[segment] * (1 - weight) + bodyRail[segment + 1] * weight;
                    const auto a = d::profilePoint(surface(0, v), profile), b = d::profilePoint(surface(1, v), profile);
                    p = p + ((front ? roof : body) - a) * (1 - u) + ((front ? body : roof) - b) * u;
                }
                maximumDisplacement = std::max(maximumDisplacement, std::hypot(p.x - original.x, p.y - original.y, p.z - original.z));
                return p;
            };
            std::vector<double> stations;
            if (engineering && (part == "windshield" || part == "backlight")) {
                for (int j = 0; j <= 28; ++j)
                    stations.push_back(double(j) / 28);
                const bool front = part == "windshield";
                const double y0 = d::profilePoint(surface(front ? 1 : 0, 0), profile).y, y1 = d::profilePoint(surface(front ? 1 : 0, 1), profile).y;
                for (int j = 0; j <= 16; ++j) {
                    const double y = d::profilePoint(d::sedanBodySurface(front ? 1.02 : -1.35, (1 + double(j) / 16) / 3), profile).y;
                    const double v = (y - y0) / (y1 - y0);
                    if (v > 0 && v < 1)
                        stations.push_back(v);
                }
                std::sort(stations.begin(), stations.end());
                // Algebraically identical rail stations can differ at roundoff.
                // This parameter tolerance is <2pm on the authored glass width.
                stations.erase(std::unique(stations.begin(), stations.end(), [](double a, double b) { return std::abs(a - b) < 1e-12; }), stations.end());
            } else
                for (int j = 0; j <= columns; ++j)
                    stations.push_back(double(j) / columns);
            for (int i = 0; i < rows; ++i)
                for (std::size_t j = 0; j + 1 < stations.size(); ++j) {
                    const double u = double(i) / rows, v = stations[j], u1 = double(i + 1) / rows, v1 = stations[j + 1];
                    quad({point(u, v), point(u1, v), point(u1, v1), point(u, v1)}, reverse);
                }
        });
        for (bool front : {true, false})
            for (bool left : {true, false}) {
                out << "g wheel_" << (front ? "F" : "R") << (left ? "L" : "R") << '\n';
                const auto point = [&](std::size_t j, int i) {
                    const double angle = 2 * d::pi * i / 72, r = d::wheelProfile[j][0];
                    return d::Point{(front ? d::neutralWheelX : -d::neutralWheelX) + r * std::cos(angle), (left ? d::neutralWheelY : -d::neutralWheelY) + d::wheelProfile[j][1], d::neutralWheelZ + r * std::sin(angle)};
                };
                for (std::size_t j = 1; j < d::wheelProfile.size(); ++j)
                    for (int i = 0; i < 72; ++i)
                        // Profile order: radial then lateral. Outward tire winding.
                        quad({point(j - 1, i), point(j - 1, i + 1), point(j, i + 1), point(j, i)}, true);
            }
        out << "# maxDerivedDisplacement_m " << maximumDisplacement << '\n';
        out.flush();
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "geometry-export: " << e.what() << '\n';
        return 1;
    }
}
