#include "vehicle/studio_display.hpp"
#include "vehicle/studio_geometry.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <bit>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <map>
#include <numeric>
#include <optional>
#include <set>
#include <sstream>
#include <string_view>
#include <functional>
#include <tuple>
#include <vector>

using namespace vehicle::studio;
namespace {
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void write(const std::filesystem::path& p, const std::string& bytes) {
    std::filesystem::create_directories(p.parent_path());
    std::ofstream out(p, std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
}
std::string field(const std::string& s, const std::string& key) {
    const auto start = s.find("\"" + key + "\":\"");
    require(start != std::string::npos, "missing field " + key);
    const auto a = start + key.size() + 4, b = s.find('"', a);
    return s.substr(a, b - a);
}
void save(const std::filesystem::path& dir, const DisplayPacket& p, const StudioDisplayRequest& r) {
    const auto data = studioDisplayPayload(p, r);
    write(dir / "display.json", data.manifest);
    write(dir / "display.bin", data.binary);
}
double distance(Vec a, Vec b) {
    const auto d = a - b;
    return std::sqrt(dot(d, d));
}
Vec inverseTransposeNormal(const DisplayMatrix& m, Vec n) {
    const double a00 = m[0], a01 = m[4], a02 = m[8], a10 = m[1], a11 = m[5], a12 = m[9], a20 = m[2], a21 = m[6], a22 = m[10];
    const double c00 = a11 * a22 - a12 * a21, c01 = a12 * a20 - a10 * a22, c02 = a10 * a21 - a11 * a20;
    const double c10 = a02 * a21 - a01 * a22, c11 = a00 * a22 - a02 * a20, c12 = a01 * a20 - a00 * a21;
    const double c20 = a01 * a12 - a02 * a11, c21 = a02 * a10 - a00 * a12, c22 = a00 * a11 - a01 * a10;
    const double det = a00 * c00 + a01 * c01 + a02 * c02;
    return unit({(c00 * n.x + c01 * n.y + c02 * n.z) / det, (c10 * n.x + c11 * n.y + c12 * n.z) / det, (c20 * n.x + c21 * n.y + c22 * n.z) / det});
}
void requireFacing(const DisplayPacket& packet, const std::string& label) {
    const char* watched[]{"body-shell", "hood", "glass", "hood-inner"};
    for (const auto& batch : packet) {
        bool watch = false;
        for (const char* name : watched)
            watch = watch || batch.component == name;
        if (!watch || batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            const auto& va = batch.vertices[ids[i]];
            const auto& vb = batch.vertices[ids[i + 1]];
            const auto& vc = batch.vertices[ids[i + 2]];
            const Vec a = displayPoint(batch.matrix, va.position), b = displayPoint(batch.matrix, vb.position), c = displayPoint(batch.matrix, vc.position);
            const Vec face = cross(b - a, c - a);
            if (dot(face, face) < 1e-16)
                continue;
            const Vec na = inverseTransposeNormal(batch.matrix, va.normal);
            const Vec nb = inverseTransposeNormal(batch.matrix, vb.normal);
            const Vec nc = inverseTransposeNormal(batch.matrix, vc.normal);
            const double agreement = dot(unit(face), unit(na + nb + nc));
            require(agreement >= -1e-8, label + " " + batch.component + " triangle faces its normals");
        }
    }
}
Vec designTopNormalAt(double x, double t) {
    const double hx = std::min(0.02, std::min(x + 2.35, 2.35 - x) * 0.5 + 1e-4);
    const double ht = std::min(0.02, std::min(t + 1, 1 - t) * 0.5 + 1e-4);
    const Vec du = designTop(DesignCurve::A, x + hx, t) - designTop(DesignCurve::A, x - hx, t);
    const Vec dv = designTop(DesignCurve::A, x, t + ht) - designTop(DesignCurve::A, x, t - ht);
    auto n = unit(cross(du, dv));
    if (n.z < 0)
        n = n * -1;
    return n;
}
Vec designSideNormalAt(double x, double u, double sign, double xSide = 0) {
    const double hx = 1e-3, hu = 1e-3;
    const double x0 = xSide > 0 ? x : std::max(-2.35, x - hx);
    const double x1 = xSide < 0 ? x : std::min(2.35, x + hx);
    const double u0 = std::max(0., u - hu);
    const Vec du = designSide(DesignCurve::A, x1, u, sign) - designSide(DesignCurve::A, x0, u, sign);
    const Vec dv = designSide(DesignCurve::A, x, u, sign) - designSide(DesignCurve::A, x, u0, sign);
    auto n = unit(cross(du, dv));
    if (n.y * sign < 0)
        n = n * -1;
    return n;
}
Vec designEndNormalAt(double x, double u, double t) {
    const double hu = 1e-3, ht = 1e-3;
    const double u0 = std::max(0., u - hu);
    const double u1 = u >= 1. - 1e-12 ? u : std::min(1., u + hu);
    const bool tEdge = std::abs(std::abs(t) - 1.) < 1e-9;
    const double t0 = tEdge ? t - std::copysign(ht, t) : std::max(-1., t - ht);
    const double t1 = tEdge ? t : std::min(1., t + ht);
    const Vec du = designEnd(DesignCurve::A, x, u1, t) - designEnd(DesignCurve::A, x, u0, t);
    const Vec dv = designEnd(DesignCurve::A, x, u, t1) - designEnd(DesignCurve::A, x, u, t0);
    auto n = unit(cross(du, dv));
    if (n.x * x < 0)
        n = n * -1;
    return n;
}
struct ExportedShell {
    std::vector<Vec> position, normal;
    std::vector<std::uint32_t> indices;
};
ExportedShell readDesignShell(const std::filesystem::path& file, const DisplayPacket& packet) {
    std::ifstream in(file, std::ios::binary);
    require(in.good(), "design display.bin was not written");
    in.seekg(0, std::ios::end);
    const auto length = static_cast<std::size_t>(in.tellg());
    in.seekg(0);
    std::string bytes(length, '\0');
    in.read(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    require(static_cast<std::size_t>(in.gcount()) == length, "design display.bin was short");
    const DisplayBatch* shell = nullptr;
    std::size_t vertexCursor = 0, indexCursor = 0, shellVertex = 0, shellIndex = 0;
    for (const auto& batch : packet) {
        const auto ids = studioDisplayIndices(batch);
        if (batch.component == "body-shell" && batch.materialPart.find("/shell") != std::string::npos && (!shell || batch.vertices.size() > shell->vertices.size())) {
            shell = &batch;
            shellVertex = vertexCursor;
            shellIndex = indexCursor;
        }
        vertexCursor += batch.vertices.size();
        indexCursor += ids.size();
    }
    require(shell != nullptr, "design shell batch missing from display.bin");
    const std::size_t indexBase = vertexCursor * 48;
    require(indexBase + indexCursor * 4 == length, "display.bin length does not match the exported batches");
    const auto f64 = [&](std::size_t off) {
        std::uint64_t bits = 0;
        for (int k = 0; k < 8; ++k)
            bits |= static_cast<std::uint64_t>(static_cast<unsigned char>(bytes[off + k])) << (8 * k);
        return std::bit_cast<double>(bits);
    };
    const auto u32 = [&](std::size_t off) {
        std::uint32_t value = 0;
        for (int k = 0; k < 4; ++k)
            value |= static_cast<std::uint32_t>(static_cast<unsigned char>(bytes[off + k])) << (8 * k);
        return value;
    };
    ExportedShell mesh;
    mesh.position.resize(shell->vertices.size());
    mesh.normal.resize(shell->vertices.size());
    for (std::size_t i = 0; i < shell->vertices.size(); ++i) {
        const std::size_t off = (shellVertex + i) * 48;
        const Vec local{f64(off), f64(off + 8), f64(off + 16)};
        const Vec normal{f64(off + 24), f64(off + 32), f64(off + 40)};
        require(distance(local, shell->vertices[i].position) == 0, "display.bin vertex does not match the shell batch");
        mesh.position[i] = displayPoint(shell->matrix, local);
        mesh.normal[i] = inverseTransposeNormal(shell->matrix, normal);
    }
    const auto ids = studioDisplayIndices(*shell);
    mesh.indices.resize(ids.size());
    for (std::size_t i = 0; i < ids.size(); ++i) {
        const auto stored = u32(indexBase + (shellIndex + i) * 4);
        require(stored == ids[i], "display.bin index does not match the shell batch");
        mesh.indices[i] = stored;
    }
    return mesh;
}
void requireShellTriangleSolid(std::uint32_t ia, std::uint32_t ib, std::uint32_t ic, Vec a, Vec b, Vec c, const std::string& where) {
    require(ia != ib && ib != ic && ia != ic, where + " repeats a vertex");
    const auto identical = [](Vec p, Vec q) { return p.x == q.x && p.y == q.y && p.z == q.z; };
    require(!identical(a, b) && !identical(b, c) && !identical(a, c), where + " repeats a vertex");
    const Vec face = cross(b - a, c - a);
    // Every shell triangle is tested. A small cross product is not skipped.
    require(dot(face, face) > 0, where + " has zero area");
}
void requireExportedShellSolid(const std::filesystem::path& file, const DisplayPacket& packet) {
    std::ifstream in(file, std::ios::binary);
    require(in.good(), "design display.bin was not written");
    in.seekg(0, std::ios::end);
    const auto length = static_cast<std::size_t>(in.tellg());
    in.seekg(0);
    std::string bytes(length, '\0');
    in.read(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    require(static_cast<std::size_t>(in.gcount()) == length, "design display.bin was short");
    std::size_t vertexCursor = 0, indexCursor = 0;
    for (const auto& batch : packet) {
        vertexCursor += batch.vertices.size();
        indexCursor += studioDisplayIndices(batch).size();
    }
    const std::size_t indexBase = vertexCursor * 48;
    require(indexBase + indexCursor * 4 == length, "display.bin length does not match the exported batches");
    const auto f64 = [&](std::size_t off) {
        std::uint64_t bits = 0;
        for (int k = 0; k < 8; ++k)
            bits |= static_cast<std::uint64_t>(static_cast<unsigned char>(bytes[off + k])) << (8 * k);
        return std::bit_cast<double>(bits);
    };
    const auto u32 = [&](std::size_t off) {
        std::uint32_t value = 0;
        for (int k = 0; k < 4; ++k)
            value |= static_cast<std::uint32_t>(static_cast<unsigned char>(bytes[off + k])) << (8 * k);
        return value;
    };
    const auto pointAt = [&](std::size_t vertex) {
        const std::size_t off = vertex * 48;
        return Vec{f64(off), f64(off + 8), f64(off + 16)};
    };
    const std::size_t formerZeroArea[]{8470, 8478, 8486, 8494, 8503, 8511, 8519, 8527, 8791, 8799, 8807, 8815, 8822, 8830, 8838, 8846};
    std::size_t shellTriangles = 0;
    std::size_t formerSeen = 0;
    bool haveProbe = false;
    std::uint32_t probeIndex = 0, probeOther = 0;
    Vec probeA{}, probeB{};
    vertexCursor = 0;
    indexCursor = 0;
    for (const auto& batch : packet) {
        const auto ids = studioDisplayIndices(batch);
        const bool lines = batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points;
        if (batch.component == "body-shell" && !lines) {
            require(ids.size() % 3 == 0, "design shell indices are not triangles");
            for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                const auto ia = u32(indexBase + (indexCursor + i) * 4);
                const auto ib = u32(indexBase + (indexCursor + i + 1) * 4);
                const auto ic = u32(indexBase + (indexCursor + i + 2) * 4);
                require(ia == ids[i] && ib == ids[i + 1] && ic == ids[i + 2], "display.bin index does not match the shell batch");
                const Vec a = pointAt(vertexCursor + ia), b = pointAt(vertexCursor + ib), c = pointAt(vertexCursor + ic);
                require(distance(a, batch.vertices[ia].position) == 0 && distance(b, batch.vertices[ib].position) == 0 && distance(c, batch.vertices[ic].position) == 0, "display.bin vertex does not match the shell batch");
                const std::string where = file.string() + " shell triangle " + std::to_string(shellTriangles);
                requireShellTriangleSolid(ia, ib, ic, a, b, c, where);
                if (!haveProbe) {
                    haveProbe = true;
                    probeIndex = ia;
                    probeOther = ib;
                    probeA = a;
                    probeB = b;
                }
                for (const auto former : formerZeroArea)
                    if (former == shellTriangles)
                        ++formerSeen;
                ++shellTriangles;
            }
        }
        vertexCursor += batch.vertices.size();
        indexCursor += ids.size();
    }
    require(shellTriangles > formerZeroArea[15], "design shell lost the former corner triangle indexes");
    require(formerSeen == 16, "former zero-area shell indexes were not checked");
    require(haveProbe, "design shell has no triangles");
    bool rejectedRepeat = false;
    try {
        requireShellTriangleSolid(probeIndex, probeIndex, probeOther, probeA, probeA, probeB, "repeated shell vertex");
    } catch (const std::runtime_error& error) {
        rejectedRepeat = std::string(error.what()).find("repeats a vertex") != std::string::npos;
    }
    require(rejectedRepeat, "a shell triangle with a repeated vertex did not fail the export assertion");
}
void appendVec(std::ostringstream& out, Vec p) {
    out << '[' << p.x << ',' << p.y << ',' << p.z << ']';
}
// The locator is the old sharp station. A transition is an exported section whose
// interior leaves both tangent planes, between the two side tangents.
void requireBoundaryTransition(const ExportedShell& mesh, const std::string& name, Vec locator, Vec edgeDir, Vec nA, Vec nB, std::ostringstream& out) {
    edgeDir = unit(edgeDir);
    nA = unit(nA);
    nB = unit(nB);
    std::vector<int> canon(mesh.position.size());
    std::vector<Vec> welded;
    std::map<std::tuple<long long, long long, long long>, int> weld;
    const auto keyOf = [](Vec p) {
        const auto q = [](double v) { return std::llround(v * 1e6); };
        return std::tuple{q(p.x), q(p.y), q(p.z)};
    };
    for (std::size_t i = 0; i < mesh.position.size(); ++i) {
        const auto key = keyOf(mesh.position[i]);
        const auto found = weld.find(key);
        if (found == weld.end()) {
            canon[i] = static_cast<int>(welded.size());
            weld.emplace(key, canon[i]);
            welded.push_back(mesh.position[i]);
        } else
            canon[i] = found->second;
    }
    struct Use {
        int opposite;
    };
    std::map<std::pair<int, int>, std::vector<Use>> shared;
    for (std::size_t i = 0; i + 2 < mesh.indices.size(); i += 3) {
        const int id[3] = {canon[mesh.indices[i]], canon[mesh.indices[i + 1]], canon[mesh.indices[i + 2]]};
        const int a[3] = {0, 1, 2}, b[3] = {1, 2, 0}, o[3] = {2, 0, 1};
        for (int e = 0; e < 3; ++e) {
            int u = id[a[e]], v = id[b[e]];
            if (u == v)
                continue;
            if (u > v)
                std::swap(u, v);
            shared[{u, v}].push_back(Use{id[o[e]]});
        }
    }
    for (const auto& [edge, uses] : shared) {
        if (uses.size() < 2)
            continue;
        const Vec p = welded[edge.first], q = welded[edge.second], dir = q - p;
        const double len2 = dot(dir, dir);
        if (len2 < 1e-12)
            continue;
        const double t = std::clamp(dot(locator - p, dir) / len2, 0., 1.);
        if (distance(p + dir * t, locator) > 0.009)
            continue;
        const auto height = [&](int opposite) {
            const Vec w = welded[opposite] - p;
            return distance(w, dir * (dot(w, dir) / len2));
        };
        for (std::size_t i = 0; i < uses.size(); ++i)
            for (std::size_t j = i + 1; j < uses.size(); ++j)
                require(!(height(uses[i].opposite) > 0.010 && height(uses[j].opposite) > 0.010), name + " is still a single sharp intersection");
    }
    std::vector<std::pair<Vec, Vec>> segments;
    for (std::size_t i = 0; i + 2 < mesh.indices.size(); i += 3) {
        const Vec p[3] = {mesh.position[mesh.indices[i]], mesh.position[mesh.indices[i + 1]], mesh.position[mesh.indices[i + 2]]};
        const double d[3] = {dot(p[0] - locator, edgeDir), dot(p[1] - locator, edgeDir), dot(p[2] - locator, edgeDir)};
        Vec hits[3];
        int count = 0;
        const auto cut = [&](int a, int b) {
            if (count >= 3)
                return;
            const double da = d[a], db = d[b];
            if ((da > 1e-12 && db > 1e-12) || (da < -1e-12 && db < -1e-12))
                return;
            if (std::abs(da) <= 1e-12 && std::abs(db) <= 1e-12)
                return;
            if (std::abs(da) <= 1e-12)
                hits[count++] = p[a];
            else if (std::abs(db) <= 1e-12)
                hits[count++] = p[b];
            else
                hits[count++] = p[a] + (p[b] - p[a]) * (da / (da - db));
        };
        cut(0, 1);
        cut(1, 2);
        cut(2, 0);
        if (count < 2)
            continue;
        Vec a = hits[0], b = hits[1];
        if (count == 3) {
            if (distance(hits[0], hits[1]) < 1e-8)
                b = hits[2];
            else if (distance(hits[1], hits[2]) >= 1e-8 && distance(hits[0], hits[2]) > distance(hits[0], hits[1]))
                b = hits[2];
        }
        if (distance(a, b) < 1e-8)
            continue;
        const Vec dir = b - a;
        const double len2 = dot(dir, dir);
        const double t = std::clamp(dot(locator - a, dir) / len2, 0., 1.);
        if (distance(a + dir * t, locator) <= 0.02)
            segments.push_back({a, b});
    }
    require(!segments.empty(), name + " section missed the exported shell");
    struct Node {
        Vec p;
        std::vector<int> adj;
    };
    std::vector<Node> nodes;
    const auto addNode = [&](Vec p) {
        for (int i = 0; i < static_cast<int>(nodes.size()); ++i)
            if (distance(nodes[i].p, p) < 1e-6)
                return i;
        nodes.push_back({p, {}});
        return static_cast<int>(nodes.size() - 1);
    };
    struct Link {
        int a, b;
    };
    std::vector<Link> links;
    for (const auto& segment : segments) {
        const int a = addNode(segment.first), b = addNode(segment.second);
        if (a == b)
            continue;
        links.push_back({a, b});
        nodes[a].adj.push_back(static_cast<int>(links.size() - 1));
        nodes[b].adj.push_back(static_cast<int>(links.size() - 1));
    }
    int start = 0;
    double nearest = 1e9;
    for (int i = 0; i < static_cast<int>(nodes.size()); ++i) {
        const double d = distance(nodes[i].p, locator);
        if (d < nearest) {
            nearest = d;
            start = i;
        }
    }
    std::vector<char> seen(nodes.size());
    std::vector<int> stack{start}, component;
    seen[start] = 1;
    while (!stack.empty()) {
        const int u = stack.back();
        stack.pop_back();
        component.push_back(u);
        for (int edge : nodes[u].adj) {
            const int v = links[edge].a == u ? links[edge].b : links[edge].a;
            if (!seen[v]) {
                seen[v] = 1;
                stack.push_back(v);
            }
        }
    }
    int endpoint = component.front();
    for (int u : component)
        if (nodes[u].adj.size() == 1) {
            endpoint = u;
            break;
        }
    std::vector<int> chain{endpoint};
    int previous = -1, current = endpoint;
    while (chain.size() <= component.size() + 1) {
        int next = -1;
        for (int edge : nodes[current].adj) {
            const int v = links[edge].a == current ? links[edge].b : links[edge].a;
            if (v != previous) {
                next = v;
                break;
            }
        }
        if (next < 0 || std::find(chain.begin(), chain.end(), next) != chain.end())
            break;
        previous = current;
        current = next;
        chain.push_back(current);
    }
    require(chain.size() >= 3, name + " section is not a cross-section transition");
    std::vector<int> kind(chain.size(), 0);
    for (std::size_t i = 0; i < chain.size(); ++i) {
        const Vec p = nodes[chain[i]].p;
        if (distance(p, locator) > 0.018) {
            kind[i] = -1;
            continue;
        }
        const double dA = dot(p - locator, nA), dB = dot(p - locator, nB);
        kind[i] = dA < -0.0003 && dB < -0.0003 ? 2 : 0;
    }
    int run = -1, bestRun = -1, bestLen = 0;
    for (std::size_t i = 0; i <= chain.size(); ++i) {
        if (i < chain.size() && kind[i] == 2) {
            if (run < 0)
                run = static_cast<int>(i);
        } else if (run >= 0) {
            const int len = static_cast<int>(i) - run;
            if (len > bestLen) {
                bestLen = len;
                bestRun = run;
            }
            run = -1;
        }
    }
    require(bestLen >= 1, name + " has no transition strip between the two tangents");
    require(bestRun > 0 && bestRun + bestLen < static_cast<int>(chain.size()), name + " transition does not sit between two side tangents");
    const Vec tangentA = nodes[chain[bestRun - 1]].p;
    const Vec tangentB = nodes[chain[bestRun + bestLen]].p;
    const double chord = distance(tangentA, tangentB);
    require(chord >= 0.0005, name + " transition is narrower than 0.5 mm");
    require(chord <= 0.03, name + " section left the local transition");
    const Vec p0 = nodes[chain[bestRun]].p;
    const Vec p1 = nodes[chain[bestRun + bestLen / 2]].p;
    const Vec p2 = bestLen >= 2 ? nodes[chain[bestRun + bestLen - 1]].p : tangentB;
    const Vec left = bestLen >= 3 ? p0 : tangentA;
    const Vec mid = p1;
    const Vec right = bestLen >= 3 ? p2 : tangentB;
    const double ab = distance(left, mid), bc = distance(mid, right), ca = distance(right, left);
    const double area = 0.5 * std::sqrt(std::max(0., dot(cross(mid - left, right - left), cross(mid - left, right - left))));
    require(area > 1e-12, name + " transition is colinear");
    const double fitted = ab * bc * ca / (4. * area);
    require(fitted >= 0.0005 && fitted <= 0.02, name + " fitted section radius is outside the design transition");
    out << "{\"id\":\"" << name << "\",\"locator\":";
    appendVec(out, locator);
    out << ",\"designRadiusM\":" << designExposedEdgeRadius << ",\"chordM\":" << chord << ",\"fittedRadiusM\":" << fitted << ",\"tangentA\":";
    appendVec(out, tangentA);
    out << ",\"tangentB\":";
    appendVec(out, tangentB);
    out << ",\"transition\":[";
    for (int i = 0; i < bestLen; ++i) {
        if (i)
            out << ',';
        appendVec(out, nodes[chain[bestRun + i]].p);
    }
    out << "]}";
}
template <class F>
void rejects(std::ofstream& log, const char* scenario, F action) {
    bool rejected = false;
    try {
        action();
    } catch (const std::invalid_argument& e) {
        rejected = true;
        log << scenario << ",rejected," << e.what() << '\n';
    }
    require(rejected, std::string("not rejected: ") + scenario);
}
void sameGeometry(const DisplayPacket& a, const DisplayPacket& b) {
    require(a.size() == b.size(), "paint changed batch count");
    for (std::size_t i = 0; i < a.size(); ++i) {
        const auto& p = a[i];
        const auto& q = b[i];
        require(p.component == q.component && p.canonicalPart == q.canonicalPart && p.owner == q.owner && p.instance == q.instance && p.matrix == q.matrix && p.primitive == q.primitive && p.visible == q.visible && p.vertices.size() == q.vertices.size(), "paint changed geometry binding");
        require(p.materialPart == q.materialPart && p.materialSolid == q.materialSolid && p.assemblyRole == q.assemblyRole, "paint changed material/contact identity");
    }
}
struct RoundTri {
    Vec a, b, c;
    bool degen = false, wound = false;
    std::string part, role, inst, component;
};
std::vector<RoundTri> roundTriangles(const DisplayPacket& packet, const std::function<bool(const DisplayBatch&)>& want) {
    std::vector<RoundTri> out;
    for (const auto& batch : packet) {
        if (!want(batch) || batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            const auto& va = batch.vertices[ids[i]];
            const auto& vb = batch.vertices[ids[i + 1]];
            const auto& vc = batch.vertices[ids[i + 2]];
            RoundTri tri;
            tri.a = displayPoint(batch.matrix, va.position);
            tri.b = displayPoint(batch.matrix, vb.position);
            tri.c = displayPoint(batch.matrix, vc.position);
            tri.part = batch.materialPart;
            tri.role = batch.assemblyRole;
            tri.inst = batch.instance;
            tri.component = batch.component;
            const Vec face = cross(tri.b - tri.a, tri.c - tri.a);
            tri.degen = dot(face, face) < 1e-18;
            if (!tri.degen) {
                const Vec na = inverseTransposeNormal(batch.matrix, va.normal);
                const Vec nb = inverseTransposeNormal(batch.matrix, vb.normal);
                const Vec nc = inverseTransposeNormal(batch.matrix, vc.normal);
                tri.wound = dot(unit(face), unit(na + nb + nc)) < -1e-8;
            }
            out.push_back(tri);
        }
    }
    return out;
}
bool interiorHit(Vec p, Vec q, Vec a, Vec b, Vec c) {
    constexpr double eps = 1e-8;
    const Vec dir = q - p, e1 = b - a, e2 = c - a, pv = cross(dir, e2);
    const double det = dot(e1, pv);
    if (std::abs(det) < 1e-14)
        return false;
    const double inv = 1 / det;
    const Vec tv = p - a;
    const double u = dot(tv, pv) * inv;
    if (u <= eps || u >= 1 - eps)
        return false;
    const Vec qv = cross(tv, e1);
    const double v = dot(dir, qv) * inv;
    if (v <= eps || u + v >= 1 - eps)
        return false;
    const double t = dot(e2, qv) * inv;
    return t > eps && t < 1 - eps;
}
bool strictCross(const RoundTri& a, const RoundTri& b) {
    const Vec edges[6][2]{{a.a, a.b}, {a.b, a.c}, {a.c, a.a}, {b.a, b.b}, {b.b, b.c}, {b.c, b.a}};
    for (int k = 0; k < 6; ++k) {
        const auto& tri = k < 3 ? b : a;
        if (interiorHit(edges[k][0], edges[k][1], tri.a, tri.b, tri.c))
            return true;
    }
    return false;
}
// Triangles that pass through each other. Shared edges, coplanar overlap and a
// touch shorter than 1e-8 m are not a crossing. Each unordered pair is counted once.
double strictOverlapLength(const RoundTri& A, const RoundTri& B) {
    if (A.degen || B.degen)
        return 0;
    constexpr double eps = 1e-9;
    const auto planeOf = [](Vec a, Vec b, Vec c, Vec& n) {
        n = cross(b - a, c - a);
        const double area = std::sqrt(dot(n, n));
        if (area < 1e-12)
            return false;
        n = n * (1 / area);
        return true;
    };
    Vec nA, nB;
    if (!planeOf(A.a, A.b, A.c, nA) || !planeOf(B.a, B.b, B.c, nB))
        return 0;
    const auto signedDist = [](Vec n, Vec origin, Vec p) { return dot(n, p - origin); };
    const double db[3]{signedDist(nA, A.a, B.a), signedDist(nA, A.a, B.b), signedDist(nA, A.a, B.c)};
    const double da[3]{signedDist(nB, B.a, A.a), signedDist(nB, B.a, A.b), signedDist(nB, B.a, A.c)};
    const auto both = [](const double* d) {
        bool pos = false, neg = false;
        for (int i = 0; i < 3; ++i) {
            pos = pos || d[i] > eps;
            neg = neg || d[i] < -eps;
        }
        return pos && neg;
    };
    if (!both(da) || !both(db))
        return 0;
    const auto samePoint = [](Vec u, Vec v) { return dot(u - v, u - v) <= 1e-18; };
    const auto cut = [&](Vec p, Vec q, Vec r, const double* d) {
        std::vector<Vec> pts;
        const auto add = [&](Vec v) {
            for (const auto& existing : pts)
                if (samePoint(existing, v))
                    return;
            pts.push_back(v);
        };
        const auto onPlane = [](double value) { return std::abs(value) <= eps; };
        const auto edge = [&](Vec u, Vec v, double du, double dv) {
            if (onPlane(du))
                add(u);
            if (onPlane(dv))
                add(v);
            if ((du > eps && dv < -eps) || (du < -eps && dv > eps))
                add(u + (v - u) * (du / (du - dv)));
        };
        edge(p, q, d[0], d[1]);
        edge(q, r, d[1], d[2]);
        edge(r, p, d[2], d[0]);
        if (pts.size() <= 2)
            return pts;
        std::size_t i0 = 0, i1 = 1;
        double best = -1;
        for (std::size_t i = 0; i < pts.size(); ++i)
            for (std::size_t j = i + 1; j < pts.size(); ++j) {
                const double span = dot(pts[j] - pts[i], pts[j] - pts[i]);
                if (span > best) {
                    best = span;
                    i0 = i;
                    i1 = j;
                }
            }
        return std::vector<Vec>{pts[i0], pts[i1]};
    };
    const auto segA = cut(A.a, A.b, A.c, da);
    const auto segB = cut(B.a, B.b, B.c, db);
    if (segA.size() != 2 || segB.size() != 2)
        return 0;
    Vec dir = cross(nA, nB);
    const double len = std::sqrt(dot(dir, dir));
    if (len < 1e-12)
        return 0;
    dir = dir * (1 / len);
    double a0 = dot(segA[0], dir), a1 = dot(segA[1], dir), b0 = dot(segB[0], dir), b1 = dot(segB[1], dir);
    if (a0 > a1)
        std::swap(a0, a1);
    if (b0 > b1)
        std::swap(b0, b1);
    return std::max(0., std::min(a1, b1) - std::max(a0, b0));
}
struct WeldKey {
    long long x, y, z;
    bool operator<(const WeldKey& other) const { return std::tie(x, y, z) < std::tie(other.x, other.y, other.z); }
    bool operator==(const WeldKey& other) const { return x == other.x && y == other.y && z == other.z; }
};
WeldKey weldKey(Vec p) {
    return {std::llround(p.x * 1e9), std::llround(p.y * 1e9), std::llround(p.z * 1e9)};
}
int meshComponents(const std::vector<RoundTri>& tris) {
    const int n = static_cast<int>(tris.size());
    if (n == 0)
        return 0;
    std::vector<int> parent(n);
    std::iota(parent.begin(), parent.end(), 0);
    const auto find = [&](int v) {
        int r = v;
        while (parent[r] != r)
            r = parent[r];
        while (parent[v] != r) {
            const int next = parent[v];
            parent[v] = r;
            v = next;
        }
        return r;
    };
    std::map<WeldKey, int> owner;
    for (int i = 0; i < n; ++i)
        for (Vec p : {tris[i].a, tris[i].b, tris[i].c}) {
            const auto key = weldKey(p);
            const auto found = owner.find(key);
            if (found == owner.end())
                owner.emplace(key, i);
            else {
                const int ra = find(i), rb = find(found->second);
                if (ra != rb)
                    parent[ra] = rb;
            }
        }
    std::set<int> roots;
    for (int i = 0; i < n; ++i)
        roots.insert(find(i));
    return static_cast<int>(roots.size());
}
int boundaryEdges(const std::vector<RoundTri>& tris) {
    std::map<std::pair<WeldKey, WeldKey>, int> uses;
    const auto add = [&](Vec p, Vec q) {
        auto a = weldKey(p), b = weldKey(q);
        if (b < a)
            std::swap(a, b);
        if (a == b)
            return;
        ++uses[{a, b}];
    };
    for (const auto& tri : tris) {
        add(tri.a, tri.b);
        add(tri.b, tri.c);
        add(tri.c, tri.a);
    }
    int boundary = 0;
    for (const auto& [edge, count] : uses)
        if (count == 1)
            ++boundary;
    return boundary;
}
int edgesSharedByMoreThanTwo(const std::vector<RoundTri>& tris) {
    std::map<std::pair<WeldKey, WeldKey>, int> uses;
    const auto add = [&](Vec p, Vec q) {
        auto a = weldKey(p), b = weldKey(q);
        if (b < a)
            std::swap(a, b);
        if (!(a == b))
            ++uses[{a, b}];
    };
    for (const auto& tri : tris) {
        add(tri.a, tri.b);
        add(tri.b, tri.c);
        add(tri.c, tri.a);
    }
    int extra = 0;
    for (const auto& [edge, count] : uses)
        if (count > 2)
            ++extra;
    return extra;
}
int sameDirectionSharedEdges(const std::vector<RoundTri>& tris) {
    std::map<std::pair<WeldKey, WeldKey>, std::vector<int>> signs;
    for (const auto& tri : tris) {
        if (tri.degen)
            continue;
        const Vec p[3]{tri.a, tri.b, tri.c};
        for (int e = 0; e < 3; ++e) {
            auto a = weldKey(p[e]), b = weldKey(p[(e + 1) % 3]);
            int sign = 1;
            if (b < a) {
                std::swap(a, b);
                sign = -1;
            } else if (a == b)
                continue;
            signs[{a, b}].push_back(sign);
        }
    }
    int bad = 0;
    for (const auto& item : signs)
        if (item.second.size() == 2 && item.second[0] == item.second[1])
            ++bad;
    return bad;
}
struct TriBox {
    Vec lo, hi;
};
TriBox triBox(const RoundTri& tri) {
    return {{std::min({tri.a.x, tri.b.x, tri.c.x}), std::min({tri.a.y, tri.b.y, tri.c.y}), std::min({tri.a.z, tri.b.z, tri.c.z})},
            {std::max({tri.a.x, tri.b.x, tri.c.x}), std::max({tri.a.y, tri.b.y, tri.c.y}), std::max({tri.a.z, tri.b.z, tri.c.z})}};
}
bool boxesOverlap(const TriBox& a, const TriBox& b) {
    return a.lo.x <= b.hi.x && b.lo.x <= a.hi.x && a.lo.y <= b.hi.y && b.lo.y <= a.hi.y && a.lo.z <= b.hi.z && b.lo.z <= a.hi.z;
}
int strictPairs(const std::vector<RoundTri>& tris, double reach) {
    (void)reach;
    int count = 0;
    std::vector<TriBox> boxes(tris.size());
    for (std::size_t i = 0; i < tris.size(); ++i)
        boxes[i] = triBox(tris[i]);
    for (std::size_t i = 0; i < tris.size(); ++i) {
        if (tris[i].degen)
            continue;
        for (std::size_t j = i + 1; j < tris.size(); ++j) {
            if (tris[j].degen)
                continue;
            if (!boxesOverlap(boxes[i], boxes[j]))
                continue;
            if (strictOverlapLength(tris[i], tris[j]) > 1e-8)
                ++count;
        }
    }
    return count;
}
int strictPairsBetween(const std::vector<RoundTri>& a, const std::vector<RoundTri>& b, double reach) {
    (void)reach;
    int count = 0;
    std::vector<TriBox> boxes(b.size());
    for (std::size_t i = 0; i < b.size(); ++i)
        boxes[i] = triBox(b[i]);
    for (const auto& tri : a) {
        if (tri.degen)
            continue;
        const TriBox box = triBox(tri);
        for (std::size_t j = 0; j < b.size(); ++j) {
            if (b[j].degen)
                continue;
            if (!boxesOverlap(box, boxes[j]))
                continue;
            if (strictOverlapLength(tri, b[j]) > 1e-8)
                ++count;
        }
    }
    return count;
}
void reportCrossings(const char* label, const std::vector<RoundTri>& a, const std::vector<RoundTri>& b, bool self) {
    int shown = 0, total = 0;
    std::vector<TriBox> boxesB(b.size());
    for (std::size_t i = 0; i < b.size(); ++i)
        boxesB[i] = triBox(b[i]);
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (a[i].degen)
            continue;
        const TriBox box = triBox(a[i]);
        const std::size_t begin = self ? i + 1 : 0;
        for (std::size_t j = begin; j < b.size(); ++j) {
            if (b[j].degen || (self && i == j))
                continue;
            if (!boxesOverlap(box, boxesB[j]))
                continue;
            const double length = strictOverlapLength(a[i], b[j]);
            if (length <= 1e-8)
                continue;
            ++total;
            if (shown >= 8)
                continue;
            ++shown;
            const Vec mid = (a[i].a + a[i].b + a[i].c + b[j].a + b[j].b + b[j].c) * (1. / 6.);
            std::cout << "cross " << label << " i=" << i << " j=" << j << " mm=" << length * 1000. << " mid=[" << mid.x << ',' << mid.y << ',' << mid.z << "]\n";
        }
    }
    std::cout << "cross-total " << label << ' ' << total << '\n';
}
void requireDetectorCases() {
    const auto tri = [](Vec a, Vec b, Vec c) {
        RoundTri t;
        t.a = a;
        t.b = b;
        t.c = c;
        return t;
    };
    const RoundTri sharedA = tri({0, 0, 0}, {0.04, 0, 0}, {0, 0.03, 0});
    const RoundTri sharedVertex = tri({0, 0, 0}, {0, 0.02, 0.03}, {-0.03, 0, 0.02});
    const RoundTri sharedEdge = tri({0, 0, 0}, {0.04, 0, 0}, {0.01, 0, 0.03});
    const RoundTri crossA = tri({-0.02, 0, 0}, {0.02, 0, 0}, {0, 0.03, 0});
    const RoundTri crossB = tri({0, -0.02, -0.02}, {0, 0.02, -0.02}, {0, 0, 0.02});
    // Shared vertex, one end on the other plane, remaining ends opposite: still a crossing.
    const RoundTri onPlaneA = tri({0, 0, 0}, {0.05, 0, 0.00009304}, {0.01, 0.04, -0.00023806});
    const RoundTri onPlaneB = tri({0, 0, 0}, {0.03, -0.02, 0.00003435}, {0.02, 0.03, -0.00005991});
    const RoundTri thinA = tri({0, 0, 0}, {0.30, 0, 0}, {0.30, 0.002, 0});
    const RoundTri thinB = tri({0.02, -0.01, -0.01}, {0.02, 0.01, -0.01}, {0.22, 0, 0.01});
    require(strictOverlapLength(sharedA, sharedVertex) <= 1e-8, "shared vertex was counted as a crossing");
    require(strictOverlapLength(sharedA, sharedEdge) <= 1e-8, "shared edge was counted as a crossing");
    require(strictOverlapLength(crossA, crossB) > 1e-8, "real crossing was missed");
    require(strictOverlapLength(onPlaneA, onPlaneB) > 1e-8, "on-plane vertex crossing was missed");
    require(strictPairsBetween({thinA}, {thinB}, .08) == 1, "long thin AABB overlap was skipped");
    const Vec ca = (thinA.a + thinA.b + thinA.c) * (1. / 3.), cb = (thinB.a + thinB.b + thinB.c) * (1. / 3.);
    require(dot(cb - ca, cb - ca) > .08 * .08, "thin-triangle fixture no longer exceeds the old centroid reach");
}
int exactDuplicateTriangles(const std::vector<RoundTri>& tris) {
    std::map<std::tuple<WeldKey, WeldKey, WeldKey>, int> seen;
    int extras = 0;
    for (const auto& tri : tris) {
        WeldKey k[3]{weldKey(tri.a), weldKey(tri.b), weldKey(tri.c)};
        std::sort(k, k + 3);
        extras += seen[{k[0], k[1], k[2]}]++;
    }
    return extras;
}
bool rayTriangle(Vec origin, Vec direction, Vec a, Vec b, Vec c, double& distance) {
    const Vec e1 = b - a, e2 = c - a, p = cross(direction, e2);
    const double det = dot(e1, p);
    if (std::abs(det) < 1e-14)
        return false;
    const double inv = 1 / det;
    const Vec tvec = origin - a;
    const double u = dot(tvec, p) * inv;
    if (u < 0 || u > 1)
        return false;
    const Vec q = cross(tvec, e1);
    const double v = dot(direction, q) * inv;
    if (v < 0 || u + v > 1)
        return false;
    distance = dot(e2, q) * inv;
    return distance > 1e-5;
}

Vec archPixelRay(Vec eye, Vec target, double px, double py) {
    const Vec zhat = unit(eye - target);
    const Vec xhat = unit(cross(Vec{0, 0, 1}, zhat));
    const Vec yhat = cross(zhat, xhat);
    const double ndcX = ((px + .5) / 1280.) * 2. - 1.;
    const double ndcY = 1. - ((py + .5) / 720.) * 2.;
    const double tany = std::tan(28. * pi / 180. / 2.), tanx = tany * (1280. / 720.);
    return unit(xhat * (ndcX * tanx) + yhat * (ndcY * tany) - zhat);
}

void auditDesignWellView(const DisplayPacket& designA, const DisplayPacket& designB, StudioDisplayRequest request, const std::filesystem::path& root) {
    std::ostringstream report, bumperReport, failures;
    constexpr const char* columns = "scenario,corner,pixelX,pixelY,component,materialPart,instance,role,distanceM,xM,yM,zM,zAtDesignFloorNearEdgeM,horizontalFloorHit,withWheelHidden\n";
    report << std::setprecision(9) << columns;
    bumperReport << std::setprecision(9) << columns;
    constexpr int xFirst = 201, xLast = 301, yFirst = 273, yLast = 363, step = 5;
    constexpr int centerX = 241, centerY = 318, tyreX = 301;
    constexpr int bumperCenterX = 1064, bumperCenterY = 310;
    constexpr std::array bumperX{1035, 1046, 1057, bumperCenterX, 1075, 1086, 1096};
    constexpr std::array bumperY{221, 240, 260, 280, 300, bumperCenterY, 330, 350, 370, 390, 410, 428};
    constexpr double designFloorHalfWidth = .70;
    const auto audit = [&](const DisplayPacket& packet, const char* scenario, bool native) {
        const auto scene = roundTriangles(packet, [](const DisplayBatch& b) { return b.visible && !b.style.blend && b.style.rgba.a > .99f; });
        for (const std::string_view id : {"FR", "FL", "RR", "RL"}) {
            const bool front = id[0] == 'F';
            const double axleSign = front ? 1. : -1., sideSign = id[1] == 'L' ? 1. : -1.;
            const bool mirrorPixels = front == (sideSign > 0);
            const auto pixelX = [&](int x) { return mirrorPixels ? 1279 - x : x; };
            const Vec eye{axleSign * 1.68, sideSign * 2.18, .54}, target{axleSign * 1.40, sideSign * .85, .40};

            // Cull each opening end with its own four ray planes.
            const auto candidatesIn = [&](int left, int right, int top, int bottom) {
                const Vec tl = archPixelRay(eye, target, pixelX(left), top);
                const Vec tr = archPixelRay(eye, target, pixelX(right), top);
                const Vec br = archPixelRay(eye, target, pixelX(right), bottom);
                const Vec bl = archPixelRay(eye, target, pixelX(left), bottom);
                const Vec middle = tl + br;
                std::array<Vec, 4> planes{cross(tl, tr), cross(tr, br), cross(br, bl), cross(bl, tl)};
                for (Vec& plane : planes)
                    if (dot(plane, middle) < 0)
                        plane = plane * -1.;
                std::vector<const RoundTri*> candidates;
                for (const auto& tri : scene)
                    if (!tri.degen && std::none_of(planes.begin(), planes.end(), [&](Vec plane) {
                            return dot(tri.a - eye, plane) < -1e-10 && dot(tri.b - eye, plane) < -1e-10 && dot(tri.c - eye, plane) < -1e-10;
                        }))
                        candidates.push_back(&tri);
                return candidates;
            };
            const auto nearest = [&](const std::vector<const RoundTri*>& candidates, Vec direction, bool hideWheel) {
                double best = std::numeric_limits<double>::infinity();
                const RoundTri* hit = nullptr;
                for (const auto* tri : candidates) {
                    if (hideWheel && tri->component == "wheel" && tri->inst == id)
                        continue;
                    double distance;
                    if (rayTriangle(eye, direction, tri->a, tri->b, tri->c, distance) && distance < best) {
                        best = distance;
                        hit = tri;
                    }
                }
                return std::pair{hit, best};
            };
            const auto horizontalFloor = [](const RoundTri* hit, Vec point) {
                return hit && hit->component == "body-shell" &&
                       std::max({hit->a.z, hit->b.z, hit->c.z}) - std::min({hit->a.z, hit->b.z, hit->c.z}) < 1e-6 &&
                       point.z < cabinFloorCenter.z - cabinFloorHalf.z;
            };
            const auto opposite = [&](const RoundTri* hit, Vec point) {
                return hit && (point.y * sideSign <= 0 || (hit->component == "wheel" && hit->inst != id));
            };
            const auto record = [&](std::ostream& out, int x, int y, const RoundTri* hit, double depth, Vec point, Vec ray, bool floorHit, std::string_view withoutWheel = {}) {
                out << scenario << ',' << id << ',' << pixelX(x) << ',' << y << ',';
                if (hit)
                    out << hit->component << ',' << hit->part << ',' << hit->inst << ',' << hit->role << ',' << depth << ',' << point.x << ',' << point.y << ',' << point.z;
                else
                    out << ",,,,,,,";
                const double floorEntryZ = eye.z + ray.z * (sideSign * designFloorHalfWidth - eye.y) / ray.y;
                out << ',' << floorEntryZ << ',' << floorHit << ',' << withoutWheel << '\n';
            };
            const auto belowFloorIsOpen = [&](int x, int y) {
                const Vec lowEye{eye.x, eye.y, .12}, lowTarget{target.x, target.y, .12};
                const Vec lowRay = archPixelRay(lowEye, lowTarget, pixelX(x), y);
                const double floorExit = (-sideSign * designFloorHalfWidth - lowEye.y) / lowRay.y;
                return std::none_of(scene.begin(), scene.end(), [&](const RoundTri& tri) {
                    double depth;
                    return !tri.degen && rayTriangle(lowEye, lowRay, tri.a, tri.b, tri.c, depth) && depth <= floorExit;
                });
            };

            const auto candidates = candidatesIn(xFirst, xLast, yFirst, yLast);
            int oppositeSide = 0, open = 0, floorHits = 0, tyreSamples = 0;
            bool centerSupported = false, wheelVisibility = false;
            for (int y = yFirst; y <= yLast; y += step)
                for (int x = xFirst; x <= xLast; x += step) {
                    const bool center = x == centerX && y == centerY;
                    const bool tyreControl = x == tyreX && y == centerY;
                    if (native && !center && !tyreControl)
                        continue;
                    const Vec direction = archPixelRay(eye, target, pixelX(x), y);
                    const auto [hit, depth] = nearest(candidates, direction, false);
                    const Vec point = hit ? eye + direction * depth : Vec{};
                    const bool near = hit && point.y * sideSign > 0;
                    const bool tyre = near && hit->component == "wheel" && hit->inst == id && (hit->role == "wheel-tyre" || hit->role == "wheel-tread");
                    const bool localArch = near && (hit->part.find("/arch-liner") != std::string::npos || hit->part.find("/arch-lip") != std::string::npos);
                    const bool floorHit = !near && horizontalFloor(hit, point);
                    floorHits += floorHit;
                    // This survey enters the Design floor footprint from above. A distant floor hit or open ray still bypasses the near wheel well.
                    oppositeSide += opposite(hit, point);
                    open += !hit;
                    if (center) {
                        const bool nearShell = near && hit->component == "body-shell";
                        const bool nearFloor = near && hit->component == "interior";
                        centerSupported = native ? localArch || tyre || nearShell || (!front && nearFloor) : near;
                    }
                    tyreSamples += tyre;
                    std::string_view withoutWheel;
                    if (tyreControl) {
                        const auto [hidden, hiddenDepth] = nearest(candidates, direction, true);
                        withoutWheel = hidden ? std::string_view(hidden->component) : "no-hit";
                        wheelVisibility = tyre && (!hidden || hiddenDepth > depth);
                    }
                    record(report, x, y, hit, depth, point, direction, floorHit, withoutWheel);
                }
            const bool belowFloorOpen = native || belowFloorIsOpen(centerX, centerY);
            std::ostringstream result;
            result << scenario << ' ' << id << " opposite-side=" << oppositeSide << " open=" << open << " horizontal-floor=" << floorHits
                   << " center-supported=" << centerSupported << " below-floor-control=" << (native ? "not-run" : belowFloorOpen ? "open"
                                                                                                                                 : "blocked")
                   << " tyre-samples=" << tyreSamples << " wheel-visibility=" << wheelVisibility << '\n';
            std::cout << "design-well-view " << result.str();
            if (oppositeSide || open || !centerSupported || !wheelVisibility || !belowFloorOpen)
                failures << result.str();
            if (native)
                continue;

            const auto bumperCandidates = candidatesIn(bumperX.front(), bumperX.back(), bumperY.front(), bumperY.back());
            int bumperOpposite = 0, bumperOpen = 0, bumperFloor = 0;
            for (int y : bumperY)
                for (int x : bumperX) {
                    const Vec direction = archPixelRay(eye, target, pixelX(x), y);
                    const auto [hit, depth] = nearest(bumperCandidates, direction, false);
                    const Vec point = hit ? eye + direction * depth : Vec{};
                    const bool far = opposite(hit, point);
                    const bool floorHit = far && horizontalFloor(hit, point);
                    bumperOpposite += far;
                    bumperOpen += !hit;
                    bumperFloor += floorHit;
                    record(bumperReport, x, y, hit, depth, point, direction, floorHit);
                }
            // The bumper view enters the floor footprint from above. A floor hit also shows through the opening.
            // Lowering the same camera and target to 0.12 m instead gives a clear path under the floor.
            const bool bumperBelowFloorOpen = belowFloorIsOpen(bumperCenterX, bumperCenterY);
            std::ostringstream bumperResult;
            bumperResult << scenario << ' ' << id << " opposite-side=" << bumperOpposite << " open=" << bumperOpen << " horizontal-floor=" << bumperFloor
                         << " below-floor-control=" << (bumperBelowFloorOpen ? "open" : "blocked") << '\n';
            std::cout << "design-well-bumper " << bumperResult.str();
            if (bumperOpposite || bumperOpen || !bumperBelowFloorOpen)
                failures << bumperResult.str();
        }
    };
    audit(designA, "design-A-ICE", false);
    audit(designB, "design-B-ICE", false);
    request.electric = true;
    audit(makeStudioDisplay(request), "design-A-EV", false);
    request.designCurve = DesignCurve::B;
    audit(makeStudioDisplay(request), "design-B-EV", false);
    request.electric = false;
    request.presentation = DisplayPresentation::Native;
    request.designCurve = DesignCurve::A;
    audit(makeStudioDisplay(request), "native-A-ICE", true);
    write(root / "design-well-view.csv", report.str());
    write(root / "design-well-bumper.csv", bumperReport.str());
    require(failures.str().empty(), "wheel-view occlusion failed\n" + failures.str());
}

struct ClosedSolid {
    double aboutCenter = 0, aboutOrigin = 0;
};
std::vector<ClosedSolid> closedSolids(const std::vector<RoundTri>& tris, Vec center) {
    const int n = static_cast<int>(tris.size());
    std::vector<ClosedSolid> out;
    if (n == 0)
        return out;
    std::vector<int> parent(n);
    std::iota(parent.begin(), parent.end(), 0);
    const auto find = [&](int v) {
        int r = v;
        while (parent[r] != r)
            r = parent[r];
        while (parent[v] != r) {
            const int next = parent[v];
            parent[v] = r;
            v = next;
        }
        return r;
    };
    std::map<WeldKey, int> owner;
    std::map<std::pair<WeldKey, WeldKey>, std::vector<int>> edgeTris;
    for (int i = 0; i < n; ++i) {
        if (tris[i].degen)
            continue;
        const Vec p[3]{tris[i].a, tris[i].b, tris[i].c};
        for (Vec point : p) {
            const auto key = weldKey(point);
            const auto found = owner.find(key);
            if (found == owner.end())
                owner.emplace(key, i);
            else {
                const int ra = find(i), rb = find(found->second);
                if (ra != rb)
                    parent[ra] = rb;
            }
        }
        for (int e = 0; e < 3; ++e) {
            auto a = weldKey(p[e]), b = weldKey(p[(e + 1) % 3]);
            if (b < a)
                std::swap(a, b);
            if (!(a == b))
                edgeTris[{a, b}].push_back(i);
        }
    }
    struct Acc {
        double aboutCenter = 0, aboutOrigin = 0;
        int boundary = 0;
    };
    std::map<int, Acc> acc;
    const Vec origin{0, 0, 0};
    for (int i = 0; i < n; ++i) {
        if (tris[i].degen)
            continue;
        Acc& slot = acc[find(i)];
        slot.aboutCenter += dot(tris[i].a - center, cross(tris[i].b - center, tris[i].c - center)) / 6.;
        slot.aboutOrigin += dot(tris[i].a - origin, cross(tris[i].b - origin, tris[i].c - origin)) / 6.;
    }
    for (const auto& [edge, users] : edgeTris)
        if (users.size() == 1)
            acc[find(users[0])].boundary += 1;
    for (const auto& [root, slot] : acc) {
        if (slot.boundary != 0)
            continue;
        out.push_back({slot.aboutCenter, slot.aboutOrigin});
    }
    return out;
}
int circleEdges(const std::vector<RoundTri>& tris, double sx, double sy, double side, double axial, double radius) {
    std::set<std::pair<WeldKey, WeldKey>> edges;
    const auto on = [&](Vec p) {
        const double a = (p.y - sy) * side;
        const double r = std::hypot(p.x - sx, p.z - .35);
        return std::abs(a - axial) < 2e-5 && std::abs(r - radius) < 2e-4;
    };
    for (const auto& tri : tris) {
        if (tri.degen)
            continue;
        const Vec p[3]{tri.a, tri.b, tri.c};
        for (int e = 0; e < 3; ++e) {
            if (!on(p[e]) || !on(p[(e + 1) % 3]))
                continue;
            auto a = weldKey(p[e]), b = weldKey(p[(e + 1) % 3]);
            if (b < a)
                std::swap(a, b);
            if (!(a == b))
                edges.insert({a, b});
        }
    }
    return static_cast<int>(edges.size());
}
struct OuterFace {
    int count = 0, inward = 0;
};
OuterFace axialOuterFaces(const DisplayPacket& packet, const std::string& inst, const std::string& part, double axial, double sy, double side) {
    OuterFace out;
    const Vec outward{0, side, 0};
    for (const auto& batch : packet) {
        if (batch.instance != inst || batch.materialPart.find(part) == std::string::npos)
            continue;
        if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            const auto& va = batch.vertices[ids[i]];
            const auto& vb = batch.vertices[ids[i + 1]];
            const auto& vc = batch.vertices[ids[i + 2]];
            const Vec a = displayPoint(batch.matrix, va.position), b = displayPoint(batch.matrix, vb.position), c = displayPoint(batch.matrix, vc.position);
            const double a0 = (a.y - sy) * side, a1 = (b.y - sy) * side, a2 = (c.y - sy) * side;
            if (std::abs(a0 - axial) > 2e-5 || std::abs(a1 - axial) > 2e-5 || std::abs(a2 - axial) > 2e-5)
                continue;
            const Vec face = cross(b - a, c - a);
            if (dot(face, face) < 1e-18)
                continue;
            ++out.count;
            const Vec na = inverseTransposeNormal(batch.matrix, va.normal);
            const Vec nb = inverseTransposeNormal(batch.matrix, vb.normal);
            const Vec nc = inverseTransposeNormal(batch.matrix, vc.normal);
            if (dot(unit(face), outward) <= 0.99 || dot(unit(na), outward) <= 0.99 || dot(unit(nb), outward) <= 0.99 || dot(unit(nc), outward) <= 0.99)
                ++out.inward;
        }
    }
    return out;
}
void requireOutwardSolid(const std::string& label, const ClosedSolid& solid, double low, double high) {
    require(solid.aboutCenter > low && solid.aboutCenter < high, label + " signed volume " + std::to_string(solid.aboutCenter));
    require(solid.aboutOrigin > 0, label + " origin volume is not outward");
    require(std::abs(solid.aboutCenter - solid.aboutOrigin) < 1e-9, label + " center and origin volumes disagree");
}
void auditWheelRound(const DisplayPacket& packet, const std::filesystem::path& root) {
    const auto lip = roundTriangles(packet, [](const DisplayBatch& b) { return b.materialPart.find("/arch-lip") != std::string::npos; });
    const auto liner = roundTriangles(packet, [](const DisplayBatch& b) { return b.materialPart.find("/arch-liner") != std::string::npos; });
    const auto shell = roundTriangles(packet, [](const DisplayBatch& b) { return b.component == "body-shell"; });
    const auto wheels = roundTriangles(packet, [](const DisplayBatch& b) { return b.component == "wheel"; });
    const auto bad = [](const std::vector<RoundTri>& tris, bool wound) {
        return std::count_if(tris.begin(), tris.end(), [&](const RoundTri& t) { return wound ? t.wound : t.degen; });
    };
    require(bad(lip, false) == 0 && bad(liner, false) == 0 && bad(wheels, false) == 0, "arch or wheel triangle is degenerate");
    require(bad(lip, true) == 0 && bad(liner, true) == 0 && bad(wheels, true) == 0, "arch or wheel face opposes its normals");
    const auto crossings = [&](const std::vector<RoundTri>& tris) {
        int count = 0;
        for (const auto& tri : tris)
            for (const auto& other : shell) {
                if (std::abs(other.a.x - tri.a.x) > .12 || std::abs(other.a.y - tri.a.y) > .25 || std::abs(other.a.z - tri.a.z) > .15)
                    continue;
                count += strictCross(tri, other) ? 1 : 0;
            }
        return count;
    };
    const int lipCross = crossings(lip), linerCross = crossings(liner);
    require(lipCross == 0, "arch lip intersects the shell");
    require(linerCross == 0, "arch liner intersects the shell");
    int overlapPairs = 0;
    for (const char* arch : {"F+", "F-", "R+", "R-"}) {
        std::vector<const RoundTri*> group;
        for (const auto& tri : lip) {
            const std::string key = std::string(tri.a.x >= 0 ? "F" : "R") + (tri.a.y >= 0 ? "+" : "-");
            if (key == arch)
                group.push_back(&tri);
        }
        require(!group.empty(), "arch lip missing");
        for (std::size_t i = 0; i < group.size(); ++i) {
            const Vec ca = (group[i]->a + group[i]->b + group[i]->c) * (1. / 3.);
            const Vec na = unit(cross(group[i]->b - group[i]->a, group[i]->c - group[i]->a));
            for (std::size_t j = i + 1; j < group.size(); ++j) {
                const Vec cb = (group[j]->a + group[j]->b + group[j]->c) * (1. / 3.);
                if (dot(cb - ca, cb - ca) > .015 * .015 || std::abs(dot(na, unit(cross(group[j]->b - group[j]->a, group[j]->c - group[j]->a)))) < .999)
                    continue;
                const double plane = std::max({std::abs(dot(group[j]->a - group[i]->a, na)), std::abs(dot(group[j]->b - group[i]->a, na)), std::abs(dot(group[j]->c - group[i]->a, na))});
                if (plane > 2e-4)
                    continue;
                const Vec e1 = group[i]->b - group[i]->a, e2 = group[i]->c - group[i]->a;
                const double area2 = dot(cross(e1, e2), cross(e1, e2));
                int inside = 0;
                for (Vec p : {group[j]->a, group[j]->b, group[j]->c}) {
                    const Vec d = p - group[i]->a;
                    const double u = dot(d, e1), v = dot(d, e2), w = dot(e1, e2);
                    const double den = area2;
                    const double bu = (u * dot(e2, e2) - v * w) / den, bv = (v * dot(e1, e1) - u * w) / den;
                    if (bu > .02 && bv > .02 && bu + bv < .98)
                        ++inside;
                }
                if (inside > 0)
                    ++overlapPairs;
            }
        }
    }
    require(overlapPairs == 0, "arch lip still has coplanar overlap");
    int caliperSpoke = 0;
    for (const auto& caliper : wheels)
        if (caliper.role == "wheel-caliper")
            for (const auto& spoke : wheels)
                if (spoke.inst == caliper.inst && spoke.part.find("wheel-spoke") != std::string::npos && strictCross(caliper, spoke))
                    ++caliperSpoke;
    require(caliperSpoke == 0, "caliper intersects a spoke");
    std::ostringstream out;
    out << std::setprecision(8) << "{\"presentation\":\"design\",\"curve\":\"A\",\"archLipTriangles\":" << lip.size()
        << ",\"archLinerTriangles\":" << liner.size() << ",\"shellCrossings\":" << lipCross + linerCross
        << ",\"coplanarOverlapPairs\":" << overlapPairs << ",\"windingOpposes\":0,\"degenerateTriangles\":0,\"caliperSpokeCrossings\":" << caliperSpoke << ",\"wheels\":[";
    bool firstWheel = true;
    for (const char* id : {"FL", "FR", "RL", "RR"}) {
        if (!firstWheel)
            out << ',';
        firstWheel = false;
        const double sx = id[0] == 'F' ? wheelX : -wheelX, sy = id[1] == 'L' ? wheelY : -wheelY, side = sy > 0 ? 1. : -1.;
        double tyreR = 0, tyreZ = 8, disc0 = 8, disc1 = -8, cal0 = 8, cal1 = -8, grooveClear = 8;
        bool nearDisc = false, pastDisc = false, throughDisc = false;
        std::set<std::string> roles;
        for (const auto& tri : wheels) {
            if (tri.inst != id)
                continue;
            roles.insert(tri.role);
            for (Vec p : {tri.a, tri.b, tri.c}) {
                const double axial = (p.y - sy) * side;
                const double radius = std::hypot(p.x - sx, p.z - .35);
                if (tri.role == "wheel-tyre") {
                    tyreR = std::max(tyreR, radius);
                    tyreZ = std::min(tyreZ, p.z);
                }
                if (tri.part.find("brake-disc") != std::string::npos) {
                    disc0 = std::min(disc0, axial);
                    disc1 = std::max(disc1, axial);
                }
                if (tri.role == "wheel-caliper") {
                    cal0 = std::min(cal0, axial);
                    cal1 = std::max(cal1, axial);
                    nearDisc = nearDisc || (axial > .0392 && axial < .0400);
                    pastDisc = pastDisc || (axial > .0540 && axial < .0550);
                    throughDisc = throughDisc || (axial > .0408 && axial < .0532);
                }
                if (tri.part.find("tire-groove") != std::string::npos && std::abs(axial) <= .074) {
                    const double span = .075 * .075 - axial * axial;
                    grooveClear = std::min(grooveClear, radius - (.275 + std::sqrt(std::max(0., span))));
                }
            }
        }
        require(roles.count("wheel-tyre") && roles.count("wheel-rotor") && roles.count("wheel-caliper") && roles.count("wheel-tread"), std::string(id) + " wheel role missing");
        require(tyreR > .349 && tyreR < .351 && tyreZ > -1e-9 && tyreZ < .002, std::string(id) + " engineering tyre envelope moved");
        require(disc0 > .039 && disc0 < .041 && disc1 > .053 && disc1 < .055, std::string(id) + " brake disc left 40–54 mm");
        require(cal0 > .036 && cal1 < .058 && nearDisc && pastDisc && !throughDisc, std::string(id) + " caliper does not meet the disc");
        require(grooveClear > .0003, std::string(id) + " main groove is inside the engineering tyre");
        out << "{\"id\":\"" << id << "\",\"tyreRadiusM\":" << tyreR << ",\"tyreMinZM\":" << tyreZ
            << ",\"discAxialM\":[" << disc0 << ',' << disc1 << "],\"caliperAxialM\":[" << cal0 << ',' << cal1 << "]"
            << ",\"grooveClearanceM\":" << grooveClear << '}';
    }
    std::set<std::tuple<long long, long long, long long>> mirrored;
    const auto keyOf = [](Vec p) { return std::tuple{std::llround(p.x * 1e5), std::llround(p.y * 1e5), std::llround(p.z * 1e5)}; };
    for (const auto& tri : wheels)
        if (tri.inst == "FR" && tri.part.find("wheel-spoke") != std::string::npos)
            for (Vec p : {tri.a, tri.b, tri.c})
                mirrored.insert(keyOf({p.x, -p.y, p.z}));
    int spoke = 0, matched = 0;
    for (const auto& tri : wheels)
        if (tri.inst == "FL" && tri.part.find("wheel-spoke") != std::string::npos)
            for (Vec p : {tri.a, tri.b, tri.c}) {
                ++spoke;
                matched += mirrored.count(keyOf(p)) ? 1 : 0;
            }
    require(spoke > 0 && matched == spoke, "left and right spokes are not mirrors");
    int spokeComponents = 0, spokeBoundary = 0, spokeUnjoined = 0, branchCrossings = 0, boltCapCrossings = 0;
    int treadDuplicates = 0, treadNonManifold = 0, discBoundary = 0, caliperComponents = 0, caliperBoundary = 0, boltHeads = 0;
    int treadSameDirection = 0, treadBoundaryEdges = 0;
    double steerClearance = 8;
    for (const char* id : {"FL", "FR", "RL", "RR"}) {
        std::vector<RoundTri> spokeTris, rimTris, treadTris, discTris, caliperTris, capTris, headTris;
        for (const auto& tri : wheels) {
            if (tri.inst != id || tri.degen)
                continue;
            if (tri.part.find("wheel-spoke") != std::string::npos)
                spokeTris.push_back(tri);
            if (tri.part.find("/rim") != std::string::npos)
                rimTris.push_back(tri);
            if (tri.part.find("tire-") != std::string::npos)
                treadTris.push_back(tri);
            if (tri.part.find("brake-disc") != std::string::npos)
                discTris.push_back(tri);
            if (tri.role == "wheel-caliper")
                caliperTris.push_back(tri);
            if (tri.part.find("center-cap") != std::string::npos)
                capTris.push_back(tri);
            if (tri.part.find("bolt-head") != std::string::npos)
                headTris.push_back(tri);
        }
        const int components = meshComponents(spokeTris);
        spokeComponents += components;
        require(components == 1, std::string(id) + " spoke is not one connected Y");
        std::map<std::pair<WeldKey, WeldKey>, int> rimEdges;
        const auto addEdge = [&](auto& uses, Vec p, Vec q) {
            auto a = weldKey(p), b = weldKey(q);
            if (b < a)
                std::swap(a, b);
            if (!(a == b))
                ++uses[{a, b}];
        };
        for (const auto& tri : rimTris) {
            addEdge(rimEdges, tri.a, tri.b);
            addEdge(rimEdges, tri.b, tri.c);
            addEdge(rimEdges, tri.c, tri.a);
        }
        std::map<std::pair<WeldKey, WeldKey>, int> spokeEdges;
        for (const auto& tri : spokeTris) {
            addEdge(spokeEdges, tri.a, tri.b);
            addEdge(spokeEdges, tri.b, tri.c);
            addEdge(spokeEdges, tri.c, tri.a);
        }
        int boundary = 0, unjoined = 0;
        for (const auto& [edge, count] : spokeEdges)
            if (count == 1) {
                ++boundary;
                if (!rimEdges.count(edge))
                    ++unjoined;
            }
        spokeBoundary += boundary;
        spokeUnjoined += unjoined;
        require(unjoined == 0, std::string(id) + " spoke boundary does not meet the rim");
        int crossings = 0;
        for (std::size_t i = 0; i < spokeTris.size(); ++i) {
            const Vec ca = (spokeTris[i].a + spokeTris[i].b + spokeTris[i].c) * (1. / 3.);
            for (std::size_t j = i + 1; j < spokeTris.size(); ++j) {
                const Vec cb = (spokeTris[j].a + spokeTris[j].b + spokeTris[j].c) * (1. / 3.);
                if (dot(cb - ca, cb - ca) > .16 * .16)
                    continue;
                if (strictOverlapLength(spokeTris[i], spokeTris[j]) > 1e-8)
                    ++crossings;
            }
        }
        branchCrossings += crossings;
        require(crossings == 0, std::string(id) + " spoke triangles cross");
        int boltCross = 0;
        for (const auto& head : headTris)
            for (const auto& cap : capTris)
                if (strictOverlapLength(head, cap) > 1e-8)
                    ++boltCross;
        boltCapCrossings += boltCross;
        require(boltCross == 0, std::string(id) + " bolt head intersects the center cap");
        boltHeads += static_cast<int>(headTris.size() > 0);
        double capAxial = -8, headAxial = -8;
        const double side = id[1] == 'L' ? 1. : -1.;
        const double sy = id[1] == 'L' ? wheelY : -wheelY;
        for (const auto& tri : capTris)
            for (Vec p : {tri.a, tri.b, tri.c})
                capAxial = std::max(capAxial, (p.y - sy) * side);
        for (const auto& tri : headTris)
            for (Vec p : {tri.a, tri.b, tri.c})
                headAxial = std::max(headAxial, (p.y - sy) * side);
        require(headTris.size() > 0 && headAxial > capAxial + .001, std::string(id) + " bolt heads are not proud of the cap");
        const double sx = id[0] == 'F' ? wheelX : -wheelX;
        std::set<long long> headBins;
        for (const auto& tri : headTris) {
            const Vec c = (tri.a + tri.b + tri.c) * (1. / 3.);
            headBins.insert(std::llround(std::atan2(c.z - .35, c.x - sx) / (2 * pi / 5.)));
        }
        require(headBins.size() == 5, std::string(id) + " does not show five bolt heads");
        const int treadDir = sameDirectionSharedEdges(treadTris);
        const int treadOpen = boundaryEdges(treadTris);
        treadSameDirection += treadDir;
        treadBoundaryEdges += treadOpen;
        require(treadDir == 0, std::string(id) + " tread has " + std::to_string(treadDir) + " same-direction edges");
        require(treadOpen == 0, std::string(id) + " tread has " + std::to_string(treadOpen) + " boundary edges");
        treadDuplicates += exactDuplicateTriangles(treadTris);
        treadNonManifold += edgesSharedByMoreThanTwo(treadTris);
        discBoundary += boundaryEdges(discTris);
        caliperComponents += meshComponents(caliperTris);
        caliperBoundary += boundaryEdges(caliperTris);
    }
    require(treadDuplicates == 0, "tread still has exact duplicate triangles");
    require(treadNonManifold == 0, "tread edge is shared by more than two faces");
    require(discBoundary == 0, "brake disc is not a closed section");
    require(caliperComponents == 4, "caliper is not one solid per wheel");
    require(caliperBoundary == 0, "caliper shell is open");
    for (const auto& tri : liner) {
        const double axle = tri.a.x >= 0 ? wheelX : -wheelX;
        const double lateral = tri.a.y >= 0 ? wheelY : -wheelY;
        for (Vec p : {tri.a, tri.b, tri.c}) {
            for (double steer : {-0.25, 0., 0.25}) {
                const double lx = p.x - axle, ly = p.y - lateral, lz = p.z - .35;
                const double c = std::cos(steer), sn = std::sin(steer);
                const double xr = c * lx + sn * ly, yr = -sn * lx + c * ly;
                const double gap = std::hypot(std::hypot(xr, lz) - .275, yr) - .075;
                steerClearance = std::min(steerClearance, gap);
            }
        }
    }
    require(steerClearance > .004, "liner enters the steered tyre");
    int blockedRays = 0, openRays = 0;
    std::vector<RoundTri> blockers = liner;
    blockers.insert(blockers.end(), lip.begin(), lip.end());
    blockers.insert(blockers.end(), shell.begin(), shell.end());
    for (const auto& tri : wheels)
        if (tri.role == "wheel-tyre" || tri.role == "wheel-caliper" || tri.part.find("arch-liner") != std::string::npos)
            blockers.push_back(tri);
    const Vec cameras[2]{{2.00258314, -2.71456021, .53}, {2.62, -2.4, .16}};
    for (const Vec& camera : cameras)
        for (double tx : {1.22, 1.40, 1.58})
            for (double tz : {.55, .68, .78}) {
                const Vec target{tx, .20, tz};
                const Vec direction = target - camera;
                const double dy = direction.y;
                if (std::abs(dy) < 1e-9)
                    continue;
                const double u = (-.90 - camera.y) / dy;
                if (u < 0 || u > 1)
                    continue;
                const Vec atOpening = camera + direction * u;
                if (std::hypot(atOpening.x - wheelX, atOpening.z - .35) > .46)
                    continue;
                double best = 1e9;
                double hitY = 0;
                bool hit = false;
                for (const auto& tri : blockers) {
                    double distance = 0;
                    if (!rayTriangle(camera, direction, tri.a, tri.b, tri.c, distance))
                        continue;
                    if (distance < best) {
                        best = distance;
                        hitY = (tri.a.y + tri.b.y + tri.c.y) / 3;
                        hit = true;
                    }
                }
                if (!hit || hitY > -.15)
                    ++openRays;
                else
                    ++blockedRays;
            }
    require(openRays == 0 && blockedRays > 0, "wheel well still sees through to the far side");
    auto archId = [](Vec p) {
        std::string id;
        id += p.x >= 0 ? 'F' : 'R';
        id += p.y >= 0 ? 'L' : 'R';
        return id;
    };
    std::map<std::string, std::vector<RoundTri>> lipByArch, linerByArch;
    for (const auto& tri : lip) {
        if (!tri.degen)
            lipByArch[archId((tri.a + tri.b + tri.c) * (1. / 3.))].push_back(tri);
    }
    for (const auto& tri : liner) {
        if (!tri.degen)
            linerByArch[archId((tri.a + tri.b + tri.c) * (1. / 3.))].push_back(tri);
    }
    int linerSelf = 0, lipSame = 0, linerSame = 0, lipLinerCross = 0;
    for (const char* id : {"FL", "FR", "RL", "RR"}) {
        const int self = strictPairs(linerByArch[id], .12);
        const int lipDir = sameDirectionSharedEdges(lipByArch[id]);
        const int linerDir = sameDirectionSharedEdges(linerByArch[id]);
        const int join = strictPairsBetween(lipByArch[id], linerByArch[id], .08);
        linerSelf += self;
        lipSame += lipDir;
        linerSame += linerDir;
        lipLinerCross += join;
        require(self == 0, std::string(id) + " arch liner self-intersects " + std::to_string(self));
        require(lipDir == 0, std::string(id) + " arch lip has " + std::to_string(lipDir) + " same-direction edges");
        require(linerDir == 0, std::string(id) + " arch liner has " + std::to_string(linerDir) + " same-direction edges");
        require(join == 0, std::string(id) + " lip intersects the liner " + std::to_string(join));
    }
    int caliperSame = 0, hubCross = 0, supportBoundary = 0, capBoundary = 0;
    double supportCapGap = 8, capSeatGap = 8, seatHeadGap = 8;
    std::ostringstream capVolJson, seatVolJson;
    capVolJson << std::setprecision(12) << '[';
    seatVolJson << std::setprecision(12) << '[';
    bool firstCapJson = true, firstSeatWheel = true;
    double capSeatContactMm2 = 1e9;
    int reportedCapNeck = -1, reportedSupportNeck = -1;
    for (const char* id : {"FL", "FR", "RL", "RR"}) {
        std::vector<RoundTri> caliperTris, spokeTris, supportTris, capTris, seatTris, headTris;
        for (const auto& tri : wheels) {
            if (tri.inst != id || tri.degen)
                continue;
            if (tri.role == "wheel-caliper")
                caliperTris.push_back(tri);
            if (tri.part.find("wheel-spoke") != std::string::npos)
                spokeTris.push_back(tri);
            if (tri.part.find("hub-support") != std::string::npos)
                supportTris.push_back(tri);
            if (tri.part.find("center-cap") != std::string::npos)
                capTris.push_back(tri);
            if (tri.part.find("bolt-seat") != std::string::npos)
                seatTris.push_back(tri);
            if (tri.part.find("bolt-head") != std::string::npos)
                headTris.push_back(tri);
        }
        const int dir = sameDirectionSharedEdges(caliperTris);
        caliperSame += dir;
        require(dir == 0, std::string(id) + " caliper has " + std::to_string(dir) + " same-direction edges");
        const int cross = strictPairsBetween(supportTris, spokeTris, .08) + strictPairsBetween(supportTris, capTris, .05) + strictPairsBetween(supportTris, seatTris, .05) + strictPairsBetween(supportTris, headTris, .05) + strictPairsBetween(capTris, seatTris, .04) + strictPairsBetween(seatTris, headTris, .04) + strictPairsBetween(capTris, headTris, .05);
        hubCross += cross;
        require(cross == 0, std::string(id) + " hub parts intersect " + std::to_string(cross));
        const int supportOpen = boundaryEdges(supportTris), capOpen = boundaryEdges(capTris);
        supportBoundary += supportOpen;
        capBoundary += capOpen;
        require(supportOpen == 0, std::string(id) + " hub support has " + std::to_string(supportOpen) + " boundary edges");
        require(capOpen == 0, std::string(id) + " center cap has " + std::to_string(capOpen) + " boundary edges");
        const double side = id[1] == 'L' ? 1. : -1.;
        const double sy = id[1] == 'L' ? wheelY : -wheelY;
        const auto axialOf = [&](const std::vector<RoundTri>& tris, bool high) {
            double v = high ? -8 : 8;
            for (const auto& tri : tris)
                for (Vec p : {tri.a, tri.b, tri.c}) {
                    const double axial = (p.y - sy) * side;
                    v = high ? std::max(v, axial) : std::min(v, axial);
                }
            return v;
        };
        const double supportTop = axialOf(supportTris, true), capBottom = axialOf(capTris, false), capTop = axialOf(capTris, true);
        const double seatBottom = axialOf(seatTris, false), seatTop = axialOf(seatTris, true), headBottom = axialOf(headTris, false);
        supportCapGap = std::min(supportCapGap, capBottom - supportTop);
        capSeatGap = std::min(capSeatGap, seatBottom - capTop);
        seatHeadGap = std::min(seatHeadGap, headBottom - seatTop);
        const double sx = id[0] == 'F' ? wheelX : -wheelX;
        const Vec wheelCenter{sx, sy, .35};
        const auto supportSolids = closedSolids(supportTris, wheelCenter);
        const auto capSolids = closedSolids(capTris, wheelCenter);
        const auto seatSolids = closedSolids(seatTris, wheelCenter);
        const auto headSolids = closedSolids(headTris, wheelCenter);
        require(supportSolids.size() == 1, std::string(id) + " hub support is not one closed solid");
        requireOutwardSolid(std::string(id) + " hub support", supportSolids[0], 5.4e-5, 5.5e-5);
        require(capSolids.size() == 1, std::string(id) + " center cap is not one closed solid");
        requireOutwardSolid(std::string(id) + " center cap", capSolids[0], 6.42588e-6, 6.42590e-6);
        require(seatSolids.size() == 5, std::string(id) + " bolt seats are not five closed solids");
        require(headSolids.size() == 5, std::string(id) + " bolt heads are not five closed solids");
        if (!firstCapJson)
            capVolJson << ',';
        firstCapJson = false;
        capVolJson << capSolids[0].aboutCenter * 1e9;
        if (!firstSeatWheel)
            seatVolJson << ',';
        firstSeatWheel = false;
        seatVolJson << '[';
        for (int s = 0; s < 5; ++s) {
            requireOutwardSolid(std::string(id) + " bolt seat", seatSolids[s], 1.83822e-7, 1.83824e-7);
            requireOutwardSolid(std::string(id) + " bolt head", headSolids[s], 3.65e-7, 3.67e-7);
            if (s)
                seatVolJson << ',';
            seatVolJson << seatSolids[s].aboutCenter * 1e9;
        }
        seatVolJson << ']';
        const auto capFace = axialOuterFaces(packet, id, "center-cap", 0.120, sy, side);
        const auto seatFace = axialOuterFaces(packet, id, "bolt-seat", 0.1242, sy, side);
        require(capFace.count == 32 && capFace.inward == 0, std::string(id) + " cap outer face " + std::to_string(capFace.count) + "/" + std::to_string(capFace.inward));
        require(seatFace.count == 120 && seatFace.inward == 0, std::string(id) + " seat outer face " + std::to_string(seatFace.count) + "/" + std::to_string(seatFace.inward));
        const int capNeck = circleEdges(capTris, sx, sy, side, 0.1132, 0.026);
        const int supportNeck = circleEdges(supportTris, sx, sy, side, 0.1132, 0.026);
        require(capNeck == 32 && supportNeck == 15, std::string(id) + " cap/support neck edges " + std::to_string(capNeck) + "/" + std::to_string(supportNeck));
        reportedCapNeck = capNeck;
        reportedSupportNeck = supportNeck;
        double contact = 0;
        for (const auto& tri : seatTris) {
            const double a0 = (tri.a.y - sy) * side, a1 = (tri.b.y - sy) * side, a2 = (tri.c.y - sy) * side;
            if (std::abs(a0 - 0.120) > 2e-5 || std::abs(a1 - 0.120) > 2e-5 || std::abs(a2 - 0.120) > 2e-5)
                continue;
            const Vec span = vehicle::studio::cross(tri.b - tri.a, tri.c - tri.a);
            contact += 0.5 * std::sqrt(dot(span, span)) * 1e6;
        }
        require(contact > 222.5 && contact < 222.7, std::string(id) + " cap/seat contact " + std::to_string(contact));
        capSeatContactMm2 = std::min(capSeatContactMm2, contact);
    }
    capVolJson << ']';
    seatVolJson << ']';
    require(std::abs(supportCapGap) < 2e-4, "support to cap still floats by " + std::to_string(supportCapGap));
    require(std::abs(capSeatGap) < 2e-4, "cap to seat still floats by " + std::to_string(capSeatGap));
    require(std::abs(seatHeadGap) < 2e-4, "seat to head still floats by " + std::to_string(seatHeadGap));
    const auto scene = roundTriangles(packet, [](const DisplayBatch&) { return true; });
    int hoodLeaks = 0, mirrorShell = 0, oppositeDisc = 0;
    std::string rayReport;
    const auto cast = [&](const char* name, Vec eye, Vec target, double px, double py) {
        const Vec dir = archPixelRay(eye, target, px, py);
        double best = 1e9;
        const RoundTri* hit = nullptr;
        for (const auto& tri : scene) {
            if (tri.degen)
                continue;
            double distance = 0;
            if (!rayTriangle(eye, dir, tri.a, tri.b, tri.c, distance) || distance >= best)
                continue;
            best = distance;
            hit = &tri;
        }
        require(hit != nullptr, std::string(name) + " ray hit nothing");
        const Vec point = eye + dir * best;
        const bool hood = hit->component == "hood" || hit->component == "hood-inner";
        const bool farShell = hit->component == "body-shell" && point.y * eye.y < 0;
        const bool flDisc = hit->inst == "FL" && hit->part.find("brake-disc") != std::string::npos;
        if (std::string(name).find("crown") == 0 && hood)
            ++hoodLeaks;
        if (std::string(name).find("mirror") == 0 && farShell)
            ++mirrorShell;
        if (std::string(name).find("orbit") == 0 && flDisc)
            ++oppositeDisc;
        rayReport += std::string(rayReport.empty() ? "" : "; ") + name + " " + hit->component + "/" + hit->part + " @" + std::to_string(point.y);
        return point;
    };
    cast("crown-75", {2.62, -2.40, .16}, {1.40, -.86, .39}, 640, 75);
    cast("crown-76", {2.62, -2.40, .16}, {1.40, -.86, .39}, 640, 76);
    cast("crown-77", {2.62, -2.40, .16}, {1.40, -.86, .39}, 640, 77);
    cast("mirror-1028-227", {1.68, 2.18, .54}, {1.4, .85, .4}, 1028, 227);
    cast("orbit-920-356", {2.00258314, -2.71456021, .53}, {1.4, -.86, .4}, 920, 356);
    require(hoodLeaks == 0, "arch crown still sees the hood: " + rayReport);
    require(mirrorShell == 0, "mirror ray still reaches the far shell: " + rayReport);
    require(oppositeDisc == 0, "FR +18 still hits the left brake disc: " + rayReport);
    std::size_t batches = 0, meshBatches = 0, triangles = 0;
    for (const auto& batch : packet) {
        ++batches;
        if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        ++meshBatches;
        triangles += studioDisplayIndices(batch).size() / 3;
    }
    out << "],\"exportBatches\":" << batches << ",\"exportMeshBatches\":" << meshBatches << ",\"exportTriangles\":" << triangles
        << ",\"spokeComponents\":" << spokeComponents << ",\"spokeBoundaryEdges\":" << spokeBoundary << ",\"spokeEdgesUnjoinedToRim\":" << spokeUnjoined
        << ",\"spokeStrictCrossings\":" << branchCrossings << ",\"boltCapStrictCrossings\":" << boltCapCrossings << ",\"boltHeadWheels\":" << boltHeads
        << ",\"treadDuplicateTriangles\":" << treadDuplicates << ",\"treadEdgesOverTwoFaces\":" << treadNonManifold
        << ",\"discBoundaryEdges\":" << discBoundary << ",\"caliperComponents\":" << caliperComponents << ",\"caliperBoundaryEdges\":" << caliperBoundary
        << ",\"steerClearanceM\":" << steerClearance << ",\"wellRaysBlocked\":" << blockedRays << ",\"wellRaysOpen\":" << openRays
        << ",\"spokeMirrorMatches\":" << matched << ",\"rollRadiusM\":0.0045,\"discEdgeRadiusM\":0.001,\"tireShellM\":0.0015"
        << ",\"vesselDrawCalls\":{\"note\":\"Reviewed Vessel capture. Not export batches. Frames on this host are NOT_RUN.\",\"wheelCloseUp\":{\"callsBefore\":73,\"callsAfter\":63,\"trianglesBefore\":39700,\"trianglesAfter\":57076},\"fullCarCloseUp\":{\"callsBefore\":122,\"callsAfter\":102,\"trianglesBefore\":54916,\"trianglesAfter\":86604},\"far\":{\"callsBefore\":118,\"callsAfter\":86,\"trianglesBefore\":53636,\"trianglesAfter\":62028}}"
        << ",\"linerSelfPairs\":" << linerSelf << ",\"lipSameDirection\":" << lipSame << ",\"linerSameDirection\":" << linerSame
        << ",\"lipLinerCrossings\":" << lipLinerCross << ",\"caliperSameDirection\":" << caliperSame << ",\"hubCrossings\":" << hubCross
        << ",\"supportBoundaryEdges\":" << supportBoundary << ",\"capBoundaryEdges\":" << capBoundary
        << ",\"supportCapGapM\":" << supportCapGap << ",\"capSeatGapM\":" << capSeatGap << ",\"seatHeadGapM\":" << seatHeadGap
        << ",\"capVolumeMm3\":" << capVolJson.str() << ",\"seatVolumeMm3\":" << seatVolJson.str()
        << ",\"treadSameDirectionEdges\":" << treadSameDirection << ",\"treadBoundaryEdges\":" << treadBoundaryEdges
        << ",\"capNeckEdges\":" << reportedCapNeck << ",\"supportNeckEdges\":" << reportedSupportNeck
        << ",\"capSeatContactMm2\":" << capSeatContactMm2
        << ",\"contactVersusIntersection\":\"Strict hub crossings stay 0. The cap bottom loop has 32 edges and the support neck has 15, so that joint is not one shared circle of vertices. Cap top against the seat bottoms is coplanar contact of about 222.6 mm^2 per wheel, a buried interface, not a visible intersection.\""
        << ",\"namedRays\":\"" << rayReport << "\""
        << ",\"exposedEdgeExceptions\":[{\"place\":\"brake pad face\",\"reason\":\"functional 0.3 mm running clearance against the disc, not a styled edge\"},{\"place\":\"Y branch shared seam\",\"reason\":\"the two branches of each spoke weld along this edge; it is the fork joint, not a free styled edge\"},{\"place\":\"spoke tip on the rim inner opening\",\"reason\":\"shared weld to the rim hole, not an exposed silhouette\"}]"
        << ",\"frames\":\"NOT_RUN\",\"replay\":{\"viewport\":[1280,720],\"devicePixelRatio\":1,\"fovDeg\":28"
        << ",\"views\":[\"front-right\",\"mirror-side\",\"near-ground-oblique\",\"wheel-FL\",\"wheel-FR\",\"wheel-RL\",\"wheel-RR\"]"
        << ",\"orbit\":{\"target\":\"FR\",\"stepDeg\":3,\"fromDeg\":-18,\"toDeg\":18,\"frames\":13}"
        << ",\"stimulus\":{\"steerRad\":0.25,\"spinRad\":[0,1.2]}}}";
    write(root / "wheel-round.json", out.str());
}
double coplanarOverlapArea(const RoundTri& A, const RoundTri& B) {
    if (A.degen || B.degen)
        return 0;
    Vec n = cross(A.b - A.a, A.c - A.a);
    const double area = std::sqrt(dot(n, n));
    if (area < 1e-12)
        return 0;
    n = n * (1 / area);
    if (std::abs(dot(n, B.a - A.a)) > 1e-8 || std::abs(dot(n, B.b - A.a)) > 1e-8 || std::abs(dot(n, B.c - A.a)) > 1e-8)
        return 0;
    Vec nB = cross(B.b - B.a, B.c - B.a);
    const double areaB = std::sqrt(dot(nB, nB));
    if (areaB < 1e-12 || std::abs(dot(n, nB * (1 / areaB))) < 1 - 1e-6)
        return 0;
    int axis = 0;
    if (std::abs(n.y) >= std::abs(n.x) && std::abs(n.y) >= std::abs(n.z))
        axis = 1;
    else if (std::abs(n.z) >= std::abs(n.x) && std::abs(n.z) >= std::abs(n.y))
        axis = 2;
    using P = std::pair<double, double>;
    const auto project = [&](Vec p) {
        if (axis == 0)
            return P{p.y, p.z};
        if (axis == 1)
            return P{p.x, p.z};
        return P{p.x, p.y};
    };
    const auto left = [](P p, P q, P s) { return (q.first - p.first) * (s.second - p.second) - (q.second - p.second) * (s.first - p.first); };
    const P tri[3]{project(A.a), project(A.b), project(A.c)};
    const double orient = left(tri[0], tri[1], tri[2]);
    if (std::abs(orient) < 1e-18)
        return 0;
    const double side = orient > 0 ? 1 : -1;
    std::vector<P> poly{project(B.a), project(B.b), project(B.c)};
    for (int e = 0; e < 3 && !poly.empty(); ++e) {
        const P p = tri[e], q = tri[(e + 1) % 3];
        std::vector<P> next;
        for (std::size_t i = 0; i < poly.size(); ++i) {
            const P a = poly[i], b = poly[(i + 1) % poly.size()];
            const double da = side * left(p, q, a), db = side * left(p, q, b);
            if (da >= -1e-12)
                next.push_back(a);
            if ((da > 1e-12 && db < -1e-12) || (da < -1e-12 && db > 1e-12)) {
                const double t = da / (da - db);
                next.push_back({a.first + (b.first - a.first) * t, a.second + (b.second - a.second) * t});
            }
        }
        poly.swap(next);
    }
    if (poly.size() < 3)
        return 0;
    double acc = 0;
    for (std::size_t i = 0; i < poly.size(); ++i) {
        const auto& a = poly[i];
        const auto& b = poly[(i + 1) % poly.size()];
        acc += a.first * b.second - b.first * a.second;
    }
    const double axisN = axis == 0 ? std::abs(n.x) : axis == 1 ? std::abs(n.y)
                                                               : std::abs(n.z);
    return axisN < 1e-12 ? 0 : std::abs(acc) * 0.5 / axisN;
}
int coplanarPairs(const std::vector<RoundTri>& tris, double reach) {
    int count = 0;
    for (std::size_t i = 0; i < tris.size(); ++i) {
        if (tris[i].degen)
            continue;
        const Vec ca = (tris[i].a + tris[i].b + tris[i].c) * (1. / 3.);
        for (std::size_t j = i + 1; j < tris.size(); ++j) {
            if (tris[j].degen)
                continue;
            const Vec cb = (tris[j].a + tris[j].b + tris[j].c) * (1. / 3.);
            if (dot(cb - ca, cb - ca) > reach * reach)
                continue;
            if (coplanarOverlapArea(tris[i], tris[j]) > 1e-12)
                ++count;
        }
    }
    return count;
}
int coplanarPairsBetween(const std::vector<RoundTri>& a, const std::vector<RoundTri>& b, double reach) {
    int count = 0;
    for (const auto& tri : a) {
        if (tri.degen)
            continue;
        const Vec ca = (tri.a + tri.b + tri.c) * (1. / 3.);
        for (const auto& other : b) {
            if (other.degen)
                continue;
            const Vec cb = (other.a + other.b + other.c) * (1. / 3.);
            if (dot(cb - ca, cb - ca) > reach * reach)
                continue;
            if (coplanarOverlapArea(tri, other) > 1e-12)
                ++count;
        }
    }
    return count;
}
double coplanarAreaBetween(const std::vector<RoundTri>& a, const std::vector<RoundTri>& b, double reach, int& pairs) {
    double area = 0;
    pairs = 0;
    for (const auto& tri : a) {
        if (tri.degen)
            continue;
        const Vec ca = (tri.a + tri.b + tri.c) * (1. / 3.);
        for (const auto& other : b) {
            if (other.degen)
                continue;
            const Vec cb = (other.a + other.b + other.c) * (1. / 3.);
            if (dot(cb - ca, cb - ca) > reach * reach)
                continue;
            const double overlap = coplanarOverlapArea(tri, other);
            if (overlap > 1e-12) {
                area += overlap;
                ++pairs;
            }
        }
    }
    return area;
}
int openingFolds(const std::vector<Vec>& edge, double axle) {
    int folds = 0, prev = 0;
    for (std::size_t i = 1; i < edge.size(); ++i) {
        const double a0 = std::atan2(edge[i - 1].z - .35, edge[i - 1].x - axle);
        const double a1 = std::atan2(edge[i].z - .35, edge[i].x - axle);
        double turn = a1 - a0;
        if (turn > pi)
            turn -= 2 * pi;
        if (turn < -pi)
            turn += 2 * pi;
        const int sign = turn > 1e-9 ? 1 : turn < -1e-9 ? -1
                                                        : 0;
        if (sign && prev && sign != prev)
            ++folds;
        if (sign)
            prev = sign;
    }
    return folds;
}
void auditNativeArch(const std::filesystem::path& root) {
    const auto requestFor = [](DisplaySurface surface) {
        StudioDisplayRequest request;
        request.surface = surface;
        request.object = DisplayObject::Body;
        request.mode = EngineMode::Assembled;
        request.crankRadians = 0;
        request.hoodDegrees = 0;
        request.electric = false;
        request.awd = false;
        request.neutralTrack = true;
        request.showStructure = false;
        request.effects = false;
        request.presentation = DisplayPresentation::Native;
        request.designCurve = DesignCurve::A;
        return request;
    };
    std::ostringstream out;
    out << std::setprecision(8) << "{\"frames\":\"NOT_RUN\",\"surfaces\":[";
    bool firstSurface = true;
    for (const auto surface : {DisplaySurface::ModelStudio, DisplaySurface::SculptedScene}) {
        const auto request = requestFor(surface);
        const auto packet = makeStudioDisplay(request);
        const char* name = surface == DisplaySurface::ModelStudio ? "model-studio" : "sculpted-scene";
        const auto lip = roundTriangles(packet, [](const DisplayBatch& b) { return b.materialPart.find("/arch-lip") != std::string::npos; });
        const auto liner = roundTriangles(packet, [](const DisplayBatch& b) { return b.materialPart.find("/arch-liner") != std::string::npos; });
        const auto shell = roundTriangles(packet, [](const DisplayBatch& b) { return b.component == "body-shell"; });
        require(std::count_if(lip.begin(), lip.end(), [](const RoundTri& t) { return t.degen; }) == 0, std::string(name) + " arch lip is degenerate");
        require(std::count_if(liner.begin(), liner.end(), [](const RoundTri& t) { return t.degen; }) == 0, std::string(name) + " arch liner is degenerate");
        auto cornerOf = [](Vec p) {
            std::string id;
            id += p.x >= 0 ? 'F' : 'R';
            id += p.y >= 0 ? 'L' : 'R';
            return id;
        };
        std::map<std::string, std::vector<RoundTri>> lipBy, linerBy, shellBy;
        for (const auto& tri : lip)
            lipBy[cornerOf((tri.a + tri.b + tri.c) * (1. / 3.))].push_back(tri);
        for (const auto& tri : liner)
            linerBy[cornerOf((tri.a + tri.b + tri.c) * (1. / 3.))].push_back(tri);
        for (const auto& tri : shell) {
            const Vec c = (tri.a + tri.b + tri.c) * (1. / 3.);
            if (std::abs(std::abs(c.x) - wheelX) > 0.7 || std::abs(c.y) < 0.4 || c.z < 0.15 || c.z > 1.15)
                continue;
            shellBy[cornerOf(c)].push_back(tri);
        }
        if (!firstSurface)
            out << ',';
        firstSurface = false;
        out << "{\"surface\":\"" << name << "\",\"presentation\":\"native\",\"corners\":[";
        bool firstCorner = true;
        std::map<std::string, int> pointsBy;
        for (const char* id : {"FL", "FR", "RL", "RR"}) {
            const auto& cornerLip = lipBy[id];
            const auto& cornerLiner = linerBy[id];
            const auto& cornerShell = shellBy[id];
            const double axle = id[0] == 'F' ? wheelX : -wheelX;
            const int lipSelf = strictPairs(cornerLip, 1.5);
            const int linerSelf = strictPairs(cornerLiner, 1.5);
            const int lipLiner = strictPairsBetween(cornerLip, cornerLiner, 0.8);
            const int lipCoplanar = coplanarPairs(cornerLip, 0.4);
            const int linerCoplanar = coplanarPairs(cornerLiner, 0.4);
            const int betweenCoplanar = coplanarPairsBetween(cornerLip, cornerLiner, 0.3);
            const int lipDir = sameDirectionSharedEdges(cornerLip);
            const int linerDir = sameDirectionSharedEdges(cornerLiner);
            int facing = 0;
            for (const auto& tri : cornerLip)
                facing += tri.wound ? 1 : 0;
            for (const auto& tri : cornerLiner)
                facing += tri.wound ? 1 : 0;
            const int lipOpen = boundaryEdges(cornerLip);
            const int linerOpen = boundaryEdges(cornerLiner);
            const int shellCross = strictPairsBetween(cornerLip, cornerShell, 0.5) + strictPairsBetween(cornerLiner, cornerShell, 0.5);
            const int shellCoplanar = coplanarPairsBetween(cornerLip, cornerShell, 0.25) + coplanarPairsBetween(cornerLiner, cornerShell, 0.25);
            std::map<std::pair<WeldKey, WeldKey>, int> lipEdges, shellEdges;
            const auto addEdge = [](auto& uses, Vec p, Vec q) {
                auto a = weldKey(p), b = weldKey(q);
                if (b < a)
                    std::swap(a, b);
                if (!(a == b))
                    ++uses[{a, b}];
            };
            for (const auto& tri : cornerLip) {
                addEdge(lipEdges, tri.a, tri.b);
                addEdge(lipEdges, tri.b, tri.c);
                addEdge(lipEdges, tri.c, tri.a);
            }
            for (const auto& tri : cornerShell) {
                addEdge(shellEdges, tri.a, tri.b);
                addEdge(shellEdges, tri.b, tri.c);
                addEdge(shellEdges, tri.c, tri.a);
            }
            std::map<WeldKey, std::vector<WeldKey>> joinAdj;
            int shellJoin = 0;
            for (const auto& [edge, count] : lipEdges) {
                if (!shellEdges.count(edge))
                    continue;
                ++shellJoin;
                joinAdj[edge.first].push_back(edge.second);
                joinAdj[edge.second].push_back(edge.first);
            }
            int ends = 0, branch = 0;
            WeldKey start{};
            bool haveStart = false;
            for (const auto& [vertex, next] : joinAdj) {
                if (next.size() == 1) {
                    ++ends;
                    if (!haveStart) {
                        start = vertex;
                        haveStart = true;
                    }
                } else if (next.size() != 2)
                    ++branch;
            }
            std::vector<Vec> opening;
            if (haveStart) {
                WeldKey prev = start, cur = joinAdj[start][0];
                opening.push_back({prev.x * 1e-9, prev.y * 1e-9, prev.z * 1e-9});
                std::set<std::pair<WeldKey, WeldKey>> walked;
                while (joinAdj.count(cur) && opening.size() <= joinAdj.size()) {
                    opening.push_back({cur.x * 1e-9, cur.y * 1e-9, cur.z * 1e-9});
                    const auto& next = joinAdj[cur];
                    if (next.size() < 2)
                        break;
                    const WeldKey nxt = next[0] == prev ? next[1] : next[0];
                    auto a = prev, b = cur;
                    if (b < a)
                        std::swap(a, b);
                    if (!walked.insert({a, b}).second)
                        break;
                    prev = cur;
                    cur = nxt;
                }
            }
            const int folds = openingFolds(opening, axle);
            double minZ = 8, maxGap = 0, angleMin = 8, angleMax = -8;
            for (const auto& p : opening) {
                minZ = std::min(minZ, p.z);
                const double angle = std::atan2(p.z - .35, p.x - axle);
                angleMin = std::min(angleMin, angle);
                angleMax = std::max(angleMax, angle);
            }
            for (std::size_t i = 1; i < opening.size(); ++i)
                maxGap = std::max(maxGap, distance(opening[i - 1], opening[i]));
            pointsBy[id] = static_cast<int>(opening.size());
            std::cout << "native-arch " << name << ' ' << id << " lipSelf=" << lipSelf << " linerSelf=" << linerSelf << " lipLiner=" << lipLiner
                      << " lipCoplanar=" << lipCoplanar << " linerCoplanar=" << linerCoplanar << " betweenCoplanar=" << betweenCoplanar
                      << " facing=" << facing << " lipBoundary=" << lipOpen << " linerBoundary=" << linerOpen << " points=" << opening.size()
                      << " folds=" << folds << " shellJoin=" << shellJoin << " shellCross=" << shellCross << " shellCoplanar=" << shellCoplanar << '\n';
            require(!cornerLip.empty() && !cornerLiner.empty(), std::string(name) + ' ' + id + " arch lip or liner is missing");
            require(lipSelf == 0, std::string(name) + ' ' + id + " lip self-intersects " + std::to_string(lipSelf));
            require(linerSelf == 0, std::string(name) + ' ' + id + " liner self-intersects " + std::to_string(linerSelf));
            require(lipLiner == 0, std::string(name) + ' ' + id + " lip intersects liner " + std::to_string(lipLiner));
            require(lipCoplanar == 0 && linerCoplanar == 0 && betweenCoplanar == 0, std::string(name) + ' ' + id + " arch has coplanar overlap");
            require(facing == 0 && lipDir == 0 && linerDir == 0, std::string(name) + ' ' + id + " arch facing opposes its winding");
            require(lipOpen == 0 && linerOpen == 0, std::string(name) + ' ' + id + " arch opening is not a closed solid");
            require(ends == 2 && branch == 0 && folds == 0 && opening.size() >= 8, std::string(name) + ' ' + id + " opening is not one unfolded arch");
            require(minZ > 0.40 && angleMax - angleMin > 2.5 && maxGap < 0.20, std::string(name) + ' ' + id + " steep blend was swept or the opening has a gap z=" + std::to_string(minZ) + " span=" + std::to_string(angleMax - angleMin) + " gap=" + std::to_string(maxGap));
            require(shellCross == 0, std::string(name) + ' ' + id + " arch intersects the shell " + std::to_string(shellCross));
            require(shellCoplanar == 0, std::string(name) + ' ' + id + " arch overlaps the shell in plane");
            require(shellJoin + 1 == static_cast<int>(opening.size()), std::string(name) + ' ' + id + " shell join is not the opening path");
            if (!firstCorner)
                out << ',';
            firstCorner = false;
            out << "{\"id\":\"" << id << "\",\"lipSelf\":" << lipSelf << ",\"linerSelf\":" << linerSelf << ",\"lipLiner\":" << lipLiner
                << ",\"lipCoplanar\":" << lipCoplanar << ",\"linerCoplanar\":" << linerCoplanar << ",\"lipLinerCoplanar\":" << betweenCoplanar
                << ",\"facingOpposes\":" << facing << ",\"sameDirection\":" << lipDir + linerDir << ",\"lipBoundary\":" << lipOpen
                << ",\"linerBoundary\":" << linerOpen << ",\"openingPoints\":" << opening.size() << ",\"openingFolds\":" << folds
                << ",\"shellJoinEdges\":" << shellJoin << ",\"shellCrossings\":" << shellCross << ",\"shellCoplanarPairs\":" << shellCoplanar << '}';
        }
        require(pointsBy["FL"] == pointsBy["FR"] && pointsBy["RL"] == pointsBy["RR"], std::string(name) + " left and right openings differ");
        out << "]}";
    }
    out << "]}";
    write(root / "native-arch.json", out.str());
}
void auditRearWellFloor(const std::filesystem::path& root) {
    const double xLo = cabinFloorCenter.x - cabinFloorHalf.x;
    const double xHi = cabinFloorCenter.x + cabinFloorHalf.x;
    const double zLo = cabinFloorCenter.z - cabinFloorHalf.z;
    const double zHi = cabinFloorCenter.z + cabinFloorHalf.z;
    const double wallY = cabinFloorHalf.y;
    // Inside the rear arch the inner wall still crosses the floor slab.
    const double rearArchX = -wheelX + .42;
    const auto onWall = [&](Vec p) { return std::abs(std::abs(p.y) - wallY) < 1e-5; };
    const auto inFloor = [&](Vec p) { return p.x >= xLo - 1e-6 && p.x <= xHi + 1e-6 && p.z >= zLo - 1e-6 && p.z <= zHi + 1e-6; };
    std::ostringstream out;
    out << std::setprecision(8) << std::fixed
        << "{\"frames\":\"NOT_RUN\",\"replay\":{\"viewport\":[1280,720],\"devicePixelRatio\":1,\"fovDeg\":28,\"up\":\"Z\""
        << ",\"rightRear\":{\"eye\":[-1.08,-2.94,0.54],\"target\":[-1.40,-0.86,0.40]},\"leftRear\":\"Y flipped\"}"
        << ",\"reviewedBeforeMm2\":{\"leftRear\":32770.70,\"rightRear\":32770.70},\"surfaces\":[";
    bool firstSurface = true;
    for (const auto surface : {DisplaySurface::ModelStudio, DisplaySurface::SculptedScene}) {
        StudioDisplayRequest request;
        request.surface = surface;
        request.object = DisplayObject::Body;
        request.mode = EngineMode::Assembled;
        request.crankRadians = 0;
        request.hoodDegrees = 0;
        request.electric = false;
        request.awd = false;
        request.neutralTrack = true;
        request.showStructure = false;
        request.effects = false;
        request.presentation = DisplayPresentation::Native;
        request.designCurve = DesignCurve::A;
        const auto packet = makeStudioDisplay(request);
        const char* name = surface == DisplaySurface::ModelStudio ? "model-studio" : "sculpted-scene";
        int floorBatches = 0;
        for (const auto& batch : packet) {
            if (batch.component != "interior")
                continue;
            bool slab = !batch.vertices.empty();
            for (const auto& vertex : batch.vertices)
                slab = slab && inFloor(displayPoint(batch.matrix, vertex.position));
            if (!slab)
                continue;
            ++floorBatches;
            require(batch.visible && batch.owner == "interior" && batch.canonicalPart == "interior", std::string(name) + " floor left the interior show/hide owner");
        }
        require(floorBatches == 1, std::string(name) + " cabin floor is not one interior solid");
        const auto floor = roundTriangles(packet, [&](const DisplayBatch& batch) {
            if (batch.component != "interior" || !batch.visible)
                return false;
            if (batch.vertices.empty())
                return false;
            for (const auto& vertex : batch.vertices)
                if (!inFloor(displayPoint(batch.matrix, vertex.position)))
                    return false;
            return true;
        });
        const auto shell = roundTriangles(packet, [](const DisplayBatch& batch) { return batch.component == "body-shell"; });
        std::map<std::string, std::vector<RoundTri>> wallBy;
        for (const auto& tri : shell) {
            if (tri.degen || !onWall(tri.a) || !onWall(tri.b) || !onWall(tri.c))
                continue;
            if (tri.a.y * tri.b.y <= 0)
                continue;
            const Vec c = (tri.a + tri.b + tri.c) * (1. / 3.);
            std::string id;
            id += c.x >= 0 ? 'F' : 'R';
            id += c.y >= 0 ? 'L' : 'R';
            wallBy[id].push_back(tri);
        }
        require(boundaryEdges(floor) == 0, std::string(name) + " cabin floor seam is open");
        double volume = 0;
        bool centerTop = false;
        int insetSide[2]{0, 0};
        for (const auto& tri : floor) {
            if (tri.degen)
                continue;
            volume += dot(tri.a, cross(tri.b, tri.c)) / 6.;
            const Vec c = (tri.a + tri.b + tri.c) * (1. / 3.);
            const double minY = std::min({tri.a.y, tri.b.y, tri.c.y});
            const double maxY = std::max({tri.a.y, tri.b.y, tri.c.y});
            const double minZ = std::min({tri.a.z, tri.b.z, tri.c.z});
            if (c.x < -1. && minZ > cabinFloorCenter.z && minY < 0 && maxY > 0)
                centerTop = true;
            const Vec n = cross(tri.b - tri.a, tri.c - tri.a);
            if (std::abs(n.y) < .9 * std::sqrt(dot(n, n)))
                continue;
            const double minX = std::min({tri.a.x, tri.b.x, tri.c.x});
            const double maxX = std::max({tri.a.x, tri.b.x, tri.c.x});
            if (minX > rearArchX || maxX < xLo)
                continue;
            const double plane = (std::abs(tri.a.y) + std::abs(tri.b.y) + std::abs(tri.c.y)) / 3.;
            require(plane <= wallY - .004, std::string(name) + " rear floor side is still on the wheel-well wall");
            ++insetSide[c.y >= 0 ? 0 : 1];
        }
        require(centerTop, std::string(name) + " rear cabin floor is missing");
        require(volume > 0, std::string(name) + " cabin floor is not a closed outward solid");
        require(insetSide[0] > 0 && insetSide[1] > 0, std::string(name) + " rear floor side was deleted");
        if (!firstSurface)
            out << ',';
        firstSurface = false;
        out << "{\"surface\":\"" << name << "\",\"corners\":[";
        bool firstCorner = true;
        for (const char* id : {"FL", "FR", "RL", "RR"}) {
            const bool rear = id[0] == 'R';
            const auto& wall = wallBy[id];
            int throughSlab = 0;
            if (rear)
                for (const auto& tri : wall) {
                    const double lo = std::min({tri.a.z, tri.b.z, tri.c.z});
                    const double hi = std::max({tri.a.z, tri.b.z, tri.c.z});
                    const double midX = (tri.a.x + tri.b.x + tri.c.x) / 3.;
                    if (lo < zLo && hi > zHi && midX <= rearArchX)
                        ++throughSlab;
                }
            int pairs = 0;
            const double area = coplanarAreaBetween(floor, wall, 3., pairs);
            const int crossings = strictPairsBetween(floor, wall, 3.);
            std::cout << "rear-well-floor " << name << ' ' << id << " pairs=" << pairs << " areaMm2=" << area * 1e6 << " crossings=" << crossings << " wall=" << wall.size() << '\n';
            require(!wall.empty(), std::string(name) + ' ' + id + " inner wall is missing");
            if (rear)
                require(throughSlab > 0, std::string(name) + ' ' + id + " rear inner wall no longer crosses the floor");
            if (rear)
                require(pairs == 0 && area <= 1e-12, std::string(name) + ' ' + id + " floor still overlaps the inner wall");
            else
                require(pairs == 0 && area <= 1e-12, std::string(name) + ' ' + id + " front floor overlaps the inner wall");
            require(crossings == 0, std::string(name) + ' ' + id + " floor crosses the inner wall");
            if (!firstCorner)
                out << ',';
            firstCorner = false;
            out << "{\"id\":\"" << id << "\",\"coplanarPairs\":" << pairs << ",\"coplanarMm2\":" << area * 1e6 << ",\"crossings\":" << crossings << ",\"wallTriangles\":" << wall.size() << '}';
        }
        out << "]}";
    }
    out << "]}";
    write(root / "rear-well-floor.json", out.str());
}
bool segmentHits(Vec p, Vec q, Vec a, Vec b, Vec c, double& tHit) {
    constexpr double eps = 1e-5;
    const Vec dir = q - p, e1 = b - a, e2 = c - a, pv = cross(dir, e2);
    const double det = dot(e1, pv);
    if (std::abs(det) < 1e-14)
        return false;
    const double inv = 1 / det;
    const Vec tv = p - a;
    const double u = dot(tv, pv) * inv;
    if (u <= eps || u >= 1 - eps)
        return false;
    const Vec qv = cross(tv, e1);
    const double v = dot(dir, qv) * inv;
    if (v <= eps || u + v >= 1 - eps)
        return false;
    tHit = dot(e2, qv) * inv;
    return tHit > eps && tHit < 1 - eps;
}
void auditStandaloneMirrorTrim(DesignCurve curve) {
    StudioDisplayRequest request;
    request.surface = DisplaySurface::ModelStudio;
    request.presentation = DisplayPresentation::Design;
    request.designCurve = curve;
    request.crankRadians = 0;
    request.effects = false;
    const auto trim = makeStudioDisplayComponent(DisplayComponent::Trim, request);
    const auto assembled = makeStudioDisplay(request);
    validateStudioDisplay(trim);
    for (const std::string_view part : {"/mirror-shell", "/mirror-lens", "/mirror-stalk", "/mirror-split", "/mirror-cavity"}) {
        const auto mirrorBatches = [&](const DisplayPacket& packet) {
            std::vector<const DisplayBatch*> out;
            for (const auto& batch : packet)
                if (batch.component == "trim" && batch.materialPart.ends_with(part))
                    out.push_back(&batch);
            return out;
        };
        const auto standalone = mirrorBatches(trim), whole = mirrorBatches(assembled);
        const std::string label = "standalone trim " + std::string(part);
        require(!standalone.empty() && standalone.size() == whole.size(), label + " batch count differs from the body");
        bool left = false, right = false;
        std::size_t vertices = 0;
        for (std::size_t j = 0; j < standalone.size(); ++j) {
            const auto& a = *standalone[j];
            const auto& b = *whole[j];
            require(a.materialPart == b.materialPart && a.canonicalPart == b.canonicalPart && a.owner == b.owner && a.instance == b.instance &&
                        a.assemblyRole == b.assemblyRole && a.visible == b.visible,
                    label + " identity differs from the body");
            require(a.primitive == b.primitive && a.vertices.size() == b.vertices.size() && studioDisplayIndices(a) == studioDisplayIndices(b),
                    label + " topology differs from the body");
            const bool leftBatch = displayPoint(a.matrix, a.vertices.front().position).y > 0;
            for (std::size_t i = 0; i < a.vertices.size(); ++i) {
                const Vec p = displayPoint(a.matrix, a.vertices[i].position);
                const Vec q = displayPoint(b.matrix, b.vertices[i].position);
                const Vec na = inverseTransposeNormal(a.matrix, a.vertices[i].normal);
                const Vec nb = inverseTransposeNormal(b.matrix, b.vertices[i].normal);
                require(distance(p, q) < 1e-10 && distance(na, nb) < 1e-10, label + " world geometry differs from the body");
                require(leftBatch ? p.y > 0 : p.y < 0, label + " batch crosses the body centerline");
            }
            left |= leftBatch;
            right |= !leftBatch;
            vertices += a.vertices.size();
        }
        require(left && right, label + " is missing a side");
        std::cout << label << " curve=" << (request.designCurve == DesignCurve::A ? 'A' : 'B') << " batches=" << standalone.size()
                  << " vertices=" << vertices << " left=1 right=1\n";
    }
}

void auditWindowCloseout(const std::filesystem::path& root, const DisplayPacket& packet, const StudioDisplayRequest& request) {
    const auto glass = roundTriangles(packet, [](const DisplayBatch& b) { return b.component == "glass"; });
    const auto shell = roundTriangles(packet, [](const DisplayBatch& b) { return b.component == "body-shell"; });
    const auto seal = roundTriangles(packet, [&](const DisplayBatch& b) { return b.materialPart.find("/glass-seal") != std::string::npos; });
    const auto frit = roundTriangles(packet, [&](const DisplayBatch& b) { return b.materialPart.find("/glass-frit") != std::string::npos; });
    const auto pillar = roundTriangles(packet, [&](const DisplayBatch& b) { return b.materialPart.find("/pillar") != std::string::npos; });
    const auto gap = roundTriangles(packet, [&](const DisplayBatch& b) { return b.materialPart.find("/panel-gap") != std::string::npos; });
    const auto handle = roundTriangles(packet, [&](const DisplayBatch& b) { return b.materialPart.find("/door-handle") != std::string::npos; });
    const auto mirrorShell = roundTriangles(packet, [&](const DisplayBatch& b) { return b.materialPart.find("/mirror-shell") != std::string::npos; });
    const auto mirrorLens = roundTriangles(packet, [&](const DisplayBatch& b) { return b.materialPart.find("/mirror-lens") != std::string::npos; });
    const auto mirrorStalk = roundTriangles(packet, [&](const DisplayBatch& b) { return b.materialPart.find("/mirror-stalk") != std::string::npos; });
    const auto blockers = roundTriangles(packet, [](const DisplayBatch& b) {
        if (b.component == "glass")
            return false;
        if (b.materialPart.find("/mirror-lens") != std::string::npos)
            return false;
        return b.component == "trim" || b.component == "body-shell" || b.component == "hood" || b.component == "interior" || b.component == "wheel";
    });
    auto countPart = [&](const char* name) {
        int n = 0;
        for (const auto& batch : packet)
            if (batch.materialPart.find(name) != std::string::npos)
                ++n;
        return n;
    };
    const auto probe = [&](double x, double t, const char* name, std::ostream& out, bool& first) {
        const Vec surface = designTop(DesignCurve::A, x, t);
        const Vec n = designTopNormalAt(x, t);
        const Vec expected = surface - n * .007;
        double best = 1e9;
        Vec at{};
        for (const auto& tri : glass) {
            if (tri.degen)
                continue;
            for (Vec p : {tri.a, tri.b, tri.c}) {
                const double d = distance(p, expected);
                if (d < best) {
                    best = d;
                    at = p;
                }
            }
        }
        double alongBest = 0, nearSurface = 1e9;
        Vec insetAt{};
        for (const auto& tri : glass) {
            if (tri.degen)
                continue;
            for (Vec p : {tri.a, tri.b, tri.c}) {
                const double d = distance(p, surface);
                if (d < nearSurface) {
                    nearSurface = d;
                    alongBest = dot(surface - p, n);
                    insetAt = p;
                }
            }
        }
        if (!first)
            out << ',';
        first = false;
        out << "{\"name\":\"" << name << "\",\"x\":" << x << ",\"t\":" << t << ",\"nearestToInsetM\":" << best << ",\"nearestToSurfaceM\":" << nearSurface << ",\"alongNormalM\":" << alongBest << ",\"surface\":[" << surface.x << ',' << surface.y << ',' << surface.z << "],\"glass\":[" << insetAt.x << ',' << insetAt.y << ',' << insetAt.z << "]}";
        std::cout << "probe " << name << " near=" << nearSurface << " along=" << alongBest << '\n';
        require(nearSurface < .18, std::string(name) + " glass is missing");
        require(alongBest > .004 && alongBest < .013, std::string(name) + " is not inset along the local normal");
    };
    int glassTriangles = 0;
    for (const auto& tri : glass)
        if (!tri.degen)
            ++glassTriangles;
    const int sealSelf = strictPairs(seal, .2), fritSelf = strictPairs(frit, .2), pillarSelf = strictPairs(pillar, .2), gapSelf = strictPairs(gap, .15);
    const int mirrorSelf = strictPairs(mirrorShell, .25);
    const int sealCoplanar = coplanarPairs(seal, .2), fritCoplanar = coplanarPairs(frit, .2), pillarCoplanar = coplanarPairs(pillar, .2), gapCoplanar = coplanarPairs(gap, .15);
    const int fritGlassCoplanar = coplanarPairsBetween(frit, glass, .05);
    const int sealShell = strictPairsBetween(seal, shell, .08);
    const int fritShell = strictPairsBetween(frit, shell, .08);
    const int pillarShell = strictPairsBetween(pillar, shell, .08);
    const int gapShell = strictPairsBetween(gap, shell, .08);
    const int glassShell = strictPairsBetween(glass, shell, .08);
    const int mirrorBody = strictPairsBetween(mirrorShell, shell, .2);
    const int stalkBody = strictPairsBetween(mirrorStalk, shell, .08);
    const int stalkMirror = strictPairsBetween(mirrorStalk, mirrorShell, .12);
    const Vec eye{0, .38, 1.16};
    struct LensSample {
        Vec point, normal, center;
        double ySpan = 0;
        int unobstructed = 0, samples = 0, rimClear = 0, rimSamples = 0;
        std::map<std::string, int> blocked;
        std::string example;
    };
    auto auditLens = [&](double sign) {
        std::vector<RoundTri> lens;
        for (const auto& tri : mirrorLens) {
            if (tri.degen)
                continue;
            const Vec c = (tri.a + tri.b + tri.c) * (1. / 3.);
            if (c.y * sign > .2)
                lens.push_back(tri);
        }
        LensSample out;
        out.samples = 256;
        double area = 0;
        for (const auto& tri : lens)
            area += std::sqrt(dot(cross(tri.b - tri.a, tri.c - tri.a), cross(tri.b - tri.a, tri.c - tri.a))) * .5;
        require(area > 1e-5, sign > 0 ? "left mirror glass is missing" : "right mirror glass is missing");
        Vec acc{}, nacc{}, lo{8, 8, 8}, hi{-8, -8, -8};
        std::vector<Vec> points;
        points.reserve(256);
        double walked = 0;
        for (const auto& tri : lens) {
            const double triArea = std::sqrt(dot(cross(tri.b - tri.a, tri.c - tri.a), cross(tri.b - tri.a, tri.c - tri.a))) * .5;
            const int quota = std::max(1, static_cast<int>(std::lround(256.0 * triArea / area)));
            for (int s = 0; s < quota && static_cast<int>(points.size()) < 256; ++s) {
                const double r1 = (s + .5) / quota, r2 = std::fmod(s * .61803398875 + walked, 1.);
                const double su = std::sqrt(r1);
                points.push_back(tri.a * (1 - su) + tri.b * (su * (1 - r2)) + tri.c * (su * r2));
                const Vec gn = unit(cross(tri.b - tri.a, tri.c - tri.a));
                nacc = nacc + gn;
            }
            walked += .37;
            for (Vec p : {tri.a, tri.b, tri.c}) {
                acc = acc + p;
                lo.x = std::min(lo.x, p.x);
                lo.y = std::min(lo.y, p.y);
                lo.z = std::min(lo.z, p.z);
                hi.x = std::max(hi.x, p.x);
                hi.y = std::max(hi.y, p.y);
                hi.z = std::max(hi.z, p.z);
            }
        }
        while (static_cast<int>(points.size()) < 256 && !lens.empty())
            points.push_back(lens.front().a);
        out.samples = static_cast<int>(points.size());
        int used = 0;
        for (const auto& tri : lens)
            for (Vec p : {tri.a, tri.b, tri.c})
                ++used;
        out.center = acc * (1. / std::max(1, used));
        out.normal = unit(nacc);
        out.ySpan = hi.y - lo.y;
        for (const auto& point : points) {
            double nearest = 2;
            std::string part;
            for (const auto& tri : blockers) {
                if (tri.degen)
                    continue;
                double t = 0;
                if (!segmentHits(eye, point, tri.a, tri.b, tri.c, t) || t >= nearest)
                    continue;
                nearest = t;
                part = tri.part.empty() ? tri.component : tri.part;
            }
            if (part.empty())
                ++out.unobstructed;
            else if (out.blocked[part]++ < 1 && out.example.empty()) {
                const Vec hit = eye + (point - eye) * nearest;
                std::ostringstream line;
                line << std::setprecision(6) << part << " t=" << nearest << " hit=[" << hit.x << ',' << hit.y << ',' << hit.z << "] target=[" << point.x << ',' << point.y << ',' << point.z << ']';
                out.example = line.str();
            }
        }
        // Probe every welded boundary edge slightly inside its lens triangle.
        // Boundary coverage is independent of the face order and the 256-ray audit.
        std::map<std::pair<WeldKey, WeldKey>, std::pair<int, Vec>> edges;
        for (const auto& tri : lens) {
            const Vec points[]{tri.a, tri.b, tri.c};
            for (int i = 0; i < 3; ++i) {
                const Vec a = points[i], b = points[(i + 1) % 3];
                auto& [uses, target] = edges[std::minmax(weldKey(a), weldKey(b))];
                ++uses;
                target = (a + b) * .485 + points[(i + 2) % 3] * .03;
            }
        }
        for (const auto& [key, use] : edges) {
            const auto& [uses, target] = use;
            require(uses <= 2, "mirror lens rim has a non-manifold edge");
            if (uses != 1)
                continue;
            ++out.rimSamples;
            const bool occluded = std::any_of(blockers.begin(), blockers.end(), [&](const RoundTri& tri) {
                double hit = 0;
                return !tri.degen && segmentHits(eye, target, tri.a, tri.b, tri.c, hit);
            });
            out.rimClear += !occluded;
        }
        return out;
    };
    const auto left = auditLens(1), right = auditLens(-1);
    bool sill = false, archEnd = false;
    for (const auto& tri : gap) {
        for (Vec p : {tri.a, tri.b, tri.c}) {
            if (p.z < .36 && std::abs(p.x) < 1.2)
                sill = true;
            const double d = p.x + wheelX;
            if (p.x < -.9 && std::abs(d) < .45 && p.z < .85)
                archEnd = true;
        }
    }
    double handleGap = 1e9;
    const Vec handleTarget = designSide(DesignCurve::A, .42, .42, 1);
    for (const auto& tri : handle)
        for (Vec p : {tri.a, tri.b, tri.c})
            handleGap = std::min(handleGap, distance(p, handleTarget));
    double footGap = 1e9;
    const Vec footTarget = designSide(DesignCurve::A, .40, .93, 1);
    for (const auto& tri : mirrorStalk)
        for (Vec p : {tri.a, tri.b, tri.c})
            if (p.y > 0)
                footGap = std::min(footGap, distance(p, footTarget));
    double mirrorRootRingToSkinM = 0;
    {
        const auto closestShell = [&](Vec p) {
            double best = 1e300;
            Vec hit = p;
            for (const auto& tri : shell) {
                if (tri.degen)
                    continue;
                const Vec ab = tri.b - tri.a, ac = tri.c - tri.a, ap = p - tri.a;
                const double d00 = dot(ab, ab), d01 = dot(ab, ac), d11 = dot(ac, ac), d20 = dot(ap, ab), d21 = dot(ap, ac);
                const double denom = d00 * d11 - d01 * d01;
                Vec q = tri.a;
                if (std::abs(denom) >= 1e-18) {
                    double v = (d11 * d20 - d01 * d21) / denom;
                    double w = (d00 * d21 - d01 * d20) / denom;
                    double u = 1. - v - w;
                    if (u >= 0 && v >= 0 && w >= 0)
                        q = tri.a * u + tri.b * v + tri.c * w;
                    else {
                        const auto onEdge = [&](Vec e0, Vec e1) {
                            const Vec edge = e1 - e0;
                            const double len = dot(edge, edge);
                            const double t = len < 1e-18 ? 0. : std::clamp(dot(p - e0, edge) / len, 0., 1.);
                            return e0 + edge * t;
                        };
                        const Vec q0 = onEdge(tri.a, tri.b), q1 = onEdge(tri.b, tri.c), q2 = onEdge(tri.c, tri.a);
                        q = q0;
                        if (distance(q1, p) < distance(q, p))
                            q = q1;
                        if (distance(q2, p) < distance(q, p))
                            q = q2;
                    }
                }
                const double d = distance(p, q);
                if (d < best) {
                    best = d;
                    hit = q;
                }
            }
            return best;
        };
        for (double sign : {1., -1.}) {
            std::vector<Vec> pts;
            for (const auto& tri : mirrorStalk)
                for (Vec p : {tri.a, tri.b, tri.c}) {
                    if (p.y * sign <= 0)
                        continue;
                    bool seen = false;
                    for (Vec q : pts)
                        if (distance(p, q) < 1e-7)
                            seen = true;
                    if (!seen)
                        pts.push_back(p);
                }
            std::vector<std::pair<double, Vec>> ranked;
            for (Vec p : pts)
                ranked.push_back({closestShell(p), p});
            std::sort(ranked.begin(), ranked.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
            require(ranked.size() >= 16, "mirror stalk root ring is missing");
            std::vector<Vec> ring;
            for (int i = 0; i < 16; ++i)
                ring.push_back(ranked[i].second);
            Vec c{};
            for (Vec p : ring)
                c = c + p;
            c = c * (1. / 16.);
            std::sort(ring.begin(), ring.end(), [&](Vec a, Vec b) { return std::atan2(a.z - c.z, a.x - c.x) < std::atan2(b.z - c.z, b.x - c.x); });
            double sideGap = 0;
            for (int i = 0; i < 16; ++i) {
                const Vec a = ring[i], b = ring[(i + 1) % 16];
                for (int s = 0; s <= 16; ++s) {
                    const double t = s / 16.;
                    sideGap = std::max(sideGap, closestShell(a * (1. - t) + b * t));
                }
            }
            mirrorRootRingToSkinM = std::max(mirrorRootRingToSkinM, sideGap);
            std::cout << "mirror-root-ring y=" << sign << " gapMm=" << sideGap * 1000. << " footToDesignCenterM=" << footGap << '\n';
        }
    }
    const int sealPieces = meshComponents(seal), fritPieces = meshComponents(frit), pillarPieces = meshComponents(pillar);
    const int sealGlass = strictPairsBetween(seal, glass, .08);
    const int fritGlass = strictPairsBetween(frit, glass, .08);
    const int sealFrit = strictPairsBetween(seal, frit, .08);
    reportCrossings("seal-self", seal, seal, true);
    reportCrossings("frit-self", frit, frit, true);
    reportCrossings("pillar-self", pillar, pillar, true);
    reportCrossings("seal-glass", seal, glass, false);
    reportCrossings("frit-glass", frit, glass, false);
    reportCrossings("seal-frit", seal, frit, false);
    reportCrossings("seal-shell", seal, shell, false);
    reportCrossings("handle-shell", handle, shell, false);
    int handleShell = 0, handlePads = 0, handleRimPoints = 0;
    double handleEdgeLo = 1e9, handleEdgeHi = -1e9, handleChamfer = 1e9, handleEndChamfer = 1e9;
    double handleUprightGap = 0, frontUprightGap = 0;
    {
        struct Pad {
            double sign = 0, x = 0;
            std::vector<RoundTri> tris;
        };
        std::vector<Pad> pads;
        for (const auto& tri : handle) {
            if (tri.degen)
                continue;
            const Vec c = (tri.a + tri.b + tri.c) * (1. / 3.);
            Pad* found = nullptr;
            for (auto& pad : pads)
                if (pad.sign == (c.y >= 0 ? 1. : -1.) && std::abs(pad.x - (c.x > 0 ? .42 : -.62)) < .12)
                    found = &pad;
            if (!found) {
                pads.push_back({c.y >= 0 ? 1. : -1., c.x > 0 ? .42 : -.62, {}});
                found = &pads.back();
            }
            found->tris.push_back(tri);
        }
        const auto closest = [&](Vec p, Vec& nOut) {
            double best = 1e300;
            Vec hit = p;
            nOut = {0, p.y >= 0 ? 1. : -1., 0};
            for (const auto& tri : shell) {
                if (tri.degen)
                    continue;
                const Vec ab = tri.b - tri.a, ac = tri.c - tri.a, ap = p - tri.a;
                const double d00 = dot(ab, ab), d01 = dot(ab, ac), d11 = dot(ac, ac), d20 = dot(ap, ab), d21 = dot(ap, ac);
                const double denom = d00 * d11 - d01 * d01;
                Vec q = tri.a;
                if (std::abs(denom) >= 1e-18) {
                    double v = (d11 * d20 - d01 * d21) / denom;
                    double w = (d00 * d21 - d01 * d20) / denom;
                    double u = 1. - v - w;
                    if (u >= 0 && v >= 0 && w >= 0)
                        q = tri.a * u + tri.b * v + tri.c * w;
                    else {
                        const auto onEdge = [&](Vec e0, Vec e1) {
                            const Vec edge = e1 - e0;
                            const double len = dot(edge, edge);
                            const double t = len < 1e-18 ? 0. : std::clamp(dot(p - e0, edge) / len, 0., 1.);
                            return e0 + edge * t;
                        };
                        const Vec q0 = onEdge(tri.a, tri.b), q1 = onEdge(tri.b, tri.c), q2 = onEdge(tri.c, tri.a);
                        q = q0;
                        if (dot(q1 - p, q1 - p) < dot(q - p, q - p))
                            q = q1;
                        if (dot(q2 - p, q2 - p) < dot(q - p, q - p))
                            q = q2;
                    }
                }
                const double d = dot(q - p, q - p);
                if (d < best) {
                    best = d;
                    hit = q;
                    nOut = unit(cross(tri.b - tri.a, tri.c - tri.a));
                    if (nOut.y * (p.y >= 0 ? 1. : -1.) < 0)
                        nOut = nOut * -1;
                }
            }
            return hit;
        };
        handlePads = static_cast<int>(pads.size());
        const auto batchTris = [&](const DisplayBatch& batch) {
            std::vector<RoundTri> out;
            if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
                return out;
            const auto ids = studioDisplayIndices(batch);
            for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                RoundTri tri;
                tri.a = displayPoint(batch.matrix, batch.vertices[ids[i]].position);
                tri.b = displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position);
                tri.c = displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position);
                out.push_back(tri);
            }
            return out;
        };
        const auto closestOnTris = [&](Vec p, const std::vector<RoundTri>& tris) {
            double best = 1e300;
            for (const auto& tri : tris) {
                if (tri.degen)
                    continue;
                const Vec ab = tri.b - tri.a, ac = tri.c - tri.a, ap = p - tri.a;
                const double d00 = dot(ab, ab), d01 = dot(ab, ac), d11 = dot(ac, ac), d20 = dot(ap, ab), d21 = dot(ap, ac);
                const double denom = d00 * d11 - d01 * d01;
                Vec q = tri.a;
                if (std::abs(denom) >= 1e-18) {
                    double v = (d11 * d20 - d01 * d21) / denom;
                    double w = (d00 * d21 - d01 * d20) / denom;
                    double u = 1. - v - w;
                    if (u >= 0 && v >= 0 && w >= 0)
                        q = tri.a * u + tri.b * v + tri.c * w;
                    else {
                        const auto onEdge = [&](Vec e0, Vec e1) {
                            const Vec edge = e1 - e0;
                            const double len = dot(edge, edge);
                            const double t = len < 1e-18 ? 0. : std::clamp(dot(p - e0, edge) / len, 0., 1.);
                            return e0 + edge * t;
                        };
                        const Vec q0 = onEdge(tri.a, tri.b), q1 = onEdge(tri.b, tri.c), q2 = onEdge(tri.c, tri.a);
                        q = q0;
                        if (dot(q1 - p, q1 - p) < dot(q - p, q - p))
                            q = q1;
                        if (dot(q2 - p, q2 - p) < dot(q - p, q - p))
                            q = q2;
                    }
                }
                best = std::min(best, distance(p, q));
            }
            return best;
        };
        struct HandleAsm {
            double sign = 0, x = 0;
            std::vector<RoundTri> pad, upright, bar;
        };
        std::vector<HandleAsm> assemblies;
        const auto assemblyFor = [&](Vec c) -> HandleAsm& {
            for (auto& item : assemblies)
                if (item.sign == (c.y >= 0 ? 1. : -1.) && std::abs(item.x - (c.x > 0 ? .42 : -.62)) < .12)
                    return item;
            assemblies.push_back({c.y >= 0 ? 1. : -1., c.x > 0 ? .42 : -.62, {}, {}, {}});
            return assemblies.back();
        };
        for (const auto& batch : packet) {
            if (batch.materialPart.find("/door-handle") == std::string::npos)
                continue;
            const auto tris = batchTris(batch);
            if (tris.empty())
                continue;
            Vec c{};
            int n = 0;
            for (const auto& tri : tris) {
                c = c + (tri.a + tri.b + tri.c) * (1. / 3.);
                ++n;
            }
            c = c * (1. / std::max(1, n));
            auto& item = assemblyFor(c);
            const bool graphite = batch.style.rgba.r < .1f && batch.style.rgba.g < .1f && batch.style.rgba.b < .12f;
            if (batch.primitive == DisplayPrimitive::Triangles)
                item.pad.insert(item.pad.end(), tris.begin(), tris.end());
            else if (graphite)
                item.upright.insert(item.upright.end(), tris.begin(), tris.end());
            else
                item.bar.insert(item.bar.end(), tris.begin(), tris.end());
        }
        require(static_cast<int>(assemblies.size()) == 4, "handle assemblies are missing");
        for (const auto& pad : pads) {
            const int crossN = strictPairsBetween(pad.tris, shell, .08);
            handleShell += crossN;
            HandleAsm* item = nullptr;
            for (auto& candidate : assemblies)
                if (candidate.sign == pad.sign && candidate.x == pad.x)
                    item = &candidate;
            require(item && item->pad.size() >= 8, "handle pad mesh is missing");
            std::vector<RoundTri> bottom;
            std::vector<Vec> lip, top;
            std::vector<Vec> padPts;
            for (const auto& tri : item->pad) {
                bool seat = true;
                for (Vec p : {tri.a, tri.b, tri.c}) {
                    Vec nrm{};
                    const Vec hit = closest(p, nrm);
                    const double along = dot(p - hit, nrm);
                    if (!(std::abs(along) < .00035 && distance(p, hit) < .0008))
                        seat = false;
                    bool seen = false;
                    for (Vec q : padPts)
                        if (distance(p, q) < 1e-7)
                            seen = true;
                    if (!seen)
                        padPts.push_back(p);
                }
                if (seat)
                    bottom.push_back(tri);
            }
            for (Vec p : padPts) {
                Vec nrm{};
                const Vec hit = closest(p, nrm);
                const double along = dot(p - hit, nrm);
                if (along > .0013 && along < .0019)
                    lip.push_back(p);
                else if (along > .0019 && along < .0026)
                    top.push_back(p);
            }
            std::map<std::pair<WeldKey, WeldKey>, int> edgeCount;
            std::map<WeldKey, Vec> keyPoint;
            for (const auto& tri : bottom) {
                const Vec verts[3]{tri.a, tri.b, tri.c};
                for (int e = 0; e < 3; ++e) {
                    WeldKey a = weldKey(verts[e]), b = weldKey(verts[(e + 1) % 3]);
                    keyPoint[a] = verts[e];
                    keyPoint[b] = verts[(e + 1) % 3];
                    if (b < a)
                        std::swap(a, b);
                    edgeCount[{a, b}] += 1;
                }
            }
            std::map<WeldKey, std::vector<WeldKey>> adj;
            int boundary = 0;
            for (const auto& itemEdge : edgeCount) {
                if (itemEdge.second != 1)
                    continue;
                ++boundary;
                adj[itemEdge.first.first].push_back(itemEdge.first.second);
                adj[itemEdge.first.second].push_back(itemEdge.first.first);
            }
            require(boundary == 64 && !adj.empty(), "handle pad outer rim is not the 64-point bottom boundary");
            std::vector<Vec> rim;
            const WeldKey start = adj.begin()->first;
            WeldKey prev{}, cur = start;
            bool havePrev = false;
            for (int guard = 0; guard < 80; ++guard) {
                rim.push_back(keyPoint[cur]);
                const auto& nbrs = adj[cur];
                require(nbrs.size() == 2, "handle pad rim is not a single loop");
                const WeldKey next = (!havePrev || !(nbrs[0] == prev)) ? nbrs[0] : nbrs[1];
                if (next == start)
                    break;
                prev = cur;
                havePrev = true;
                cur = next;
            }
            require(static_cast<int>(rim.size()) == 64, "handle pad outer rim is not ordered");
            handleRimPoints = static_cast<int>(rim.size());
            std::vector<std::pair<double, int>> turns;
            for (int i = 0; i < 64; ++i) {
                const Vec v1 = unit(rim[i] - rim[(i + 63) % 64]);
                const Vec v2 = unit(rim[(i + 1) % 64] - rim[i]);
                turns.push_back({dot(v1, v2), i});
            }
            std::sort(turns.begin(), turns.end());
            int corner[4]{turns[0].second, turns[1].second, turns[2].second, turns[3].second};
            std::sort(corner, corner + 4);
            std::cout << "handle-pad y=" << pad.sign << " x=" << pad.x << " tris=" << pad.tris.size() << " shellCross=" << crossN
                      << " padTris=" << item->pad.size() << " bottom=" << bottom.size() << " rim=" << rim.size()
                      << " lip=" << lip.size() << " top=" << top.size() << '\n';
            require(lip.size() >= 8 && top.size() >= 8, "handle pad is not seated on the shell triangles");
            double lo = 1e9, hi = -1e9;
            for (int e = 0; e < 4; ++e) {
                const int begin = corner[e], end = e == 3 ? corner[0] + 64 : corner[e + 1];
                std::vector<Vec> side;
                for (int i = begin; i <= end; ++i)
                    side.push_back(rim[i % 64]);
                require(side.size() >= 2, "handle pad edge is missing");
                for (int s = 0; s < 33; ++s) {
                    const double t = s / 32. * (side.size() - 1);
                    const int i0 = std::min(static_cast<int>(side.size()) - 2, static_cast<int>(t));
                    const double u = t - i0;
                    const Vec p = side[i0] * (1. - u) + side[i0 + 1] * u;
                    Vec nrm{};
                    const Vec hit = closest(p, nrm);
                    const double signedMm = dot(p - hit, nrm) * 1000.;
                    lo = std::min(lo, signedMm);
                    hi = std::max(hi, signedMm);
                }
            }
            handleEdgeLo = std::min(handleEdgeLo, lo);
            handleEdgeHi = std::max(handleEdgeHi, hi);
            std::cout << "handle-edge y=" << pad.sign << " x=" << pad.x << " rim=64 signedMm=[" << lo << ',' << hi << "]\n";
            double chamfer = 1e9;
            for (Vec t : top) {
                double best = 1e9;
                for (Vec l : lip)
                    best = std::min(best, distance(t, l));
                chamfer = std::min(chamfer, best);
            }
            handleChamfer = std::min(handleChamfer, chamfer);
            std::cout << "handle-chamfer y=" << pad.sign << " x=" << pad.x << " m=" << chamfer << '\n';
            std::vector<std::vector<RoundTri>> posts(2);
            for (const auto& tri : item->upright) {
                const Vec c = (tri.a + tri.b + tri.c) * (1. / 3.);
                posts[c.x < pad.x ? 0 : 1].push_back(tri);
            }
            require(!posts[0].empty() && !posts[1].empty(), "handle upright is missing");
            for (int ui = 0; ui < 2; ++ui) {
                double gap = 1e9;
                for (const auto& tri : posts[ui])
                    for (Vec p : {tri.a, tri.b, tri.c})
                        gap = std::min(gap, closestOnTris(p, item->pad));
                handleUprightGap = std::max(handleUprightGap, gap);
                if (pad.x > 0)
                    frontUprightGap = std::max(frontUprightGap, gap);
                std::cout << "handle-upright y=" << pad.sign << " x=" << pad.x << " i=" << ui << " gapMm=" << gap * 1000. << '\n';
                require(gap < 1e-7, "handle upright does not touch its pad");
            }
            require(!item->bar.empty(), "handle grip is missing");
            {
                std::map<std::pair<WeldKey, WeldKey>, std::pair<int, int>> edges;
                int reversedFaces = 0, faces = 0;
                double minDot = 1;
                for (const auto& batch : packet) {
                    if (batch.materialPart.find("/door-handle") == std::string::npos)
                        continue;
                    if (batch.primitive == DisplayPrimitive::Triangles || batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
                        continue;
                    const bool graphite = batch.style.rgba.r < .1f && batch.style.rgba.g < .1f && batch.style.rgba.b < .12f;
                    if (graphite)
                        continue;
                    const auto ids = studioDisplayIndices(batch);
                    if (ids.size() < 3)
                        continue;
                    Vec c{};
                    int n = 0;
                    for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                        c = c + (displayPoint(batch.matrix, batch.vertices[ids[i]].position) + displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position) + displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position)) * (1. / 3.);
                        ++n;
                    }
                    c = c * (1. / std::max(1, n));
                    if ((c.y >= 0 ? 1. : -1.) != pad.sign || std::abs((c.x > 0 ? .42 : -.62) - pad.x) >= .12)
                        continue;
                    for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                        const auto& va = batch.vertices[ids[i]];
                        const auto& vb = batch.vertices[ids[i + 1]];
                        const auto& vc = batch.vertices[ids[i + 2]];
                        const Vec a = displayPoint(batch.matrix, va.position), b = displayPoint(batch.matrix, vb.position), d = displayPoint(batch.matrix, vc.position);
                        const Vec face = cross(b - a, d - a);
                        require(dot(face, face) >= 1e-18, "handle grip triangle is degenerate");
                        const Vec na = inverseTransposeNormal(batch.matrix, va.normal);
                        const Vec nb = inverseTransposeNormal(batch.matrix, vb.normal);
                        const Vec nc = inverseTransposeNormal(batch.matrix, vc.normal);
                        const double agreement = dot(unit(face), unit(na + nb + nc));
                        minDot = std::min(minDot, agreement);
                        if (agreement < -1e-8)
                            ++reversedFaces;
                        ++faces;
                        const Vec p[3]{a, b, d};
                        for (int e = 0; e < 3; ++e) {
                            auto ka = weldKey(p[e]), kb = weldKey(p[(e + 1) % 3]);
                            const int sign = ka < kb ? 1 : -1;
                            if (kb < ka)
                                std::swap(ka, kb);
                            if (ka == kb)
                                continue;
                            auto& count = edges[{ka, kb}];
                            ++count.first;
                            count.second += sign;
                        }
                    }
                }
                int open = 0, sameDir = 0;
                for (const auto& [edge, count] : edges) {
                    if (count.first != 2)
                        ++open;
                    if (count.second != 0)
                        ++sameDir;
                }
                std::cout << "handle-grip-winding y=" << pad.sign << " x=" << pad.x << " faces=" << faces << " reversed=" << reversedFaces
                          << " open=" << open << " sameDir=" << sameDir << " minDot=" << minDot << '\n';
                require(faces >= 16, "handle grip mesh is missing");
                require(open == 0 && sameDir == 0, "handle grip is not a closed oriented solid");
                require(reversedFaces == 0, "handle grip triangle faces its normals");
            }
            const auto uniquePts = [&](const std::vector<RoundTri>& tris) {
                std::vector<Vec> pts;
                for (const auto& tri : tris)
                    for (Vec p : {tri.a, tri.b, tri.c}) {
                        bool seen = false;
                        for (Vec q : pts)
                            if (distance(p, q) < 1e-7)
                                seen = true;
                        if (!seen)
                            pts.push_back(p);
                    }
                return pts;
            };
            const auto principalAxis = [&](const std::vector<Vec>& pts, Vec seed) {
                Vec mean{};
                for (Vec p : pts)
                    mean = mean + p;
                mean = mean * (1. / std::max<std::size_t>(1, pts.size()));
                Vec axis = unit(seed);
                if (dot(axis, axis) < 1e-18)
                    axis = {1, 0, 0};
                for (int k = 0; k < 16; ++k) {
                    Vec next{};
                    for (Vec p : pts) {
                        const Vec d = p - mean;
                        next = next + d * dot(d, axis);
                    }
                    if (dot(next, next) < 1e-18)
                        break;
                    axis = unit(next);
                }
                return std::pair<Vec, Vec>{mean, axis};
            };
            const auto endChamfer = [&](const std::vector<Vec>& pts, Vec mean, Vec axis, bool bothEnds) {
                double lo = 1e9, hi = -1e9, wallR = 0;
                for (Vec p : pts) {
                    const double t = dot(p - mean, axis);
                    lo = std::min(lo, t);
                    hi = std::max(hi, t);
                    const Vec radial = (p - mean) - axis * t;
                    wallR = std::max(wallR, std::sqrt(dot(radial, radial)));
                }
                double chamfer = 1e9;
                const int ends = bothEnds ? 2 : 1;
                for (int e = 0; e < ends; ++e) {
                    const bool hiEnd = !bothEnds || e;
                    const double endT = hiEnd ? hi : lo;
                    double capR = 0, wallEnd = hiEnd ? -1e9 : 1e9;
                    int capN = 0, wallN = 0;
                    for (Vec p : pts) {
                        const double t = dot(p - mean, axis);
                        const Vec radial = (p - mean) - axis * t;
                        const double r = std::sqrt(dot(radial, radial));
                        if (std::abs(t - endT) < 1.5e-4) {
                            capR = std::max(capR, r);
                            ++capN;
                        }
                        if (r > wallR - 1.5e-4) {
                            wallEnd = hiEnd ? std::max(wallEnd, t) : std::min(wallEnd, t);
                            ++wallN;
                        }
                    }
                    require(capN >= 3 && wallN >= 3, "handle end profile is missing");
                    const double axial = hiEnd ? endT - wallEnd : wallEnd - endT;
                    const double radial = wallR - capR;
                    chamfer = std::min(chamfer, std::min(axial, radial));
                }
                return chamfer;
            };
            const auto barPts = uniquePts(item->bar);
            require(barPts.size() >= 16, "handle grip mesh is missing");
            Vec barSeed{1, 0, 0};
            {
                Vec loP = barPts.front(), hiP = barPts.front();
                for (Vec p : barPts) {
                    loP = {std::min(loP.x, p.x), std::min(loP.y, p.y), std::min(loP.z, p.z)};
                    hiP = {std::max(hiP.x, p.x), std::max(hiP.y, p.y), std::max(hiP.z, p.z)};
                }
                const Vec ext = hiP - loP;
                barSeed = ext.x >= ext.y && ext.x >= ext.z ? Vec{1, 0, 0} : ext.y >= ext.z ? Vec{0, 1, 0}
                                                                                           : Vec{0, 0, 1};
            }
            const auto barFrame = principalAxis(barPts, barSeed);
            const double gripChamfer = endChamfer(barPts, barFrame.first, barFrame.second, true);
            handleEndChamfer = std::min(handleEndChamfer, gripChamfer);
            std::cout << "handle-end y=" << pad.sign << " x=" << pad.x << " gripChamferM=" << gripChamfer << '\n';
            require(gripChamfer >= .0005, "handle grip end is still square");
            double barLo = 1e9, barHi = -1e9;
            for (Vec p : barPts) {
                const double t = dot(p - barFrame.first, barFrame.second);
                barLo = std::min(barLo, t);
                barHi = std::max(barHi, t);
            }
            for (int ui = 0; ui < 2; ++ui) {
                const auto postPts = uniquePts(posts[ui]);
                require(postPts.size() >= 8, "handle upright mesh is missing");
                auto postFrame = principalAxis(postPts, Vec{0, pad.sign, 0});
                Vec padC{};
                int padN = 0;
                double near = 1e9;
                for (Vec p : postPts)
                    near = std::min(near, closestOnTris(p, item->pad));
                for (Vec p : postPts)
                    if (closestOnTris(p, item->pad) < near + 5e-5) {
                        padC = padC + p;
                        ++padN;
                    }
                require(padN >= 1, "handle upright ends are missing");
                padC = padC * (1. / padN);
                if (dot(postFrame.first - padC, postFrame.second) < 0)
                    postFrame.second = postFrame.second * -1;
                const double postChamfer = endChamfer(postPts, postFrame.first, postFrame.second, false);
                handleEndChamfer = std::min(handleEndChamfer, postChamfer);
                std::cout << "handle-post-end y=" << pad.sign << " x=" << pad.x << " i=" << ui << " chamferM=" << postChamfer << '\n';
                require(postChamfer >= .0005, "handle upright top is still square");
                bool joined = false;
                for (Vec p : postPts) {
                    const double t = dot(p - barFrame.first, barFrame.second);
                    const Vec radial = (p - barFrame.first) - barFrame.second * t;
                    if (t > barLo + .0006 && t < barHi - .0006 && std::sqrt(dot(radial, radial)) < .0042)
                        joined = true;
                }
                require(joined, "handle upright does not join the grip");
            }
            double wrap = 1e9;
            for (const auto& post : posts) {
                Vec c{};
                int n = 0;
                for (const auto& tri : post) {
                    c = c + (tri.a + tri.b + tri.c) * (1. / 3.);
                    ++n;
                }
                c = c * (1. / std::max(1, n));
                const double t = dot(c - barFrame.first, barFrame.second);
                double lo = 1e9, hi = -1e9;
                for (Vec p : barPts) {
                    const double u = dot(p - barFrame.first, barFrame.second);
                    lo = std::min(lo, u);
                    hi = std::max(hi, u);
                }
                wrap = std::min(wrap, std::min(t - lo, hi - t));
            }
            require(wrap >= .0032, "handle grip does not wrap the uprights");
        }
    }
    int sealOuter = 0, sealBuried = 0, sealOther = 0;
    {
        std::vector<TriBox> shellBoxes(shell.size());
        for (std::size_t i = 0; i < shell.size(); ++i)
            shellBoxes[i] = triBox(shell[i]);
        for (std::size_t i = 0; i < seal.size(); ++i) {
            if (seal[i].degen)
                continue;
            const TriBox box = triBox(seal[i]);
            bool hit = false;
            for (std::size_t j = 0; j < shell.size(); ++j) {
                if (shell[j].degen || !boxesOverlap(box, shellBoxes[j]))
                    continue;
                if (strictOverlapLength(seal[i], shell[j]) > 1e-8) {
                    hit = true;
                    break;
                }
            }
            if (!hit)
                continue;
            const int wall = static_cast<int>(i % 8);
            if (wall == 0 || wall == 1)
                ++sealOuter;
            else if (wall == 6 || wall == 7)
                ++sealBuried;
            else
                ++sealOther;
        }
        std::cout << "seal-join outer=" << sealOuter << " buried=" << sealBuried << " other=" << sealOther
                  << " named=seal-lip-buried-wall lip=+0.15mm to -1.5mm\n";
    }
    {
        const auto stationNear = [&](double xWant) {
            int best = -1;
            double bestD = 1e9;
            for (std::size_t i = 0; i + 7 < seal.size(); i += 8) {
                Vec c{};
                for (int k = 0; k < 8; ++k)
                    c = c + (seal[i + k].a + seal[i + k].b + seal[i + k].c) * (1. / 3.);
                c = c * (1. / 8.);
                const double d = std::abs(c.x - xWant);
                if (d < bestD) {
                    bestD = d;
                    best = static_cast<int>(i);
                }
            }
            if (best < 0)
                return;
            Vec c{};
            for (int k = 0; k < 8; ++k)
                c = c + (seal[best + k].a + seal[best + k].b + seal[best + k].c) * (1. / 3.);
            c = c * (1. / 8.);
            std::cout << "seal-station xWant=" << xWant << " i=" << best << " c=[" << c.x << ',' << c.y << ',' << c.z << "] dx=" << bestD << '\n';
        };
        stationNear(.46);
        stationNear(-.23);
        stationNear(-.29);
        stationNear(-1.2);
    }
    int sealFritCoplanar = 0;
    const double sealFritArea = coplanarAreaBetween(seal, frit, .08, sealFritCoplanar);
    int glassFlat = 0;
    for (const auto& batch : packet) {
        if (batch.component != "glass")
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            const Vec& na = batch.vertices[ids[i]].normal;
            const Vec& nb = batch.vertices[ids[i + 1]].normal;
            const Vec& nc = batch.vertices[ids[i + 2]].normal;
            if (na.x == nb.x && na.y == nb.y && na.z == nb.z && na.x == nc.x && na.y == nc.y && na.z == nc.z)
                ++glassFlat;
        }
    }
    const int glassDir = sameDirectionSharedEdges(glass);
    const int gapDir = sameDirectionSharedEdges(gap);
    const auto identity = studioDisplayPayload(packet, request);
    const std::string geometryHash = field(identity.manifest, "displayGeometryHash");
    const std::string assetHash = field(identity.manifest, "displayAssetHash");
    std::ifstream manifestIn(root / "design-A" / "display.json");
    require(manifestIn.good(), "design-A manifest from this run is missing");
    const std::string savedManifest((std::istreambuf_iterator<char>(manifestIn)), std::istreambuf_iterator<char>());
    require(field(savedManifest, "displayGeometryHash") == geometryHash, "window close-out geometry hash does not match this run's design-A manifest");
    require(field(savedManifest, "displayAssetHash") == assetHash, "window close-out asset hash does not match this run's design-A manifest");
    require(std::abs(request.crankRadians) < 1e-12 && request.presentation == DisplayPresentation::Design && request.designCurve == DesignCurve::A, "window identity request is not the saved design-A pose");
    std::cout << "window-join sealPieces=" << sealPieces << " fritPieces=" << fritPieces << " pillarPieces=" << pillarPieces
              << " sealGlass=" << sealGlass << " fritGlass=" << fritGlass << " sealFrit=" << sealFrit
              << " sealFritCoplanar=" << sealFritCoplanar << " sealFritMm2=" << sealFritArea * 1e6
              << " glassFlat=" << glassFlat << " glassDir=" << glassDir << " gapDir=" << gapDir
              << " hash=" << geometryHash << '\n';
    std::ostringstream out;
    out << std::setprecision(8);
    out << "{\"issue\":411,\"frames\":\"NOT_RUN\",\"glassInsetM\":0.007,\"glassThicknessM\":0.004,\"sealClearanceM\":0.0035,\"fritWidthM\":0.006,\"gapVisualTrialM\":0.0036,\"gapDepthM\":0.0035"
        << ",\"note\":\"3 to 4 mm recesses are a visual trial, not a measured production gap\""
        << ",\"glassTriangles\":" << glassTriangles
        << ",\"batches\":{\"glass-seal\":" << countPart("/glass-seal") << ",\"glass-frit\":" << countPart("/glass-frit") << ",\"pillar\":" << countPart("/pillar") << ",\"panel-gap\":" << countPart("/panel-gap") << ",\"door-handle\":" << countPart("/door-handle") << ",\"mirror-shell\":" << countPart("/mirror-shell") << ",\"mirror-lens\":" << countPart("/mirror-lens") << ",\"mirror-stalk\":" << countPart("/mirror-stalk") << ",\"mirror-split\":" << countPart("/mirror-split") << ",\"mirror-cavity\":" << countPart("/mirror-cavity") << '}'
        << ",\"strictSelf\":{\"seal\":" << sealSelf << ",\"frit\":" << fritSelf << ",\"pillar\":" << pillarSelf << ",\"panelGap\":" << gapSelf << ",\"mirrorShell\":" << mirrorSelf << '}'
        << ",\"coplanarSelf\":{\"seal\":" << sealCoplanar << ",\"frit\":" << fritCoplanar << ",\"pillar\":" << pillarCoplanar << ",\"panelGap\":" << gapCoplanar << ",\"fritOnGlass\":" << fritGlassCoplanar << '}'
        << ",\"strictCrossings\":{\"sealShell\":" << sealShell << ",\"fritShell\":" << fritShell << ",\"pillarShell\":" << pillarShell << ",\"gapShell\":" << gapShell << ",\"glassShell\":" << glassShell << ",\"mirrorShellBody\":" << mirrorBody << ",\"stalkBody\":" << stalkBody << ",\"stalkMirrorJoint\":" << stalkMirror << '}'
        << ",\"probes\":[";
    std::cout << "window-counts glass=" << glassTriangles << " sealSelf=" << sealSelf << " fritSelf=" << fritSelf << " pillarSelf=" << pillarSelf << " gapSelf=" << gapSelf
              << " mirrorSelf=" << mirrorSelf << " sealShell=" << sealShell << " fritShell=" << fritShell << " pillarShell=" << pillarShell << " gapShell=" << gapShell
              << " glassShell=" << glassShell << " mirrorBody=" << mirrorBody << " stalkBody=" << stalkBody << " stalkJoint=" << stalkMirror
              << " coplanar=" << sealCoplanar << ',' << fritCoplanar << ',' << pillarCoplanar << ',' << gapCoplanar << ',' << fritGlassCoplanar
              << " left=" << left.unobstructed << '/' << left.samples << " right=" << right.unobstructed << '/' << right.samples
              << " yL=" << left.ySpan << " yR=" << right.ySpan << " nL=" << left.normal.x << ',' << left.normal.y << ',' << left.normal.z
              << " foot=" << footGap << " handle=" << handleGap << " sill=" << sill << " arch=" << archEnd << '\n';
    std::cout << "window-block L " << left.example << "\nwindow-block R " << right.example << '\n';
    bool firstProbe = true;
    probe(.62, .2, "windshield", out, firstProbe);
    probe(-1.2, .15, "rear-window", out, firstProbe);
    probe(-.06, .78, "side-left", out, firstProbe);
    probe(-.06, -.78, "side-right", out, firstProbe);
    std::cout << "window-closeout glass=" << glassTriangles << " sealSelf=" << sealSelf << " fritSelf=" << fritSelf << " pillarSelf=" << pillarSelf << " gapSelf=" << gapSelf
              << " mirrorSelf=" << mirrorSelf << " sealShell=" << sealShell << " fritShell=" << fritShell << " pillarShell=" << pillarShell << " gapShell=" << gapShell
              << " glassShell=" << glassShell << " mirrorBody=" << mirrorBody << " stalkBody=" << stalkBody << " stalkJoint=" << stalkMirror
              << " coplanar=" << sealCoplanar << ',' << fritCoplanar << ',' << pillarCoplanar << ',' << gapCoplanar << ',' << fritGlassCoplanar
              << " left=" << left.unobstructed << '/' << left.samples << " right=" << right.unobstructed << '/' << right.samples
              << " ySpan=" << left.ySpan << ',' << right.ySpan << " foot=" << footGap << " handle=" << handleGap
              << " sill=" << sill << " arch=" << archEnd << '\n';
    std::cout << "window-block L " << left.example << "\nwindow-block R " << right.example << '\n';
    out << "],\"mirrors\":{\"eye\":[0,0.38,1.16],\"windshield\":\"transparent\",\"regulatoryFieldOfView\":false,\"left\":{\"center\":[" << left.center.x << ',' << left.center.y << ',' << left.center.z << "],\"normal\":[" << left.normal.x << ',' << left.normal.y << ',' << left.normal.z << "],\"ySpanM\":" << left.ySpan << ",\"samples\":" << left.samples << ",\"unobstructed\":" << left.unobstructed << ",\"example\":\"" << left.example << "\"},\"right\":{\"center\":[" << right.center.x << ',' << right.center.y << ',' << right.center.z << "],\"normal\":[" << right.normal.x << ',' << right.normal.y << ',' << right.normal.z << "],\"ySpanM\":" << right.ySpan << ",\"samples\":" << right.samples << ",\"unobstructed\":" << right.unobstructed << ",\"example\":\"" << right.example << "\"}}"
        << ",\"sections\":{\"doorGap\":{\"sill\":" << (sill ? "true" : "false") << ",\"rearArch\":" << (archEnd ? "true" : "false") << ",\"handleToSkinM\":" << handleGap << "},\"mirrorFootToDesignCenterM\":" << footGap << ",\"mirrorRootRingToSkinM\":" << mirrorRootRingToSkinM << ",\"mirrorFootToSkinM\":" << mirrorRootRingToSkinM << '}'
        << ",\"replay\":{\"presentation\":\"design\",\"curve\":\"A\",\"appearance\":\"A\",\"modes\":[\"solid\",\"clay\"],\"backgrounds\":[\"#121418\",\"#e6e2da\"],\"frames\":\"NOT_RUN\""
        << ",\"command\":\"vehicle_studio_display_export --output DIR --surface model-studio --object body --mode 0 --phase-deg 0 --hood-deg 0 --electric false --awd false --neutral-track true --structure false --effects false --appearance A --presentation design --curve A\""
        << ",\"cameras\":[{\"name\":\"side-glass-close\",\"eye\":[-0.2,1.55,1.15],\"target\":[-0.05,0.85,1.05]},{\"name\":\"rear-shoulder\",\"eye\":[-2.4,1.35,1.15],\"target\":[-1.35,0.55,1.05]},{\"name\":\"a-pillar\",\"eye\":[0.85,1.25,1.25],\"target\":[0.55,0.55,1.15]},{\"name\":\"mirror-left\",\"eye\":[0.15,1.35,1.2],\"target\":[0.7,0.95,1.05]},{\"name\":\"mirror-right\",\"eye\":[0.15,-1.35,1.2],\"target\":[0.7,-0.95,1.05]},{\"name\":\"driver-eye\",\"eye\":[0,0.38,1.16],\"target\":[0.75,0.95,1.04]},{\"name\":\"driver-eye-right-mirror\",\"eye\":[0,0.38,1.16],\"target\":[0.49,-1.04,1.04]},{\"name\":\"grazing-1\",\"eye\":[2.8,0.15,0.85],\"target\":[0.4,0.2,1.05]},{\"name\":\"grazing-2\",\"eye\":[-0.4,2.6,0.72],\"target\":[0.1,0.4,0.9]},{\"name\":\"grazing-3\",\"eye\":[-3.1,-0.2,1.35],\"target\":[-1.2,0,1.05]}]}"
        << ",\"package\":{\"presentation\":\"design\",\"curve\":\"A\",\"surface\":\"model-studio\",\"displayGeometryHash\":\"" << geometryHash << "\",\"displayAssetHash\":\"" << assetHash << "\",\"manifest\":\"design-A/display.json\"}"
        << ",\"connectedPieces\":{\"seal\":" << sealPieces << ",\"frit\":" << fritPieces << ",\"pillar\":" << pillarPieces << "}"
        << ",\"crossings\":{\"sealGlass\":" << sealGlass << ",\"fritGlass\":" << fritGlass << ",\"sealFrit\":" << sealFrit << ",\"sealFritCoplanar\":" << sealFritCoplanar << ",\"sealFritMm2\":" << sealFritArea * 1e6 << "}"
        << ",\"orientation\":{\"glassSameDirection\":" << glassDir << ",\"glassFlatNormals\":" << glassFlat << ",\"gapSameDirection\":" << gapDir << "}"
        << ",\"sealJoin\":{\"designed\":\"seal-lip-buried-wall\",\"lipOuterM\":0.00015,\"lipInnerM\":-0.0015,\"outerWall\":" << sealOuter << ",\"buriedWall\":" << sealBuried << ",\"other\":" << sealOther << "}"
        << ",\"handles\":{\"pads\":" << handlePads << ",\"shellCrossings\":" << handleShell << ",\"rimPoints\":" << handleRimPoints << ",\"edgeSignedMm\":[" << handleEdgeLo << ',' << handleEdgeHi << "],\"chamferM\":" << handleChamfer << ",\"endChamferM\":" << handleEndChamfer << ",\"uprightGapM\":" << handleUprightGap << ",\"frontUprightGapM\":" << frontUprightGap << "}}";
    write(root / "window-closeout.json", out.str());
    std::cout << "window-closeout glass=" << glassTriangles << " sealSelf=" << sealSelf << " fritSelf=" << fritSelf << " pillarSelf=" << pillarSelf << " gapSelf=" << gapSelf
              << " mirrorSelf=" << mirrorSelf << " sealShell=" << sealShell << " fritShell=" << fritShell << " pillarShell=" << pillarShell << " gapShell=" << gapShell
              << " glassShell=" << glassShell << " mirrorBody=" << mirrorBody << " stalkBody=" << stalkBody << " stalkJoint=" << stalkMirror
              << " left=" << left.unobstructed << '/' << left.samples << " right=" << right.unobstructed << '/' << right.samples
              << " ySpan=" << left.ySpan << ',' << right.ySpan << " foot=" << footGap << " handle=" << handleGap << '\n';
    std::cout << "window-block L " << left.example << "\nwindow-block R " << right.example << '\n';
    require(countPart("/glass-seal") > 0 && countPart("/glass-frit") > 0 && countPart("/pillar") > 0 && countPart("/panel-gap") > 0, "window frame batches missing");
    require(sill && archEnd, "door gap does not end on the sill and the rear arch");
    require(handleGap < .045, "door handle left the local skin");
    require(handlePads == 4 && handleShell == 0, "handle pad crosses or floats off the shell");
    require(handleRimPoints == 64, "handle pad edge was not sampled on the outer rim");
    require(handleEdgeLo > -.25 && handleEdgeHi < .25, "handle pad edge left the shell");
    require(handleChamfer >= .0005 && handleChamfer < 1e8, "handle outer top edge is still square");
    require(handleEndChamfer >= .0005 && handleEndChamfer < 1e8, "handle exposed end is still square");
    require(frontUprightGap < 1e-7 && handleUprightGap < 1e-7, "front-door handle upright does not touch its pad");
    require(footGap < .02, "mirror stalk foot left the skin");
    require(mirrorRootRingToSkinM < .02, "mirror stalk root ring left the skin");
    require(left.ySpan > .008 && right.ySpan > .008, "mirror glass is still a constant-Y patch");
    require(dot(left.normal, eye - left.center) > .5 && dot(right.normal, eye - right.center) > .5, "mirror glass does not face the driver");
    require(left.center.y > .4 && right.center.y < -.4 && std::abs(left.center.x - right.center.x) < .03, "mirrors lost left/right handedness");
    require(sealSelf == 0 && fritSelf == 0 && pillarSelf == 0 && gapSelf == 0 && mirrorSelf == 0, "frame or mirror shell self-intersects");
    require(sealCoplanar == 0 && fritCoplanar == 0 && pillarCoplanar == 0 && gapCoplanar == 0 && fritGlassCoplanar == 0, "frame has coplanar overlap");
    require(glassShell == 0 && sealShell == 0 && fritShell == 0 && gapShell == 0 && pillarShell == 0 && mirrorBody == 0, "close-off crosses the shell");
    require(sealOuter == 0 && sealOther == 0, "outer-wall or unnamed seal-shell crossing remains");
    require(sealGlass == 0 && fritGlass == 0 && sealFrit == 0, "cross-part strict pair is not a named buried join");
    require(left.unobstructed >= 200 && right.unobstructed >= 200, "driver eye still cannot see the mirror glass");
    std::cout << "mirror boundary eye rays left=" << left.rimClear << '/' << left.rimSamples
              << " right=" << right.rimClear << '/' << right.rimSamples << '\n';
    require(left.rimSamples > 0 && right.rimSamples > 0 && left.rimClear == left.rimSamples && right.rimClear == right.rimSamples,
            "driver eye cannot see the full mirror lens rim");
}
bool segmentHits(Vec orig, Vec dest, Vec a, Vec b, Vec c) {
    const Vec dir = dest - orig;
    const Vec e1 = b - a, e2 = c - a;
    const Vec p = cross(dir, e2);
    const double det = dot(e1, p);
    if (std::abs(det) < 1e-18)
        return false;
    const double inv = 1. / det;
    const Vec tvec = orig - a;
    const double u = dot(tvec, p) * inv;
    if (u < -1e-8 || u > 1. + 1e-8)
        return false;
    const Vec q = cross(tvec, e1);
    const double v = dot(dir, q) * inv;
    if (v < -1e-8 || u + v > 1. + 1e-8)
        return false;
    const double t = dot(e2, q) * inv;
    return t > 1e-6 && t < 1. - 1e-6;
}
void collectTriangles(const DisplayPacket& packet, const std::function<bool(const DisplayBatch&)>& keep, std::vector<std::array<Vec, 3>>& out) {
    for (const auto& batch : packet) {
        if (!keep(batch) || batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            out.push_back({displayPoint(batch.matrix, batch.vertices[ids[i]].position),
                           displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position),
                           displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position)});
        }
    }
}
struct ExhaustHit {
    std::string_view part;
    double distance = std::numeric_limits<double>::infinity();
    double facing = 0;
};
ExhaustHit firstExhaustHit(const std::vector<RoundTri>& tris, Vec origin, Vec direction) {
    ExhaustHit hit;
    for (const auto& tri : tris) {
        double t;
        if (tri.degen || !rayTriangle(origin, direction, tri.a, tri.b, tri.c, t) || t >= hit.distance)
            continue;
        const std::string_view part = tri.part;
        hit = {part.substr(part.find_last_of('/') + 1), t, -dot(unit(cross(tri.b - tri.a, tri.c - tri.a)), direction)};
    }
    return hit;
}
void auditExhaustCavities(const DisplayPacket& ice, const DisplayPacket& ev, const std::filesystem::path& root, double (*pointToTriangle)(Vec, Vec, Vec, Vec)) {
    const auto rear = [](const DisplayPacket& packet) {
        auto tris = roundTriangles(packet, [](const DisplayBatch& batch) { return batch.visible; });
        std::erase_if(tris, [](const RoundTri& tri) { return std::min({tri.a.x, tri.b.x, tri.c.x}) > -2.; });
        return tris;
    };
    const auto iceTris = rear(ice), evTris = rear(ev);
    const auto evBatches = std::count_if(ev.begin(), ev.end(), [](const DisplayBatch& batch) {
        const std::string_view part = batch.materialPart;
        return part.substr(part.find_last_of('/') + 1).starts_with("exhaust-");
    });
    constexpr Vec forward{1, 0, 0};
    constexpr double start = .080;
    std::ostringstream report;
    report << std::setprecision(9) << std::boolalpha << "{\"evExhaustBatches\":" << evBatches << ",\"sides\":[";
    bool valid = evBatches == 0;
    for (const double side : {-1., 1.}) {
        if (side > 0)
            report << ',';
        const Vec anchor = designEnd(DesignCurve::A, -2.35, .18, side * .70);
        const auto thisSide = [&](const RoundTri& tri) { return side * (tri.a.y + tri.b.y + tri.c.y) > 0; };
        Vec mouth = anchor;
        mouth.x -= .042;
        double lipX = std::numeric_limits<double>::infinity();
        for (const auto& tri : iceTris)
            if (thisSide(tri) && tri.part.ends_with("/exhaust-tip"))
                lipX = std::min({lipX, tri.a.x, tri.b.x, tri.c.x});
        const bool anchored = std::abs(lipX - mouth.x) < .003;
        if (anchored)
            mouth.x = lipX;
        report << "{\"side\":" << side << ",\"mouthM\":[" << mouth.x << ',' << mouth.y << ',' << mouth.z << "],\"anchored\":" << anchored;
        std::array<double, 8> seamGaps;
        seamGaps.fill(std::numeric_limits<double>::infinity());
        for (const auto& tri : iceTris) {
            if (!thisSide(tri) || !tri.part.ends_with("/exhaust-seat"))
                continue;
            for (const Vec p : {tri.a, tri.b, tri.c}) {
                const Vec offset = p - mouth;
                if (std::hypot(offset.y, offset.z) < .049)
                    continue;
                const double angle = std::atan2(offset.z, offset.y);
                const auto sector = static_cast<std::size_t>((angle + pi) * (4 / pi)) % seamGaps.size();
                for (const auto& diffuser : iceTris)
                    if (diffuser.part.ends_with("/rear-diffuser"))
                        seamGaps[sector] = std::min(seamGaps[sector], pointToTriangle(p, diffuser.a, diffuser.b, diffuser.c));
            }
        }
        report << ",\"seatToDiffuserGapM\":[";
        for (std::size_t i = 0; i < seamGaps.size(); ++i) {
            if (i != 0)
                report << ',';
            if (std::isfinite(seamGaps[i]))
                report << seamGaps[i];
            else
                report << "null";
        }
        report << ']';
        const bool mountingSeam = *std::max_element(seamGaps.begin(), seamGaps.end()) < .002;
        struct ScanCounts {
            int axial, seatFirst, oblique, walls, rims;
        };
        const auto scan = [&](const std::vector<RoundTri>& tris, std::string_view name, bool electric) {
            report << ",\"" << name << "\":[";
            bool first = true;
            auto probe = [&](const char* kind, Vec at, Vec dir, double zero, const auto& accept) {
                const auto hit = firstExhaustHit(tris, at, dir);
                const double depth = hit.distance * (dir.x == 0 ? 1 : dir.x) - zero;
                const bool passed = accept(hit, depth);
                if (!first)
                    report << ',';
                first = false;
                report << "{\"kind\":\"" << kind << "\",\"atM\":[" << at.x << ',' << at.y << ',' << at.z << "],\"direction\":[" << dir.x << ',' << dir.y << ',' << dir.z
                       << "],\"part\":\"" << hit.part << "\",\"depthM\":";
                if (std::isfinite(depth))
                    report << depth;
                else
                    report << "null";
                report << ",\"facing\":" << hit.facing << ",\"pass\":" << passed << '}';
                return std::pair{passed, hit.part};
            };
            int axial = 0, seatFirst = 0, oblique = 0, walls = 0, rims = 0;
            for (int i = -1; i < 16; ++i) {
                const double theta = i * pi / 8;
                const Vec offset = i < 0 ? Vec{} : Vec{0, .028 * std::cos(theta), .028 * std::sin(theta)};
                const auto [passed, part] = probe(i < 0 ? "center" : "axial", mouth + offset - forward * start, forward, start, [&](ExhaustHit hit, double depth) {
                    if (electric)
                        return hit.part == "rear-diffuser" && depth > 0 && depth < .080 && hit.facing > .10;
                    const bool interior = hit.part == "exhaust-liner" || hit.part == "exhaust-cavity";
                    // The old seat face is 40 mm behind the lip. The center must see the deep closeout.
                    return interior && depth > (i < 0 ? .100 : .065) && depth < .200 && hit.facing > (i < 0 ? .60 : .04);
                });
                axial += passed;
                seatFirst += part == "exhaust-seat";
            }
            if (!electric) {
                for (int i = 0; i < 8; ++i) {
                    const double theta = i * pi / 4 + .17;
                    const Vec radial{0, std::cos(theta), std::sin(theta)};
                    const Vec slant = unit(forward + radial * .23);
                    oblique += probe("oblique", mouth + radial * .020 - slant * (start / slant.x), slant, start, [](ExhaustHit hit, double depth) {
                                   return hit.part == "exhaust-liner" && depth > .030 && depth < .105 && hit.facing > .12;
                               }).first;
                    // Radial cuts detect missing wall segments even when the deep backing remains.
                    for (const double station : {.010, .049, .090})
                        walls += probe("inside-wall", mouth + forward * station, radial, 0, [](ExhaustHit hit, double radius) {
                                     return hit.part == "exhaust-liner" && radius > .028 && radius < .041 && hit.facing > .65;
                                 }).first;
                    for (const double radius : {.041, .049, .055})
                        rims += probe("rim", mouth + radial * radius - forward * start, forward, start, [&](ExhaustHit hit, double depth) {
                                    if (radius < .045)
                                        return hit.part == "exhaust-tip" && std::abs(depth) < .008 && hit.facing > .15;
                                    if (radius < .052)
                                        return hit.part == "exhaust-seat" && depth > .018 && depth < .065;
                                    return (hit.part == "rear-diffuser" || hit.part == "rear-return") && depth > .012 && depth < .075;
                                }).first;
                }
            }
            report << "],\"" << name << "Counts\":{\"axial\":" << axial << ",\"seatFirst\":" << seatFirst << ",\"oblique\":" << oblique << ",\"wall\":" << walls << ",\"rim\":" << rims << '}';
            return ScanCounts{axial, seatFirst, oblique, walls, rims};
        };
        const auto [axial, seatFirst, oblique, walls, rims] = scan(iceTris, "ice", false);
        const auto evCounts = scan(evTris, "ev", true);
        auto changed = iceTris;
        const Vec cap = mouth + forward * .040;
        const Vec a = cap + Vec{0, -.030, -.030}, b = cap + Vec{0, -.030, .030};
        const Vec c = cap + Vec{0, .030, .030}, d = cap + Vec{0, .030, -.030};
        changed.push_back({a, b, c, false, false, "/exhaust-seat", {}, {}, {}});
        changed.push_back({a, c, d, false, false, "/exhaust-seat", {}, {}, {}});
        const auto capped = scan(changed, "solidSeat", false);
        changed[changed.size() - 2].part = changed.back().part = "/exhaust-cavity";
        const auto renamed = scan(changed, "renamedCap", false);
        changed.resize(iceTris.size());
        std::erase_if(changed, [&](const RoundTri& tri) { return thisSide(tri) && tri.part.ends_with("/exhaust-liner"); });
        const auto unlined = scan(changed, "missingLiner", false);
        changed = iceTris;
        std::erase_if(changed, [&](const RoundTri& tri) { return thisSide(tri) && tri.part.ends_with("/exhaust-cavity"); });
        const auto open = scan(changed, "missingCloseout", false);
        report << '}';
        std::cout << "exhaust-cavity side=" << side << " seat=" << seatFirst << "/17 axial=" << axial << "/17 oblique=" << oblique << "/8 wall=" << walls
                  << "/24 rim=" << rims << "/24 ev=" << evCounts.axial << "/17\n";
        const bool negatives = capped.axial == 0 && capped.seatFirst == 17 && renamed.axial == 0 && unlined.oblique == 0 && unlined.walls == 0 && open.axial < 17;
        valid = valid && anchored && mountingSeam && seatFirst == 0 && axial == 17 && oblique == 8 && walls == 24 && rims == 24 && evCounts.axial == 17 && negatives;
    }
    report << "],\"pass\":" << valid << '}';
    write(root / "exhaust-cavity.json", report.str());
    require(valid, "exhaust cavity failed axial depth, wall, rim, mounting seam or EV closure checks; see exhaust-cavity.json");
}
struct FinSection {
    Vec a, b, normal;
};
std::vector<FinSection> cutRearFin(const std::vector<RoundTri>& fins, double y) {
    std::vector<FinSection> section;
    for (const auto& tri : fins) {
        if (tri.degen)
            continue;
        const Vec p[]{tri.a, tri.b, tri.c};
        std::array<Vec, 2> hit{};
        int count = 0;
        for (int i = 0; i < 3; ++i) {
            const Vec a = p[i], b = p[(i + 1) % 3];
            if ((a.y <= y) == (b.y <= y))
                continue;
            hit[count++] = a + (b - a) * ((y - a.y) / (b.y - a.y));
            hit[count - 1].y = y;
        }
        if (count == 2 && distance(hit[0], hit[1]) > 1e-9)
            section.push_back({hit[0], hit[1], unit(cross(tri.b - tri.a, tri.c - tri.a))});
    }
    return section;
}
bool rearFinCap(Vec normal) {
    return normal.x < -.95 && std::abs(normal.z) < .30;
}
struct FinBevel {
    double capSetback = 0, topSetback = 0;
    bool joined = false;
};
FinBevel rearFinTopBevel(const std::vector<FinSection>& section) {
    const FinSection *cap = nullptr, *top = nullptr;
    Vec capEnd{}, topEnd{};
    for (const auto& seg : section) {
        const Vec high = seg.a.z > seg.b.z ? seg.a : seg.b;
        const Vec aft = seg.a.x < seg.b.x ? seg.a : seg.b;
        if (rearFinCap(seg.normal) && (!cap || high.x < capEnd.x - 1e-9 || (std::abs(high.x - capEnd.x) <= 1e-9 && high.z > capEnd.z))) {
            cap = &seg;
            capEnd = high;
        }
        if (seg.normal.z > .85 && seg.normal.x > -.10 && (!top || aft.x < topEnd.x)) {
            top = &seg;
            topEnd = aft;
        }
    }
    if (!cap || !top)
        return {};
    const Vec capTangent = unit(cap->b - cap->a), topTangent = unit(top->b - top->a);
    const double sine = cross(capTangent, topTangent).y;
    if (std::abs(sine) < .2)
        return {};
    // The uncut corner is where the cap and upper land planes would meet.
    const Vec corner = capEnd + capTangent * (cross(topEnd - capEnd, topTangent).y / sine);
    if (corner.x > topEnd.x + 1e-9 || corner.z < capEnd.z - 1e-9)
        return {};
    // Follow actual section edges within the corner from one principal face to the other.
    const auto inCorner = [&](Vec p) {
        return p.x >= std::min({capEnd.x, topEnd.x, corner.x}) - 1e-8 && p.x <= std::max({capEnd.x, topEnd.x, corner.x}) + 1e-8 &&
               p.z >= std::min(capEnd.z, topEnd.z) - 1e-8 && p.z <= std::max({capEnd.z, topEnd.z, corner.z}) + 1e-8;
    };
    std::map<WeldKey, std::vector<WeldKey>> neighbors;
    for (const auto& seg : section)
        if (inCorner(seg.a) && inCorner(seg.b)) {
            const auto a = weldKey(seg.a), b = weldKey(seg.b);
            neighbors[a].push_back(b);
            neighbors[b].push_back(a);
        }
    std::vector<WeldKey> pending{weldKey(capEnd)};
    std::set<WeldKey> visited{pending.front()};
    for (std::size_t i = 0; i < pending.size(); ++i)
        for (const auto& next : neighbors[pending[i]])
            if (visited.insert(next).second)
                pending.push_back(next);
    return {distance(corner, capEnd), distance(corner, topEnd), visited.contains(weldKey(topEnd))};
}
bool auditRearFinish(const DisplayPacket& ice, const DisplayPacket& ev, StudioDisplayRequest comparison, const std::filesystem::path& root) {
    std::ostringstream report;
    report << std::setprecision(9) << std::boolalpha << "{\"scenarios\":[";
    const auto scan = [&](const DisplayPacket& packet, const char* scenario) {
        const auto fins = roundTriangles(packet, [](const DisplayBatch& batch) { return batch.materialPart.ends_with("/rear-fin"); });
        const auto diffuser = roundTriangles(packet, [](const DisplayBatch& batch) { return batch.materialPart.ends_with("/rear-diffuser"); });
        const auto degenerate = [](const std::vector<RoundTri>& tris) {
            return std::count_if(tris.begin(), tris.end(), [](const RoundTri& tri) {
                const auto area = cross(tri.b - tri.a, tri.c - tri.a);
                return !std::isfinite(dot(area, area)) || dot(area, area) <= 1e-28;
            });
        };
        const auto badFins = degenerate(fins), badDiffuser = degenerate(diffuser);
        // Merge overlapping transverse spans to find the fins without identifying their batches or face order.
        std::vector<std::pair<double, double>> spans, finsByY;
        for (const auto& tri : fins)
            spans.emplace_back(std::min({tri.a.y, tri.b.y, tri.c.y}), std::max({tri.a.y, tri.b.y, tri.c.y}));
        std::sort(spans.begin(), spans.end());
        for (const auto& [lo, hi] : spans) {
            if (finsByY.empty() || lo > finsByY.back().second + 1e-9)
                finsByY.emplace_back(lo, hi);
            else
                finsByY.back().second = std::max(finsByY.back().second, hi);
        }
        report << "{\"name\":\"" << scenario << "\",\"diffuserFaces\":" << diffuser.size() << ",\"finFaces\":" << fins.size() << ",\"degenerateDiffuser\":" << badDiffuser
               << ",\"degenerateFin\":" << badFins << ",\"finBands\":" << finsByY.size() << ",\"sections\":[";
        bool first = true;
        bool passed = !diffuser.empty() && !fins.empty() && badFins == 0 && badDiffuser == 0;
        for (const auto& [lo, hi] : finsByY) {
            // A fin can drift sideways over its length. Take sections inside the aft cap itself.
            double rearX = std::numeric_limits<double>::infinity();
            double capLo = hi, capHi = lo;
            for (const auto& tri : fins) {
                if (tri.degen || tri.a.y < lo || tri.a.y > hi || !rearFinCap(unit(cross(tri.b - tri.a, tri.c - tri.a))))
                    continue;
                const double x = std::min({tri.a.x, tri.b.x, tri.c.x});
                if (x < rearX - 1e-8) {
                    rearX = x;
                    capLo = hi;
                    capHi = lo;
                }
                if (x <= rearX + 1e-8) {
                    capLo = std::min({capLo, tri.a.y, tri.b.y, tri.c.y});
                    capHi = std::max({capHi, tri.a.y, tri.b.y, tri.c.y});
                }
            }
            passed = passed && capHi > capLo;
            for (const double fraction : {.40, .50, .60}) {
                const double y = std::lerp(capLo, capHi, fraction);
                const auto bevel = rearFinTopBevel(cutRearFin(fins, y));
                const bool sectionPassed = bevel.joined && std::min(bevel.capSetback, bevel.topSetback) >= .0005;
                if (!first)
                    report << ',';
                first = false;
                report << "{\"yM\":" << y << ",\"capSetbackM\":" << bevel.capSetback << ",\"topSetbackM\":" << bevel.topSetback << ",\"bridge\":" << bevel.joined
                       << ",\"pass\":" << sectionPassed << '}';
                passed = passed && sectionPassed;
            }
        }
        report << "],\"pass\":" << passed << '}';
        return passed;
    };
    const bool aIce = scan(ice, "A-ICE");
    report << ',';
    const bool aEv = scan(ev, "A-EV");
    report << ',';
    comparison.designCurve = DesignCurve::B;
    const bool bIce = scan(makeStudioDisplay(comparison), "B-ICE");
    report << ',';
    comparison.electric = true;
    const bool bEv = scan(makeStudioDisplay(comparison), "B-EV");
    const bool passed = aIce && aEv && bIce && bEv;
    report << "],\"pass\":" << passed << '}';
    write(root / "rear-finish.json", report.str());
    return passed;
}
void auditLampAndTail(const std::filesystem::path& root) {
    StudioDisplayRequest ice;
    ice.surface = DisplaySurface::ModelStudio;
    ice.presentation = DisplayPresentation::Design;
    ice.effects = false;
    ice.crankRadians = 0;
    auto ev = ice;
    ev.electric = true;
    const auto icePacket = makeStudioDisplay(ice);
    const auto evPacket = makeStudioDisplay(ev);
    const bool rearFinish = auditRearFinish(icePacket, evPacket, ice, root);
    std::vector<std::array<Vec, 3>> occluders;
    collectTriangles(icePacket, [](const DisplayBatch& batch) { return batch.component == "body-shell" || batch.component == "hood"; }, occluders);
    require(!occluders.empty(), "lamp audit has no shell or hood");
    std::ostringstream report;
    report << std::setprecision(8) << "{\"frames\":\"NOT_RUN\",\"eyes\":{\"frontAxial\":[6,0,1.10],\"rearAxial\":[-6,0,1.10]},\"cavities\":[";
    int cavityCount = 0;
    bool seen[4] = {false, false, false, false};
    bool first = true;
    for (const auto& batch : icePacket) {
        if (batch.materialPart.find("lamp-cavity") == std::string::npos)
            continue;
        const auto ids = studioDisplayIndices(batch);
        require(ids.size() >= 9, "lamp cavity has no triangles");
        Vec center{};
        int samples = 0, visibleAxial = 0, visibleOblique = 0;
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            const Vec a = displayPoint(batch.matrix, batch.vertices[ids[i]].position);
            const Vec b = displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position);
            const Vec c = displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position);
            center = center + (a + b + c) * (1. / 3.);
            ++samples;
        }
        center = center * (1. / std::max(samples, 1));
        const bool front = batch.materialPart.find("head-lamp-cavity") != std::string::npos;
        const bool left = center.y > 0;
        const Vec axial{front ? 6. : -6., 0, 1.10};
        const Vec oblique{front ? 3.45 : -3.45, left ? 1.52 : -1.52, 1.06};
        int checked = 0;
        for (std::size_t i = 0; i + 2 < ids.size() && checked < 64; i += 3, ++checked) {
            const Vec a = displayPoint(batch.matrix, batch.vertices[ids[i]].position);
            const Vec b = displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position);
            const Vec c = displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position);
            const Vec p = (a + b + c) * (1. / 3.);
            const auto seen = [&](Vec eye) {
                for (const auto& tri : occluders)
                    if (segmentHits(eye, p, tri[0], tri[1], tri[2]))
                        return false;
                return true;
            };
            if (seen(axial))
                ++visibleAxial;
            if (seen(oblique))
                ++visibleOblique;
        }
        require(visibleAxial > 0 && visibleOblique > 0 && visibleAxial <= checked && visibleOblique <= checked, "lamp cavity stays hidden behind the shell");
        if (!first)
            report << ',';
        first = false;
        report << "{\"part\":\"" << batch.materialPart << "\",\"end\":\"" << (front ? "front" : "rear") << "\",\"side\":\"" << (left ? "left" : "right")
               << "\",\"axial\":" << visibleAxial << ",\"oblique\":" << visibleOblique << ",\"checked\":" << checked << '}';
        if (front && left)
            seen[0] = true;
        if (front && !left)
            seen[1] = true;
        if (!front && left)
            seen[2] = true;
        if (!front && !left)
            seen[3] = true;
        ++cavityCount;
    }
    require(seen[0] && seen[1] && seen[2] && seen[3], "a front or rear lamp cavity is missing");
    report << "],\"exhaust\":[";
    int tips = 0;
    bool tipLeft = false, tipRight = false;
    first = true;
    std::vector<std::array<Vec, 3>> mounts;
    collectTriangles(icePacket, [](const DisplayBatch& batch) { return batch.materialPart.find("exhaust-seat") != std::string::npos || batch.materialPart.find("rear-diffuser") != std::string::npos; }, mounts);
    double sideNearest[2] = {1e9, 1e9};
    for (const auto& batch : icePacket) {
        if (batch.materialPart.find("exhaust-tip") == std::string::npos)
            continue;
        double yMean = 0;
        for (const auto& vertex : batch.vertices)
            yMean += displayPoint(batch.matrix, vertex.position).y;
        if (!batch.vertices.empty())
            yMean /= batch.vertices.size();
        if (yMean > 0)
            tipLeft = true;
        else
            tipRight = true;
        double nearest = 1e9;
        const auto closest = [](Vec p, Vec a, Vec b, Vec c) {
            const Vec ab = b - a, ac = c - a, ap = p - a;
            const double d1 = dot(ab, ap), d2 = dot(ac, ap);
            if (d1 <= 0 && d2 <= 0)
                return distance(p, a);
            const Vec bp = p - b;
            const double d3 = dot(ab, bp), d4 = dot(ac, bp);
            if (d3 >= 0 && d4 <= d3)
                return distance(p, b);
            const double vc = d1 * d4 - d3 * d2;
            if (vc <= 0 && d1 >= 0 && d3 <= 0)
                return distance(p, a + ab * (d1 / (d1 - d3)));
            const Vec cp = p - c;
            const double d5 = dot(ab, cp), d6 = dot(ac, cp);
            if (d6 >= 0 && d5 <= d6)
                return distance(p, c);
            const double vb = d5 * d2 - d1 * d6;
            if (vb <= 0 && d2 >= 0 && d6 <= 0)
                return distance(p, a + ac * (d2 / (d2 - d6)));
            const double va = d3 * d6 - d5 * d4;
            if (va <= 0 && (d4 - d3) >= 0 && (d5 - d6) >= 0)
                return distance(p, b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6))));
            const double denom = 1. / (va + vb + vc);
            return distance(p, a + ab * (vb * denom) + ac * (vc * denom));
        };
        for (const auto& vertex : batch.vertices) {
            const Vec p = displayPoint(batch.matrix, vertex.position);
            for (const auto& tri : mounts)
                nearest = std::min(nearest, closest(p, tri[0], tri[1], tri[2]));
        }
        require(std::isfinite(nearest) && nearest >= 0, "exhaust tip distance is not finite");
        sideNearest[yMean > 0 ? 0 : 1] = std::min(sideNearest[yMean > 0 ? 0 : 1], nearest);
        ++tips;
    }
    require(tipLeft && tipRight, "ICE package is missing a left or right exhaust tip");
    const auto closestOnTri = [](Vec p, Vec a, Vec b, Vec c) {
        const Vec ab = b - a, ac = c - a, ap = p - a;
        const double d1 = dot(ab, ap), d2 = dot(ac, ap);
        if (d1 <= 0 && d2 <= 0)
            return distance(p, a);
        const Vec bp = p - b;
        const double d3 = dot(ab, bp), d4 = dot(ac, bp);
        if (d3 >= 0 && d4 <= d3)
            return distance(p, b);
        const double vc = d1 * d4 - d3 * d2;
        if (vc <= 0 && d1 >= 0 && d3 <= 0)
            return distance(p, a + ab * (d1 / (d1 - d3)));
        const Vec cp = p - c;
        const double d5 = dot(ab, cp), d6 = dot(ac, cp);
        if (d6 >= 0 && d5 <= d6)
            return distance(p, c);
        const double vb = d5 * d2 - d1 * d6;
        if (vb <= 0 && d2 >= 0 && d6 <= 0)
            return distance(p, a + ac * (d2 / (d2 - d6)));
        const double va = d3 * d6 - d5 * d4;
        if (va <= 0 && (d4 - d3) >= 0 && (d5 - d6) >= 0)
            return distance(p, b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6))));
        const double denom = 1. / (va + vb + vc);
        return distance(p, a + ab * (vb * denom) + ac * (vc * denom));
    };
    const auto groupGap = [&](const DisplayPacket& packet, double side) {
        std::vector<std::array<Vec, 3>> mountTris;
        collectTriangles(packet, [](const DisplayBatch& batch) { return batch.materialPart.find("exhaust-seat") != std::string::npos || batch.materialPart.find("rear-diffuser") != std::string::npos; }, mountTris);
        std::vector<std::vector<std::array<Vec, 3>>> parts;
        std::vector<double> radial;
        Vec axis{};
        int axisCount = 0;
        for (const auto& batch : packet) {
            if (batch.materialPart.find("/exhaust-tip") == std::string::npos)
                continue;
            double yMean = 0;
            for (const auto& vertex : batch.vertices)
                yMean += displayPoint(batch.matrix, vertex.position).y;
            if (!batch.vertices.empty())
                yMean /= batch.vertices.size();
            if (yMean * side <= 0)
                continue;
            for (const auto& vertex : batch.vertices) {
                axis = axis + displayPoint(batch.matrix, vertex.position);
                ++axisCount;
            }
        }
        if (axisCount)
            axis = axis * (1. / axisCount);
        for (const auto& batch : packet) {
            if (batch.materialPart.find("/exhaust-tip") == std::string::npos)
                continue;
            double yMean = 0;
            for (const auto& vertex : batch.vertices)
                yMean += displayPoint(batch.matrix, vertex.position).y;
            if (!batch.vertices.empty())
                yMean /= batch.vertices.size();
            if (yMean * side <= 0)
                continue;
            std::vector<std::array<Vec, 3>> tris;
            const auto ids = studioDisplayIndices(batch);
            double meanR = 0;
            int samples = 0;
            for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                const Vec a = displayPoint(batch.matrix, batch.vertices[ids[i]].position);
                const Vec b = displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position);
                const Vec c = displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position);
                tris.push_back({a, b, c});
                for (Vec p : {a, b, c}) {
                    meanR += std::hypot(p.y - axis.y, p.z - axis.z);
                    ++samples;
                }
            }
            parts.push_back(std::move(tris));
            radial.push_back(samples ? meanR / samples : 0);
        }
        std::vector<int> parent(parts.size());
        for (int i = 0; i < static_cast<int>(parent.size()); ++i)
            parent[i] = i;
        const auto find = [&](int i) {
            while (parent[i] != i)
                i = parent[i] = parent[parent[i]];
            return i;
        };
        const auto nearParts = [&](const std::vector<std::array<Vec, 3>>& a, const std::vector<std::array<Vec, 3>>& b) {
            for (const auto& ta : a)
                for (const auto& tb : b) {
                    for (Vec p : ta)
                        if (closestOnTri(p, tb[0], tb[1], tb[2]) < 0.002)
                            return true;
                    for (Vec p : tb)
                        if (closestOnTri(p, ta[0], ta[1], ta[2]) < 0.002)
                            return true;
                }
            return false;
        };
        for (int i = 0; i < static_cast<int>(parts.size()); ++i)
            for (int j = i + 1; j < static_cast<int>(parts.size()); ++j)
                if (nearParts(parts[i], parts[j]))
                    parent[find(i)] = find(j);
        std::map<int, double> gap;
        for (int i = 0; i < static_cast<int>(parts.size()); ++i) {
            double nearest = 1e9;
            for (const auto& tri : parts[i])
                for (Vec p : tri)
                    for (const auto& mount : mountTris)
                        nearest = std::min(nearest, closestOnTri(p, mount[0], mount[1], mount[2]));
            const int rootId = find(i);
            gap[rootId] = gap.count(rootId) ? std::min(gap[rootId], nearest) : nearest;
        }
        double worst = 0;
        for (const auto& item : gap)
            worst = std::max(worst, item.second);
        int outer = -1;
        double bestR = -1;
        for (int i = 0; i < static_cast<int>(radial.size()); ++i)
            if (radial[i] > bestR) {
                bestR = radial[i];
                outer = i;
            }
        return std::tuple<int, double, int>{static_cast<int>(gap.size()), worst, outer};
    };
    const auto leftGap = groupGap(icePacket, 1);
    const auto rightGap = groupGap(icePacket, -1);
    require(std::get<0>(leftGap) > 0 && std::get<0>(rightGap) > 0 && std::get<1>(leftGap) < 0.002 && std::get<1>(rightGap) < 0.002, "an exhaust part group is still separated from its seat");
    report << std::get<1>(leftGap) << ',' << std::get<1>(rightGap);
    {
        auto loosened = icePacket;
        const int outer = std::get<2>(groupGap(loosened, -1));
        require(outer >= 0, "negative exhaust case has no outer tip");
        int seen = -1;
        for (auto& batch : loosened) {
            if (batch.materialPart.find("/exhaust-tip") == std::string::npos)
                continue;
            double yMean = 0;
            for (const auto& vertex : batch.vertices)
                yMean += displayPoint(batch.matrix, vertex.position).y;
            if (!batch.vertices.empty())
                yMean /= batch.vertices.size();
            if (yMean >= 0)
                continue;
            ++seen;
            if (seen != outer)
                continue;
            for (auto& vertex : batch.vertices)
                vertex.position.x -= 0.100;
        }
        const auto loosenedGap = groupGap(loosened, -1);
        require(std::get<1>(loosenedGap) >= 0.002, "moving only the outer exhaust tube was not rejected");
    }
    {
        auto shifted = icePacket;
        for (auto& batch : shifted) {
            if (batch.materialPart.find("/exhaust-tip") == std::string::npos)
                continue;
            double yMean = 0;
            for (const auto& vertex : batch.vertices)
                yMean += displayPoint(batch.matrix, vertex.position).y;
            if (!batch.vertices.empty())
                yMean /= batch.vertices.size();
            if (yMean >= 0)
                continue;
            for (auto& vertex : batch.vertices)
                vertex.position.x -= 0.100;
        }
        const auto shiftedGap = groupGap(shifted, -1);
        require(std::get<1>(shiftedGap) >= 0.002, "moving one whole exhaust side was not rejected");
    }
    int evTips = 0;
    for (const auto& batch : evPacket)
        if (batch.materialPart.find("exhaust-tip") != std::string::npos || batch.materialPart.find("exhaust-seat") != std::string::npos ||
            batch.materialPart.find("exhaust-liner") != std::string::npos)
            ++evTips;
    require(evTips == 0, "EV package still carries exhaust tips");
    {
        const auto shell = roundTriangles(icePacket, [](const DisplayBatch& batch) { return batch.component == "body-shell"; });
        require(!shell.empty(), "lamp wrap or shell is missing");
        const auto cornerOf = [](Vec p) {
            std::string id;
            id += p.x >= 0 ? 'F' : 'R';
            id += p.y >= 0 ? 'L' : 'R';
            return id;
        };
        const auto takeCorner = [&](const DisplayPacket& packet, const char* role, const std::string& corner) {
            return roundTriangles(packet, [&](const DisplayBatch& batch) {
                if (batch.materialPart.find(role) == std::string::npos)
                    return false;
                Vec c{};
                if (batch.vertices.empty())
                    return false;
                for (const auto& vertex : batch.vertices)
                    c = c + displayPoint(batch.matrix, vertex.position);
                c = c * (1. / batch.vertices.size());
                return cornerOf(c) == corner;
            });
        };
        const auto firstHit = [&](Vec eye, Vec p, const std::vector<RoundTri>& tris) {
            double best = 1e9;
            bool hit = false;
            const Vec dir = p - eye;
            for (const auto& tri : tris) {
                double tHit = 0;
                if (!segmentHits(eye, p, tri.a, tri.b, tri.c, tHit))
                    continue;
                if (tHit < best) {
                    best = tHit;
                    hit = true;
                }
            }
            return std::pair{hit, best};
        };
        const auto auditCorners = [&](const DisplayPacket& packet, bool expectPass) {
            const auto packetShell = roundTriangles(packet, [](const DisplayBatch& batch) { return batch.component == "body-shell"; });
            for (const char* corner : {"FL", "FR", "RL", "RR"}) {
                const auto wraps = takeCorner(packet, "lamp-wrap", corner);
                const auto guides = takeCorner(packet, "lamp-guide", corner);
                const auto lenses = takeCorner(packet, "lamp-lens", corner);
                const bool present = !wraps.empty() && !guides.empty() && !lenses.empty();
                if (!expectPass) {
                    if (!present)
                        return false;
                    continue;
                }
                require(present, std::string("lamp corner ") + corner + " is missing wrap, guide or lens");
                require(boundaryEdges(lenses) == 0, std::string("lamp lens ") + corner + " is not closed");
                if (boundaryEdges(wraps) != 0 || edgesSharedByMoreThanTwo(wraps) != 0 || strictPairs(wraps, 0.8) != 0)
                    std::cerr << "wrap-topo " << corner << " open=" << boundaryEdges(wraps) << " multi=" << edgesSharedByMoreThanTwo(wraps)
                              << " self=" << strictPairs(wraps, 0.8) << " tris=" << wraps.size() << "\n";
                require(boundaryEdges(wraps) == 0, std::string("lamp wrap ") + corner + " is not closed");
                require(edgesSharedByMoreThanTwo(guides) == 0, std::string("lamp guide ") + corner + " has a multi-face edge");
                require(edgesSharedByMoreThanTwo(wraps) == 0, std::string("lamp wrap ") + corner + " has a multi-face edge");
                require(strictPairs(wraps, 0.8) == 0, std::string("lamp wrap ") + corner + " still self-intersects");
                require(strictPairsBetween(wraps, packetShell, 0.8) == 0, std::string("lamp wrap ") + corner + " still crosses the shell");
                int seenGuide = 0, checked = 0, protrude = 0;
                const Vec eye{corner[0] == 'F' ? 3.45 : -3.45, corner[1] == 'L' ? 1.52 : -1.52, 1.06};
                for (const auto& tri : guides) {
                    if (checked >= 48)
                        break;
                    const Vec p = (tri.a + tri.b + tri.c) * (1. / 3.);
                    const auto lensHit = firstHit(eye, p, lenses);
                    const auto guideHit = firstHit(eye, p, guides);
                    const auto wrapHit = firstHit(eye, p, wraps);
                    const auto shellHit = firstHit(eye, p, packetShell);
                    if (lensHit.first && guideHit.first && lensHit.second + 1e-4 < guideHit.second &&
                        (!wrapHit.first || guideHit.second + 1e-4 < wrapHit.second) &&
                        (!shellHit.first || guideHit.second + 1e-4 < shellHit.second))
                        ++seenGuide;
                    ++checked;
                }
                for (const auto& tri : guides)
                    for (Vec p : {tri.a, tri.b, tri.c}) {
                        double nearest = 1e9;
                        for (const auto& lens : lenses)
                            nearest = std::min(nearest, closestOnTri(p, lens.a, lens.b, lens.c));
                        if (std::abs(p.x) < 2.28 && nearest > 0.002)
                            ++protrude;
                    }
                require(seenGuide > 0, std::string("lamp guide ") + corner + " is not visible through the lens");
                require(protrude == 0, std::string("lamp guide ") + corner + " protrudes past the lens");
            }
            return true;
        };
        auditCorners(icePacket, true);
        {
            const auto auditBacking = [&](const DisplayPacket& packet, const char* label) {
                int backings = 0;
                for (const char* corner : {"FL", "FR", "RL", "RR"}) {
                    std::vector<std::vector<RoundTri>> parts;
                    for (const auto& batch : packet) {
                        if (batch.materialPart.find("lamp-gasket") == std::string::npos || batch.vertices.empty())
                            continue;
                        Vec c{};
                        for (const auto& vertex : batch.vertices)
                            c = c + displayPoint(batch.matrix, vertex.position);
                        c = c * (1. / batch.vertices.size());
                        if (cornerOf(c) != corner)
                            continue;
                        parts.push_back(roundTriangles(packet, [&](const DisplayBatch& item) { return &item == &batch; }));
                    }
                    require(parts.size() == 2, std::string(label) + " lamp corner " + corner + " is missing the gasket or backing");
                    const auto& backing = parts[0].size() < parts[1].size() ? parts[0] : parts[1];
                    const int open = boundaryEdges(backing), multi = edgesSharedByMoreThanTwo(backing), self = strictPairs(backing, 0.8);
                    if (open != 0 || multi != 0 || self != 0)
                        std::cerr << "backing-topo " << label << " " << corner << " open=" << open << " multi=" << multi << " self=" << self
                                  << " tris=" << backing.size() << "\n";
                    require(open == 0, std::string(label) + " lamp backing " + corner + " is not closed");
                    require(multi == 0, std::string(label) + " lamp backing " + corner + " still has an internal partition");
                    require(self == 0, std::string(label) + " lamp backing " + corner + " still self-intersects");
                    ++backings;
                }
                require(backings == 4, std::string(label) + " is missing a lamp backing");
            };
            auditBacking(icePacket, "ICE");
            auditBacking(evPacket, "EV");
            auto curveB = ice;
            curveB.designCurve = DesignCurve::B;
            auditBacking(makeStudioDisplay(curveB), "ICE-B");
            const auto shellTris = roundTriangles(icePacket, [](const DisplayBatch& batch) { return batch.component == "body-shell"; });
            for (const bool front : {true, false})
                for (const double sign : {-1., 1.}) {
                    const bool left = sign > 0;
                    const auto window = [&]() {
                        if (front)
                            return std::array<double, 2>{0.635, 0.868};
                        return std::array<double, 2>{0.652, 0.868};
                    }();
                    const double uMid = 0.5 * (window[0] + window[1]);
                    const double half0 = 0.5 * (window[1] - window[0]);
                    int covered = 0, samples = 0;
                    for (int i = 0; i <= 8; ++i) {
                        const double along = 0.08 + 0.84 * i / 8;
                        const double x = front ? 2.35 - 0.11 * along : -2.35 + 0.11 * along;
                        const double s = 0.58 + 0.42 * along;
                        const double half = half0 * (1. - 0.52 * std::max(0., (s - 0.55) / 0.45));
                        for (const double u : {uMid - half - 0.012, uMid + half + 0.012}) {
                            const Vec p = designSide(DesignCurve::A, x, u, sign);
                            double nearest = 1e9;
                            for (const auto& tri : shellTris)
                                nearest = std::min(nearest, closestOnTri(p, tri.a, tri.b, tri.c));
                            if (nearest < 0.002)
                                ++covered;
                            ++samples;
                        }
                    }
                    require(samples > 0 && covered == samples, std::string("lamp wrap side ") + (front ? "F" : "R") + (left ? "L" : "R") + " still leaves a shell gap");
                }
        }
        {
            auto missing = icePacket;
            missing.erase(std::remove_if(missing.begin(), missing.end(), [](const DisplayBatch& batch) {
                              if (batch.materialPart.find("lamp-wrap") == std::string::npos)
                                  return false;
                              Vec c{};
                              if (batch.vertices.empty())
                                  return false;
                              for (const auto& vertex : batch.vertices)
                                  c = c + displayPoint(batch.matrix, vertex.position);
                              c = c * (1. / batch.vertices.size());
                              return c.x < 0 && c.y < 0;
                          }),
                          missing.end());
            bool failed = false;
            try {
                auditCorners(missing, true);
            } catch (const std::exception&) {
                failed = true;
            }
            require(failed, "removing one rear lamp wrap was not rejected");
        }
        std::vector<std::array<Vec, 3>> evDiffuser, iceDiffuser;
        collectTriangles(evPacket, [](const DisplayBatch& batch) { return batch.materialPart.find("rear-diffuser") != std::string::npos; }, evDiffuser);
        collectTriangles(icePacket, [](const DisplayBatch& batch) { return batch.materialPart.find("rear-diffuser") != std::string::npos; }, iceDiffuser);
        require(!evDiffuser.empty() && !iceDiffuser.empty(), "rear diffuser is missing");
        require(evDiffuser.size() != iceDiffuser.size(), "EV diffuser still shares the ICE exhaust openings");
        for (const double sign : {-1., 1.}) {
            const Vec seat = designEnd(DesignCurve::A, -2.35, .18, sign * .70);
            double evNear = 1e9, iceNear = 1e9;
            for (const auto& tri : evDiffuser)
                evNear = std::min(evNear, closestOnTri(seat, tri[0], tri[1], tri[2]));
            for (const auto& tri : iceDiffuser)
                iceNear = std::min(iceNear, closestOnTri(seat, tri[0], tri[1], tri[2]));
            require(evNear < 0.012, "EV diffuser still leaves an exhaust opening");
            require(iceNear > 0.040, "ICE diffuser closed the exhaust seat");
            const Vec eye{-3.44, seat.y + sign * 0.18, seat.z + 0.02};
            std::vector<std::array<Vec, 3>> liner;
            collectTriangles(icePacket, [](const DisplayBatch& batch) { return batch.materialPart.find("exhaust-liner") != std::string::npos || batch.materialPart.find("exhaust-tip") != std::string::npos ||
                                                                               batch.materialPart.find("exhaust-seat") != std::string::npos; }, liner);
            int paintFirst = 0, checkedMouth = 0;
            for (int i = 0; i < 16; ++i) {
                const double a = 2 * 3.141592653589793 * i / 16;
                const Vec sample = seat + Vec{-.040, 0.028 * std::cos(a), 0.028 * std::sin(a)};
                const Vec dest{-2.10, sample.y, sample.z};
                double shellT = 1e9, linerT = 1e9;
                for (const auto& tri : shell) {
                    double tHit = 0;
                    if (segmentHits(eye, dest, tri.a, tri.b, tri.c, tHit))
                        shellT = std::min(shellT, tHit);
                }
                for (const auto& tri : liner) {
                    double tHit = 0;
                    if (segmentHits(eye, dest, tri[0], tri[1], tri[2], tHit))
                        linerT = std::min(linerT, tHit);
                }
                if (shellT < linerT)
                    ++paintFirst;
                ++checkedMouth;
            }
            if (paintFirst)
                std::cerr << "exhaust-paint sign=" << sign << " paintFirst=" << paintFirst << "/" << checkedMouth << " seat=" << seat.x << ',' << seat.y << ',' << seat.z << "\n";
            require(checkedMouth > 0 && paintFirst == 0, "ICE exhaust mouth still shows body paint");
        }
        const auto returns = roundTriangles(icePacket, [](const DisplayBatch& batch) {
            return batch.materialPart.find("rear-return") != std::string::npos;
        });
        require(!returns.empty(), "rear return is missing");
        require(strictPairsBetween(returns, shell, 0.8) == 0, "rear return still saws through the shell");
    }
    int reversed = 0, checked = 0;
    for (const auto& batch : icePacket) {
        const auto& part = batch.materialPart;
        if (part.find("lamp-") == std::string::npos && part.find("front-bumper") == std::string::npos && part.find("side-skirt") == std::string::npos &&
            part.find("rear-diffuser") == std::string::npos && part.find("rear-fin") == std::string::npos && part.find("exhaust-") == std::string::npos)
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            const auto& va = batch.vertices[ids[i]];
            const auto& vb = batch.vertices[ids[i + 1]];
            const auto& vc = batch.vertices[ids[i + 2]];
            const Vec a = displayPoint(batch.matrix, va.position), b = displayPoint(batch.matrix, vb.position), c = displayPoint(batch.matrix, vc.position);
            const Vec face = cross(b - a, c - a);
            if (dot(face, face) < 1e-18)
                continue;
            const Vec n = inverseTransposeNormal(batch.matrix, va.normal) + inverseTransposeNormal(batch.matrix, vb.normal) + inverseTransposeNormal(batch.matrix, vc.normal);
            ++checked;
            if (dot(unit(face), unit(n)) < -1e-6)
                ++reversed;
        }
    }
    require(reversed == 0 && checked > 0, "new lamp or tail faces disagree with their normals");
    const auto payload = studioDisplayPayload(icePacket, ice);
    report << "],\"evExhaustBatches\":0,\"reversed\":0,\"checkedFaces\":" << checked
           << ",\"presentation\":\"design\",\"curve\":\"A\",\"displayGeometryHash\":\"" << field(payload.manifest, "displayGeometryHash")
           << "\",\"displayAssetHash\":\"" << field(payload.manifest, "displayAssetHash") << "\""
           << ",\"replay\":{\"presentation\":\"design\",\"curve\":\"A\",\"lamps\":[\"off\",\"on\"],\"electric\":[false,true],\"hoodDeg\":[0,32,65],\"cameras\":[\"front\",\"lamp\",\"rear\",\"side\"],\"frames\":\"NOT_RUN\"}}";
    write(root / "lamp-tail.json", report.str());
    std::cout << "lamp-tail cavities=" << cavityCount << " iceTips=" << tips << " reversed=" << reversed << " checked=" << checked << "\n";
    auditExhaustCavities(icePacket, evPacket, root, closestOnTri);
    require(rearFinish, "degenerate rear diffuser or fin triangles, or insufficient rear fin top bevel; see rear-finish.json");
}
double skirtCross2(double ax, double az, double bx, double bz) {
    return ax * bz - az * bx;
}
bool skirtInsideHalf(double px, double pz, double ax, double az, double bx, double bz, double orient) {
    return orient * skirtCross2(bx - ax, bz - az, px - ax, pz - az) >= -1e-12;
}
void skirtClipEdge(std::vector<std::pair<double, double>>& poly, double ax, double az, double bx, double bz, double orient) {
    if (poly.empty())
        return;
    std::vector<std::pair<double, double>> out;
    auto prev = poly.back();
    bool prevIn = skirtInsideHalf(prev.first, prev.second, ax, az, bx, bz, orient);
    for (const auto& cur : poly) {
        const bool curIn = skirtInsideHalf(cur.first, cur.second, ax, az, bx, bz, orient);
        if (curIn != prevIn) {
            const double dx = cur.first - prev.first, dz = cur.second - prev.second;
            const double ex = bx - ax, ez = bz - az;
            const double den = skirtCross2(dx, dz, ex, ez);
            if (std::abs(den) > 1e-18) {
                const double t = skirtCross2(ax - prev.first, az - prev.second, ex, ez) / den;
                out.push_back({prev.first + t * dx, prev.second + t * dz});
            }
        }
        if (curIn)
            out.push_back(cur);
        prev = cur;
        prevIn = curIn;
    }
    poly.swap(out);
}
std::vector<std::pair<double, double>> skirtXzOverlap(const std::array<Vec, 3>& p, const std::array<Vec, 3>& q) {
    std::vector<std::pair<double, double>> poly{{p[0].x, p[0].z}, {p[1].x, p[1].z}, {p[2].x, p[2].z}};
    const double orient = skirtCross2(q[1].x - q[0].x, q[1].z - q[0].z, q[2].x - q[0].x, q[2].z - q[0].z) >= 0 ? 1.0 : -1.0;
    skirtClipEdge(poly, q[0].x, q[0].z, q[1].x, q[1].z, orient);
    skirtClipEdge(poly, q[1].x, q[1].z, q[2].x, q[2].z, orient);
    skirtClipEdge(poly, q[2].x, q[2].z, q[0].x, q[0].z, orient);
    return poly;
}
bool skirtBaryY(const std::array<Vec, 3>& t, double x, double z, double& y) {
    const double v0x = t[1].x - t[0].x, v0z = t[1].z - t[0].z;
    const double v1x = t[2].x - t[0].x, v1z = t[2].z - t[0].z;
    const double v2x = x - t[0].x, v2z = z - t[0].z;
    const double den = skirtCross2(v0x, v0z, v1x, v1z);
    if (std::abs(den) < 1e-16)
        return false;
    const double b = skirtCross2(v2x, v2z, v1x, v1z) / den;
    const double c = skirtCross2(v0x, v0z, v2x, v2z) / den;
    y = (1.0 - b - c) * t[0].y + b * t[1].y + c * t[2].y;
    return true;
}
bool skirtAabbOverlap(const std::array<Vec, 3>& p, const std::array<Vec, 3>& q) {
    const double pminx = std::min({p[0].x, p[1].x, p[2].x}), pmaxx = std::max({p[0].x, p[1].x, p[2].x});
    const double pminz = std::min({p[0].z, p[1].z, p[2].z}), pmaxz = std::max({p[0].z, p[1].z, p[2].z});
    const double qminx = std::min({q[0].x, q[1].x, q[2].x}), qmaxx = std::max({q[0].x, q[1].x, q[2].x});
    const double qminz = std::min({q[0].z, q[1].z, q[2].z}), qmaxz = std::max({q[0].z, q[1].z, q[2].z});
    return pminx <= qmaxx && qminx <= pmaxx && pminz <= qmaxz && qminz <= pmaxz;
}
struct SkirtSideMeasure {
    int outer = 0, reversed = 0, inverted = 0, overlapFaces = 0, overlapSamples = 0;
    double minGap = std::numeric_limits<double>::infinity();
    double frontWheelSepX = std::numeric_limits<double>::infinity();
    double rearWheelSepX = std::numeric_limits<double>::infinity();
    Vec witness{};
    std::string reason;
};
double intervalSeparation(double a0, double a1, double b0, double b1) {
    if (a1 < b0)
        return b0 - a1;
    if (b1 < a0)
        return a0 - b1;
    return 0;
}
bool skirtOnSide(const std::array<Vec, 3>& skirt, double sign) {
    const Vec c = (skirt[0] + skirt[1] + skirt[2]) * (1.0 / 3.0);
    return c.y * sign > 0.2;
}
Vec skirtFaceNormal(const std::array<Vec, 3>& skirt) {
    return unit(cross(skirt[1] - skirt[0], skirt[2] - skirt[0]));
}
bool skirtFrontFace(const std::array<Vec, 3>& skirt, double sign) {
    return skirtOnSide(skirt, sign) && std::abs(skirtFaceNormal(skirt).y) > 0.90;
}
SkirtSideMeasure measureSkirtSide(const std::vector<std::array<Vec, 3>>& skirts, const std::vector<std::array<Vec, 3>>& shells,
                                  const std::vector<std::array<Vec, 3>>& wheels, double sign) {
    SkirtSideMeasure out;
    double skirtFront0 = std::numeric_limits<double>::infinity(), skirtFront1 = -std::numeric_limits<double>::infinity();
    double skirtRear0 = std::numeric_limits<double>::infinity(), skirtRear1 = -std::numeric_limits<double>::infinity();
    double wheelFront0 = std::numeric_limits<double>::infinity(), wheelFront1 = -std::numeric_limits<double>::infinity();
    double wheelRear0 = std::numeric_limits<double>::infinity(), wheelRear1 = -std::numeric_limits<double>::infinity();
    for (const auto& wheel : wheels) {
        const Vec c = (wheel[0] + wheel[1] + wheel[2]) * (1.0 / 3.0);
        if (c.y * sign <= 0)
            continue;
        for (const auto& p : wheel) {
            if (c.x >= 0) {
                wheelFront0 = std::min(wheelFront0, p.x);
                wheelFront1 = std::max(wheelFront1, p.x);
            } else {
                wheelRear0 = std::min(wheelRear0, p.x);
                wheelRear1 = std::max(wheelRear1, p.x);
            }
        }
    }
    for (const auto& skirt : skirts) {
        const Vec c = (skirt[0] + skirt[1] + skirt[2]) * (1.0 / 3.0);
        if (c.y * sign <= 0)
            continue;
        for (const auto& p : skirt) {
            if (p.x >= 0) {
                skirtFront0 = std::min(skirtFront0, p.x);
                skirtFront1 = std::max(skirtFront1, p.x);
            } else {
                skirtRear0 = std::min(skirtRear0, p.x);
                skirtRear1 = std::max(skirtRear1, p.x);
            }
        }
        if (!skirtFrontFace(skirt, sign))
            continue;
        ++out.outer;
        const Vec n = skirtFaceNormal(skirt);
        if (!(n.y * sign > 0.90))
            ++out.reversed;
        double triMin = std::numeric_limits<double>::infinity();
        int triSamples = 0;
        for (const auto& shell : shells) {
            const Vec sc = (shell[0] + shell[1] + shell[2]) * (1.0 / 3.0);
            if (sc.y * sign <= 0.15 || !skirtAabbOverlap(skirt, shell))
                continue;
            const auto poly = skirtXzOverlap(skirt, shell);
            if (poly.size() < 3)
                continue;
            ++out.overlapFaces;
            for (const auto& p : poly) {
                double ys = 0, yh = 0;
                if (!skirtBaryY(skirt, p.first, p.second, ys) || !skirtBaryY(shell, p.first, p.second, yh))
                    continue;
                const double gap = sign * (ys - yh);
                ++triSamples;
                ++out.overlapSamples;
                triMin = std::min(triMin, gap);
                if (gap < out.minGap) {
                    out.minGap = gap;
                    out.witness = {p.first, ys, p.second};
                }
            }
        }
        if (triSamples == 0)
            ++out.inverted;
        else if (triMin < 0)
            ++out.inverted;
    }
    if (std::isfinite(skirtFront0) && std::isfinite(wheelFront0))
        out.frontWheelSepX = intervalSeparation(skirtFront0, skirtFront1, wheelFront0, wheelFront1);
    if (std::isfinite(skirtRear0) && std::isfinite(wheelRear0))
        out.rearWheelSepX = intervalSeparation(skirtRear0, skirtRear1, wheelRear0, wheelRear1);
    if (out.outer < 200)
        out.reason = "side-skirt outer coverage disappeared";
    else if (out.reversed)
        out.reason = "visible side-skirt face is reversed";
    else if (out.overlapFaces < 20 || out.overlapSamples < 40 || !std::isfinite(out.minGap))
        out.reason = "side-skirt has no usable shell overlap";
    else if (out.inverted || !(out.minGap > 0.0005))
        out.reason = "visible side-skirt still sits inside the shell";
    else if (!std::isfinite(out.frontWheelSepX) || !std::isfinite(out.rearWheelSepX) || !(out.frontWheelSepX > 0.04) || !(out.rearWheelSepX > 0.04))
        out.reason = "side-skirt X interval is not separated from a wheel";
    return out;
}
void auditSideSkirtContinuity(const std::filesystem::path& root) {
    std::ostringstream report;
    report << std::setprecision(8) << "{\"cases\":[";
    bool first = true;
    std::vector<std::array<Vec, 3>> liveSkirts, liveShells, liveWheels;
    for (const bool electric : {false, true}) {
        StudioDisplayRequest request;
        request.surface = DisplaySurface::ModelStudio;
        request.presentation = DisplayPresentation::Design;
        request.effects = false;
        request.crankRadians = 0;
        request.electric = electric;
        const auto packet = makeStudioDisplay(request);
        std::vector<std::array<Vec, 3>> skirts, shells, wheels;
        collectTriangles(packet, [](const DisplayBatch& batch) { return batch.materialPart.find("side-skirt") != std::string::npos; }, skirts);
        collectTriangles(packet, [](const DisplayBatch& batch) { return batch.component == "body-shell"; }, shells);
        collectTriangles(packet, [](const DisplayBatch& batch) { return batch.component == "wheel"; }, wheels);
        require(!skirts.empty() && !shells.empty() && !wheels.empty(), "side-skirt audit is missing skirt, shell or wheel triangles");
        if (!electric) {
            liveSkirts = skirts;
            liveShells = shells;
            liveWheels = wheels;
        }
        for (const double sign : {-1., 1.}) {
            const auto measured = measureSkirtSide(skirts, shells, wheels, sign);
            require(measured.reason.empty(), measured.reason);
            if (!first)
                report << ',';
            first = false;
            report << "{\"electric\":" << (electric ? "true" : "false") << ",\"sign\":" << sign
                   << ",\"outer\":" << measured.outer << ",\"reversed\":" << measured.reversed
                   << ",\"inverted\":" << measured.inverted << ",\"overlapFaces\":" << measured.overlapFaces
                   << ",\"overlapSamples\":" << measured.overlapSamples << ",\"minGapM\":" << measured.minGap
                   << ",\"frontWheelSepX\":" << measured.frontWheelSepX << ",\"rearWheelSepX\":" << measured.rearWheelSepX
                   << ",\"witness\":[" << measured.witness.x << ',' << measured.witness.y << ',' << measured.witness.z << "]}";
            std::cout << "side-skirt electric=" << electric << " sign=" << sign << " outer=" << measured.outer
                      << " inverted=" << measured.inverted << " minGapM=" << measured.minGap
                      << " frontWheelSepX=" << measured.frontWheelSepX << " rearWheelSepX=" << measured.rearWheelSepX << "\n";
        }
        auto mirrored = request;
        mirrored.alternatePaint = true;
        const auto paintB = studioDisplayPayload(makeStudioDisplay(mirrored), mirrored);
        const auto paintA = studioDisplayPayload(packet, request);
        require(paintA.binary == paintB.binary, "appearance B changed side-skirt geometry bytes");
    }
    auto shifted = liveSkirts;
    for (auto& tri : shifted)
        for (auto& p : tri)
            p.x += 4;
    require(measureSkirtSide(shifted, liveShells, liveWheels, 1).reason == "side-skirt has no usable shell overlap",
            "shifted side-skirt did not fail overlap");
    auto flipped = liveSkirts;
    bool flippedOne = false;
    for (auto& tri : flipped) {
        if (skirtOnSide(tri, -1) && skirtFaceNormal(tri).y < -0.90) {
            std::swap(tri[1], tri[2]);
            flippedOne = true;
            break;
        }
    }
    require(flippedOne, "no right-side front face was available to flip");
    require(measureSkirtSide(flipped, liveShells, liveWheels, -1).reason == "visible side-skirt face is reversed", "reversed side-skirt face still passed");
    auto buried = liveSkirts;
    for (auto& tri : buried)
        for (auto& p : tri)
            p.y -= 0.01 * (p.y >= 0 ? 1 : -1);
    require(measureSkirtSide(buried, liveShells, liveWheels, 1).reason == "visible side-skirt still sits inside the shell", "shell-penetrating side-skirt still passed");
    std::vector<std::array<Vec, 3>> rearOnly;
    for (const auto& wheel : liveWheels) {
        const Vec c = (wheel[0] + wheel[1] + wheel[2]) * (1.0 / 3.0);
        if (c.x < 0)
            rearOnly.push_back(wheel);
    }
    require(!rearOnly.empty(), "rear wheel triangles missing from the live packet");
    const auto missingFront = measureSkirtSide(liveSkirts, liveShells, rearOnly, 1);
    require(missingFront.reason == "side-skirt X interval is not separated from a wheel", "missing front wheel still passed");
    require(std::isfinite(missingFront.rearWheelSepX), "missing front wheel produced a non-finite rear separation");
    int transitions = 0;
    for (const auto& tri : liveSkirts) {
        if (!skirtOnSide(tri, 1))
            continue;
        const double ny = std::abs(skirtFaceNormal(tri).y);
        if (ny > 0.25 && ny <= 0.90)
            ++transitions;
    }
    require(transitions > 0, "side-skirt transition faces disappeared");
    const auto mountReason = [&](const std::vector<std::array<Vec, 3>>& skirts, double sign) {
        std::map<std::pair<WeldKey, WeldKey>, int> undirected;
        std::map<std::pair<WeldKey, WeldKey>, int> directed;
        const auto ordered = [](WeldKey a, WeldKey b) { return b < a ? std::pair<WeldKey, WeldKey>{b, a} : std::pair<WeldKey, WeldKey>{a, b}; };
        for (const auto& tri : skirts) {
            if (!skirtOnSide(tri, sign))
                continue;
            WeldKey k[3]{weldKey(tri[0]), weldKey(tri[1]), weldKey(tri[2])};
            for (int e = 0; e < 3; ++e) {
                const auto a = k[e], b = k[(e + 1) % 3];
                ++undirected[ordered(a, b)];
                ++directed[{a, b}];
            }
        }
        std::map<WeldKey, int> degree;
        int boundary = 0;
        for (const auto& edge : undirected) {
            if (edge.second > 2)
                return std::string("side-skirt has a non-manifold edge");
            if (edge.second == 2) {
                const auto a = edge.first.first, b = edge.first.second;
                if (directed[{a, b}] != 1 || directed[{b, a}] != 1)
                    return std::string("side-skirt shared edge is not opposite");
            }
            if (edge.second == 1) {
                ++boundary;
                ++degree[edge.first.first];
                ++degree[edge.first.second];
            }
        }
        if (boundary == 0)
            return std::string("side-skirt mount boundary is missing");
        for (const auto& point : degree)
            if (point.second != 2)
                return std::string("side-skirt mount boundary is not a closed loop");
        return std::string();
    };
    for (const auto curve : {DesignCurve::A, DesignCurve::B}) {
        StudioDisplayRequest request;
        request.surface = DisplaySurface::ModelStudio;
        request.presentation = DisplayPresentation::Design;
        request.designCurve = curve;
        request.effects = false;
        request.crankRadians = 0;
        std::vector<std::array<Vec, 3>> skirts;
        collectTriangles(makeStudioDisplay(request), [](const DisplayBatch& batch) { return batch.materialPart.find("side-skirt") != std::string::npos; }, skirts);
        for (const double sign : {-1., 1.})
            require(mountReason(skirts, sign).empty(), mountReason(skirts, sign));
        if (curve == DesignCurve::A) {
            bool caught = false;
            for (std::size_t drop = 0; drop < skirts.size() && !caught; ++drop) {
                auto opened = skirts;
                opened.erase(opened.begin() + static_cast<std::ptrdiff_t>(drop));
                if (mountReason(opened, 1) == "side-skirt mount boundary is not a closed loop")
                    caught = true;
            }
            require(caught, "removing one skirt triangle did not open the mount loop");
        }
    }
    report << "]}";
    write(root / "side-skirt.json", report.str());
}
} // namespace
struct PillarHit {
    double dist = 1e9;
    std::string component, part;
    Vec point{};
    bool opaque = false;
};
PillarHit firstPillarHit(const DisplayPacket& packet, Vec eye, Vec dir, bool dropLeft, bool dropRight, bool dropMiddle) {
    PillarHit hit;
    for (const auto& batch : packet) {
        if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        if (!batch.visible || batch.style.rgba.a < 0.05f)
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            const Vec a = displayPoint(batch.matrix, batch.vertices[ids[i]].position);
            const Vec b = displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position);
            const Vec c = displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position);
            const Vec mid = (a + b + c) * (1. / 3.);
            const bool inBand = mid.x > 0.34 && mid.x < 0.70 && std::abs(mid.y) > 0.58 && std::abs(mid.y) < 0.76;
            if (inBand && batch.component != "glass") {
                if (dropLeft && mid.y > 0)
                    continue;
                if (dropRight && mid.y < 0)
                    continue;
                if (dropMiddle && mid.x > 0.39 && mid.x < 0.45)
                    continue;
            }
            double dist = 0;
            if (!rayTriangle(eye, dir, a, b, c, dist) || dist >= hit.dist)
                continue;
            hit.dist = dist;
            hit.component = batch.component;
            hit.part = batch.materialPart;
            hit.point = eye + dir * dist;
            hit.opaque = !batch.style.blend && batch.style.rgba.a >= 0.99f;
        }
    }
    return hit;
}
int glassComponent(const std::vector<std::array<Vec, 3>>& glass, Vec sample) {
    const auto key = [](Vec p) {
        return std::tuple<long long, long long, long long>{std::llround(p.x * 1e9), std::llround(p.y * 1e9), std::llround(p.z * 1e9)};
    };
    std::map<std::pair<std::tuple<long long, long long, long long>, std::tuple<long long, long long, long long>>, std::vector<int>> edges;
    int best = -1;
    double bestD = 1e9;
    for (int i = 0; i < static_cast<int>(glass.size()); ++i) {
        const Vec c = (glass[i][0] + glass[i][1] + glass[i][2]) * (1.0 / 3.0);
        const double d = distance(c, sample);
        if (d < bestD) {
            bestD = d;
            best = i;
        }
        for (int e = 0; e < 3; ++e) {
            auto a = key(glass[i][e]), b = key(glass[i][(e + 1) % 3]);
            if (b < a)
                std::swap(a, b);
            edges[{a, b}].push_back(i);
        }
    }
    std::vector<int> parent(glass.size());
    std::iota(parent.begin(), parent.end(), 0);
    const auto find = [&](int v) {
        while (parent[v] != v)
            v = parent[v] = parent[parent[v]];
        return v;
    };
    for (const auto& edge : edges)
        for (std::size_t k = 1; k < edge.second.size(); ++k)
            parent[find(edge.second[k])] = find(edge.second[0]);
    require(best >= 0, "glass sample is missing");
    return find(best);
}
int countOpaquePillarHits(const DisplayPacket& packet, DesignCurve curve, double sign, bool dropLeft, bool dropRight, bool dropMiddle) {
    const Vec eye{1.86, sign * 2.32, 1.55};
    int opaque = 0;
    for (double x : {0.37, 0.395, 0.42, 0.445, 0.47}) {
        for (double t : {0.735, 0.755, 0.770}) {
            const Vec target = designTop(curve, x, sign * t);
            const auto hit = firstPillarHit(packet, eye, unit(target - eye), dropLeft, dropRight, dropMiddle);
            if (hit.dist < 1e8 && hit.component == "body-shell" && hit.opaque)
                ++opaque;
        }
    }
    return opaque;
}
Vec designTopNormalFd(DesignCurve curve, double x, double t) {
    const double h = 1e-4;
    const Vec dx = designTop(curve, x + h, t) - designTop(curve, x - h, t);
    const Vec dt = designTop(curve, x, t + h) - designTop(curve, x, t - h);
    Vec n = unit(cross(dx, dt));
    if (n.z < 0)
        n = n * -1;
    return n;
}
struct InnerLayerAudit {
    int expected = 0, exterior = 0, interior = 0, thick = 0, oriented = 0;
    bool passed() const { return expected > 0 && exterior == expected && interior == expected && thick == expected && oriented == expected; }
};
InnerLayerAudit auditInnerLayer(const std::vector<RoundTri>& shell, DesignCurve curve, double sign) {
    InnerLayerAudit out;
    for (double x = 0.40; x <= 0.78 + 1e-9; x += 0.02) {
        for (double t : {0.742, 0.755, 0.768}) {
            ++out.expected;
            const Vec p = designTop(curve, x, sign * t);
            const Vec n = designTopNormalFd(curve, x, sign * t);
            const Vec origin = p + n * .002;
            const Vec dir = n * -1;
            const auto nearest = [&](double after) {
                double best = 1e9;
                const RoundTri* face = nullptr;
                for (const auto& tri : shell) {
                    double dist = 0;
                    if (rayTriangle(origin, dir, tri.a, tri.b, tri.c, dist) && dist > after && dist < best) {
                        best = dist;
                        face = &tri;
                    }
                }
                return std::pair{best, face};
            };
            const auto [outerDepth, outer] = nearest(0);
            // An installed chord can sit more than 2 mm below the analytic locator.
            // Search the mounting envelope and check the layer separation independently.
            if (!outer || outerDepth >= .006)
                continue;
            ++out.exterior;
            const auto [innerDepth, inner] = nearest(outerDepth + 1e-5);
            if (!inner)
                continue;
            ++out.interior;
            const double thickness = innerDepth - outerDepth;
            if (thickness > .0034 && thickness < .0048)
                ++out.thick;
            if (dot(cross(outer->b - outer->a, outer->c - outer->a), n) > 0 &&
                dot(cross(inner->b - inner->a, inner->c - inner->a), n) < 0)
                ++out.oriented;
        }
    }
    return out;
}
using WindowEdge = std::array<Vec, 2>;
struct WindowEdgeUse {
    WindowEdge edge;
    int forward = 0, reverse = 0;
    int count() const { return forward + reverse; }
};
using WindowEdges = std::map<std::pair<WeldKey, WeldKey>, WindowEdgeUse>;

WindowEdges windowEdges(const std::vector<RoundTri>& faces) {
    WindowEdges edges;
    for (const auto& face : faces) {
        const Vec points[]{face.a, face.b, face.c};
        for (int i = 0; i < 3; ++i) {
            const Vec a = points[i], b = points[(i + 1) % 3];
            const auto ka = weldKey(a), kb = weldKey(b);
            if (ka == kb)
                continue;
            if (ka < kb) {
                auto& use = edges[{ka, kb}];
                use.edge = {a, b};
                ++use.forward;
            } else {
                auto& use = edges[{kb, ka}];
                use.edge = {b, a};
                ++use.reverse;
            }
        }
    }
    return edges;
}

constexpr double windowWeld = 1e-9;

std::optional<std::pair<double, double>> windowEdgeInterval(const WindowEdge& rim, const WindowEdge& landing) {
    const double length = distance(rim[0], rim[1]);
    const Vec axis = (rim[1] - rim[0]) * (1. / length);
    const Vec a = landing[0] - rim[0], b = landing[1] - rim[0];
    const double s = dot(a, axis), t = dot(b, axis);
    const double lo = std::min(s, t), hi = std::max(s, t);
    if (lo < -windowWeld || hi > length + windowWeld ||
        distance(a, axis * s) > windowWeld || distance(b, axis * t) > windowWeld)
        return std::nullopt;
    return std::pair{lo, hi};
}

bool coversWindowEdge(const WindowEdge& rim, const std::vector<WindowEdge>& landing) {
    const double length = distance(rim[0], rim[1]);
    if (length <= windowWeld)
        return true;
    std::vector<std::pair<double, double>> coverage;
    for (const auto& edge : landing)
        if (const auto interval = windowEdgeInterval(rim, edge))
            coverage.push_back(*interval);
    std::sort(coverage.begin(), coverage.end());
    double end = 0;
    for (const auto& [lo, hi] : coverage) {
        if (lo > end + windowWeld)
            break;
        end = std::max(end, hi);
        if (end >= length - windowWeld)
            return true;
    }
    return false;
}

bool frontSealRegion(Vec p, double sign) {
    return p.x >= .19 && p.x <= .97 && sign * p.y >= .52 && sign * p.y <= .90 && p.z >= .90 && p.z <= 1.38;
}

Vec outwardAt(DesignCurve curve, Vec p) {
    return designTopNormalFd(curve, p.x, std::clamp(p.y / designWidth(curve, p.x), -1., 1.));
}

double windowFacing(const RoundTri& face, DesignCurve curve) {
    const Vec center = (face.a + face.b + face.c) * (1. / 3.);
    return dot(unit(cross(face.b - face.a, face.c - face.a)), outwardAt(curve, center));
}

const DisplayBatch* roofSkinBatch(const DisplayPacket& packet) {
    const Vec origin{.12, .04, 2.};
    const Vec inward{0, 0, -1};
    double nearest = std::numeric_limits<double>::infinity();
    const DisplayBatch* skin = nullptr;
    for (const auto& batch : packet) {
        if (!batch.visible || batch.component != "body-shell")
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            const Vec a = displayPoint(batch.matrix, batch.vertices[ids[i]].position);
            const Vec b = displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position);
            const Vec c = displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position);
            double hit = 0;
            if (rayTriangle(origin, inward, a, b, c, hit) && hit < nearest) {
                nearest = hit;
                skin = &batch;
            }
        }
    }
    return skin;
}

std::pair<std::vector<RoundTri>, std::vector<RoundTri>> windowShellLayers(const DisplayPacket& packet, DesignCurve curve) {
    const auto* roof = roofSkinBatch(packet);
    require(roof != nullptr, "outer roof panel is missing");
    auto exterior = roundTriangles(packet, [&](const DisplayBatch& batch) { return &batch == roof; });
    const auto roofEdges = windowEdges(exterior);
    const auto joinsRoof = [&](const RoundTri& face) {
        const Vec points[]{face.a, face.b, face.c};
        if (windowFacing(face, curve) <= .5)
            return false;
        for (int i = 0; i < 3; ++i) {
            const Vec a = points[i], b = points[(i + 1) % 3];
            const Vec mid = (a + b) * .5;
            if (!frontSealRegion(mid, mid.y < 0 ? -1. : 1.))
                continue;
            const auto ka = weldKey(a), kb = weldKey(b);
            const auto join = roofEdges.find(std::minmax(ka, kb));
            if (join != roofEdges.end() && join->second.count() == 1 &&
                (ka < kb ? join->second.reverse : join->second.forward) == 1)
                return true;
        }
        return false;
    };
    std::vector<RoundTri> backing;
    for (const auto& batch : packet) {
        if (&batch == roof || !batch.visible || batch.component != "body-shell")
            continue;
        const auto faces = roundTriangles(packet, [&](const DisplayBatch& candidate) { return &candidate == &batch; });
        // Only groups directly joining the seed's exterior opening are eligible.
        // Following their own open edges in turn would also pick up the return.
        const bool extendsRoof = batch.materialPart == roof->materialPart && std::any_of(faces.begin(), faces.end(), joinsRoof);
        auto& layer = extendsRoof ? exterior : backing;
        layer.insert(layer.end(), faces.begin(), faces.end());
    }
    return {std::move(exterior), std::move(backing)};
}

std::vector<WindowEdge> exteriorWindowRim(const std::vector<RoundTri>& exterior) {
    std::vector<WindowEdge> rim;
    for (const auto& [key, use] : windowEdges(exterior))
        if (use.count() == 1)
            rim.push_back(use.forward == 1 ? use.edge : WindowEdge{use.edge[1], use.edge[0]});
    return rim;
}

std::vector<WindowEdge> installedWindowRim(const std::vector<WindowEdge>& rim, bool windshieldOnly) {
    std::map<WeldKey, std::vector<std::size_t>> incident;
    for (std::size_t i = 0; i < rim.size(); ++i)
        for (const auto p : rim[i])
            incident[weldKey(p)].push_back(i);

    std::vector<std::size_t> connected;
    std::vector<bool> visited(rim.size());
    const auto enqueue = [&](std::size_t i) {
        if (!visited[i]) {
            visited[i] = true;
            connected.push_back(i);
        }
    };
    for (std::size_t i = 0; i < rim.size(); ++i) {
        const Vec mid = (rim[i][0] + rim[i][1]) * .5;
        const auto atRoofCenter = [](Vec p) { return p.x > .33 && p.x < .39 && std::abs(p.y) < .08 && p.z > 1.25; };
        const bool windshield = atRoofCenter(rim[i][0]) || atRoofCenter(rim[i][1]);
        const bool frontSide = mid.x > .20 && mid.x < .27 && std::abs(mid.y) > .66 && mid.z > 1.20;
        if (windshield || (!windshieldOnly && frontSide))
            enqueue(i);
    }
    // Follow the installed perimeter from the roof-crossing windshield edge
    // and the forward side-window rails. Small unrelated loops in the shell
    // cannot stand in for either of these mounting boundaries.
    for (std::size_t i = 0; i < connected.size(); ++i)
        for (const auto p : rim[connected[i]])
            for (const auto neighbor : incident.at(weldKey(p)))
                enqueue(neighbor);
    std::vector<WindowEdge> out;
    for (const auto i : connected)
        out.push_back(rim[i]);
    return out;
}

std::vector<WindowEdge> windowSegments(const std::vector<RoundTri>& faces) {
    std::vector<WindowEdge> out;
    for (const auto& [key, use] : windowEdges(faces))
        out.push_back(use.edge);
    return out;
}

struct SealJoinAudit {
    int candidates = 0, misses = 0;
    bool passed() const { return candidates > 0 && misses == 0; }
};

double pointWindowTriangleDistance(Vec p, const RoundTri& face) {
    const Vec points[]{face.a, face.b, face.c};
    const Vec n = unit(cross(face.b - face.a, face.c - face.a));
    bool inside = !face.degen;
    double edgeDistance = std::numeric_limits<double>::infinity();
    for (int i = 0; i < 3; ++i) {
        const Vec a = points[i], edge = points[(i + 1) % 3] - a;
        const double length2 = dot(edge, edge);
        const double t = length2 > 0 ? std::clamp(dot(p - a, edge) / length2, 0., 1.) : 0.;
        edgeDistance = std::min(edgeDistance, distance(p, a + edge * t));
        inside &= dot(cross(edge, p - a), n) >= 0;
    }
    return inside ? std::abs(dot(p - face.a, n)) : edgeDistance;
}

std::vector<std::vector<WindowEdge>> mirrorEndLoops(const std::vector<RoundTri>& stalk) {
    std::map<WeldKey, WindowEdge> outgoing;
    for (const auto& edge : exteriorWindowRim(stalk))
        if (!outgoing.emplace(weldKey(edge[0]), edge).second)
            return {};
    std::vector<std::vector<WindowEdge>> loops;
    while (!outgoing.empty()) {
        const auto start = outgoing.begin()->first;
        auto key = start;
        auto& loop = loops.emplace_back();
        do {
            const auto next = outgoing.find(key);
            if (next == outgoing.end())
                return {};
            loop.push_back(next->second);
            key = weldKey(next->second[1]);
            outgoing.erase(next);
        } while (!(key == start));
    }
    return loops;
}

double mirrorSectionArea(const std::vector<RoundTri>& stalk, Vec center, Vec axis) {
    double twiceArea = 0;
    for (const auto& face : stalk) {
        const Vec points[]{face.a, face.b, face.c};
        Vec enter{}, exit{};
        int cuts = 0;
        for (int i = 0; i < 3; ++i) {
            const Vec a = points[i] - center, b = points[(i + 1) % 3] - center;
            const double da = dot(a, axis), db = dot(b, axis);
            if ((da <= 0) == (db <= 0))
                continue;
            (da <= 0 ? exit : enter) = a + (b - a) * (da / (da - db));
            ++cuts;
        }
        if (cuts == 2)
            twiceArea += dot(axis, cross(enter, exit));
    }
    return std::abs(twiceArea) * .5;
}

void auditMirrorFit(const std::filesystem::path& root, const DisplayPacket& packet) {
    const auto exterior = windowShellLayers(packet, DesignCurve::A).first;
    std::ostringstream report, failures;
    report << std::setprecision(8);
    const auto check = [&](bool pass, std::string_view side, std::string_view label) {
        if (!pass)
            failures << side << ": " << label << '\n';
    };
    for (const double sign : {1., -1.}) {
        const std::string_view side = sign > 0 ? "left" : "right";
        const auto facesOf = [&](std::string_view part) {
            auto faces = roundTriangles(packet, [&](const DisplayBatch& b) { return b.visible && b.materialPart.ends_with(part); });
            std::erase_if(faces, [&](const RoundTri& f) { return f.degen || (f.a.y + f.b.y + f.c.y) * sign <= 0; });
            return faces;
        };
        const auto stalk = facesOf("/mirror-stalk"), housing = facesOf("/mirror-shell");
        auto loops = mirrorEndLoops(stalk);
        report << side << " endLoops=" << loops.size() << '\n';
        check(loops.size() == 2 && meshComponents(stalk) == 1, side, "mirror support must connect two closed end loops");
        if (loops.size() == 2) {
            const auto centerOf = [](const auto& loop) {
                Vec center{};
                double perimeter = 0;
                for (const auto& [a, b] : loop) {
                    const double length = distance(a, b);
                    center = center + (a + b) * (.5 * length);
                    perimeter += length;
                }
                return center * (1. / perimeter);
            };
            if ((centerOf(loops[0]).y - centerOf(loops[1]).y) * sign > 0)
                std::swap(loops[0], loops[1]);
            const auto& foot = loops[0];
            const auto& collar = loops[1];
            const Vec from = centerOf(foot), to = centerOf(collar), axis = unit(to - from);
            const double length = distance(from, to);
            const auto areaOf = [&](const auto& loop, Vec center) {
                Vec twiceArea{};
                for (const auto& [a, b] : loop)
                    twiceArea = twiceArea + cross(a - center, b - center);
                return .5 * distance(twiceArea, Vec{});
            };
            const double footArea = areaOf(foot, from), collarArea = areaOf(collar, to);
            const double early = mirrorSectionArea(stalk, from + axis * (.25 * length), axis);
            const double middle = mirrorSectionArea(stalk, from + axis * (.50 * length), axis);
            const double late = mirrorSectionArea(stalk, from + axis * (.75 * length), axis);
            const double waist = std::min({early, middle, late});
            report << side << " supportLengthM=" << length << " rootAreaM2=" << footArea << " quarterAreaM2=" << early
                   << " midAreaM2=" << middle << " threeQuarterAreaM2=" << late << " collarAreaM2=" << collarArea << '\n';
            // A thickened version of the former 0.36 m rod still fails the length gate.
            check(length > .04 && length < .30, side, "mirror support still spans a long stretch of the door");
            check(footArea > .0008 && footArea > 1.35 * collarArea && early > waist * 1.10 && waist > .0001,
                  side, "mirror support lacks a broad root and a narrower waist");

            // Measure contact against the installed exterior triangles. The rim's
            // segments can bridge shallow chords between points on the skin.
            const auto footContact = [&](Vec offset) {
                double worst = 0;
                std::array<bool, 4> seatedQuarters{};
                const double perimeter = std::accumulate(foot.begin(), foot.end(), 0., [](double length, const WindowEdge& edge) {
                    return length + distance(edge[0], edge[1]);
                });
                double walked = 0;
                for (const auto& [a, b] : foot) {
                    const int quarter = std::min(3, static_cast<int>(4 * walked / perimeter));
                    for (const double t : {0., .25, .5, .75}) {
                        const Vec p = a + (b - a) * t + offset;
                        double nearest = std::numeric_limits<double>::infinity();
                        for (const auto& face : exterior)
                            nearest = std::min(nearest, pointWindowTriangleDistance(p, face));
                        worst = std::max(worst, nearest);
                        if (t == 0. && nearest < .00005)
                            seatedQuarters[quarter] = true;
                    }
                    walked += distance(a, b);
                }
                return std::pair{worst, std::count(seatedQuarters.begin(), seatedQuarters.end(), true)};
            };
            const auto housingEdges = windowEdges(housing);
            int unseatedCollarEdges = 0;
            for (const auto& [a, b] : collar) {
                const auto found = housingEdges.find(std::minmax(weldKey(a), weldKey(b)));
                unseatedCollarEdges += found == housingEdges.end() || found->second.count() != 1;
            }
            const auto [gap, seatedQuarters] = footContact(Vec{});
            const int bodyCrossings = strictPairsBetween(stalk, exterior, .08);
            const int housingCrossings = strictPairsBetween(stalk, housing, .12);
            report << side << " rootSkinGapM=" << gap << " rootSeatedQuarters=" << seatedQuarters << " collarUnseatedEdges=" << unseatedCollarEdges << " bodyCrossings="
                   << bodyCrossings << " housingCrossings=" << housingCrossings << '\n';
            constexpr double seatingTolerance = .0005;
            check(gap < seatingTolerance && seatedQuarters == 4, side, "mirror root is detached from the outer door skin");
            check(unseatedCollarEdges == 0, side, "mirror collar does not share its rim with the housing");
            check(bodyCrossings == 0 && housingCrossings == 0, side, "mirror support crosses the door skin or the housing");

            const Vec shift{0., .020 * sign, 0.};
            auto throughSkin = stalk;
            for (auto& face : throughSkin)
                for (Vec* p : {&face.a, &face.b, &face.c})
                    *p = *p - shift;
            const auto [liftedGap, liftedQuarters] = footContact(Vec{0., .001 * sign, 0.});
            const int piercing = strictPairsBetween(throughSkin, exterior, .08);
            report << side << " liftedRootGapM=" << liftedGap << " liftedRootSeatedQuarters=" << liftedQuarters << " pressedRootCrossings=" << piercing << '\n';
            check(liftedGap >= seatingTolerance && liftedQuarters == 0, side, "detached-root mutation escaped the seating check");
            check(piercing > 0, side, "pressed-root mutation escaped the strict intersection check");
        }

        const Vec datum{.50, sign * 1.055, 1.055};
        const Vec glassNormal = unit(Vec{0, .38, 1.16} - datum);
        const Vec noseAxis = glassNormal * -1.;
        const auto depth = [&](Vec p) { return dot(p - datum, noseAxis); };
        double tip = -1.;
        for (const auto& face : housing)
            tip = std::max({tip, depth(face.a), depth(face.b), depth(face.c)});
        double tipFaceDot = 1., sharedNormalDot = 1., lensCenterNormalDot = 1.;
        int shared = 0, lensCenterSamples = 0;
        std::map<WeldKey, Vec> noseNormals;
        for (const auto& face : housing)
            if (std::max({depth(face.a), depth(face.b), depth(face.c)}) >= tip - 1e-8)
                tipFaceDot = std::min(tipFaceDot, dot(unit(cross(face.b - face.a, face.c - face.a)), noseAxis));
        for (const auto& batch : packet) {
            const bool lens = batch.materialPart.ends_with("/mirror-lens");
            if (!batch.visible || (!lens && !batch.materialPart.ends_with("/mirror-shell")))
                continue;
            for (const auto id : studioDisplayIndices(batch)) {
                const auto& vertex = batch.vertices[id];
                const Vec p = displayPoint(batch.matrix, vertex.position);
                if (p.y * sign <= 0)
                    continue;
                const Vec n = unit(inverseTransposeNormal(batch.matrix, vertex.normal));
                if (lens && distance(p, datum) < 1e-7) {
                    ++lensCenterSamples;
                    lensCenterNormalDot = std::min(lensCenterNormalDot, dot(n, glassNormal));
                }
                if (!lens && depth(p) >= tip - .015) {
                    const auto [it, inserted] = noseNormals.emplace(weldKey(p), n);
                    if (!inserted) {
                        ++shared;
                        sharedNormalDot = std::min(sharedNormalDot, dot(it->second, n));
                    }
                }
            }
        }
        const int windingConflicts = sameDirectionSharedEdges(housing);
        const auto reversedFaces = std::count_if(housing.begin(), housing.end(), [](const RoundTri& face) { return face.wound; });
        auto flippedNose = housing;
        const auto noseFace = std::max_element(flippedNose.begin(), flippedNose.end(), [&](const RoundTri& a, const RoundTri& b) {
            return depth((a.a + a.b + a.c) * (1. / 3.)) < depth((b.a + b.b + b.c) * (1. / 3.));
        });
        int flippedConflicts = 0;
        if (noseFace != flippedNose.end()) {
            std::swap(noseFace->b, noseFace->c);
            flippedConflicts = sameDirectionSharedEdges(flippedNose);
        }
        report << side << " housingWindingConflicts=" << windingConflicts << " housingReversedFaces=" << reversedFaces
               << " flippedNoseConflicts=" << flippedConflicts << '\n';
        check(windingConflicts == 0 && reversedFaces == 0, side, "mirror housing has reversed winding");
        check(flippedConflicts > windingConflicts, side, "flipped-nose mutation escaped the shared-edge winding check");
        report << side << " noseDepthM=" << tip << " tipFaceDot=" << tipFaceDot << " sharedNoseSamples=" << shared
               << " sharedNoseNormalDot=" << sharedNormalDot << " lensCenterSamples=" << lensCenterSamples << " lensCenterNormalDot=" << lensCenterNormalDot << '\n';
        check(tip > .04 && tipFaceDot > .90 && shared > 0 && sharedNormalDot > .999,
              side, "mirror nose still has a conical tip or discontinuous display normals");
        check(lensCenterSamples > 0 && lensCenterNormalDot > .999, side, "mirror lens center or optical axis moved");
    }
    report << failures.str();
    write(root / "mirror-fit.log", report.str());
    std::cout << report.str();
    require(failures.str().empty(), "mirror fit regression; see mirror-fit.log");
}

double maxSampledSealGap(const std::vector<WindowEdge>& rim, const std::vector<RoundTri>& seal, double sign) {
    // Keep the old quarter-point proximity measurement alongside exact seating.
    double worst = 0;
    for (const auto& edge : rim) {
        if (!frontSealRegion(edge[0], sign) || !frontSealRegion(edge[1], sign))
            continue;
        for (const double t : {0., .25, .5, .75, 1.}) {
            const Vec p = edge[0] * (1. - t) + edge[1] * t;
            double nearest = std::numeric_limits<double>::infinity();
            for (const auto& face : seal)
                nearest = std::min(nearest, pointWindowTriangleDistance(p, face));
            worst = std::max(worst, nearest);
        }
    }
    return worst;
}

SealJoinAudit auditSealLanding(const std::vector<WindowEdge>& rim, const std::vector<WindowEdge>& landing, double sign) {
    SealJoinAudit out;
    for (const auto& edge : rim) {
        if (!frontSealRegion(edge[0], sign) || !frontSealRegion(edge[1], sign))
            continue;
        ++out.candidates;
        if (!coversWindowEdge(edge, landing))
            ++out.misses;
    }
    return out;
}

bool frontChamferSpan(const WindowEdge& edge, double sign) {
    return frontSealRegion((edge[0] + edge[1]) * .5, sign);
}

struct ChamferAudit {
    int spans = 0, tooNarrow = 0;
    double minimumWidth = std::numeric_limits<double>::infinity();
    std::optional<WindowEdge> narrowest;
    bool passed() const { return spans > 0 && tooNarrow == 0; }
};

ChamferAudit auditChamfer(const std::vector<WindowEdge>& rim, const std::vector<RoundTri>& exterior, const std::vector<RoundTri>& inner, double sign) {
    std::set<WeldKey> rimStations;
    std::map<std::pair<WeldKey, WeldKey>, std::optional<Vec>> backing;
    for (const auto& edge : rim) {
        rimStations.insert(weldKey(edge[0]));
        rimStations.insert(weldKey(edge[1]));
        if (frontChamferSpan(edge, sign))
            backing.emplace(std::minmax(weldKey(edge[0]), weldKey(edge[1])), std::nullopt);
    }
    std::map<WeldKey, std::pair<double, Vec>> shoulders;
    std::map<WeldKey, std::pair<double, Vec>> bottoms;
    const auto rememberNearest = [](auto& neighbors, WeldKey station, Vec p, Vec neighbor) {
        const double length = distance(p, neighbor);
        auto [where, inserted] = neighbors.try_emplace(station, length, neighbor);
        if (!inserted && length < where->second.first)
            where->second = {length, neighbor};
    };
    for (const auto& face : exterior) {
        const Vec points[]{face.a, face.b, face.c};
        const WeldKey keys[]{weldKey(face.a), weldKey(face.b), weldKey(face.c)};
        for (int i = 0; i < 3; ++i) {
            if (!rimStations.contains(keys[i]))
                continue;
            const Vec p = points[i];
            for (const int j : {(i + 1) % 3, (i + 2) % 3}) {
                const double length = distance(p, points[j]);
                if (rimStations.contains(keys[j]) || length > .0025)
                    continue;
                rememberNearest(shoulders, keys[i], p, points[j]);
            }
        }
    }
    for (const auto& face : inner) {
        const Vec points[]{face.a, face.b, face.c};
        const WeldKey keys[]{weldKey(face.a), weldKey(face.b), weldKey(face.c)};
        for (int i = 0; i < 3; ++i) {
            if (!rimStations.contains(keys[i]))
                continue;
            for (const int j : {(i + 1) % 3, (i + 2) % 3})
                if (!rimStations.contains(keys[j]))
                    rememberNearest(bottoms, keys[i], points[i], points[j]);
            const auto edge = backing.find(std::minmax(keys[i], keys[(i + 1) % 3]));
            if (edge != backing.end())
                edge->second = points[(i + 2) % 3];
        }
    }
    ChamferAudit out;
    for (const auto& edge : rim) {
        const auto a = weldKey(edge[0]), b = weldKey(edge[1]);
        const auto wall = backing.find(std::minmax(a, b));
        if (wall == backing.end() || !wall->second)
            continue;
        ++out.spans;
        const auto widthAt = [&](WeldKey station, Vec p) {
            const auto shoulder = shoulders.find(station);
            const auto bottom = bottoms.find(station);
            if (shoulder == shoulders.end() || bottom == bottoms.end())
                return 0.;
            const Vec across = unit(cross(edge[1] - edge[0], bottom->second.second - p));
            return std::abs(dot(shoulder->second.second - p, across));
        };
        const double width = std::min(widthAt(a, edge[0]), widthAt(b, edge[1]));
        if (width < out.minimumWidth) {
            out.minimumWidth = width;
            out.narrowest = edge;
        }
        if (width < .0005)
            ++out.tooNarrow;
    }
    return out;
}

bool frontReturnRegion(Vec p, double sign) {
    return p.x >= .21 && p.x <= .97 && sign * p.y >= .52 && sign * p.y <= .82 && p.z >= .92 && p.z <= 1.38;
}

struct ReturnTopologyAudit {
    int forks = 0, reversed = 0, cracks = 0;
    bool passed() const { return forks == 0 && reversed == 0 && cracks == 0; }
};

struct WindowFaceOverlap {
    int crossing = 0, coplanar = 0;
};

WindowFaceOverlap windowSelfOverlap(const std::vector<RoundTri>& faces) {
    std::vector<TriBox> bounds;
    for (const auto& face : faces)
        bounds.push_back(triBox(face));
    WindowFaceOverlap out;
    for (std::size_t i = 0; i < faces.size(); ++i) {
        if (faces[i].degen)
            continue;
        for (std::size_t j = i + 1; j < faces.size(); ++j) {
            if (faces[j].degen || !boxesOverlap(bounds[i], bounds[j]))
                continue;
            if (strictOverlapLength(faces[i], faces[j]) > 1e-8)
                ++out.crossing;
            else if (coplanarOverlapArea(faces[i], faces[j]) > 1e-12)
                ++out.coplanar;
        }
    }
    return out;
}

ReturnTopologyAudit auditReturnTopology(const WindowEdges& shell, const WindowEdges& backing, const std::vector<WindowEdge>& rim, const std::vector<WindowEdge>& landing, double sign) {
    ReturnTopologyAudit out;
    for (const auto& [key, use] : shell) {
        const Vec mid = (use.edge[0] + use.edge[1]) * .5;
        const bool mountedReturn = backing.contains(key) && frontSealRegion(mid, sign) && coversWindowEdge(use.edge, landing);
        if (!frontReturnRegion(mid, sign) && !mountedReturn)
            continue;
        if (use.count() > 2)
            ++out.forks;
        else if (use.count() == 2 && use.forward != 1)
            ++out.reversed;
        else if (use.count() == 1 && !coversWindowEdge(use.edge, rim))
            ++out.cracks;
    }
    return out;
}

bool windshieldUpperCorner(Vec p, double sign) {
    return p.x >= .31 && p.x <= .44 && sign * p.y >= .52 && sign * p.y < .66 && p.z >= 1.18;
}

struct WindowCornerView {
    Vec eye, forward, right, up;

    explicit WindowCornerView(double sign)
        : eye{1.86, sign * 2.32, 1.55}, forward(unit(Vec{.57, sign * .714, 1.148} - eye)),
          right(unit(cross(forward, {0, 0, 1}))), up(cross(right, forward)) {}

    Vec project(Vec p) const {
        const Vec d = p - eye;
        const double depth = dot(d, forward);
        return {dot(d, right) / depth, dot(d, up) / depth, 0};
    }
};

int detachedUpperGarnishRows(const std::vector<WindowEdge>& windshield, double sign, const std::vector<RoundTri>& shell, const std::vector<RoundTri>& pillar,
                             const std::vector<RoundTri>& seal, const std::vector<RoundTri>& frit, const std::vector<RoundTri>& glass) {
    const WindowCornerView view(sign);
    const double step = std::tan(14. * std::acos(-1.) / 180.) / 360.;
    const double margin = 8 * step;
    const auto project = [&](Vec p) {
        Vec q = view.project(p);
        q.x *= -sign;
        return q;
    };
    double west = 1, east = -1, south = 1, north = -1;
    for (const auto& edge : windshield)
        for (Vec p : edge)
            if (windshieldUpperCorner(p, sign)) {
                const Vec q = project(p);
                west = std::min(west, q.x);
                east = std::max(east, q.x);
                south = std::min(south, q.y);
                north = std::max(north, q.y);
            }
    require(east > west && north > south, "the installed windshield corner has no projection for the garnish check");
    enum class Cover { None,
                       Paint,
                       Pillar,
                       Window };
    struct Face {
        const RoundTri* tri;
        Cover cover;
        double west, east, south, north;
    };
    std::vector<Face> faces;
    const auto add = [&](const std::vector<RoundTri>& mesh, Cover cover) {
        for (const auto& tri : mesh) {
            const Vec a = project(tri.a), b = project(tri.b), c = project(tri.c);
            const Face f{&tri, cover, std::min({a.x, b.x, c.x}), std::max({a.x, b.x, c.x}),
                         std::min({a.y, b.y, c.y}), std::max({a.y, b.y, c.y})};
            if (f.west <= east + margin && f.east >= west - margin && f.south <= north + margin && f.north >= south - margin)
                faces.push_back(f);
        }
    };
    add(shell, Cover::Paint);
    add(pillar, Cover::Pillar);
    add(seal, Cover::Window);
    add(frit, Cover::Window);
    add(glass, Cover::Window);
    int detached = 0;
    // Sweep from roof paint toward the windshield at the review camera's ray spacing.
    for (double y = (std::floor((south - margin) / step) + .5) * step; y <= north + margin; y += step) {
        Cover previous = Cover::None;
        bool afterPillar = false;
        int paint = 0;
        for (double x = (std::floor((west - margin) / step) + .5) * step; x <= east + margin; x += step) {
            const Vec ray = unit(view.forward + view.right * (-sign * x) + view.up * y);
            double nearest = 1e9;
            Cover visible = Cover::None;
            for (const auto& f : faces) {
                if (x < f.west || x > f.east || y < f.south || y > f.north)
                    continue;
                const auto& t = *f.tri;
                double hit = 0;
                if (rayTriangle(view.eye, ray, t.a, t.b, t.c, hit) && hit < nearest) {
                    nearest = hit;
                    visible = f.cover;
                }
            }
            if (visible == Cover::Pillar && previous == Cover::Paint) {
                afterPillar = true;
                paint = 0;
            } else if (visible == Cover::Paint && afterPillar) {
                ++paint;
            } else if (visible == Cover::Window && afterPillar && paint >= 2) {
                ++detached;
                break;
            } else if (visible != Cover::Pillar) {
                afterPillar = false;
                paint = 0;
            }
            previous = visible;
        }
    }
    return detached;
}

struct WindowCornerAudit {
    int stations = 0, breaks = 0;
    double maxTurn = 0, maxProjectedTurn = 0, sweep = 0;
    bool passed() const {
        // Bound the sampled direction change through the rounded bend and its end joins.
        return stations > 0 && breaks == 0 && maxTurn <= 12 && maxProjectedTurn <= 12 && sweep >= 45;
    }
};

WindowCornerAudit auditUpperCorner(const std::vector<WindowEdge>& rim, double sign) {
    struct CornerStation {
        std::vector<Vec> into, out;
        Vec p;
    };
    std::map<WeldKey, CornerStation> stations;
    for (const auto& edge : rim) {
        auto& a = stations[weldKey(edge[0])];
        auto& b = stations[weldKey(edge[1])];
        a.p = edge[0];
        b.p = edge[1];
        a.out.push_back(b.p);
        b.into.push_back(a.p);
    }
    const WindowCornerView view(sign);
    const auto turnDegrees = [](Vec p, Vec q, Vec r) {
        const Vec u = unit(q - p), v = unit(r - q);
        return std::acos(std::clamp(dot(u, v), -1., 1.)) * 180. / std::acos(-1.);
    };
    WindowCornerAudit out;
    for (const auto& [key, station] : stations) {
        if (!windshieldUpperCorner(station.p, sign))
            continue;
        ++out.stations;
        if (station.into.size() != 1 || station.out.size() != 1) {
            ++out.breaks;
            continue;
        }
        const Vec p = station.into.front(), q = station.p, r = station.out.front();
        const double turn = turnDegrees(p, q, r);
        out.maxTurn = std::max(out.maxTurn, turn);
        out.maxProjectedTurn = std::max(out.maxProjectedTurn, turnDegrees(view.project(p), view.project(q), view.project(r)));
        out.sweep += turn;
    }
    return out;
}

void exerciseSealControls(const std::vector<WindowEdge>& rim, const std::vector<WindowEdge>& landing, double sign, std::ostream& report) {
    const auto witness = std::find_if(rim.begin(), rim.end(), [&](const auto& edge) {
        return frontSealRegion(edge[0], sign) && frontSealRegion(edge[1], sign) && distance(edge[0], edge[1]) > .004;
    });
    require(witness != rim.end(), "front seal has no continuous land for the split-edge control");
    const auto [a, b] = *witness;
    const Vec before = a + (b - a) * .36;
    const Vec after = before + unit(b - a) * .0003;
    require(coversWindowEdge(*witness, {{a, before}, {before, after}, {after, b}}),
            "seal control rejected a complete landing split into three edges");
    require(!coversWindowEdge(*witness, {{a, before}, {after, b}}),
            "seal control missed a 0.30 mm gap between quarter points");
    auto missing = landing;
    std::erase_if(missing, [&](const auto& edge) { return windowEdgeInterval(*witness, edge).has_value(); });
    require(missing.size() < landing.size() && !auditSealLanding(rim, missing, sign).passed(),
            "one deleted seal landing segment still passed");
    report << "negative seal-gap=REJECTED seal-segment-deleted=REJECTED\n";
}

void exerciseReturnControls(const std::vector<RoundTri>& shell, const WindowEdges& backing, const std::vector<WindowEdge>& rim, const std::vector<WindowEdge>& landing, DesignCurve curve, double sign, std::ostream& report) {
    const auto inner = [&](const RoundTri& face) {
        return frontReturnRegion((face.a + face.b + face.c) * (1. / 3.), sign) && windowFacing(face, curve) < -.85;
    };
    auto missing = shell;
    std::erase_if(missing, inner);
    require(missing.size() < shell.size() && !auditInnerLayer(missing, curve, sign).passed(),
            "deleted inner faces on one side still passed");
    auto noExterior = shell;
    std::erase_if(noExterior, [&](const RoundTri& face) {
        return frontReturnRegion((face.a + face.b + face.c) * (1. / 3.), sign) && windowFacing(face, curve) > .85;
    });
    const auto outer = auditInnerLayer(noExterior, curve, sign);
    require(noExterior.size() < shell.size() && !outer.passed() && outer.expected == auditInnerLayer(shell, curve, sign).expected,
            "deleted exterior faces on one side still passed or reduced the expected ray count");
    auto flipped = shell;
    for (auto& f : flipped)
        if (inner(f))
            std::swap(f.b, f.c);
    const auto reverse = auditInnerLayer(flipped, curve, sign);
    require(reverse.thick == reverse.expected && reverse.oriented < reverse.expected,
            "inner layer winding control did not isolate a normal reversal");

    auto duplicate = shell;
    const auto inside = std::find_if(shell.begin(), shell.end(), inner);
    require(inside != shell.end(), "missing inner face for the three-face edge control");
    duplicate.push_back(*inside);
    require(auditReturnTopology(windowEdges(duplicate), backing, rim, landing, sign).forks > 0,
            "duplicated inner face did not create a detected three-face edge");
    RoundTri patch = *inside;
    const Vec center = (patch.a + patch.b + patch.c) * (1. / 3.);
    patch.a = (center + patch.a) * .5;
    patch.b = (center + patch.b) * .5;
    patch.c = (center + patch.c) * .5;
    const auto overlap = windowSelfOverlap({*inside, patch});
    require(overlap.coplanar == 1 && overlap.crossing == 0, "positive-area coplanar subface still passed");
    report << "negative inner-side-deleted=REJECTED exterior-side-deleted=REJECTED inner-reversed=REJECTED three-face-edge=REJECTED coplanar-subface=REJECTED\n";
}

void exerciseChamferControls(const std::vector<RoundTri>& exterior, const std::vector<RoundTri>& backing, const std::vector<WindowEdge>& rim, const std::vector<WindowEdge>& landing, double sign, std::ostream& report) {
    std::set<WeldKey> mouth;
    for (const auto& edge : rim)
        if (frontChamferSpan(edge, sign))
            for (const auto p : edge)
                mouth.insert(weldKey(p));
    const auto belongs = [&](const RoundTri& face) {
        const Vec points[]{face.a, face.b, face.c};
        for (const auto p : points) {
            if (!mouth.contains(weldKey(p)))
                continue;
            for (const auto q : points) {
                const double length = distance(p, q);
                if (length > windowWeld && length < .0025 && !mouth.contains(weldKey(q)))
                    return true;
            }
        }
        return false;
    };
    auto intact = exterior;
    intact.insert(intact.end(), backing.begin(), backing.end());
    const auto backingEdges = windowEdges(backing);
    const auto midSpan = std::find_if(rim.begin(), rim.end(), [&](const auto& edge) {
        const Vec mid = (edge[0] + edge[1]) * .5;
        return mid.x >= .43 && mid.x <= .62 && frontReturnRegion(mid, sign) &&
               backingEdges.contains(std::minmax(weldKey(edge[0]), weldKey(edge[1])));
    });
    require(midSpan != rim.end(), "no joined mid-span bevel for the missing segment control");
    const auto deleteAt = [](std::vector<RoundTri>& skin, const WindowEdge& edge) {
        const auto facet = std::find_if(skin.begin(), skin.end(), [&](const auto& face) {
            const auto has = [&](Vec p) { return weldKey(p) == weldKey(face.a) || weldKey(p) == weldKey(face.b) || weldKey(p) == weldKey(face.c); };
            return has(edge[0]) && has(edge[1]);
        });
        require(facet != skin.end(), "no exterior bevel facet incident on the selected landing edge");
        skin.erase(facet);
    };
    auto missingStrip = exterior;
    deleteAt(missingStrip, *midSpan);
    const auto intactTopology = auditReturnTopology(windowEdges(intact), backingEdges, exteriorWindowRim(exterior), landing, sign);
    const auto cracksAfterDeletion = [&](const std::vector<RoundTri>& openSkin) {
        auto opened = openSkin;
        opened.insert(opened.end(), backing.begin(), backing.end());
        return auditReturnTopology(windowEdges(opened), backingEdges, exteriorWindowRim(openSkin), landing, sign).cracks;
    };
    require(cracksAfterDeletion(missingStrip) > intactTopology.cracks,
            "one deleted bevel triangle did not expose a detectable crack");
    const auto bevel = auditChamfer(rim, exterior, backing, sign);
    require(bevel.narrowest.has_value(), "no joined bevel for the return-end deletion control");
    auto missingEnd = exterior;
    deleteAt(missingEnd, *bevel.narrowest);
    require(cracksAfterDeletion(missingEnd) > intactTopology.cracks,
            "a deleted bevel facet at the return end did not expose a detectable crack");
    std::erase_if(missingStrip, belongs);
    require(!auditChamfer(rim, missingStrip, backing, sign).passed(), "a deleted bevel strip still passed");
    report << "negative bevel-mid-section-deleted=REJECTED bevel-end-section-deleted=REJECTED bevel-strip-deleted=REJECTED\n";
}

void exerciseCornerControl(const std::vector<WindowEdge>& rim, double sign, std::ostream& report) {
    auto broken = rim;
    const auto edge = std::find_if(broken.begin(), broken.end(), [&](const auto& e) {
        return windshieldUpperCorner(e[0], sign) && windshieldUpperCorner(e[1], sign);
    });
    require(edge != broken.end(), "no upper windshield span for the broken loop control");
    broken.erase(edge);
    require(auditUpperCorner(broken, sign).breaks > 0, "a broken windshield upper-corner loop still passed");
    report << "negative upper-corner-edge-deleted=REJECTED\n";
}

struct WindowTrimAudit {
    int expected = 0, seal = 0, frit = 0, pillar = 0, shell = 0;
    bool passed() const { return seal == expected && frit == expected && pillar == expected && shell == expected; }
};

WindowTrimAudit auditWindowTrim(const DisplayPacket& packet, DesignCurve curve, double sign) {
    WindowTrimAudit out;
    const auto near = [&](std::string_view part, Vec p, double limit) {
        for (const auto& batch : packet) {
            if (!batch.visible || (!batch.materialPart.ends_with(part) && batch.component != part))
                continue;
            const auto ids = studioDisplayIndices(batch);
            for (const auto i : ids)
                if (distance(p, displayPoint(batch.matrix, batch.vertices[i].position)) < limit)
                    return true;
        }
        return false;
    };
    for (double x : {.40, .42, .46}) {
        ++out.expected;
        const Vec band = designTop(curve, x, sign * .73);
        const Vec wind = designTop(curve, x, sign * .68);
        const Vec side = designTop(curve, x, sign * .78);
        if (near("/glass-seal", wind, .020) && near("/glass-seal", side, .020))
            ++out.seal;
        if (near("/glass-frit", wind, .024) && near("/glass-frit", side, .024))
            ++out.frit;
        if (near("/pillar", wind, .030) || near("/pillar", side, .030) || near("/pillar", band, .030))
            ++out.pillar;
        if (near("body-shell", band, .025))
            ++out.shell;
    }
    return out;
}

void auditFrontPillarSplit(const std::filesystem::path& root) {
    std::ofstream report(root / "front-window.log");
    report.exceptions(std::ios::failbit | std::ios::badbit);
    report << std::setprecision(10);
    bool sealsMeet = true, returnsClose = true, innerLayersFaceOut = true, bevelsWide = true, upperCornersRound = true;
    std::string firstMeshDefect, firstDetachedGarnish;
    for (const auto curve : {DesignCurve::A, DesignCurve::B}) {
        for (const bool electric : {false, true}) {
            for (const bool paintB : {false, true}) {
                StudioDisplayRequest request;
                request.surface = DisplaySurface::ModelStudio;
                request.presentation = DisplayPresentation::Design;
                request.effects = false;
                request.crankRadians = 0;
                request.designCurve = curve;
                request.electric = electric;
                request.alternatePaint = paintB;
                const auto packet = makeStudioDisplay(request);
                std::vector<std::vector<std::array<Vec, 3>>> layers;
                for (const auto& batch : packet) {
                    if (!batch.visible || batch.component != "glass")
                        continue;
                    std::vector<std::array<Vec, 3>> layer;
                    collectTriangles(DisplayPacket{batch}, [](const DisplayBatch&) { return true; }, layer);
                    layers.push_back(std::move(layer));
                }
                auto local = [&](auto predicate) {
                    auto faces = roundTriangles(packet, [&](const DisplayBatch& b) { return b.visible && predicate(b); });
                    std::erase_if(faces, [](const RoundTri& t) {
                        const auto box = triBox(t);
                        return box.hi.x <= .12 || box.lo.x >= 1.12 || box.hi.z <= .80;
                    });
                    return faces;
                };
                const auto isShell = [](const DisplayBatch& b) { return b.visible && b.component == "body-shell"; };
                const auto shell = roundTriangles(packet, isShell);
                const auto shellFaces = local(isShell);
                const auto sealFaces = local([](const DisplayBatch& b) { return b.materialPart.find("/glass-seal") != std::string::npos; });
                const auto fritFaces = local([](const DisplayBatch& b) { return b.materialPart.find("/glass-frit") != std::string::npos; });
                const auto pillarFaces = local([](const DisplayBatch& b) { return b.materialPart.find("/pillar") != std::string::npos; });
                const auto glassFaces = local([](const DisplayBatch& b) { return b.component == "glass"; });
                const std::string scenario = std::string(curve == DesignCurve::B ? "B" : "A") + (electric ? " EV " : " ICE ") + (paintB ? "paint-B" : "paint-A");
                const auto shellOverlap = windowSelfOverlap(shellFaces);
                const auto sealOverlap = windowSelfOverlap(sealFaces);
                const auto fritOverlap = windowSelfOverlap(fritFaces);
                const auto pillarOverlap = windowSelfOverlap(pillarFaces);
                const auto glassOverlap = windowSelfOverlap(glassFaces);
                const std::pair<const char*, int> meshDefects[]{
                    {"shell/shell", shellOverlap.crossing},
                    {"shell coplanar", shellOverlap.coplanar},
                    {"shell winding", sameDirectionSharedEdges(shellFaces)},
                    {"duplicate shell facets", exactDuplicateTriangles(shellFaces)},
                    {"seal/seal", sealOverlap.crossing},
                    {"seal coplanar", sealOverlap.coplanar},
                    {"frit/frit", fritOverlap.crossing},
                    {"frit coplanar", fritOverlap.coplanar},
                    {"pillar/pillar", pillarOverlap.crossing},
                    {"pillar coplanar", pillarOverlap.coplanar},
                    {"glass/glass", glassOverlap.crossing},
                    {"glass coplanar", glassOverlap.coplanar},
                    {"seal/shell", strictPairsBetween(sealFaces, shellFaces, .08)},
                    {"seal/pillar", strictPairsBetween(sealFaces, pillarFaces, .08)},
                    {"seal/frit", strictPairsBetween(sealFaces, fritFaces, .08)},
                    {"pillar/shell", strictPairsBetween(pillarFaces, shellFaces, .08)},
                    {"frit/shell", strictPairsBetween(fritFaces, shellFaces, .08)},
                    {"glass/shell", strictPairsBetween(glassFaces, shellFaces, .08)},
                    {"glass/seal", strictPairsBetween(glassFaces, sealFaces, .08)},
                    {"glass/frit", strictPairsBetween(glassFaces, fritFaces, .08)},
                };
                report << "front-window intersections " << scenario;
                for (const auto& [pair, defects] : meshDefects) {
                    report << " [" << pair << "]=" << defects;
                    if (defects && firstMeshDefect.empty())
                        firstMeshDefect = scenario + " [" + pair + "] " + std::to_string(defects);
                }
                report << '\n';
                const auto [exterior, backing] = windowShellLayers(packet, curve);
                const auto fullRim = exteriorWindowRim(exterior);
                const auto rim = installedWindowRim(fullRim, false);
                const auto windshield = installedWindowRim(fullRim, true);
                const auto landing = windowSegments(sealFaces);
                const auto shellEdges = windowEdges(shell);
                const auto backingEdges = windowEdges(backing);
                for (const double sign : {-1., 1.}) {
                    const auto seal = auditSealLanding(rim, landing, sign);
                    const double sealGap = maxSampledSealGap(rim, sealFaces, sign);
                    const auto topology = auditReturnTopology(shellEdges, backingEdges, fullRim, landing, sign);
                    const auto corner = auditUpperCorner(windshield, sign);
                    const auto layer = auditInnerLayer(shellFaces, curve, sign);
                    const auto bevel = auditChamfer(rim, exterior, backing, sign);
                    const int garnishRows = detachedUpperGarnishRows(windshield, sign, shellFaces, pillarFaces, sealFaces, fritFaces, glassFaces);
                    if (garnishRows > 0 && firstDetachedGarnish.empty())
                        firstDetachedGarnish = scenario + (sign < 0 ? " right" : " left") + " [" + std::to_string(garnishRows) + " scan rows]";
                    report << "front-window " << scenario << (sign < 0 ? " right" : " left")
                           << " covered=" << seal.candidates - seal.misses << '/' << seal.candidates
                           << " maxSampledSealGapM=" << sealGap
                           << " forks=" << topology.forks << " reversed=" << topology.reversed << " cracks=" << topology.cracks
                           << " outer=" << layer.exterior << " inner=" << layer.interior << " thick=" << layer.thick
                           << " oriented=" << layer.oriented << " expected=" << layer.expected
                           << " bevel=" << bevel.spans - bevel.tooNarrow << '/' << bevel.spans << " bevelMinM=" << bevel.minimumWidth
                           << " cornerStations=" << corner.stations << " breaks=" << corner.breaks
                           << " maxTurnDeg=" << corner.maxTurn << " maxProjectedTurnDeg=" << corner.maxProjectedTurn
                           << " sweepDeg=" << corner.sweep << " detachedGarnishRows=" << garnishRows;
                    if (bevel.narrowest)
                        for (const auto p : *bevel.narrowest)
                            report << " bevelWitness=(" << p.x << ',' << p.y << ',' << p.z << ')';
                    report << '\n';
                    sealsMeet &= seal.passed() && sealGap <= .001;
                    returnsClose &= topology.passed();
                    innerLayersFaceOut &= layer.passed();
                    bevelsWide &= bevel.passed();
                    upperCornersRound &= corner.passed();
                    if (!paintB && seal.passed() && topology.passed() && layer.passed() && bevel.passed() && corner.passed()) {
                        exerciseSealControls(rim, landing, sign, report);
                        exerciseReturnControls(shellFaces, backingEdges, fullRim, landing, curve, sign, report);
                        exerciseChamferControls(exterior, backing, rim, landing, sign, report);
                        exerciseCornerControl(windshield, sign, report);
                    }
                }
                require(layers.size() == 2 && layers[0].size() > 20 && layers[1].size() > 20, "a glass layer is missing");
                for (const auto& layer : layers) {
                    const int windshield = glassComponent(layer, designTop(curve, 0.62, 0.20));
                    const int left = glassComponent(layer, designTop(curve, 0.22, 0.87));
                    const int right = glassComponent(layer, designTop(curve, 0.22, -0.87));
                    require(windshield != left, "left front side glass is still connected to the windshield");
                    require(windshield != right, "right front side glass is still connected to the windshield");
                    require(left != right, "left and right front side glass share one sheet");
                }
                for (const double sign : {1., -1.}) {
                    const int opaque = countOpaquePillarHits(packet, curve, sign, false, false, false);
                    require(opaque == 15, "A-pillar band is still open on one side");
                    const Vec eye{1.86, sign * 2.32, 1.55};
                    for (const auto sample : {std::pair<double, double>{0.42, 0.58}, {0.42, 0.87}, {0.62, 0.20}}) {
                        const Vec target = designTop(curve, sample.first, sign * sample.second);
                        const auto hit = firstPillarHit(packet, eye, unit(target - eye), false, false, false);
                        require(hit.component == "glass", "A-pillar split hid the windshield or front side glass");
                    }
                    const auto trim = auditWindowTrim(packet, curve, sign);
                    report << "trim seal=" << trim.seal << " frit=" << trim.frit << " pillar=" << trim.pillar << " shell=" << trim.shell
                           << " expected=" << trim.expected << '\n';
                    require(trim.passed(), "A-pillar section is missing installed seal, frit, pillar, or shell");
                    if (!paintB)
                        for (const std::string_view part : {"/glass-seal", "/glass-frit", "/pillar"}) {
                            auto missing = packet;
                            std::erase_if(missing, [&](const DisplayBatch& batch) { return batch.materialPart.ends_with(part); });
                            require(missing.size() < packet.size() && !auditWindowTrim(missing, curve, sign).passed(),
                                    "deleted window trim still passed " + std::string(part));
                            report << "negative " << part << "-deleted=REJECTED\n";
                        }
                }
            }
        }
    }
    require(firstMeshDefect.empty(), "front window has a shell winding or intersection defect in " + firstMeshDefect);
    require(sealsMeet, "front seal does not continuously share the installed opening edge");
    require(returnsClose, "front window shell has a three-face edge, a reversed edge, or a crack in the return");
    require(innerLayersFaceOut, "A-pillar depth check missed an exterior or interior hit, thickness, or winding");
    require(bevelsWide, "the installed A-pillar bevel has a missing span or is narrower than 0.5 mm");
    require(upperCornersRound, "installed windshield upper corner does not turn continuously through both ends");
    require(firstDetachedGarnish.empty(), "front pillar garnish is isolated by paint at the windshield corner in " + firstDetachedGarnish);
    StudioDisplayRequest request;
    request.surface = DisplaySurface::ModelStudio;
    request.presentation = DisplayPresentation::Design;
    request.effects = false;
    request.crankRadians = 0;
    const auto packet = makeStudioDisplay(request);
    require(countOpaquePillarHits(packet, DesignCurve::A, 1, true, false, false) < 15, "missing left A-pillar still passed");
    require(countOpaquePillarHits(packet, DesignCurve::A, -1, false, true, false) < 15, "missing right A-pillar still passed");
    require(countOpaquePillarHits(packet, DesignCurve::A, 1, false, false, true) < 15, "broken middle A-pillar still passed");
    require(countOpaquePillarHits(packet, DesignCurve::A, -1, false, false, true) < 15, "broken middle A-pillar still passed");
    auto hidden = packet;
    for (auto& batch : hidden)
        if (batch.component == "body-shell" || batch.component == "trim")
            batch.visible = false;
    require(countOpaquePillarHits(hidden, DesignCurve::A, 1, false, false, false) < 15, "hidden A-pillar shell still counted as opaque");
    auto faded = packet;
    for (auto& batch : faded)
        if (batch.component == "body-shell" || batch.component == "trim") {
            batch.style.rgba.a = 0;
            batch.style.blend = true;
        }
    require(countOpaquePillarHits(faded, DesignCurve::A, -1, false, false, false) < 15, "transparent A-pillar shell still counted as opaque");
    auto clear = packet;
    for (auto& batch : clear)
        if (batch.component == "body-shell" || batch.component == "trim") {
            batch.style.rgba.a = 0;
            batch.style.blend = false;
        }
    require(countOpaquePillarHits(clear, DesignCurve::A, 1, false, false, false) < 15, "alpha-zero unblended A-pillar shell still counted as opaque");
    auto half = packet;
    for (auto& batch : half)
        if (batch.component == "body-shell" || batch.component == "trim") {
            batch.style.rgba.a = 0.50f;
            batch.style.blend = true;
        }
    require(countOpaquePillarHits(half, DesignCurve::A, -1, false, false, false) < 15, "half-transparent A-pillar shell still counted as opaque");
    auto thin = packet;
    for (auto& batch : thin)
        if (batch.component == "body-shell" || batch.component == "trim") {
            batch.style.rgba.a = 0.10f;
            batch.style.blend = true;
        }
    require(countOpaquePillarHits(thin, DesignCurve::A, 1, false, false, false) < 15, "low-alpha A-pillar shell still counted as opaque");
    report << "negative opaque-band-side-deleted=REJECTED opaque-band-middle-deleted=REJECTED invisible-or-transparent-band=REJECTED\n";
}
namespace {
enum class DoorPart { Other,
                      Paint,
                      Slot,
                      Window,
                      Skirt,
                      Arch,
                      Mirror };
struct DoorFace {
    const RoundTri* tri;
    DoorPart part;
    Vec lo, hi;
    Vec normal;
};
DoorFace doorFace(const RoundTri& face) {
    DoorPart part = DoorPart::Other;
    if (face.part.ends_with("/panel-gap"))
        part = DoorPart::Slot;
    else if (face.part.ends_with("/glass-seal") || face.part.ends_with("/pillar"))
        part = DoorPart::Window;
    else if (face.part.ends_with("/side-skirt"))
        part = DoorPart::Skirt;
    else if (face.part.ends_with("/arch-lip"))
        part = DoorPart::Arch;
    else if (face.part.find("/mirror-") != std::string::npos)
        part = DoorPart::Mirror;
    else if (face.component == "body-shell")
        part = DoorPart::Paint;
    return {&face, part, {std::min({face.a.x, face.b.x, face.c.x}), std::min({face.a.y, face.b.y, face.c.y}), std::min({face.a.z, face.b.z, face.c.z})}, {std::max({face.a.x, face.b.x, face.c.x}), std::max({face.a.y, face.b.y, face.c.y}), std::max({face.a.z, face.b.z, face.c.z})}, unit(cross(face.b - face.a, face.c - face.a))};
}

struct DoorBranch {
    std::string_view name;
    double minX, maxX;
    DoorPart lowerNeighbor;
};
constexpr DoorBranch doorBranches[]{
    {"front", .18, 1.03, DoorPart::Skirt}, {"middle", -.55, .03, DoorPart::Skirt}, {"rear", -1.40, -.81, DoorPart::Arch}};

struct DoorHit {
    DoorPart part = DoorPart::Other;
    double y = 0;
};
DoorHit doorSideHit(const std::vector<DoorFace>& scene, const std::vector<DoorFace>& slot, Vec target, double sign,
                    double slope = 0, std::optional<DoorPart> support = std::nullopt, bool behindMirror = false) {
    const Vec direction{0, -sign, -slope};
    const Vec eye = target - direction * (2 - sign * target.y);
    double nearest = std::numeric_limits<double>::infinity();
    DoorHit hit;
    for (const auto* faces : {&scene, &slot})
        for (const auto& face : *faces) {
            if (target.x < face.lo.x || target.x > face.hi.x || dot(face.normal, direction) >= -1e-8 ||
                (support && face.part != DoorPart::Paint && face.part != *support) || (behindMirror && face.part == DoorPart::Mirror))
                continue;
            const double zLo = target.z + slope * sign * (face.lo.y - target.y);
            const double zHi = target.z + slope * sign * (face.hi.y - target.y);
            if (std::max(zLo, zHi) < face.lo.z || std::min(zLo, zHi) > face.hi.z)
                continue;
            const auto& t = *face.tri;
            double depth;
            if (rayTriangle(eye, direction, t.a, t.b, t.c, depth) && depth < nearest) {
                nearest = depth;
                hit = {face.part, eye.y + direction.y * depth};
            }
        }
    return hit;
}

struct DoorSection {
    bool connected = false, intersects = false;
    Vec bankA{}, bankB{};
    double depth = 0;
};
DoorSection doorSection(const std::vector<DoorFace>& slot, double z, double sign) {
    // Use the intersection with every actual face. A clean section is a
    // single chain with two outer banks and an inset, even if tessellation varies.
    using Key = std::pair<long long, long long>;
    const auto key = [](Vec p) {
        return Key{std::llround(p.x * 1e8), std::llround(p.y * 1e8)};
    };
    std::map<Key, Vec> points;
    std::map<Key, std::vector<Key>> graph;
    for (const auto& face : slot) {
        if (z <= face.lo.z || z >= face.hi.z)
            continue;
        std::array<Vec, 2> hits;
        std::size_t count = 0;
        const auto& t = *face.tri;
        const Vec p[]{t.a, t.b, t.c};
        for (int e = 0; e < 3; ++e) {
            const Vec a = p[e], b = p[(e + 1) % 3];
            if ((a.z < z) != (b.z < z))
                hits[count++] = a + (b - a) * ((z - a.z) / (b.z - a.z));
        }
        if (count != 2)
            continue;
        const auto a = key(hits[0]), b = key(hits[1]);
        if (a == b)
            continue;
        points[a] = hits[0];
        points[b] = hits[1];
        graph[a].push_back(b);
        graph[b].push_back(a);
    }
    DoorSection section;
    if (points.empty())
        return section;
    section.intersects = true;
    section.bankA = points.begin()->second;
    section.bankB = points.rbegin()->second;
    std::vector<Key> ends;
    for (const auto& [at, next] : graph) {
        if (next.size() == 1)
            ends.push_back(at);
        else if (next.size() != 2)
            return section;
    }
    if (ends.size() != 2)
        return section;
    std::set<Key> seen;
    auto at = ends[0];
    while (seen.insert(at).second) {
        const auto& next = graph.at(at);
        const auto unvisited = std::find_if(next.begin(), next.end(), [&](const auto& p) { return !seen.contains(p); });
        if (unvisited == next.end())
            break;
        at = *unvisited;
    }
    if (seen.size() != graph.size())
        return section;
    section.connected = true;
    section.bankA = points.at(ends[0]);
    section.bankB = points.at(ends[1]);
    const Vec span = section.bankB - section.bankA;
    if (span.x < .001)
        return section;
    for (const auto& [_, p] : points) {
        const double nominalY = section.bankA.y + span.y * ((p.x - section.bankA.x) / span.x);
        const double depth = sign * (nominalY - p.y);
        section.depth = std::max(section.depth, depth);
    }
    return section;
}

double doorLandingDistance(Vec p, const std::vector<DoorFace>& scene, DoorPart neighbor) {
    double result = std::numeric_limits<double>::infinity();
    for (const auto& face : scene) {
        if (face.part != neighbor || p.x < face.lo.x - .10 || p.x > face.hi.x + .10 ||
            (neighbor == DoorPart::Skirt && face.normal.z < .35))
            continue;
        result = std::min(result, pointWindowTriangleDistance(p, *face.tri));
    }
    return result;
}
struct DoorEnd {
    double z = 0;
    double distance = std::numeric_limits<double>::infinity();
    Vec rim{};
};
DoorEnd doorEnd(const std::vector<DoorFace>& slot, const std::vector<DoorFace>& scene, DoorPart neighbor, bool top) {
    if (slot.empty())
        return {};
    const auto extreme = [&](double a, double b) { return top ? std::max(a, b) : std::min(a, b); };
    DoorEnd end;
    end.z = top ? slot[0].hi.z : slot[0].lo.z;
    for (const auto& face : slot)
        end.z = extreme(end.z, top ? face.hi.z : face.lo.z);
    // A cap is millimeters wide. Check the whole terminal row's mouth,
    // including its far side; one stray near vertex is insufficient.
    double outer = 0;
    const double sign = (slot[0].lo.y > 0) ? 1. : -1.;
    for (const auto& face : slot)
        for (const auto p : {face.tri->a, face.tri->b, face.tri->c})
            if (std::abs(p.z - end.z) < .005)
                outer = std::max(outer, sign * p.y);
    end.distance = 0;
    for (const auto& face : slot)
        for (const auto p : {face.tri->a, face.tri->b, face.tri->c}) {
            if (std::abs(p.z - end.z) > .005 || outer - sign * p.y > .004)
                continue;
            const double gap = doorLandingDistance(p, scene, neighbor);
            if (gap >= end.distance) {
                end.distance = gap;
                end.rim = p;
            }
        }
    return end;
}

// Combined tolerance for a terminal sample within the last 5 mm and its
// running clearance to the adjacent trim or wheel-arch opening.
constexpr double doorLandingTolerance = .009;
struct DoorAudit {
    DoorEnd upper, lower;
    int checked = 0, broken = 0, buried = 0, windowSeatedSections = 0, capLeaks = 0;
    std::array<int, 2> capProbes{};
    double firstBrokenZ = 0, firstBuriedZ = 0;
    Vec firstCapLeak{};
    double firstCapSlope = 0;
    DoorHit firstCenter, firstBankA, firstBankB;
    double firstCenterDepth = 0, firstBankDeltaA = 0, firstBankDeltaB = 0;
    double shallowest = std::numeric_limits<double>::infinity();
    double deepest = 0;
    bool passed() const { return upper.distance < doorLandingTolerance && lower.distance < doorLandingTolerance && checked > 12 && broken == 0 && buried == 0 && capProbes[0] >= 12 && capProbes[1] >= 12 && capLeaks == 0; }
};
DoorAudit measureDoorBranch(const std::vector<DoorFace>& slot, const std::vector<DoorFace>& scene, const DoorBranch& branch, double sign) {
    DoorAudit audit;
    audit.upper = doorEnd(slot, scene, DoorPart::Window, true);
    audit.lower = doorEnd(slot, scene, branch.lowerNeighbor, false);
    // Section between each pair of nearby face stations, with further samples
    // every 4 mm on long triangles. A deleted strip cannot fall between samples.
    constexpr double endMargin = .006;
    const double lo = audit.lower.z + endMargin, hi = audit.upper.z - endMargin;
    if (lo >= hi)
        return audit;
    // The cap can leak in a narrow wedge which the regular bank-to-bank
    // sections intentionally skip. Probe the actual cut just inside each end
    // from the side and at a grazing angle. A local adjacent panel can be the
    // first hit, but the cabin and far side are well behind the cut.
    for (bool upper : {true, false})
        for (int i = 0; i < 8; ++i) {
            const double offset = .00025 + .00075 * i;
            const double z = upper ? audit.upper.z - offset : audit.lower.z + offset;
            const auto cap = doorSection(slot, z, sign);
            if (!cap.intersects)
                continue;
            const Vec center = (cap.bankA + cap.bankB) * .5;
            for (const double bias : {-.00065, 0., .00065})
                for (const double slope : {0., .65}) {
                    // The lower rear cut enters an open wheel well. A downward
                    // grazing ray may legitimately travel behind the arch lip.
                    if (!upper && branch.lowerNeighbor == DoorPart::Arch && slope > 0)
                        continue;
                    const Vec target = center + Vec{bias, 0, 0};
                    const auto hit = doorSideHit(scene, slot, target, sign, slope);
                    ++audit.capProbes[upper ? 1 : 0];
                    if (sign * (target.y - hit.y) > .018 && audit.capLeaks++ == 0) {
                        audit.firstCapLeak = target;
                        audit.firstCapSlope = slope;
                    }
                }
        }
    std::vector<double> stations{lo, hi};
    for (const auto& face : slot)
        for (const auto p : {face.tri->a, face.tri->b, face.tri->c})
            if (p.z > lo && p.z < hi)
                stations.push_back(p.z);
    std::sort(stations.begin(), stations.end());
    for (std::size_t i = 1; i < stations.size(); ++i) {
        const double dz = stations[i] - stations[i - 1];
        if (dz < 1e-6)
            continue;
        const auto samples = static_cast<int>(std::ceil(dz / .004));
        for (int sample = 0; sample < samples; ++sample) {
            const double z = stations[i - 1] + dz * (sample + .5) / samples;
            const auto section = doorSection(slot, z, sign);
            const auto [a, b] = std::pair{section.bankA, section.bankB};
            ++audit.checked;
            if (!section.connected || b.x - a.x > .016 || section.depth < .0015 || section.depth > .012) {
                if (audit.broken++ == 0)
                    audit.firstBrokenZ = z;
                continue;
            }
            audit.shallowest = std::min(audit.shallowest, section.depth);
            audit.deepest = std::max(audit.deepest, section.depth);
            const Vec centerPoint = (a + b) * .5;
            auto center = doorSideHit(scene, slot, centerPoint, sign);
            if (branch.name == "front" && center.part == DoorPart::Mirror)
                center = doorSideHit(scene, slot, centerPoint, sign, 0, std::nullopt, true);
            // The projected center must see the slot. For the shoulders of
            // the section, measure seating on the actual paint (or the local
            // arch lip) even when the mirror obscures the search ray.
            const DoorPart support = branch.lowerNeighbor == DoorPart::Arch && z - audit.lower.z < .020 ? DoorPart::Arch : DoorPart::Paint;
            const auto bankA = doorSideHit(scene, slot, a - Vec{.00065, 0, 0}, sign, 0, support);
            const auto bankB = doorSideHit(scene, slot, b + Vec{.00065, 0, 0}, sign, 0, support);
            const double depth = sign * ((a.y + b.y) * .5 - center.y);
            const bool seatedAtWindow = center.part == DoorPart::Window && depth <= 0 &&
                                        audit.upper.z - z < 2 * doorLandingTolerance && audit.upper.distance < doorLandingTolerance && doorLandingDistance(centerPoint, scene, DoorPart::Window) < doorLandingTolerance;
            audit.windowSeatedSections += seatedAtWindow;
            if ((!seatedAtWindow && (center.part != DoorPart::Slot || depth < .0005)) ||
                std::abs(a.y - bankA.y) > .0013 || std::abs(b.y - bankB.y) > .0013) {
                if (audit.buried++ == 0) {
                    audit.firstBuriedZ = z;
                    audit.firstCenter = center;
                    audit.firstBankA = bankA;
                    audit.firstBankB = bankB;
                    audit.firstCenterDepth = depth;
                    audit.firstBankDeltaA = a.y - bankA.y;
                    audit.firstBankDeltaB = b.y - bankB.y;
                }
            }
        }
    }
    return audit;
}

bool auditDoorCrossings(const std::vector<DoorFace>& slot, const std::vector<RoundTri>& opaque, const std::vector<RoundTri>& translucent,
                        const DoorBranch& branch, const DoorEnd& lower, char curve, double sign, std::ostream& out) {
    if (slot.empty())
        return false;
    std::vector<RoundTri> groove;
    // Keep the immediate mating faces even when a clearance separates their boxes.
    constexpr double margin = .010;
    const Vec pad{margin, margin, margin};
    TriBox bounds{slot.front().lo, slot.front().hi};
    for (const auto& face : slot) {
        groove.push_back(*face.tri);
        bounds.lo = {std::min(bounds.lo.x, face.lo.x), std::min(bounds.lo.y, face.lo.y), std::min(bounds.lo.z, face.lo.z)};
        bounds.hi = {std::max(bounds.hi.x, face.hi.x), std::max(bounds.hi.y, face.hi.y), std::max(bounds.hi.z, face.hi.z)};
    }
    bounds.lo = bounds.lo - pad;
    bounds.hi = bounds.hi + pad;
    std::map<std::string_view, std::vector<RoundTri>> neighbors;
    for (const auto* meshes : {&opaque, &translucent})
        for (const auto& tri : *meshes) {
            const std::string_view part = tri.part;
            if (!tri.degen && !part.ends_with("/panel-gap") && boxesOverlap(bounds, triBox(tri)))
                neighbors[part.substr(part.find_last_of('/') + 1)].push_back(tri);
        }
    bool passed = true;
    const auto record = [&](std::string_view name, std::string_view run, int crossings, bool observable) {
        out << curve << ',' << sign << ',' << branch.name << ',' << name << ',' << run << ',' << groove.size() << ','
            << neighbors.at(name).size() << ',' << crossings << ',' << (observable ? "PASS" : "FAIL") << '\n';
    };
    const std::string_view lowerPart = branch.lowerNeighbor == DoorPart::Arch ? "arch-lip" : "side-skirt";
    for (auto& [name, faces] : neighbors) {
        const int crossings = strictPairsBetween(groove, faces, .08);
        record(name, "installed", crossings, crossings == 0);
        passed &= crossings == 0;
        if (name != lowerPart || crossings != 0)
            continue;
        const auto nearest = [](auto& mesh, Vec point) {
            return std::min_element(mesh.begin(), mesh.end(), [&](const RoundTri& a, const RoundTri& b) {
                return pointWindowTriangleDistance(point, a) < pointWindowTriangleDistance(point, b);
            });
        };
        // Press the real mating face at the lower termination through the
        // nearest groove face. Deform only that local neighbor triangle.
        const auto mate = nearest(faces, lower.rim);
        const auto target = nearest(groove, (mate->a + mate->b + mate->c) * (1. / 3.));
        const Vec centroidDelta = (target->a + target->b + target->c - mate->a - mate->b - mate->c) * (1. / 3.);
        const Vec tilt = unit(cross(target->b - target->a, target->c - target->a)) * .001;
        const RoundTri installed = *mate;
        mate->a = mate->a + centroidDelta + tilt;
        mate->b = mate->b + centroidDelta - tilt;
        mate->c = mate->c + centroidDelta;
        const int deformedCrossings = strictPairsBetween(groove, faces, .08);
        *mate = installed;
        record(name, "locally-deformed", deformedCrossings, deformedCrossings > 0);
        passed &= deformedCrossings > 0;
    }
    return passed && neighbors.contains(lowerPart);
}

void auditDoorSeams(const std::filesystem::path& root, const DisplayPacket& designA, const DisplayPacket& designB) {
    std::ostringstream out;
    out << std::setprecision(9) << "curve,side,branch,case,upper_x_m,upper_y_m,upper_z_m,upper_gap_m,lower_x_m,lower_y_m,lower_z_m,lower_gap_m,"
                                   "sections,broken,first_broken_z_m,projection_failures,first_projection_failure_z_m,first_center_hit,first_center_depth_m,first_bank_a,first_bank_b,first_bank_a_delta_y_m,first_bank_b_delta_y_m,min_depth_m,max_depth_m,window_seated_sections,lower_cap_probes,upper_cap_probes,cap_leaks,first_cap_leak_x_m,first_cap_leak_y_m,first_cap_leak_z_m,first_cap_leak_slope,observable\n";
    std::ostringstream crossings;
    crossings << "curve,side,branch,neighbor,case,slot_faces,neighbor_faces,strict_crossings,observable\n";
    bool contactPassed = true;
    bool passed = true;
    for (const auto& [curve, packet] : {std::pair{'A', &designA}, std::pair{'B', &designB}}) {
        const auto triangles = roundTriangles(*packet, [](const DisplayBatch& batch) {
            return batch.visible && !batch.style.blend && batch.style.rgba.a > .99f;
        });
        const auto translucent = roundTriangles(*packet, [](const DisplayBatch& batch) {
            return batch.visible && batch.style.rgba.a > 0 && (batch.style.blend || batch.style.rgba.a <= .99f);
        });
        for (double sign : {-1., 1.}) {
            std::vector<DoorFace> side;
            std::vector<RoundTri> allSlots;
            for (const auto& tri : triangles) {
                if (tri.degen || std::max({tri.a.y * sign, tri.b.y * sign, tri.c.y * sign}) < .55)
                    continue;
                auto face = doorFace(tri);
                if (face.hi.z < .23 || face.lo.z > 1.26 || face.hi.x < -1.49 || face.lo.x > 1.15)
                    continue;
                side.push_back(face);
                if (face.part == DoorPart::Slot)
                    allSlots.push_back(tri);
            }
            const int pieces = meshComponents(allSlots);
            out << "# " << curve << ' ' << sign << " groove_components=" << pieces << '\n';
            passed &= pieces == 3;
            for (const auto& branch : doorBranches) {
                std::vector<DoorFace> scene, slot;
                for (const auto& face : side) {
                    if (face.part != DoorPart::Slot && face.hi.x >= branch.minX - .10 && face.lo.x <= branch.maxX + .10)
                        scene.push_back(face);
                    const double x = (face.lo.x + face.hi.x) * .5;
                    if (face.part == DoorPart::Slot && x >= branch.minX && x <= branch.maxX)
                        slot.push_back(face);
                }
                const auto record = [&](std::string_view run, const DoorAudit& audit, bool observable) {
                    constexpr std::array names{"other", "paint", "slot", "window", "skirt", "arch", "mirror"};
                    const auto name = [&](DoorHit hit) { return names[static_cast<std::size_t>(hit.part)]; };
                    out << curve << ',' << sign << ',' << branch.name << ',' << run << ','
                        << audit.upper.rim.x << ',' << audit.upper.rim.y << ',' << audit.upper.rim.z << ',' << audit.upper.distance << ','
                        << audit.lower.rim.x << ',' << audit.lower.rim.y << ',' << audit.lower.rim.z << ',' << audit.lower.distance << ','
                        << audit.checked << ',' << audit.broken << ',' << audit.firstBrokenZ << ',' << audit.buried << ',' << audit.firstBuriedZ << ','
                        << name(audit.firstCenter) << ',' << audit.firstCenterDepth << ',' << name(audit.firstBankA) << ',' << name(audit.firstBankB) << ','
                        << audit.firstBankDeltaA << ',' << audit.firstBankDeltaB << ','
                        << audit.shallowest << ',' << audit.deepest << ',' << audit.windowSeatedSections << ',' << audit.capProbes[0] << ',' << audit.capProbes[1] << ',' << audit.capLeaks << ','
                        << audit.firstCapLeak.x << ',' << audit.firstCapLeak.y << ',' << audit.firstCapLeak.z << ',' << audit.firstCapSlope << ','
                        << (observable ? "PASS" : "FAIL") << '\n';
                };
                const auto nominal = measureDoorBranch(slot, scene, branch, sign);
                contactPassed &= auditDoorCrossings(slot, triangles, translucent, branch, nominal.lower, curve, sign, crossings);
                passed &= nominal.passed();
                record("installed", nominal, nominal.passed());
                if (!nominal.passed())
                    continue;
                const double middle = (nominal.upper.z + nominal.lower.z) * .5;
                auto missingWall = slot;
                std::erase_if(missingWall, [&](const DoorFace& face) {
                    const double center = (face.lo.z + face.hi.z) * .5;
                    return face.normal.x > .55 && std::abs(center - middle) < .045;
                });
                const auto opened = measureDoorBranch(missingWall, scene, branch, sign);
                const bool rejectedWall = missingWall.size() < slot.size() && (opened.broken > nominal.broken || opened.buried > nominal.buried);
                record("wall-removed", opened, rejectedWall);
                passed &= rejectedWall;
                for (bool top : {true, false}) {
                    auto copies = std::vector<RoundTri>{};
                    copies.reserve(slot.size());
                    for (const auto& face : slot) {
                        auto moved = *face.tri;
                        for (auto* p : {&moved.a, &moved.b, &moved.c}) {
                            const double fromEnd = top ? nominal.upper.z - p->z : p->z - nominal.lower.z;
                            const double retreat = .025 * std::clamp(1. - fromEnd / .060, 0., 1.);
                            p->z += top ? -retreat : retreat;
                        }
                        copies.push_back(std::move(moved));
                    }
                    std::vector<DoorFace> moved;
                    for (const auto& tri : copies)
                        moved.push_back(doorFace(tri));
                    const auto detached = measureDoorBranch(moved, scene, branch, sign);
                    const bool rejected = top ? detached.upper.distance >= doorLandingTolerance : detached.lower.distance >= doorLandingTolerance;
                    record(top ? "window-detached" : branch.lowerNeighbor == DoorPart::Arch ? "arch-detached"
                                                                                            : "skirt-detached",
                           detached, rejected);
                    passed &= rejected;
                }
            }
        }
    }
    write(root / "door-seams.csv", out.str());
    write(root / "door-crossings.csv", crossings.str());
    require(passed, "door seam branch, landing or cut-section regression; see door-seams.csv");
    require(contactPassed, "door seam strict crossing regression; see door-crossings.csv");
}
} // namespace

namespace {

constexpr int cowlMinCol = 398, cowlMaxCol = 572, cowlMaxRow = 189;
constexpr int cowlCols = cowlMaxCol - cowlMinCol + 1;

struct CowlHit {
    Vec ray;
    double distance = std::numeric_limits<double>::infinity();
    const DisplayBatch* batch = nullptr;
};
bool reportedCowlPixel(int col, int row) {
    constexpr int rows[]{23, 25, 28, 30, 32, 35, 38, 39, 41};
    return col >= 460 && col <= 463 && std::find(std::begin(rows), std::end(rows), row) != std::end(rows);
}
bool cowlWitness(int col, int row) {
    // The parent trace exposes a continuous run between the issue's sparse pixels.
    return (col == 461 && row >= 25 && row <= 39) || (col == 462 && row >= 37 && row <= 39);
}
std::vector<CowlHit> sampleCowlView(const DisplayPacket& packet, double side) {
    const Vec eye{3.28, side * .78, 1.30}, target{2.12, side * .60, .81};
    const Vec forward = unit(target - eye), right = unit(cross(forward, Vec{0, 0, 1}));
    const Vec up = cross(right, forward);
    const double pixelsPerSlope = 360 / std::tan(14 * pi / 180);
    std::vector<CowlHit> hits(cowlCols * (cowlMaxRow + 1));
    const auto at = [&](int col, int row) -> CowlHit& { return hits[row * cowlCols + col - cowlMinCol]; };
    for (int row = 0; row <= cowlMaxRow; ++row)
        for (int col = cowlMinCol; col <= cowlMaxCol; ++col)
            if ((row <= 141 && col >= 458 && col <= 465) || (row % 7 == 0 && (col - cowlMinCol) % 6 == 0))
                at(col, row).ray = archPixelRay(eye, target, side < 0 ? col : 1279 - col, row);

    for (const auto& batch : packet) {
        if (!batch.visible)
            continue;
        // This original Studio packet has only mesh primitives. A line/point primitive
        // would require its own Three.js picking rule.
        require(batch.primitive != DisplayPrimitive::Lines && batch.primitive != DisplayPrimitive::LineStrip &&
                    batch.primitive != DisplayPrimitive::Points,
                "cowl view includes non-mesh picking geometry");
        // Studio uploads Float32 positions and applies the batch/hood matrix after upload.
        struct Projected {
            Vec point;
            double col, row;
        };
        std::vector<Projected> points;
        points.reserve(batch.vertices.size());
        for (const auto& v : batch.vertices) {
            const Vec p = displayPoint(batch.matrix, {static_cast<float>(v.position.x), static_cast<float>(v.position.y), static_cast<float>(v.position.z)});
            const auto relative = p - eye;
            const double depth = dot(relative, forward);
            if (depth <= 0)
                throw std::runtime_error("cowl camera is inside the projected vehicle");
            points.push_back({p, 639.5 - side * pixelsPerSlope * dot(relative, right) / depth, 359.5 - pixelsPerSlope * dot(relative, up) / depth});
        }
        const auto indices = studioDisplayIndices(batch);
        for (std::size_t i = 0; i < indices.size(); i += 3) {
            const auto& a = points[indices[i]];
            const auto& b = points[indices[i + 1]];
            const auto& c = points[indices[i + 2]];
            const auto [colLo, colHi] = std::minmax({a.col, b.col, c.col});
            const auto [rowLo, rowHi] = std::minmax({a.row, b.row, c.row});
            // Screen bounds only accelerate the exact ray/triangle queries. Studio's
            // paint and fixed meshes use DoubleSide, including glass and opaque trim.
            for (int row = static_cast<int>(std::max(0., std::ceil(rowLo - 1e-8))); row <= std::min(double(cowlMaxRow), rowHi + 1e-8); ++row)
                for (int col = static_cast<int>(std::max(double(cowlMinCol), std::ceil(colLo - 1e-8))); col <= std::min(double(cowlMaxCol), colHi + 1e-8); ++col) {
                    auto& hit = at(col, row);
                    if (hit.ray.x == 0)
                        continue;
                    double depth;
                    if (rayTriangle(eye, hit.ray, a.point, b.point, c.point, depth) && depth < hit.distance)
                        hit = {hit.ray, depth, &batch};
                }
        }
    }
    return hits;
}
bool cowlCloseout(const DisplayBatch& batch) {
    return batch.component == "interior" && batch.materialPart.ends_with("/cowl-side-closeout") &&
           !batch.style.blend && batch.style.rgba.a == 1;
}
bool installedCowlHit(const DisplayBatch* part, Vec point, double side) {
    // Local to the reported firewall crossing (X .61), inside the shoulder.
    return part && cowlCloseout(*part) && point.x > .48 && point.x < .72 &&
           side * point.y > .66 && side * point.y < .75 && point.z > .79 && point.z < .88;
}
int cowlMutationMisses(const DisplayPacket& packet, double side) {
    const auto hits = sampleCowlView(packet, side);
    const Vec eye{3.28, side * .78, 1.30};
    int wrong = 0;
    for (int row = 23; row <= 41; ++row)
        for (int col : {461, 462})
            if (cowlWitness(col, row)) {
                const auto& hit = hits[row * cowlCols + col - cowlMinCol];
                wrong += !hit.batch || !installedCowlHit(hit.batch, eye + hit.ray * hit.distance, side);
            }
    return wrong;
}

bool cowlShoulder(const DisplayBatch& b) {
    return (b.component == "body-shell" && b.materialPart.ends_with("/shell")) || b.materialPart.ends_with("/panel-gap");
}

int cowlMountMisses(const DisplayPacket& packet, double side, std::ostream& report) {
    const auto skin = roundTriangles(packet, cowlShoulder);
    auto wall = roundTriangles(packet, [](const auto& b) { return b.component == "interior" && b.materialPart.empty(); });
    auto closeouts = roundTriangles(packet, cowlCloseout);
    // The original firewall straddles the reported X=.61 crossing. Isolate it
    // from the dashboard and cabin furniture before checking both mating faces.
    std::erase_if(wall, [](const auto& t) { return std::min({t.a.x, t.b.x, t.c.x}) < .57 || std::max({t.a.x, t.b.x, t.c.x}) > .65; });
    std::erase_if(closeouts, [side](const auto& t) { return side * (t.a.y + t.b.y + t.c.y) <= 0; });
    const auto first = [](const std::vector<RoundTri>& tris, Vec eye, Vec dir) {
        double closest = std::numeric_limits<double>::infinity();
        for (const auto& t : tris) {
            double distance;
            if (rayTriangle(eye, dir, t.a, t.b, t.c, distance))
                closest = std::min(closest, distance);
        }
        return closest;
    };
    // The formed locator's crest may meet the wall along an edge. Verify
    // contact on a positive length, independently of the edge subdivision.
    const auto onWall = [&](Vec p) {
        constexpr double offset = .002;
        return std::abs(first(wall, p - Vec{offset, 0, 0}, {1, 0, 0}) - offset) < 1e-7;
    };
    std::set<std::pair<WeldKey, WeldKey>> contact;
    double contactLength = 0;
    for (const auto& tri : closeouts) {
        const Vec v[]{tri.a, tri.b, tri.c};
        for (int i = 0; i < 3; ++i) {
            const Vec a = v[i], b = v[(i + 1) % 3];
            const auto ka = weldKey(a), kb = weldKey(b);
            if (onWall(a) && onWall(b) && onWall((a + b) * .5) &&
                contact.emplace(std::min(ka, kb), std::max(ka, kb)).second)
                contactLength += distance(a, b);
        }
    }
    const int wallCrossings = strictPairsBetween(closeouts, wall, .08);
    report << "  firewall contactM=" << contactLength << " crossings=" << wallCrossings << '\n';
    const int winding = sameDirectionSharedEdges(closeouts);
    const int invalidEdges = boundaryEdges(closeouts) + edgesSharedByMoreThanTwo(closeouts);
    const double volume = std::accumulate(closeouts.begin(), closeouts.end(), 0., [](double sum, const RoundTri& t) {
        return sum + dot(t.a, cross(t.b, t.c)) / 6;
    });
    report << "  closeout invalidEdges=" << invalidEdges << " sameDirectionEdges=" << winding << " signedVolumeM3=" << volume << '\n';
    int misses = contactLength < .020 || wallCrossings != 0 || invalidEdges != 0 || winding != 0 || volume <= 0;
    // Take sections below, through, and above the recorded slit. Compare the
    // actual webs to the original side of the bulkhead and the actual opaque skin.
    for (double z : {.58, .72, .82, .88, .91}) {
        Vec in{0, side, z}, out{0, 0, z};
        double front = -.5, back = .9;
        for (const auto& tri : closeouts)
            for (int i = 0; i < 3; ++i) {
                const Vec points[]{tri.a, tri.b, tri.c};
                const Vec a = points[i], b = points[(i + 1) % 3];
                if ((a.z < z) == (b.z < z) || side * a.y <= 0)
                    continue;
                const Vec p = a + (b - a) * ((z - a.z) / (b.z - a.z));
                if (side * p.y < side * in.y)
                    in = p;
                if (side * p.y > side * out.y)
                    out = p;
                front = std::max(front, p.x);
                back = std::min(back, p.x);
            }
        const double wallFront = .75 - first(wall, {.75, side * .64, z}, {-1, 0, 0});
        const double wallBack = .57 + first(wall, {.57, side * .64, z}, {1, 0, 0});
        const double wallEdge = 1 - first(wall, {(wallFront + wallBack) / 2, side, z}, {0, -side, 0});
        const double lap = wallEdge - side * in.y;
        const double wallGap = wallBack - front;
        const double shoulder = .65 + first(skin, {(front + back) / 2, side * .65, z}, {0, side, 0});
        const double skinGap = shoulder - side * out.y;
        bool seated = front > back && lap > .002 && lap < .10 && wallGap >= -.0001 && wallGap < .020 &&
                      skinGap >= -.002 && skinGap < .030;
        for (double t : {.25, .50, .75}) {
            const double y = in.y + t * (out.y - in.y);
            const double x = .80 - first(closeouts, {.80, y, z}, {-1, 0, 0});
            seated = seated && x >= back - 1e-8 && x <= front + 1e-8;
        }
        misses += !seated;
        report << "  mount z=" << z << " lap=" << lap << " wallGap=" << wallGap << " skinGap=" << skinGap << " seated=" << seated << '\n';
    }
    return misses;
}

void auditCowlView(const std::filesystem::path& root) {
    std::ostringstream report;
    report << std::setprecision(9);
    int totalRear = 0, totalWrong = 0, totalMountMisses = 0, totalCrossings = 0, totalMutationMisses = 0;
    for (bool electric : {false, true})
        for (double degrees : {0., 32., 65.}) {
            StudioDisplayRequest r;
            r.surface = DisplaySurface::ModelStudio;
            r.presentation = DisplayPresentation::Design;
            r.electric = electric;
            r.hoodDegrees = degrees;
            r.crankRadians = 0;
            r.effects = false;
            const auto packet = makeStudioDisplay(r);
            if (degrees == 32) {
                const int crossings = strictPairsBetween(roundTriangles(packet, cowlCloseout), roundTriangles(packet, cowlShoulder), .08);
                report << (electric ? "EV" : "ICE") << " closeout-to-shoulder crossings=" << crossings << '\n';
                totalCrossings += crossings;
            }
            for (double side : {-1., 1.}) {
                const auto hits = sampleCowlView(packet, side);
                const Vec eye{3.28, side * .78, 1.30};
                int sampled = 0, nearRear = 0, rear = 0, wrong = 0;
                report << (electric ? "EV" : "ICE") << ' ' << (side > 0 ? "left" : "right") << ' ' << degrees << '\n';
                for (int row = 0; row <= cowlMaxRow; ++row)
                    for (int col = cowlMinCol; col <= cowlMaxCol; ++col) {
                        const auto& hit = hits[row * cowlCols + col - cowlMinCol];
                        if (hit.ray.x == 0)
                            continue;
                        ++sampled;
                        const auto point = hit.batch ? eye + hit.ray * hit.distance : Vec{};
                        const bool tail = hit.batch && point.x < -1.95;
                        rear += tail;
                        nearRear += tail && reportedCowlPixel(col, row);
                        const bool witness = degrees > 0 && cowlWitness(col, row);
                        if (tail || witness || (degrees == 0 && reportedCowlPixel(col, row))) {
                            const auto* part = hit.batch;
                            const bool expected = degrees > 0 ? installedCowlHit(part, point, side)
                                                              : part && (part->component == "hood" || part->component == "body-shell") && point.x > .9;
                            wrong += !expected && (witness || degrees == 0);
                            report << "  " << (side < 0 ? col : 1279 - col) << ',' << row << " first=";
                            if (part)
                                report << point.x << ',' << point.y << ',' << point.z << ' ' << part->component << ' ' << part->materialPart;
                            else
                                report << "none";
                            report << (expected ? " PASS" : " WRONG") << '\n';
                        }
                    }
                if (degrees == 32)
                    totalMountMisses += cowlMountMisses(packet, side, report);
                if (!electric && degrees == 32 && wrong == 0) {
                    const auto sameSide = [&](const DisplayBatch& b) {
                        return cowlCloseout(b) && side * b.vertices.front().position.y > 0;
                    };
                    auto altered = packet;
                    std::erase_if(altered, sameSide);
                    const int removed = cowlMutationMisses(altered, side);
                    altered = packet;
                    for (auto& b : altered)
                        if (sameSide(b))
                            b.materialPart.clear();
                    const int unclassified = cowlMutationMisses(altered, side);
                    altered = packet;
                    double outer = 0;
                    for (const auto& b : altered)
                        if (sameSide(b))
                            for (const auto& v : b.vertices)
                                outer = std::max(outer, side * v.position.y);
                    for (auto& b : altered)
                        if (sameSide(b))
                            for (auto& v : b.vertices)
                                v.position.y = .70 * v.position.y + .30 * side * outer;
                    const int narrowed = cowlMutationMisses(altered, side);
                    totalMutationMisses += (removed == 0) + (unclassified == 0) + (narrowed == 0);
                    report << "  rejected witnesses: removed=" << removed << " wrong part=" << unclassified << " narrowed=" << narrowed << '\n';
                }
                totalRear += rear;
                totalWrong += wrong;
                report << "  sampled=" << sampled << " reportedRear=" << nearRear << " fieldRear=" << rear << " wrongWitnesses=" << wrong << '\n';
            }
        }
    write(root / "cowl-sightlines.txt", report.str());
    require(totalRear == 0 && totalWrong == 0 && totalMountMisses == 0 && totalCrossings == 0 && totalMutationMisses == 0,
            "cowl sightlines or installed side returns failed: rear=" + std::to_string(totalRear) + " wrong=" + std::to_string(totalWrong) +
                " mount=" + std::to_string(totalMountMisses) + " crossings=" + std::to_string(totalCrossings) + " accepted mutants=" + std::to_string(totalMutationMisses));
}

bool rearCloseout(const DisplayBatch& batch) {
    return batch.component == "interior" && batch.materialPart.ends_with("/rear-parcel-closeout");
}

struct CabinTriangle {
    Vec a, b, c;
    const DisplayBatch* batch;
    std::array<Vec, 3> bounds;
};

struct CabinHit {
    const DisplayBatch* batch = nullptr;
    double distance = std::numeric_limits<double>::infinity();
};

struct CabinRayHits {
    CabinHit first, opaque, lamp, cavity;
    // Two distinct wall distances. A shared triangulation edge counts once.
    std::array<double, 2> glass{std::numeric_limits<double>::infinity(), std::numeric_limits<double>::infinity()};
};

// With eyes inside the mesh, projected bounds need near-plane clipping. A
// world-space tree indexes the uploaded triangles once for all 86,705 rays.
class CabinRayScene {
  public:
    explicit CabinRayScene(const DisplayPacket& packet) {
        for (const auto& batch : packet) {
            if (!batch.visible || batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip ||
                batch.primitive == DisplayPrimitive::Points)
                continue;
            std::vector<Vec> points;
            points.reserve(batch.vertices.size());
            // Match the Studio binary upload and apply the batch transform after Float32 quantization.
            for (const auto& vertex : batch.vertices) {
                const Vec p = vertex.position;
                points.push_back(displayPoint(batch.matrix, {static_cast<float>(p.x), static_cast<float>(p.y), static_cast<float>(p.z)}));
            }
            const auto ids = studioDisplayIndices(batch);
            for (std::size_t i = 0; i < ids.size(); i += 3) {
                const Vec a = points[ids[i]], b = points[ids[i + 1]], c = points[ids[i + 2]];
                const Vec lo{std::min({a.x, b.x, c.x}), std::min({a.y, b.y, c.y}), std::min({a.z, b.z, c.z})};
                const Vec hi{std::max({a.x, b.x, c.x}), std::max({a.y, b.y, c.y}), std::max({a.z, b.z, c.z})};
                triangles_.push_back({a, b, c, &batch, {lo, hi, (a + b + c) * (1. / 3.)}});
            }
        }
        require(!triangles_.empty(), "cabin ray packet has no visible meshes");
        build(0, triangles_.size());
    }

    CabinRayHits cast(Vec eye, Vec direction, double near, bool removeCloseout = false) const {
        CabinRayHits hits;
        intersect(0, eye, direction, near, removeCloseout, hits);
        return hits;
    }

  private:
    struct Node {
        Vec lo, hi;
        std::size_t begin, end, left = 0, right = 0;
    };

    std::vector<CabinTriangle> triangles_;
    std::vector<Node> nodes_;

    std::size_t build(std::size_t begin, std::size_t end) {
        Node node{triangles_[begin].bounds[0], triangles_[begin].bounds[1], begin, end};
        for (std::size_t i = begin + 1; i < end; ++i) {
            const Vec lo = triangles_[i].bounds[0], hi = triangles_[i].bounds[1];
            node.lo = {std::min(node.lo.x, lo.x), std::min(node.lo.y, lo.y), std::min(node.lo.z, lo.z)};
            node.hi = {std::max(node.hi.x, hi.x), std::max(node.hi.y, hi.y), std::max(node.hi.z, hi.z)};
        }
        const std::size_t index = nodes_.size();
        nodes_.push_back(node);
        if (end - begin > 12) {
            const Vec span = node.hi - node.lo;
            const auto axis = span.x >= span.y && span.x >= span.z ? &Vec::x : span.y >= span.z ? &Vec::y
                                                                                                : &Vec::z;
            const std::size_t mid = begin + (end - begin) / 2;
            std::nth_element(triangles_.begin() + begin, triangles_.begin() + mid, triangles_.begin() + end,
                             [axis](const CabinTriangle& a, const CabinTriangle& b) { return a.bounds[2].*axis < b.bounds[2].*axis; });
            const auto left = build(begin, mid), right = build(mid, end);
            nodes_[index].left = left;
            nodes_[index].right = right;
        }
        return index;
    }

    void intersect(std::size_t i, Vec eye, Vec dir, double near, bool removeCloseout, CabinRayHits& hits) const {
        const auto& node = nodes_[i];
        double lo = near, hi = hits.opaque.distance;
        constexpr double eps = 1e-9;
        for (const auto axis : {&Vec::x, &Vec::y, &Vec::z}) {
            const double low = node.lo.*axis - eye.*axis - eps, high = node.hi.*axis - eye.*axis + eps;
            if (dir.*axis == 0) {
                if (low > 0 || high < 0)
                    return;
                continue;
            }
            const double enter = low / (dir.*axis), exit = high / (dir.*axis);
            lo = std::max(lo, std::min(enter, exit));
            hi = std::min(hi, std::max(enter, exit));
            if (lo > hi)
                return;
        }
        if (node.left != 0) {
            intersect(node.left, eye, dir, near, removeCloseout, hits);
            intersect(node.right, eye, dir, near, removeCloseout, hits);
            return;
        }
        for (std::size_t j = node.begin; j < node.end; ++j) {
            const auto& t = triangles_[j];
            const auto& batch = *t.batch;
            double d;
            if ((removeCloseout && rearCloseout(batch)) || !rayTriangle(eye, dir, t.a, t.b, t.c, d) || d < near || d > hits.opaque.distance)
                continue;
            if (d < hits.first.distance)
                hits.first = {&batch, d};
            const bool transparent = batch.style.blend || batch.style.rgba.a < 1;
            if (!transparent && d < hits.opaque.distance)
                hits.opaque = {&batch, d};
            const auto& part = batch.materialPart;
            if (part.find("/tail-lamp") != std::string::npos && d < hits.lamp.distance)
                hits.lamp = {&batch, d};
            if (part.ends_with("/tail-lamp-cavity") && d < hits.cavity.distance)
                hits.cavity = {&batch, d};
            if (transparent && batch.component == "glass" && std::abs(d - hits.glass[0]) > 1e-6) {
                if (d < hits.glass[0]) {
                    hits.glass[1] = hits.glass[0];
                    hits.glass[0] = d;
                } else {
                    hits.glass[1] = std::min(hits.glass[1], d);
                }
            }
        }
    }
};

constexpr Vec cabinRearTarget{-2.38, 0, 1.01};

CabinRayHits cabinPixel(const CabinRayScene& scene, Vec eye, Vec target, int x, int y, bool removeCloseout = false) {
    const Vec dir = archPixelRay(eye, target, x, y);
    // The Studio camera's near plane is .05 m along its forward direction.
    return scene.cast(eye, dir, .05 / dot(dir, unit(target - eye)), removeCloseout);
}

const char* cabinHitComponent(const CabinHit& hit) {
    return hit.batch ? hit.batch->component.c_str() : "background";
}

bool cabinInteriorHit(const CabinHit& hit) {
    return hit.batch && hit.batch->component == "interior";
}

bool cabinTailLeak(const CabinRayHits& hits, Vec eye, Vec dir) {
    return (hits.lamp.batch && hits.lamp.distance <= hits.opaque.distance) ||
           (hits.opaque.batch && hits.opaque.batch->component == "body-shell" && (eye + dir * hits.opaque.distance).x < -2.15);
}

bool cabinWindowOpen(const CabinRayHits& hits) {
    return hits.first.batch && hits.first.batch->component == "glass" && hits.glass[1] < hits.opaque.distance;
}

int cabinNeighborViews(const CabinRayScene& scene, std::ostream& report) {
    int failures = 0;
    const auto record = [&](const char* name, const CabinRayHits& hit, bool ok) {
        failures += !ok;
        report << "  " << name << " first=" << cabinHitComponent(hit.first) << " opaque=" << cabinHitComponent(hit.opaque)
               << " glass=" << hit.glass[0] << ',' << hit.glass[1] << (ok ? " PASS" : " FAIL") << '\n';
    };
    constexpr Vec foreEye{-.57, 0, 1.13}, foreTarget{2, 0, .93};
    const auto fore = cabinPixel(scene, foreEye, foreTarget, 639, 359);
    record("front windshield", fore, cabinWindowOpen(fore) && fore.glass[0] > 1.0);
    for (const double side : {-1., 1.}) {
        const Vec sideEye{-.45, side * .33, 1.09};
        const auto window = scene.cast(sideEye, {0, side, 0}, .05);
        record("side window", window, cabinWindowOpen(window) && window.glass[1] < .55);
        const Vec doorEye{-.45, side * .45, .83}, doorDir{0, side, 0};
        const auto door = scene.cast(doorEye, doorDir, .05);
        const Vec point = doorEye + doorDir * door.opaque.distance;
        record("door card", door, cabinInteriorHit(door.opaque) && std::abs(point.y - side * .565) < .001 && !rearCloseout(*door.opaque.batch));
    }

    // End-on exterior camera. Probe each lamp independently, retaining the
    // translucent layers and the opaque cavity behind them in the same ray.
    constexpr Vec tailEye{-4.75, 0, .87}, tailTarget{-2.35, 0, .76};
    for (const int side : {-1, 1}) {
        int lenses = 0, cavities = 0;
        for (int y = 235; y <= 475; y += 4)
            for (int x = 675; x <= 1155; x += 4) {
                const auto hit = cabinPixel(scene, tailEye, tailTarget, side > 0 ? x : 1279 - x, y);
                const bool lens = hit.first.batch && (hit.first.batch->materialPart.ends_with("/tail-lamp-lens") ||
                                                      hit.first.batch->materialPart.ends_with("/tail-lamp-guide"));
                lenses += lens;
                cavities += hit.cavity.batch && hit.cavity.distance <= hit.opaque.distance;
            }
        const bool ok = lenses > 0 && cavities > 0;
        failures += !ok;
        report << "  exterior side=" << side << " first lens/guide=" << lenses << " visible cavity=" << cavities
               << (ok ? " PASS" : " FAIL") << '\n';
    }
    return failures;
}

int cabinSeamViews(const CabinRayScene& scene, DesignCurve curve, std::ostream& report) {
    const bool b = curve == DesignCurve::B;
    struct Probe {
        const char* name;
        Vec eye;
        double fov;
        int x, y;
        std::string_view previous;
    };
    const std::array probes{
        Probe{"backlight seam", {.12, 0, 1.12}, 28, b ? 170 : 147, b ? 74 : 94, "/shell"},
        Probe{"low oblique", {.16, .075, 1.065}, 28, 128, 160, b ? "/rear-diffuser" : "/shell"},
        Probe{"rear passenger left", {-.52, .32, 1.19}, 41, b ? 31 : 7, b ? 88 : 107, "/shell"},
        Probe{"rear passenger right", {-.52, -.32, 1.19}, 41, b ? 254 : 286, b ? 88 : 107, "/shell"},
    };
    int failures = 0;
    for (const auto& probe : probes) {
        // Project the independent 288x162 survey pixel centers onto the
        // 1280x720, 28 degree ray plane, retaining the original field of view.
        const double scale = std::tan(probe.fov * pi / 360) / std::tan(14 * pi / 180) * (720. / 162.);
        const Vec ray = archPixelRay(probe.eye, cabinRearTarget, 639.5 + (probe.x + .5 - 144) * scale, 359.5 + (probe.y + .5 - 81) * scale);
        const double near = .05 / dot(ray, unit(cabinRearTarget - probe.eye));
        const auto hit = scene.cast(probe.eye, ray, near);
        const auto hidden = scene.cast(probe.eye, ray, near, true);
        const Vec point = hit.opaque.batch ? probe.eye + ray * hit.opaque.distance : Vec{};
        const bool ok = hit.first.batch && hit.first.batch == hit.opaque.batch && rearCloseout(*hit.opaque.batch) &&
                        point.x > -1.80 && point.x < -1.10 && hidden.first.batch && hidden.first.batch == hidden.opaque.batch &&
                        hidden.opaque.batch->materialPart.ends_with(probe.previous) && hidden.opaque.distance > hit.opaque.distance;
        failures += !ok;
        report << "  " << probe.name << " (" << probe.x << ',' << probe.y << ") first=" << cabinHitComponent(hit.first)
               << '/' << (hit.first.batch ? hit.first.batch->materialPart : "") << " point=" << point.x << ',' << point.y << ',' << point.z
               << " without=" << (hidden.opaque.batch ? hidden.opaque.batch->materialPart : "") << (ok ? " PASS" : " FAIL") << '\n';
    }
    return failures;
}

int cabinCloseoutFit(const DisplayPacket& packet, std::ostream& report) {
    const auto closeout = roundTriangles(packet, rearCloseout);
    const auto neighbors = roundTriangles(packet, [](const DisplayBatch& b) {
        return b.visible && (b.component == "interior" || b.component == "glass" || b.component == "body-shell") && !rearCloseout(b);
    });
    const int openEdges = boundaryEdges(closeout), sharedEdges = edgesSharedByMoreThanTwo(closeout);
    const int flipped = sameDirectionSharedEdges(closeout);
    const int duplicate = exactDuplicateTriangles(closeout);
    const int penetration = strictPairsBetween(closeout, neighbors, .08) + strictPairs(closeout, .08);
    const double volume = std::accumulate(closeout.begin(), closeout.end(), 0., [](double sum, const RoundTri& tri) {
        return sum + dot(tri.a, cross(tri.b, tri.c)) / 6.;
    });
    report << "  installation faces=" << closeout.size() << " open=" << openEdges << " nonmanifold=" << sharedEdges
           << " flipped=" << flipped << " duplicates=" << duplicate << " intersections=" << penetration << " volumeM3=" << volume << '\n';

    if (closeout.empty())
        return 1;
    std::vector<RoundTri> shelf, cards, deck;
    for (const auto& t : neighbors) {
        const auto box = triBox(t);
        if (t.component == "interior" && std::abs(box.lo.x + 1.48) < 1e-8 && std::abs(box.hi.x + 1.48) < 1e-8)
            shelf.push_back(t);
        if (t.component == "interior" && std::abs(box.lo.x + 1.15) < 1e-8 && std::abs(box.hi.x + 1.15) < 1e-8)
            cards.push_back(t);
        if (t.component == "body-shell" && box.lo.x < -1.6 && box.hi.x > -1.85 && box.hi.z > .85)
            deck.push_back(t);
    }
    const auto nearest = [](Vec point, const std::vector<RoundTri>& faces) {
        double gap = std::numeric_limits<double>::infinity();
        for (const auto& face : faces)
            gap = std::min(gap, pointWindowTriangleDistance(point, face));
        return gap;
    };
    double shelfContact = 0, deckContact = 0;
    std::array<double, 2> cardContact{};
    double rear = 0;
    for (const auto& t : closeout)
        rear = std::min(rear, triBox(t).lo.x);
    std::set<std::pair<WeldKey, WeldKey>> edges;
    for (const auto& tri : closeout) {
        const Vec points[]{tri.a, tri.b, tri.c};
        for (int i = 0; i < 3; ++i) {
            const Vec a = points[i], b = points[(i + 1) % 3], mid = (a + b) * .5;
            const auto ka = weldKey(a), kb = weldKey(b);
            if (!edges.emplace(std::min(ka, kb), std::max(ka, kb)).second)
                continue;
            const auto seated = [&](const std::vector<RoundTri>& faces, double gap) {
                return std::max({nearest(a, faces), nearest(b, faces), nearest(mid, faces)}) < gap;
            };
            if (std::abs(mid.x + 1.48) < .005 && std::abs(mid.y) < .49 && seated(shelf, .00025))
                shelfContact += distance(a, b);
            if (std::abs(mid.x + 1.15) < .005 && std::abs(mid.y) > .56 && seated(cards, .00025))
                cardContact[mid.y > 0] += distance(a, b);
            if (mid.x < rear + .006 && seated(deck, .005))
                deckContact += distance(a, b);
        }
    }

    // Actual longitudinal sections across the width must resolve a chamfer
    // between the central shelf land and the visible top. Count the projected
    // X/Z widths in that facet, independently of triangle subdivision.
    double chamfer = std::numeric_limits<double>::infinity();
    for (double y : {-.42, -.13, .13, .42}) {
        double dx = 0, dz = 0;
        for (const auto& seg : cutRearFin(closeout, y)) {
            if (std::min(seg.a.x, seg.b.x) <= -1.49 || seg.normal.x <= .1 || seg.normal.z <= .1)
                continue;
            dx += std::abs(seg.a.x - seg.b.x);
            dz += std::abs(seg.a.z - seg.b.z);
        }
        chamfer = std::min({chamfer, dx, dz});
    }
    const bool owned = std::all_of(packet.begin(), packet.end(), [](const DisplayBatch& b) {
        return !rearCloseout(b) || (b.visible && b.owner == "interior" && b.canonicalPart == "interior" && !b.style.blend && b.style.rgba.a == 1);
    });
    report << "  installation shelf contactM=" << shelfContact << " door contactM=" << cardContact[0] << ',' << cardContact[1]
           << " deck seamM=" << deckContact << " chamferM=" << chamfer << " interior owner=" << owned << '\n';
    return openEdges || sharedEdges || flipped || duplicate || penetration || volume <= 0 || shelfContact < .30 || deckContact < .30 ||
           std::min(cardContact[0], cardContact[1]) < .010 || chamfer < .0005 || !owned;
}

void auditCabinRear(const std::filesystem::path& root) {
    constexpr std::array eyes{Vec{.12, 0, 1.05}, Vec{.12, 0, 1.12}, Vec{.12, 0, 1.23}, Vec{.12, .38, 1.16}, Vec{.12, -.38, 1.16}};
    constexpr std::array<std::array<int, 2>, 18> controls{{
        {478, 575},
        {785, 573},
        {640, 550},
        {640, 620},
        {639, 359},
        {462, 565},
        {480, 588},
        {495, 576},
        {783, 577},
        {818, 565},
        {790, 589},
        {639, 475},
        {639, 575},
        {639, 350},
        {639, 390},
        {400, 584},
        {883, 584},
        {640, 642},
    }};
    // Original #428 lamp and central tail-shell witnesses. The two side pixels
    // are original door/seat occlusion controls. All three window rows are tested.
    constexpr std::array witnesses{0, 1, 2, 5, 6, 7, 8, 9, 10, 12};
    std::ostringstream report;
    report << std::setprecision(9);
    int failures = 0, leaks = 0;
    for (const auto curve : {DesignCurve::A, DesignCurve::B})
        for (bool electric : {false, true}) {
            StudioDisplayRequest request;
            request.surface = DisplaySurface::ModelStudio;
            request.presentation = DisplayPresentation::Design;
            request.designCurve = curve;
            request.electric = electric;
            request.crankRadians = 0;
            request.effects = false;
            const auto packet = makeStudioDisplay(request);
            const CabinRayScene scene(packet);
            request.alternatePaint = true;
            const auto alternate = makeStudioDisplay(request);
            sameGeometry(packet, alternate);
            for (std::size_t i = 0; i < packet.size(); ++i)
                require(packet[i].style.blend == alternate[i].style.blend && packet[i].style.rgba.a == alternate[i].style.rgba.a,
                        "cabin paint change altered optical depth classification");
            auto primary = request;
            primary.alternatePaint = false;
            require(studioDisplayPayload(packet, primary).binary == studioDisplayPayload(alternate, request).binary,
                    "cabin paint change altered uploaded triangles");
            report << (electric ? "EV" : "ICE") << " curve " << (curve == DesignCurve::A ? 'A' : 'B') << " paints A/B identical optical geometry\n";
            failures += cabinNeighborViews(scene, report) + cabinCloseoutFit(packet, report) + cabinSeamViews(scene, curve, report);
            int mutantLamps = 0, mutantShell = 0, closeoutMisses = 0;
            for (std::size_t view = 0; view < eyes.size(); ++view) {
                const Vec eye = eyes[view], forward = unit(cabinRearTarget - eye);
                report << "eye " << eye.x << ',' << eye.y << ',' << eye.z << '\n';
                for (std::size_t i = 0; i < controls.size(); ++i) {
                    const auto [x, y] = controls[i];
                    const Vec dir = archPixelRay(eye, cabinRearTarget, x, y);
                    const auto hit = scene.cast(eye, dir, .05 / dot(dir, forward));
                    const Vec point = hit.opaque.batch ? eye + dir * hit.opaque.distance : Vec{};
                    const bool rearLeak = cabinTailLeak(hit, eye, dir);
                    bool ok = !rearLeak;
                    if (view >= 3 || i == 15 || i == 16)
                        ok &= cabinInteriorHit(hit.opaque);
                    if (view < 3 && curve == DesignCurve::A && (i == 4 || i == 13 || i == 14))
                        ok &= cabinWindowOpen(hit) && !hit.opaque.batch && (eye + dir * hit.glass[0]).x < -1.;
                    if (view < 3 && std::find(witnesses.begin(), witnesses.end(), static_cast<int>(i)) != witnesses.end()) {
                        const auto removed = cabinPixel(scene, eye, cabinRearTarget, x, y, true);
                        const bool blockedByCloseout = hit.opaque.batch && rearCloseout(*hit.opaque.batch) && point.x < -1.08 && point.x > -2.15;
                        const bool needsCloseout = cabinTailLeak(removed, eye, dir);
                        ok &= cabinInteriorHit(hit.opaque) && (!needsCloseout || blockedByCloseout);
                        closeoutMisses += needsCloseout && !blockedByCloseout;
                        if (needsCloseout) {
                            const bool lampVisible = removed.lamp.batch && removed.lamp.distance <= removed.opaque.distance;
                            mutantLamps += lampVisible;
                            mutantShell += !lampVisible;
                        }
                    }
                    failures += !ok;
                    report << "  control " << x << ',' << y << " first=" << cabinHitComponent(hit.first)
                           << " opaque=" << cabinHitComponent(hit.opaque) << '/' << (hit.opaque.batch ? hit.opaque.batch->materialPart : "")
                           << " point=" << point.x << ',' << point.y << ',' << point.z << " glass=" << hit.glass[0] << ',' << hit.glass[1]
                           << (ok ? " PASS" : " FAIL") << '\n';
                }
                if (view < 3 && curve == DesignCurve::B) {
                    // Curve B's opaque deck is higher. The curve A rows above
                    // still exercise coverage, while these rays cross its backlight.
                    for (int y : {250, 270, 285}) {
                        const Vec dir = archPixelRay(eye, cabinRearTarget, 639, y);
                        const auto hit = scene.cast(eye, dir, .05 / dot(dir, forward));
                        const bool clear = cabinWindowOpen(hit) && !hit.opaque.batch && (eye + dir * hit.glass[0]).x < -1.;
                        failures += !clear;
                        report << "  curve B rear window 639," << y << " first=" << cabinHitComponent(hit.first)
                               << " glass=" << hit.glass[0] << ',' << hit.glass[1] << (clear ? " PASS" : " FAIL") << '\n';
                    }
                }
                int sampled = 0, escaped = 0;
                const auto probe = [&](int x, int y) {
                    ++sampled;
                    const Vec dir = archPixelRay(eye, cabinRearTarget, x, y);
                    const auto hit = scene.cast(eye, dir, .05 / dot(dir, forward));
                    if (!cabinTailLeak(hit, eye, dir))
                        return;
                    if (escaped++ < 8)
                        report << "  sweep leak " << x << ',' << y << " opaque=" << cabinHitComponent(hit.opaque)
                               << " part=" << (hit.opaque.batch ? hit.opaque.batch->materialPart : "") << '\n';
                };
                for (int y : {335, 397, 460, 515, 550, 573, 594, 605, 639})
                    for (int x = 440; x <= 840; x += 10)
                        probe(x, y);
                // Uniform surround plus a tighter grid below the rear opening,
                // sampled symmetrically about the 639.5-pixel centerline.
                for (int y = 4; y < 720; y += 12)
                    for (int x = 3; x < 640; x += 12) {
                        probe(x, y);
                        probe(1279 - x, y);
                    }
                for (int y = 500; y <= 680; y += 3)
                    for (int x = 382; x < 640; x += 3) {
                        probe(x, y);
                        probe(1279 - x, y);
                    }
                leaks += escaped;
                report << "  sweep sampled=" << sampled << " tail leaks=" << escaped << '\n';
            }
            report << "  missing-panel control leaks lamps=" << mutantLamps << " shell=" << mutantShell
                   << " intact witness misses=" << closeoutMisses << '\n';
            failures += mutantLamps == 0 || mutantShell == 0;
        }
    write(root / "rear-cabin-sightlines.txt", report.str());
    require(leaks == 0 && failures == 0, "rear cabin sightlines: tail leaks=" + std::to_string(leaks) +
                                             " control/mutation failures=" + std::to_string(failures) + "; see rear-cabin-sightlines.txt");
}

} // namespace
int main(int argc, char** argv) {
    try {
        const auto root = std::filesystem::path(argc > 1 ? argv[1] : "studio-display-qa");
        std::filesystem::create_directories(root);
        requireDetectorCases();
        // Exercise independent Trim before a complete vehicle can warm the design skin cache.
        auditStandaloneMirrorTrim(DesignCurve::A);
        auditStandaloneMirrorTrim(DesignCurve::B);
        // Given: the actual default sculpted Scene with all available structural groups shown.
        StudioDisplayRequest request;
        request.showStructure = true;
        // When: the native authority produces repeated packets and a paint-only B variant.
        const auto a = makeStudioDisplay(request), again = makeStudioDisplay(request);
        auto bRequest = request;
        bRequest.alternatePaint = true;
        const auto b = makeStudioDisplay(bRequest);
        const auto pa = studioDisplayPayload(a, request), repeat = studioDisplayPayload(again, request), pb = studioDisplayPayload(b, bRequest);
        // Then: binary geometry and assembly are identical; only explicitly classified paint changes.
        require(pa.binary == repeat.binary && pa.manifest == repeat.manifest, "display output nondeterministic");
        require(pa.binary == pb.binary, "paint changed position/normal/index bytes");
        sameGeometry(a, b);
        require(field(pa.manifest, "displayAssemblyHash") == field(pb.manifest, "displayAssemblyHash"), "paint changed display assembly identity");
        require(field(pa.manifest, "displayAppearanceHash") != field(pb.manifest, "displayAppearanceHash"), "paint has no appearance identity");
        std::size_t paint = 0, fixed = 0;
        for (std::size_t i = 0; i < a.size(); ++i) {
            const auto& p = a[i].style;
            const auto& q = b[i].style;
            const bool same = p.rgba.r == q.rgba.r && p.rgba.g == q.rgba.g && p.rgba.b == q.rgba.b && p.rgba.a == q.rgba.a;
            if (p.bodyPaint) {
                require(!same, "native paint did not change");
                ++paint;
            } else {
                require(same, "glass/rubber/metal/fixed cue recolored");
                ++fixed;
            }
            require(p.bodyPaint == q.bodyPaint && p.specular == q.specular && p.shininess == q.shininess && p.lighting == q.lighting && p.blend == q.blend && p.lineWidth == q.lineWidth && p.pointSize == q.pointSize, "paint changed fixed material properties");
        }
        require(paint == 13 && fixed > 100, "native material classification lost actual parts");
        save(root / "default-A", a, request);
        save(root / "default-B", b, bRequest);
        // Given: native DisplayParts group names and actual merged body draw lists.
        const auto groups = studioDisplayBoundaries(request);
        // When: component ownership and wheel instance schedules are inspected.
        std::set<std::string> instances;
        std::set<std::string> owners;
        for (const auto& p : a) {
            owners.insert(p.owner);
            if (!p.instance.empty())
                instances.insert(p.instance);
        }
        // Then: merged cabin/trim are never presented as independently separable solids.
        require(groups.size() == 8 && groups[1].status == "merged" && groups[1].owner == "body" && groups[6].status == "merged" && groups[6].owner == "body", "sculpted Qt group boundaries changed");
        require(instances == std::set<std::string>{"FL", "FR", "RL", "RR"}, "missing actual wheel instances");
        require(owners == std::set<std::string>{"body", "wheels", "engine", "drivetrain", "suspension", "interior"}, "wrong actual owners");
        auto studio = request;
        studio.surface = DisplaySurface::ModelStudio;
        require(studioDisplayBoundaries(studio)[5].status == "unavailable" && studioDisplayBoundaries(studio)[4].owner == "engine", "Model Studio unavailable/merged boundaries falsified");
        // Given: canonical closed engineering buffers, fixed independently of display packets.
        const auto& g = studioGeometry();
        const auto shell = makeStudioDisplayComponent(DisplayComponent::BodyShell);
        // When: the body shell is selected by the same component/patch predicate as Qt.
        std::vector<Vec> expected;
        for (const auto& f : g.faces)
            if (f.component == 0 && f.patch != BodyPatch::Hood && f.patch != BodyPatch::Glass)
                for (auto v : f.vertex)
                    expected.push_back(g.vertices[v]);
        // Then: every body vertex has the exact canonical Float64 coordinates.
        require(shell.size() == 1 && shell[0].vertices.size() == expected.size(), "body primitive/vertex schedule changed");
        for (std::size_t i = 0; i < expected.size(); ++i)
            require(distance(expected[i], shell[0].vertices[i].position) == 0, "body vertex differs from canonical master");
        // Given: the original seat back's native T(-.08,-.38,.85) RY(-12 degrees).
        const auto interior = makeStudioDisplayComponent(DisplayComponent::Interior);
        // When: its emitted local vertex is transformed by the packet matrix.
        bool seat = false;
        for (const auto& p : interior)
            if (std::abs(p.matrix[12] + .08) < 1e-12 && std::abs(p.matrix[13] + .38) < 1e-12 && std::abs(p.matrix[14] - .85) < 1e-12) {
                const auto v = p.vertices.front().position;
                const double c = std::cos(-12 * pi / 180), s = std::sin(-12 * pi / 180);
                const Vec q{-.08 + c * v.x + s * v.z, -.38 + v.y, .85 - s * v.x + c * v.z};
                require(distance(displayPoint(p.matrix, v), q) < 1e-12, "independent original seat transform mismatch");
                seat = true;
                break;
            }
        // Then: that real rotated piece exists, rather than a replacement axis-aligned box.
        require(seat, "actual angled seat geometry absent");
        std::ofstream cases(root / "keyframes.csv");
        cases << "surface,mode,phaseDeg,hoodDeg,batches,binarySha256\n";
        // Given: all four existing I4 modes and all requested phase keyframes.
        studio.object = DisplayObject::Engine;
        // When: native packets consume the existing StudioAssembly at each keyframe.
        for (int mode = 0; mode < 4; ++mode)
            for (int degree : {0, 180, 360, 540, 720}) {
                studio.mode = static_cast<EngineMode>(mode);
                studio.crankRadians = degree * pi / 180;
                const auto p = makeStudioDisplay(studio);
                // Given the actual moving primitives, When emitted at every
                // required keyframe, Then each lies in the certified full-cycle
                // material envelope (including hub/journal constructive unions).
                auto materialRequest = studio;
                materialRequest.effects = false;
                const auto moving = makeStudioDisplayComponent(DisplayComponent::EngineMoving, materialRequest);
                AssemblyRequest assemblyRequest;
                assemblyRequest.mode = studio.mode;
                assemblyRequest.crankRadians = studio.crankRadians;
                const auto envelopes = assemblyMovingEnvelopes(makeStudioAssembly(assemblyRequest));
                std::size_t movingVertices = 0;
                for (const auto& batch : moving)
                    for (const auto& vertex : batch.vertices) {
                        const auto q = displayPoint(batch.matrix, vertex.position);
                        require(std::any_of(envelopes.begin(), envelopes.end(), [&](const auto& e) { return std::abs(q.x - e.center.x) <= e.half.x + 1e-12 && std::abs(q.y - e.center.y) <= e.half.y + 1e-12 && std::abs(q.z - e.center.z) <= e.half.z + 1e-12; }), "emitted moving geometry escaped its certified full-phase envelope");
                        ++movingVertices;
                    }
                require(movingVertices > 0, "moving-geometry envelope correspondence was vacuous");
                const auto payload = studioDisplayPayload(p, studio);
                require(!p.empty(), "missing I4 mode");
                for (const auto& batch : p)
                    require(batch.owner == "engine", "standalone I4 leaked driving scene geometry");
                const auto dir = root / ("mode-" + std::to_string(mode) + "-phase-" + std::to_string(degree));
                save(dir, p, studio);
                cases << "model-studio," << mode << ',' << degree << ",0," << p.size() << ',' << vehicle::common::sha256(payload.binary) << '\n';
            }
        // Then: 0/32/65-degree hood transforms match an independent hinge rotation too.
        studio.object = DisplayObject::Body;
        studio.mode = EngineMode::Assembled;
        studio.crankRadians = 30 * pi / 180;
        for (int degrees : {0, 32, 65}) {
            studio.hoodDegrees = degrees;
            const auto p = makeStudioDisplay(studio);
            bool found = false;
            for (const auto& batch : p)
                if (batch.component == "hood") {
                    const auto v = batch.vertices.front().position;
                    const Vec hinge{1.02, 0, top(1.02, 0).z}, d = v - hinge;
                    const double t = degrees * pi / 180;
                    const Vec expectedPoint = hinge + Vec{std::cos(t) * d.x - std::sin(t) * d.z, d.y, std::sin(t) * d.x + std::cos(t) * d.z};
                    require(distance(displayPoint(batch.matrix, v), expectedPoint) < 1e-12, "hood axis/pivot mismatch");
                    found = true;
                }
            require(found, "hood geometry absent");
            save(root / ("hood-" + std::to_string(degrees)), p, studio);
            cases << "model-studio,0,30," << degrees << ',' << p.size() << ',' << vehicle::common::sha256(studioDisplayPayload(p, studio).binary) << '\n';
        }
        // Given: malformed external state or mutated serialized geometry.
        auto fuel = studio;
        fuel.hoodDegrees = 0;
        fuel.electric = false;
        auto electric = fuel;
        electric.electric = true;
        const auto fuelPacket = makeStudioDisplay(fuel), electricPacket = makeStudioDisplay(electric);
        require(field(studioDisplayPayload(fuelPacket, fuel).manifest, "displayAssemblyHash") != field(studioDisplayPayload(electricPacket, electric).manifest, "displayAssemblyHash"), "ICE and EV assembly identities collided");
        const auto iceManifest = studioVerifiedAssemblyManifest(makeStudioAssembly(), false);
        const auto evManifest = studioVerifiedAssemblyManifest(makeStudioAssembly(), true);
        require(field(iceManifest, "assemblyHash") != field(evManifest, "assemblyHash"), "verified whole-model identity omitted the powertrain family");
        require(iceManifest.find("\"hoodPowerPackaging\":\"PASS\"") != std::string::npos && evManifest.find("\"hoodPowerPackaging\":\"PASS\"") != std::string::npos, "visual furniture broke hood packaging");
        require(iceManifest.find("\"solverReady\":false") != std::string::npos && evManifest.find("\"solverReady\":false") != std::string::npos, "assembly manifest promoted solverReady");
        require(std::none_of(electricPacket.begin(), electricPacket.end(), [](const auto& b) { return b.component == "engine-bay" || b.component == "engine-moving"; }) && std::any_of(electricPacket.begin(), electricPacket.end(), [](const auto& b) { return b.component == "electric-bay"; }), "EV bay manufactured an I4 instance");
        std::ofstream failures(root / "rejections.csv");
        failures << "scenario,status,diagnostic\n";
        const double nan = std::numeric_limits<double>::quiet_NaN();
        // When: it crosses the native factory/payload boundary.
        rejects(failures, "unknown-component", [&] { (void)makeStudioDisplayComponent(static_cast<DisplayComponent>(999)); });
        rejects(failures, "unknown-surface", [&] {auto r=request;r.surface=static_cast<DisplaySurface>(99);(void)makeStudioDisplay(r); });
        rejects(failures, "unknown-object", [&] {auto r=request;r.object=static_cast<DisplayObject>(99);(void)makeStudioDisplay(r); });
        rejects(failures, "unknown-mode", [&] {auto r=request;r.mode=static_cast<EngineMode>(99);(void)makeStudioDisplay(r); });
        rejects(failures, "mixed-driving-I4-object", [&] {auto r=request;r.object=DisplayObject::Engine;(void)makeStudioDisplay(r); });
        rejects(failures, "driving-cutaway", [&] {auto r=request;r.mode=EngineMode::Cutaway;(void)makeStudioDisplay(r); });
        rejects(failures, "driving-open-hood", [&] {auto r=request;r.hoodDegrees=32;(void)makeStudioDisplay(r); });
        rejects(failures, "body-engine-mode", [&] {auto r=request;r.surface=DisplaySurface::ModelStudio;r.mode=EngineMode::Cutaway;(void)makeStudioDisplay(r); });
        rejects(failures, "standalone-I4-hood", [&] {auto r=request;r.surface=DisplaySurface::ModelStudio;r.object=DisplayObject::Engine;r.hoodDegrees=32;(void)makeStudioDisplay(r); });
        rejects(failures, "component-surface-mismatch", [&] {auto r=request;r.surface=DisplaySurface::ModelStudio;(void)makeStudioDisplayComponent(DisplayComponent::SceneEngine,r); });
        rejects(failures, "nonplanar-wheel-centre", [&] { (void)makeStudioDisplayComponent(DisplayComponent::Wheel, request, {wheelX, wheelY, .35}); });
        rejects(failures, "nan-phase", [&] {auto r=request;r.crankRadians=nan;(void)makeStudioDisplay(r); });
        rejects(failures, "nan-hood", [&] {auto r=request;r.hoodDegrees=nan;(void)makeStudioDisplay(r); });
        rejects(failures, "hood-outside-domain", [&] {auto r=request;r.hoodDegrees=66;(void)makeStudioDisplay(r); });
        rejects(failures, "unknown-presentation", [&] {auto r=request;r.presentation=static_cast<DisplayPresentation>(9);(void)makeStudioDisplay(r); });
        rejects(failures, "curve-b-on-native", [&] {auto r=request;r.designCurve=DesignCurve::B;(void)makeStudioDisplay(r); });
        rejects(failures, "nan-wheel", [&] { (void)makeStudioDisplayComponent(DisplayComponent::Wheel, request, {0, nan, 0}); });
        rejects(failures, "unknown-wheel-side", [&] { (void)makeStudioDisplayComponent(DisplayComponent::Wheel); });
        rejects(failures, "nan-vertex", [&] {auto p=shell;p[0].vertices[0].position.x=nan;validateStudioDisplay(p); });
        rejects(failures, "nan-normal", [&] {auto p=shell;p[0].vertices[0].normal.y=nan;validateStudioDisplay(p); });
        rejects(failures, "nan-transform", [&] {auto p=shell;p[0].matrix[12]=nan;validateStudioDisplay(p); });
        rejects(failures, "nan-material", [&] {auto p=shell;p[0].style.rgba.r=static_cast<float>(nan);validateStudioDisplay(p); });
        rejects(failures, "unknown-packet-component", [&] {auto p=shell;p[0].component="invented";validateStudioDisplay(p); });
        rejects(failures, "unknown-group", [&] {auto p=shell;p[0].canonicalPart="invented";validateStudioDisplay(p); });
        rejects(failures, "unknown-primitive", [&] {auto p=shell;p[0].primitive=static_cast<DisplayPrimitive>(99);validateStudioDisplay(p); });
        rejects(failures, "incomplete-triangle", [&] {auto p=shell;p[0].vertices.pop_back();validateStudioDisplay(p); });
        // Then: errors are explicit and no geometry packet claims scientific readiness.
        require(pa.manifest.find("\"scientificStatus\":\"UNKNOWN\"") != std::string::npos && pa.manifest.find("\"solverReady\":false") != std::string::npos && pa.manifest.find("\"mapEligible\":false") != std::string::npos, "display promoted scientific eligibility");
        // Fastback studio anchors, read from studio_model.hpp: wheelX=1.4, wheelY=0.86, wheelRadius=0.35.
        // Station span is 4.70 m (-2.35..2.35). The shell bbox below is the measured display envelope.
        require(std::abs(wheelX - 1.4) < 1e-15 && std::abs(wheelY - .86) < 1e-15 && std::abs(wheelRadius - .35) < 1e-15, "studio wheel anchors drifted");
        require(std::abs(2 * wheelX - 2.8) < 1e-15 && std::abs(2 * wheelY - 1.72) < 1e-15, "wheelbase or track drifted");
        std::set<std::string> tyreInstances, caliperInstances, rotorInstances;
        std::size_t visualParts = 0;
        for (const auto& batch : a) {
            if (batch.component == "body-shell")
                require(batch.materialPart.rfind(visualSurfaceId, 0) != 0, "engineering shell relabeled as visual furniture");
            if (batch.materialPart.rfind(visualSurfaceId, 0) == 0)
                ++visualParts;
            if (batch.assemblyRole == "wheel-tyre" && !batch.instance.empty())
                tyreInstances.insert(batch.instance);
            if (batch.assemblyRole == "wheel-caliper" && !batch.instance.empty())
                caliperInstances.insert(batch.instance);
            if (batch.assemblyRole == "wheel-rotor" && !batch.instance.empty())
                rotorInstances.insert(batch.instance);
        }
        require(visualParts > 8, "visual-v1 furniture missing");
        require(tyreInstances == instances && caliperInstances == instances && rotorInstances == instances, "wheel motion roles missing");
        double shellMinX = 8, shellMaxX = -8;
        for (const auto& vertex : shell[0].vertices) {
            shellMinX = std::min(shellMinX, vertex.position.x);
            shellMaxX = std::max(shellMaxX, vertex.position.x);
        }
        const double shellLength = shellMaxX - shellMinX;
        require(shellLength > 4.4 && shellLength < 4.9, "measured shell length left the fastback envelope");
        for (const auto& id : instances) {
            const double sx = id[0] == 'F' ? wheelX : -wheelX, sy = id[1] == 'L' ? wheelY : -wheelY;
            Vec sum{};
            std::size_t count = 0;
            double maxRadius = 0;
            bool caliperInside = false;
            for (const auto& batch : a) {
                if (batch.instance != id)
                    continue;
                for (const auto& vertex : batch.vertices) {
                    const auto p = displayPoint(batch.matrix, vertex.position);
                    if (batch.assemblyRole == "wheel-tyre") {
                        sum = sum + p;
                        ++count;
                        maxRadius = std::max(maxRadius, std::hypot(p.x - sx, p.z - .35));
                    }
                    if (batch.assemblyRole == "wheel-caliper") {
                        const double radial = std::hypot(p.x - sx, p.z - .35);
                        require(radial < .22, "caliper left the wheel");
                        caliperInside = true;
                    }
                }
            }
            require(count > 0 && caliperInside, "tyre or caliper samples missing");
            const Vec center = sum * (1. / static_cast<double>(count));
            require(std::abs(center.x - sx) < 2e-3 && std::abs(center.y - sy) < 2e-3 && std::abs(center.z - .35) < 2e-3, "tyre centroid left the locked wheel centre");
            require(maxRadius > .34 && maxRadius < .351, "tyre radius left 0.35 m");
        }
        for (int cycle = 0; cycle < 3; ++cycle) {
            const auto reloaded = makeStudioDisplay(request);
            require(studioDisplayPayload(reloaded, request).binary == pa.binary, "repeated load changed display bytes");
        }
        write(root / "visual-anchors.json", std::string("{\"visualSurfaceId\":\"") + visualSurfaceId + "\",\"wheelbaseM\":2.8,\"trackM\":1.72,\"wheelRadiusM\":0.35,\"wheelCenterZM\":0.35,\"measuredShellLengthM\":" + std::to_string(shellLength) + ",\"shellMinXM\":" + std::to_string(shellMinX) + ",\"shellMaxXM\":" + std::to_string(shellMaxX) + ",\"lengthNote\":\"station span is 4.70 m; shell bbox is the measured display envelope\",\"solverReady\":false,\"mapEligible\":false,\"scientificStatus\":\"UNKNOWN\"}");
        const auto beforeGeometry = studioGeometryManifest(studioGeometry());
        const auto scientificHash = field(beforeGeometry, "scientificGeometryHash");
        require(beforeGeometry.find("\"scientificValidation\":\"unvalidated\"") != std::string::npos, "scientific qualification changed before the design skin");
        require(std::abs(designWidth(DesignCurve::A, 1.4) - width(1.4)) < 1e-12 && std::abs(designWidth(DesignCurve::A, -1.4) - width(-1.4)) < 1e-12, "design width moved a wheel arch");
        require(std::abs(designWidth(DesignCurve::B, wheelX) - width(wheelX)) < 1e-12, "curve B moved the front arch");
        require(hoodCrown(1.02, 0) == 0 && hoodCrown(2.26, 0) == 0 && hoodCrown(1.64, 0.76) == 0 && hoodCrown(1.64, 0) > 0.04, "hood crown does not die on the cut");
        require(distance(designTop(DesignCurve::A, 1.02, 0.4), top(1.02, 0.4)) == 0, "hinge section left the engineering hard point");
        require(designTop(DesignCurve::A, 1.64, 0).z > top(1.64, 0).z + 0.03, "hood center did not leave the flat engineering chord");
        const double oldWindshield = engineeringCenterSlope(0.55);
        double steepA = 0, steepB = 0;
        for (double x = 0.20; x < 1.02; x += 0.02) {
            steepA = std::min(steepA, designCenterSlope(DesignCurve::A, x));
            steepB = std::min(steepB, designCenterSlope(DesignCurve::B, x));
        }
        require(oldWindshield < -0.95 && steepA > -0.75 && steepB < steepA, "curve choice is not visible in the windshield slope");
        require(designCenter(DesignCurve::A, -2.35) < 0.78 && designCenter(DesignCurve::A, -2.35) > 0.70, "curve A tail did not fall");
        require(designCenter(DesignCurve::B, -1.30) > designCenter(DesignCurve::A, -1.30) + 0.05, "curve B has no extra rear section");
        require(designCenter(DesignCurve::A, -0.70) > 1.30, "curve A roof entered the cabin");
        require(designSide(DesignCurve::B, 0.52, 0.22, 1).y - designSide(DesignCurve::A, 0.52, 0.22, 1).y > 0.006, "lower door has no single shallow recess");
        require(std::abs(designSide(DesignCurve::A, 0.52, 0.22, 1).y + designSide(DesignCurve::A, 0.52, 0.22, -1).y) < 1e-9, "door recess is not mirrored");
        StudioDisplayRequest design;
        design.surface = DisplaySurface::ModelStudio;
        design.presentation = DisplayPresentation::Design;
        design.effects = false;
        design.crankRadians = 0;
        const auto nativeBody = makeStudioDisplay(StudioDisplayRequest{});
        auto designRequest = design;
        const auto designBody = makeStudioDisplay(designRequest);
        auto curveB = designRequest;
        curveB.designCurve = DesignCurve::B;
        const auto comparison = makeStudioDisplay(curveB);
        const auto nativePayload = studioDisplayPayload(nativeBody, StudioDisplayRequest{});
        const auto designPayload = studioDisplayPayload(designBody, designRequest);
        const auto comparisonPayload = studioDisplayPayload(comparison, curveB);
        require(nativePayload.binary != designPayload.binary, "design skin shares the engineering display hash");
        require(field(nativePayload.manifest, "displayGeometryHash") != field(designPayload.manifest, "displayGeometryHash"), "design and native geometry hashes collided");
        require(field(designPayload.manifest, "displayGeometryHash") != field(comparisonPayload.manifest, "displayGeometryHash"), "curve A and curve B share one hash");
        require(nativePayload.manifest.find("造型展示") == std::string::npos, "native export was labeled as a design skin");
        require(designPayload.manifest.find("\"presentationLabel\":\"造型展示\"") != std::string::npos, "design export omitted 造型展示");
        require(field(designPayload.manifest, "designSurfaceId") == designSurfaceId && field(designPayload.manifest, "designCurve") == "A", "production mount is not curve A");
        require(field(comparisonPayload.manifest, "designSurfaceId") == designComparisonSurfaceId && field(comparisonPayload.manifest, "designCurve") == "B", "curve B was published as the production mount");
        require(field(designPayload.manifest, "engineeringBodyId") == engineeringBodyId && field(nativePayload.manifest, "engineeringBodyId") == engineeringBodyId, "engineering identity changed");
        require(field(studioGeometryManifest(studioGeometry()), "scientificGeometryHash") == scientificHash, "design skin mutated the engineering qualification");
        auto countRole = [](const DisplayPacket& packet, const char* component, const std::string& prefix) {
            std::size_t n = 0;
            for (const auto& batch : packet)
                if (batch.component == component && batch.materialPart.rfind(prefix, 0) == 0)
                    ++n;
            return n;
        };
        require(countRole(designBody, "body-shell", designSurfaceId) > 0 && countRole(designBody, "glass", designSurfaceId) > 0 && countRole(designBody, "hood", designSurfaceId) > 0, "design skin did not replace shell, glass and hood");
        for (const auto& batch : designBody)
            if (batch.component == "body-shell" || batch.component == "glass" || batch.component == "hood")
                require(batch.materialPart.rfind(designSurfaceId, 0) == 0 && batch.materialPart.find(visualSurfaceId) == std::string::npos, "design skin reused the engineering or furniture identity");
        for (const auto& batch : nativeBody)
            if (batch.component == "body-shell")
                require(batch.materialPart.empty(), "native shell was relabeled");
        double designMinX = 8, designMaxX = -8;
        std::size_t shellVertices = 0;
        for (const auto& batch : designBody)
            if (batch.component == "body-shell" || batch.component == "hood" || batch.component == "glass")
                for (const auto& vertex : batch.vertices) {
                    const auto p = displayPoint(batch.matrix, vertex.position);
                    designMinX = std::min(designMinX, p.x);
                    designMaxX = std::max(designMaxX, p.x);
                    if (batch.component == "body-shell")
                        ++shellVertices;
                    if (batch.component == "body-shell" && p.z > 0.75 && hoodAt(p.x, 0) && std::abs(p.y) < 0.2 && p.x > 1.08 && p.x < 2.20)
                        require(false, "design shell filled the hood opening");
                }
        require(shellVertices > 100 && designMinX < -2.30 && designMaxX > 2.30 && designMaxX - designMinX < 4.85, "design shell left the fastback length");
        for (const auto& id : instances) {
            const double sx = id[0] == 'F' ? wheelX : -wheelX, sy = id[1] == 'L' ? wheelY : -wheelY;
            Vec sum{};
            std::size_t count = 0;
            for (const auto& batch : designBody)
                if (batch.instance == id && batch.assemblyRole == "wheel-tyre")
                    for (const auto& vertex : batch.vertices) {
                        sum = sum + displayPoint(batch.matrix, vertex.position);
                        ++count;
                    }
            const Vec center = sum * (1. / static_cast<double>(count));
            require(std::abs(center.x - sx) < 2e-3 && std::abs(center.y - sy) < 2e-3 && std::abs(center.z - .35) < 2e-3, "design presentation moved a wheel");
        }
        auto designIce = designRequest;
        designIce.electric = false;
        auto designEv = designRequest;
        designEv.electric = true;
        const auto iceHood = auditStudioHoodPackaging(designIce, makeStudioDisplay(designIce));
        const auto evHood = auditStudioHoodPackaging(designEv, makeStudioDisplay(designEv));
        const auto witness = [](const HoodPackagingAudit& audit) {
            std::ostringstream out;
            out << std::setprecision(8) << audit.detail << " [" << audit.movingComponent << '/' << audit.fixedComponent << ']';
            for (const auto& p : audit.witnessMoving)
                out << " (" << p.x << ',' << p.y << ',' << p.z << ')';
            return out.str();
        };
        require(iceHood.passed && evHood.passed, "design hood intersected the shell or bay: " + witness(iceHood) + " / " + witness(evHood));
        std::ostringstream sections;
        sections << std::setprecision(8);
        sections << "{\"productionCurve\":\"A\",\"comparisonCurve\":\"B\",\"continuity\":\"C2 quintic knots match the engineering basis; the hood crown and hinge blend are C1. Curvature is sampled by finite differences, not a certified G2 CAD join.\",\"sections\":[";
        bool firstSample = true;
        for (double x : {-2.35, -1.70, -1.30, -0.70, -0.15, 0.35, 0.55, 1.02, 1.64, 2.26, 2.35}) {
            if (!firstSample)
                sections << ',';
            firstSample = false;
            const auto slopeOf = [](auto surface, double sample) {
                const double h = 1e-3;
                return (surface(sample + h) - surface(sample - h)) / (2 * h);
            };
            const auto engineeringSurface = [](double sample) { return top(sample, 0).z; };
            const auto curveSurface = [](DesignCurve curve) { return [curve](double sample) { return designTop(curve, sample, 0).z; }; };
            sections << "{\"x\":" << x << ",\"engineeringZ\":" << engineeringSurface(x) << ",\"curveAZ\":" << designTop(DesignCurve::A, x, 0).z << ",\"curveBZ\":" << designTop(DesignCurve::B, x, 0).z
                     << ",\"engineeringSlope\":" << slopeOf(engineeringSurface, x) << ",\"curveASlope\":" << slopeOf(curveSurface(DesignCurve::A), x) << ",\"curveBSlope\":" << slopeOf(curveSurface(DesignCurve::B), x)
                     << ",\"engineeringWidth\":" << width(x) << ",\"curveAWidth\":" << designWidth(DesignCurve::A, x) << ",\"curveBWidth\":" << designWidth(DesignCurve::B, x)
                     << ",\"hoodCrown\":" << hoodCrown(x, 0) << '}';
        }
        sections << "],\"oldVisibleProblems\":["
                 << "{\"view\":\"ortho-side\",\"problem\":\"hood chord is nearly straight and the windshield slope reaches about -1\",\"section\":\"x 0.30 to 2.26\",\"effect\":\"curve A crowns the hood 46 mm and keeps the windshield slope above -0.75\",\"missing\":\"clay and stripe frames are NOT_RUN on this host\"},"
                 << "{\"view\":\"ortho-side\",\"problem\":\"tail deck stays near 0.91 m and the end cap is tall\",\"section\":\"x -2.35 to -1.55\",\"effect\":\"curve A drops the visible deck to about 0.77 m and keeps a falling slope\",\"missing\":\"lamp cavities are unchanged\"},"
                 << "{\"view\":\"ortho-top\",\"problem\":\"plan width does not narrow through the rear half of the front door\",\"section\":\"x 0.25 and x -1.15\",\"effect\":\"curve A tucks the door 16 mm and opens the rear shoulder 10 mm without moving y at x=±1.4\",\"missing\":\"mirror shells stay on the old housing coordinates\"},"
                 << "{\"view\":\"clay-hero\",\"problem\":\"the product model-studio shell is the engineering mesh\",\"section\":\"body-shell / glass / hood\",\"effect\":\"design presentation replaces those three and labels 造型展示\",\"missing\":\"final paint, wheels, lamp cavities and mirror shells\"}"
                 << "],\"replay\":{\"presentation\":[\"native\",\"design\"],\"curve\":[\"A\",\"B\"],\"hoodDeg\":[0,32,65],\"electric\":[false,true],\"cameras\":[\"ortho-front\",\"ortho-rear\",\"ortho-side\",\"ortho-top\",\"hero\",\"rear\",\"side\"],\"stripes\":[0,1,2],\"frames\":\"NOT_RUN\"}}";
        write(root / "design-surface.json", sections.str());
        save(root / "design-A", designBody, designRequest);
        auditDoorSeams(root, designBody, comparison);
        auditWindowCloseout(root, designBody, designRequest);
        auditMirrorFit(root, designBody);
        save(root / "design-B", comparison, curveB);
        save(root / "native-body", nativeBody, StudioDisplayRequest{});
        requireFacing(nativeBody, "native");
        for (double hood : {0., 32., 65.})
            for (bool electric : {false, true}) {
                auto posed = designRequest;
                posed.hoodDegrees = hood;
                posed.electric = electric;
                requireFacing(makeStudioDisplay(posed), std::string(electric ? "design-ev-" : "design-ice-") + std::to_string(hood));
            }
        {
            const double us[]{0, .08, .15, .25, .42, .58, .76, .9, 1};
            std::vector<DisplayVertex> shell;
            for (const auto& batch : designBody)
                if (batch.component == "body-shell" && batch.materialPart.find("/shell") != std::string::npos)
                    shell.insert(shell.end(), batch.vertices.begin(), batch.vertices.end());
            for (double x : {-2.35, 2.35})
                for (double sign : {-1., 1.})
                    for (double u : us) {
                        const Vec corner = designSide(DesignCurve::A, x, u, sign);
                        bool sharp = false;
                        int near = 0;
                        bool sidedNormal = false;
                        for (const auto& vertex : shell) {
                            const double gap = distance(vertex.position, corner);
                            if (gap <= 1e-5)
                                sharp = true;
                            if (gap > designExposedEdgeRadius * 1.7)
                                continue;
                            ++near;
                            if (std::abs(vertex.normal.y) > 0.2)
                                sidedNormal = true;
                        }
                        require(!sharp, "exposed end still keeps the sharp side station");
                        require(near >= 2 && sidedNormal, "end and side no longer meet through a sided transition");
                    }
            requireExportedShellSolid(root / "design-A" / "display.bin", designBody);
            requireExportedShellSolid(root / "design-B" / "display.bin", comparison);
            const auto exported = readDesignShell(root / "design-A" / "display.bin", designBody);
            std::ostringstream transitions;
            transitions << std::setprecision(8) << "{\"designRadiusM\":" << designExposedEdgeRadius << ",\"minimumRadiusM\":0.0005,\"stations\":[";
            const auto tailEdge = designTop(DesignCurve::A, -2.35, .18) - designTop(DesignCurve::A, -2.35, 0);
            const Vec tail = designTop(DesignCurve::A, -2.35, .09);
            requireBoundaryTransition(exported, "tail-centerline", tail, tailEdge, designTopNormalAt(-2.35, .09), designEndNormalAt(-2.35, 1, .09), transitions);
            transitions << ',';
            const auto noseEdge = designTop(DesignCurve::A, 2.35, .18) - designTop(DesignCurve::A, 2.35, 0);
            const Vec nose = designTop(DesignCurve::A, 2.35, .09);
            requireBoundaryTransition(exported, "nose-centerline", nose, noseEdge, designTopNormalAt(2.35, .09), designEndNormalAt(2.35, 1, .09), transitions);
            transitions << ',';
            const Vec shoulderA = designSide(DesignCurve::A, 2.32, 1, -1), shoulderB = designSide(DesignCurve::A, 2.35, 1, -1);
            const Vec shoulder = (shoulderA + shoulderB) * .5;
            requireBoundaryTransition(exported, "front-shoulder-outer", shoulder, shoulderB - shoulderA, designTopNormalAt(2.335, -1), designSideNormalAt(2.335, 1, -1, 0), transitions);
            transitions << "]}";
            write(root / "boundary-transition.json", transitions.str());
        }
        auditWheelRound(designBody, root);
        auditNativeArch(root);
        auditRearWellFloor(root);
        auditLampAndTail(root);
        auditSideSkirtContinuity(root);
        auditFrontPillarSplit(root);
        auditDesignWellView(designBody, comparison, designRequest, root);
        auditCowlView(root);
        require(std::none_of(nativeBody.begin(), nativeBody.end(), rearCloseout), "rear parcel closeout leaked into native mode");
        auditCabinRear(root);
        write(root / "receipt.json", "{\"passed\":true,\"deterministic\":true,\"paintOnly\":true,\"paintBatches\":13,\"groups\":8,\"wheelInstances\":4,\"engineKeyframes\":20,\"hoodKeyframes\":3,\"rejectedCases\":26,\"productionCurve\":\"A\",\"scientificStatus\":\"UNKNOWN\"}");
        std::cout << "PASS studio.display; artifacts=" << root.string() << " batches=" << a.size() << " paint=" << paint << " fixed=" << fixed << " scientificStatus=UNKNOWN\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
