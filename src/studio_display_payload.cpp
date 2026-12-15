#include "studio_display_internal.hpp"
#include "vehicle/display_parts.hpp"
#include "vehicle/common/sha256.hpp"
#include <bit>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>

namespace vehicle::studio {
namespace detail {
void validateRequest(const StudioDisplayRequest& r) {
    switch (r.surface) {
    case DisplaySurface::SculptedScene:
    case DisplaySurface::ModelStudio:
        break;
    default:
        throw std::invalid_argument("unknown display surface");
    }
    switch (r.object) {
    case DisplayObject::Body:
    case DisplayObject::Engine:
        break;
    default:
        throw std::invalid_argument("unknown display object");
    }
    (void)engineLayout(r.mode);
    if (!std::isfinite(r.crankRadians))
        throw std::invalid_argument("nonfinite display crank phase");
    (void)hoodTransform(r.hoodDegrees);
    if (r.surface == DisplaySurface::SculptedScene && (r.object != DisplayObject::Body || r.mode != EngineMode::Assembled || r.hoodDegrees != 0))
        throw std::invalid_argument("sculpted-scene is a closed body with static driving powertrain; I4 modes/hood require model-studio");
    if (r.surface == DisplaySurface::ModelStudio && ((r.object == DisplayObject::Body && r.mode != EngineMode::Assembled) || (r.object == DisplayObject::Engine && r.hoodDegrees != 0)))
        throw std::invalid_argument("mode belongs to standalone I4; hood belongs to body view");
}
} // namespace detail

namespace {
bool finite(Vec p) {
    return std::isfinite(p.x) && std::isfinite(p.y) && std::isfinite(p.z);
}
const char* primitiveName(DisplayPrimitive p) {
    switch (p) {
    case DisplayPrimitive::Points:
        return "points";
    case DisplayPrimitive::Lines:
        return "lines";
    case DisplayPrimitive::LineStrip:
        return "line-strip";
    case DisplayPrimitive::Triangles:
        return "triangles";
    case DisplayPrimitive::TriangleFan:
        return "triangle-fan";
    case DisplayPrimitive::Quads:
        return "quads";
    case DisplayPrimitive::QuadStrip:
        return "quad-strip";
    }
    throw std::invalid_argument("unknown display primitive");
}
void number(std::ostringstream& s, double v) {
    if (!std::isfinite(v))
        throw std::invalid_argument("nonfinite display number");
    s << (v == 0 ? 0 : v);
}
template <class Range>
void numbers(std::ostringstream& s, const Range& values) {
    s << '[';
    bool comma = false;
    for (auto v : values) {
        if (comma)
            s << ',';
        comma = true;
        number(s, v);
    }
    s << ']';
}
void matrixJson(std::ostringstream& s, const DisplayMatrix& m) {
    numbers(s, m);
}
void put64(std::string& out, double v) {
    const auto bits = std::bit_cast<std::uint64_t>(v == 0 ? 0. : v);
    for (int k = 0; k < 8; ++k)
        out.push_back(char((bits >> (8 * k)) & 255));
}
void put32(std::string& out, std::uint32_t v) {
    for (int k = 0; k < 4; ++k)
        out.push_back(char((v >> (8 * k)) & 255));
}
} // namespace
std::vector<std::uint32_t> studioDisplayIndices(const DisplayBatch& b) {
    if (b.vertices.size() > std::numeric_limits<std::uint32_t>::max())
        throw std::invalid_argument("display batch too large");
    const auto n = static_cast<std::uint32_t>(b.vertices.size());
    std::vector<std::uint32_t> out;
    const auto triangle = [&](auto a, auto c, auto d) { out.insert(out.end(), {a, c, d}); };
    switch (b.primitive) {
    case DisplayPrimitive::Triangles:
        if (n % 3)
            throw std::invalid_argument("incomplete triangle");
        for (std::uint32_t i = 0; i < n; ++i)
            out.push_back(i);
        break;
    case DisplayPrimitive::Quads:
        if (n % 4)
            throw std::invalid_argument("incomplete quad");
        for (std::uint32_t i = 0; i < n; i += 4) {
            triangle(i, i + 1, i + 2);
            triangle(i, i + 2, i + 3);
        }
        break;
    case DisplayPrimitive::QuadStrip:
        if (n < 4 || n % 2)
            throw std::invalid_argument("incomplete quad strip");
        for (std::uint32_t i = 0; i + 3 < n; i += 2) {
            triangle(i, i + 1, i + 3);
            triangle(i, i + 3, i + 2);
        }
        break;
    case DisplayPrimitive::TriangleFan:
        if (n < 3)
            throw std::invalid_argument("incomplete triangle fan");
        for (std::uint32_t i = 1; i + 1 < n; ++i)
            triangle(0u, i, i + 1);
        break;
    case DisplayPrimitive::LineStrip:
        if (n < 2)
            throw std::invalid_argument("incomplete line strip");
        for (std::uint32_t i = 0; i + 1 < n; ++i)
            out.insert(out.end(), {i, i + 1});
        break;
    case DisplayPrimitive::Lines:
        if (n % 2)
            throw std::invalid_argument("incomplete line pairs");
        for (std::uint32_t i = 0; i < n; ++i)
            out.push_back(i);
        break;
    case DisplayPrimitive::Points:
        for (std::uint32_t i = 0; i < n; ++i)
            out.push_back(i);
        break;
    default:
        throw std::invalid_argument("unknown display primitive");
    }
    return out;
}
void validateStudioDisplay(const DisplayPacket& packet) {
    if (packet.empty())
        throw std::invalid_argument("empty display packet");
    for (const auto& b : packet) {
        bool component = false;
        for (int i = 0; i <= static_cast<int>(DisplayComponent::SceneSuspension); ++i)
            component = component || b.component == studioDisplayComponentName(static_cast<DisplayComponent>(i));
        if (!component)
            throw std::invalid_argument("unknown packet component");
        const auto& ids = vehicle::display::DisplayParts::canonicalIds;
        if (std::find(ids.begin(), ids.end(), b.canonicalPart) == ids.end() || std::find(ids.begin(), ids.end(), b.owner) == ids.end())
            throw std::invalid_argument("unknown packet group/owner");
        if (!b.instance.empty() && (b.canonicalPart != "wheels" || std::find(vehicle::display::DisplayParts::wheelIds.begin(), vehicle::display::DisplayParts::wheelIds.end(), b.instance) == vehicle::display::DisplayParts::wheelIds.end()))
            throw std::invalid_argument("unknown wheel instance");
        if (b.source != "src/model_studio.cpp#" + b.component && b.source != "src/vehicle_scene.cpp#" + b.component)
            throw std::invalid_argument("unknown primitive source binding");
        if (b.vertices.empty())
            throw std::invalid_argument("empty primitive");
        for (const auto& v : b.vertices)
            if (!finite(v.position) || !finite(v.normal) || dot(v.normal, v.normal) < 1e-24)
                throw std::invalid_argument("nonfinite vertex/normal");
        for (auto v : b.matrix)
            if (!std::isfinite(v))
                throw std::invalid_argument("nonfinite display transform");
        if (b.matrix[3] != 0 || b.matrix[7] != 0 || b.matrix[11] != 0 || b.matrix[15] != 1)
            throw std::invalid_argument("nonaffine display transform");
        for (float v : {b.style.rgba.r, b.style.rgba.g, b.style.rgba.b, b.style.rgba.a})
            if (!std::isfinite(v) || v < 0 || v > 1)
                throw std::invalid_argument("invalid display color");
        for (float v : b.style.specular)
            if (!std::isfinite(v) || v < 0 || v > 1)
                throw std::invalid_argument("invalid display specular");
        if (!std::isfinite(b.style.shininess) || b.style.shininess < 0 || b.style.shininess > 128 || !std::isfinite(b.style.lineWidth) || b.style.lineWidth <= 0 || !std::isfinite(b.style.pointSize) || b.style.pointSize <= 0)
            throw std::invalid_argument("invalid display material/width");
        (void)studioDisplayIndices(b);
    }
}
StudioDisplayPayload studioDisplayPayload(const DisplayPacket& packet, const StudioDisplayRequest& r) {
    detail::validateRequest(r);
    validateStudioDisplay(packet);
    std::size_t vertexCount = 0, indexCount = 0;
    for (const auto& b : packet) {
        vertexCount += b.vertices.size();
        indexCount += studioDisplayIndices(b).size();
    }
    std::string binary;
    binary.reserve(vertexCount * 48 + indexCount * 4);
    for (const auto& b : packet)
        for (const auto& v : b.vertices)
            for (double n : {v.position.x, v.position.y, v.position.z, v.normal.x, v.normal.y, v.normal.z})
                put64(binary, n);
    for (const auto& b : packet)
        for (auto i : studioDisplayIndices(b))
            put32(binary, i);
    std::ostringstream s, assembly, appearance;
    for (auto* p : {&s, &assembly, &appearance}) {
        p->imbue(std::locale::classic());
        *p << std::setprecision(17);
    }
    s << "{\"schema\":\"native-studio-display-1\",\"surface\":" << std::quoted(r.surface == DisplaySurface::SculptedScene ? "sculpted-scene" : "model-studio")
      << ",\"object\":" << std::quoted(r.object == DisplayObject::Body ? "body" : "engine") << ",\"mode\":" << static_cast<int>(r.mode) << ",\"crankRadians\":" << r.crankRadians << ",\"hoodDegrees\":" << r.hoodDegrees
      << ",\"electric\":" << (r.electric ? "true" : "false") << ",\"awd\":" << (r.awd ? "true" : "false") << ",\"neutralTrack\":" << (r.neutralTrack ? "true" : "false") << ",\"showStructure\":" << (r.showStructure ? "true" : "false") << ",\"effects\":" << (r.effects ? "true" : "false")
      << ",\"appearance\":" << std::quoted(r.alternatePaint ? "B" : "A") << ",\"sourceInputSha256\":" << std::quoted(studioDisplaySourceFingerprint())
      << ",\"engineeringBodyId\":" << std::quoted(engineeringBodyId) << ",\"scientificStatus\":\"UNKNOWN\",\"completeCollision\":\"UNKNOWN\",\"sweepStatus\":\"UNKNOWN\",\"solverReady\":false,\"mapEligible\":false,\"classification\":\"assumed display-only geometry, not a CFD boundary\",\"units\":\"metre\",\"frame\":\"right-handed X forward Y left Z up\",\"normalTransform\":\"inverse transpose of batch matrix, normalize\",\"groups\":[";
    bool comma = false;
    for (const auto& b : studioDisplayBoundaries(r)) {
        if (comma)
            s << ',';
        comma = true;
        s << "{\"id\":" << std::quoted(std::string(b.id)) << ",\"owner\":" << std::quoted(std::string(b.owner)) << ",\"status\":" << std::quoted(std::string(b.status)) << ",\"reason\":" << std::quoted(std::string(b.reason)) << '}';
    }
    s << "],\"wheelInstances\":[\"FL\",\"FR\",\"RL\",\"RR\"],\"buffer\":{\"file\":\"display.bin\",\"byteOrder\":\"little-endian\",\"vertexType\":\"Float64\",\"vertexStride\":48,\"vertexByteOffset\":0,\"vertexCount\":" << vertexCount << ",\"indexType\":\"Uint32\",\"indexByteOffset\":" << vertexCount * 48 << ",\"indexCount\":" << indexCount << ",\"byteLength\":" << binary.size() << ",\"sha256\":" << std::quoted(vehicle::common::sha256(binary)) << "},\"batches\":[";
    std::size_t vertexStart = 0, indexStart = 0;
    comma = false;
    for (const auto& b : packet) {
        const auto indices = studioDisplayIndices(b);
        if (comma)
            s << ',';
        comma = true;
        s << "{\"component\":" << std::quoted(b.component) << ",\"canonicalPart\":" << std::quoted(b.canonicalPart) << ",\"owner\":" << std::quoted(b.owner) << ",\"instance\":" << std::quoted(b.instance) << ",\"source\":" << std::quoted(b.source)
          << ",\"assemblyRole\":" << std::quoted(b.assemblyRole) << ",\"materialPart\":" << std::quoted(b.materialPart) << ",\"materialSolid\":" << b.materialSolid
          << ",\"constructionInstance\":" << std::quoted(b.constructionInstance) << ",\"constructionCell\":" << std::quoted(b.constructionCell)
          << ",\"primitive\":" << std::quoted(primitiveName(b.primitive)) << ",\"glPrimitive\":" << static_cast<unsigned>(b.primitive) << ",\"visible\":" << (b.visible ? "true" : "false") << ",\"vertexStart\":" << vertexStart << ",\"vertexCount\":" << b.vertices.size() << ",\"indexStart\":" << indexStart << ",\"indexCount\":" << indices.size() << ",\"matrix\":";
        matrixJson(s, b.matrix);
        s << ",\"rgba\":";
        numbers(s, std::array{b.style.rgba.r, b.style.rgba.g, b.style.rgba.b, b.style.rgba.a});
        s << ",\"specular\":";
        numbers(s, b.style.specular);
        s << ",\"materialClass\":" << std::quoted(b.style.bodyPaint ? "body-paint" : "native-fixed") << ",\"shininess\":" << b.style.shininess << ",\"lighting\":" << (b.style.lighting ? "true" : "false") << ",\"blend\":" << (b.style.blend ? "true" : "false") << ",\"lineWidth\":" << b.style.lineWidth << ",\"pointSize\":" << b.style.pointSize << '}';
        assembly << b.component << b.canonicalPart << b.owner << b.instance << b.visible;
        assembly << std::quoted(b.materialPart) << ':' << b.materialSolid << ':' << std::quoted(b.assemblyRole);
        assembly << ':' << std::quoted(b.constructionInstance) << ':' << std::quoted(b.constructionCell);
        matrixJson(assembly, b.matrix);
        numbers(appearance, std::array{b.style.rgba.r, b.style.rgba.g, b.style.rgba.b, b.style.rgba.a});
        numbers(appearance, b.style.specular);
        appearance << b.style.bodyPaint << b.style.shininess << b.style.lighting << b.style.blend << b.style.lineWidth << b.style.pointSize;
        vertexStart += b.vertices.size();
        indexStart += indices.size();
    }
    s << "],\"displayGeometryHash\":" << std::quoted(vehicle::common::sha256(binary)) << ",\"displayAssemblyHash\":" << std::quoted(vehicle::common::sha256(assembly.str() + binary)) << ",\"displayAppearanceHash\":" << std::quoted(vehicle::common::sha256(appearance.str()));
    const auto hash = vehicle::common::sha256(std::string("studio-display-1\0", 17) + s.str() + binary);
    s << ",\"displayAssetHash\":" << std::quoted(hash) << '}';
    return {s.str(), std::move(binary)};
}
} // namespace vehicle::studio
