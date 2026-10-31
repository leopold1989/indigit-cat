#include "vehicle/studio_geometry.hpp"
#include "vehicle/common/sha256.hpp"
#include <bit>
#include <iomanip>
#include <limits>
#include <map>
#include <numeric>
#include <set>
#include <sstream>
#include <tuple>

namespace vehicle::studio {
namespace {
std::ostringstream stream() {
    std::ostringstream s;
    s.imbue(std::locale::classic());
    s << std::setprecision(17);
    return s;
}
// Exact signed dyadic arithmetic for the represented binary64 coordinates.
// Limbs are little endian base 2^32; exponent stores the power of two.
struct Dyadic {
    int sign = 0, exponent = 0;
    std::vector<std::uint32_t> limb;
    explicit Dyadic(double value = 0) {
        const auto bits = std::bit_cast<std::uint64_t>(value);
        const auto e = (bits >> 52) & 2047;
        std::uint64_t m = bits & ((std::uint64_t{1} << 52) - 1);
        if (e) m |= std::uint64_t{1} << 52;
        if (!m) return;
        sign = bits >> 63 ? -1 : 1;
        exponent = e ? int(e) - 1023 - 52 : -1074;
        limb = {std::uint32_t(m), std::uint32_t(m >> 32)};
        trim();
    }
    void trim() {
        while (!limb.empty() && limb.back() == 0) limb.pop_back();
        if (limb.empty()) { sign = 0; exponent = 0; return; }
        while (limb.front() == 0) { limb.erase(limb.begin()); exponent += 32; }
        const int shift = std::countr_zero(limb.front());
        if (shift) {
            for (std::size_t i = 0; i < limb.size(); ++i)
                limb[i] = (limb[i] >> shift) | (i + 1 < limb.size() ? limb[i + 1] << (32 - shift) : 0);
            exponent += shift;
            while (limb.back() == 0) limb.pop_back();
        }
    }
};
std::vector<std::uint32_t> aligned(const Dyadic& a, int exponent) {
    if (!a.sign) return {};
    const auto shift = unsigned(a.exponent - exponent);
    std::vector<std::uint32_t> v(a.limb.size() + shift / 32 + 1);
    for (std::size_t i = 0; i < a.limb.size(); ++i) {
        const std::uint64_t word = std::uint64_t(a.limb[i]) << (shift % 32);
        v[i + shift / 32] |= std::uint32_t(word);
        v[i + shift / 32 + 1] |= std::uint32_t(word >> 32);
    }
    while (!v.empty() && v.back() == 0) v.pop_back();
    return v;
}
Dyadic operator-(Dyadic a) { a.sign = -a.sign; return a; }
Dyadic operator+(const Dyadic& a, const Dyadic& b) {
    if (!a.sign) return b;
    if (!b.sign) return a;
    Dyadic r;
    r.exponent = std::min(a.exponent, b.exponent);
    auto x = aligned(a, r.exponent), y = aligned(b, r.exponent);
    if (a.sign == b.sign) {
        const auto n = std::max(x.size(), y.size());
        x.resize(n); y.resize(n); r.limb.resize(n + 1);
        std::uint64_t carry = 0;
        for (std::size_t i = 0; i < n; ++i) {
            carry += std::uint64_t(x[i]) + y[i]; r.limb[i] = std::uint32_t(carry); carry >>= 32;
        }
        r.limb[n] = std::uint32_t(carry); r.sign = a.sign;
    } else {
        const bool smaller = x.size() != y.size() ? x.size() < y.size() :
            std::lexicographical_compare(x.rbegin(), x.rend(), y.rbegin(), y.rend());
        if (smaller) std::swap(x, y);
        r.sign = smaller ? b.sign : a.sign;
        y.resize(x.size()); r.limb.resize(x.size());
        std::uint64_t borrow = 0;
        for (std::size_t i = 0; i < x.size(); ++i) {
            const auto sub = std::uint64_t(y[i]) + borrow;
            r.limb[i] = std::uint32_t(std::uint64_t(x[i]) - sub); borrow = std::uint64_t(x[i]) < sub;
        }
    }
    r.trim(); return r;
}
Dyadic operator-(const Dyadic& a, const Dyadic& b) { return a + -b; }
Dyadic operator*(const Dyadic& a, const Dyadic& b) {
    Dyadic r;
    if (!a.sign || !b.sign) return r;
    r.sign = a.sign * b.sign; r.exponent = a.exponent + b.exponent;
    r.limb.resize(a.limb.size() + b.limb.size());
    for (std::size_t i = 0; i < a.limb.size(); ++i) {
        std::uint64_t carry = 0;
        for (std::size_t j = 0; j < b.limb.size(); ++j) {
            const auto word = std::uint64_t(a.limb[i]) * b.limb[j] + r.limb[i + j] + carry;
            r.limb[i + j] = std::uint32_t(word); carry = word >> 32;
        }
        r.limb[i + b.limb.size()] = std::uint32_t(carry);
    }
    r.trim(); return r;
}
int orient2(double ax, double ay, double bx, double by, double cx, double cy) {
    const double a = (ax-cx)*(by-cy), b = (ay-cy)*(bx-cx), d = a-b;
    const double bound = 16*std::numeric_limits<double>::epsilon()*(std::abs(a)+std::abs(b)) + 64*std::numeric_limits<double>::denorm_min();
    if (std::abs(d)>bound) return d>0?1:-1;
    return ((Dyadic(ax)-Dyadic(cx))*(Dyadic(by)-Dyadic(cy))-
            (Dyadic(ay)-Dyadic(cy))*(Dyadic(bx)-Dyadic(cx))).sign;
}
int orient3(Vec a, Vec b, Vec c, Vec d) {
    const Vec x=a-d,y=b-d,z=c-d;
    const double det=dot(x,cross(y,z));
    const double permanent=std::abs(x.x)*(std::abs(y.y*z.z)+std::abs(y.z*z.y))+
        std::abs(x.y)*(std::abs(y.z*z.x)+std::abs(y.x*z.z))+
        std::abs(x.z)*(std::abs(y.x*z.y)+std::abs(y.y*z.x));
    const double bound=64*std::numeric_limits<double>::epsilon()*permanent+64*std::numeric_limits<double>::denorm_min();
    if(std::abs(det)>bound) return det>0?1:-1;
    const auto xx=Dyadic(a.x)-Dyadic(d.x),xy=Dyadic(a.y)-Dyadic(d.y),xz=Dyadic(a.z)-Dyadic(d.z);
    const auto yx=Dyadic(b.x)-Dyadic(d.x),yy=Dyadic(b.y)-Dyadic(d.y),yz=Dyadic(b.z)-Dyadic(d.z);
    const auto zx=Dyadic(c.x)-Dyadic(d.x),zy=Dyadic(c.y)-Dyadic(d.y),zz=Dyadic(c.z)-Dyadic(d.z);
    return (xx*(yy*zz-yz*zy)+xy*(yz*zx-yx*zz)+xz*(yx*zy-yy*zx)).sign;
}
Vec project(Vec a,int axis) { return axis==0?Vec{a.y,a.z,0}:axis==1?Vec{a.x,a.z,0}:Vec{a.x,a.y,0}; }
int o2(Vec a,Vec b,Vec c) { return orient2(a.x,a.y,b.x,b.y,c.x,c.y); }
bool inside2(Vec p,const std::array<Vec,3>& t) {
    const int a=o2(t[0],t[1],p),b=o2(t[1],t[2],p),c=o2(t[2],t[0],p);
    return (a>=0&&b>=0&&c>=0)||(a<=0&&b<=0&&c<=0);
}
bool same(Vec a,Vec b) { return a.x==b.x&&a.y==b.y&&a.z==b.z; }
bool onSegment(Vec a,Vec b,Vec p) {
    return o2(a,b,p)==0 && p.x>=std::min(a.x,b.x)&&p.x<=std::max(a.x,b.x)&&
        p.y>=std::min(a.y,b.y)&&p.y<=std::max(a.y,b.y);
}
bool segmentCross2(Vec a,Vec b,Vec c,Vec d) {
    const int x=o2(a,b,c),y=o2(a,b,d),z=o2(c,d,a),w=o2(c,d,b);
    return x*y<0&&z*w<0;
}
int projectionAxis(const std::array<Vec,3>& t) {
    const auto n=cross(t[1]-t[0],t[2]-t[0]);
    return std::abs(n.x)>std::abs(n.y)?(std::abs(n.x)>std::abs(n.z)?0:2):(std::abs(n.y)>std::abs(n.z)?1:2);
}
// Returns true for contact beyond the exact common indexed simplex. Shared-vertex
// pairs are tested too; adjacency is never a blanket collision exemption.
bool intersects(const std::array<Vec,3>& a,const std::array<Vec,3>& b,
                const StudioFace& fa,const StudioFace& fb) {
    const auto shared=[&](int i,int j){return fa.component==fb.component&&fa.vertex[i]==fb.vertex[j];};
    const auto edgeAgainst=[&](const std::array<Vec,3>& x,const std::array<Vec,3>& t,bool reverse){
        const int axis=projectionAxis(t);
        const std::array<Vec,3> tp{project(t[0],axis),project(t[1],axis),project(t[2],axis)};
        const auto common=[&](int i,int j){return reverse?shared(j,i):shared(i,j);};
        for(int i=0;i<3;++i){
            const int k=(i+1)%3, s=orient3(t[0],t[1],t[2],x[i]),e=orient3(t[0],t[1],t[2],x[k]);
            if(s*e>0)continue;
            if(s*e<0){
                const int u=orient3(x[i],x[k],t[0],t[1]),v=orient3(x[i],x[k],t[1],t[2]),w=orient3(x[i],x[k],t[2],t[0]);
                if((u>=0&&v>=0&&w>=0)||(u<=0&&v<=0&&w<=0))return true;
            }
            if(s==0){
                bool allowed=false;for(int j=0;j<3;++j)allowed=allowed||common(i,j);
                if(!allowed&&inside2(project(x[i],axis),tp))return true;
            }
            if(s==0&&e==0){
                const Vec p=project(x[i],axis),q=project(x[k],axis);
                for(int j=0;j<3;++j){
                    const int l=(j+1)%3;
                    if(segmentCross2(p,q,tp[j],tp[l]))return true;
                    // A collinear overlap is allowed only along the shared edge.
                    const bool commonEdge=(common(i,j)&&common(k,l))||(common(i,l)&&common(k,j));
                    if(!commonEdge){
                        if(onSegment(p,q,tp[j])&&!same(tp[j],p)&&!same(tp[j],q))return true;
                        if(onSegment(tp[j],tp[l],p)&&!same(p,tp[j])&&!same(p,tp[l]))return true;
                    }
                }
            }
        }
        return false;
    };
    return edgeAgainst(a,b,false)||edgeAgainst(b,a,true);
}
struct Bounds { Vec low{8,8,8},high{-8,-8,-8}; };
void extend(Bounds& b,Vec p){b.low={std::min(b.low.x,p.x),std::min(b.low.y,p.y),std::min(b.low.z,p.z)};b.high={std::max(b.high.x,p.x),std::max(b.high.y,p.y),std::max(b.high.z,p.z)};}
bool overlaps(const Bounds& a,const Bounds& b){return a.low.x<=b.high.x&&b.low.x<=a.high.x&&a.low.y<=b.high.y&&b.low.y<=a.high.y&&a.low.z<=b.high.z&&b.low.z<=a.high.z;}
// Requires a closed, nondegenerate, intersection-free body. PASS means outside.
GeometryStatus outsideBody(Vec p,const StudioGeometry& g,const std::vector<std::array<Vec,3>>& triangles){
    Bounds body;
    for(std::size_t i=0;i<g.faces.size();++i)if(g.faces[i].component==0)for(auto v:triangles[i])extend(body,v);
    if(p.x<body.low.x||p.x>body.high.x||p.y<body.low.y||p.y>body.high.y||p.z<body.low.z||p.z>body.high.z)return GeometryStatus::Pass;
    const Vec outer{body.high.x+1,body.high.y+1,body.high.z+1};
    if(!std::isfinite(outer.x)||!std::isfinite(outer.y)||!std::isfinite(outer.z)||outer.x<=body.high.x||outer.y<=body.high.y||outer.z<=body.high.z)return GeometryStatus::Unknown;
    // Each endpoint is provably outside the body bounds. Never count an edge,
    // vertex or coplanar hit: retry a deterministic direction without epsilon.
    for(const Vec q:std::array<Vec,7>{{{outer.x,p.y,p.z},{p.x,outer.y,p.z},{p.x,p.y,outer.z},outer,
                                    {outer.x,body.low.y,p.z},{p.x,outer.y,body.low.z},{body.low.x,p.y,outer.z}}}){
        std::size_t crossings=0;bool ambiguous=false;
        for(std::size_t i=0;i<g.faces.size();++i){
            if(g.faces[i].component!=0)continue;
            const auto& t=triangles[i];const int s=orient3(t[0],t[1],t[2],p),e=orient3(t[0],t[1],t[2],q);
            if(s==0){
                const int axis=projectionAxis(t);
                if(inside2(project(p,axis),{project(t[0],axis),project(t[1],axis),project(t[2],axis)}))return GeometryStatus::Unknown;
                if(e==0){ambiguous=true;break;}
            }
            if(s*e>=0)continue;
            const int a=orient3(p,q,t[0],t[1]),b=orient3(p,q,t[1],t[2]),c=orient3(p,q,t[2],t[0]);
            if((a>=0&&b>=0&&c>=0)||(a<=0&&b<=0&&c<=0)){
                if(a==0||b==0||c==0){ambiguous=true;break;}
                ++crossings;
            }
        }
        if(!ambiguous)return crossings%2?GeometryStatus::Fail:GeometryStatus::Pass;
    }
    return GeometryStatus::Unknown;
}
std::vector<double> events(std::vector<double> knots,double density){
    std::sort(knots.begin(),knots.end());knots.erase(std::unique(knots.begin(),knots.end()),knots.end());
    std::vector<double> out;
    for(std::size_t i=0;i+1<knots.size();++i){const int n=std::max(1,int(std::ceil((knots[i+1]-knots[i])*density)));for(int j=0;j<n;++j)out.push_back(j==0?knots[i]:knots[i]+(knots[i+1]-knots[i])*j/n);}
    out.push_back(knots.back());return out;
}

std::string quotedAscii(const std::string& value) {
    // Producer IDs and appearance profile names are ASCII, hence already NFC.
    for (unsigned char c : value)
        if (c < 32 || c > 126) throw std::invalid_argument("studio identity requires printable ASCII IDs");
    auto s = stream(); s << std::quoted(value); return s.str();
}
std::string object(const std::map<std::string, std::string>& fields) {
    std::string out = "{";
    for (const auto& [key, value] : fields) {
        if (out.size() > 1) out += ',';
        out += quotedAscii(key) + ':' + value;
    }
    return out + '}';
}
void appendLe(std::string& bytes, std::uint64_t value, int width) {
    for (int i = 0; i < width; ++i) bytes.push_back(char((value >> (8 * i)) & 255));
}
std::uint64_t floatBits(double value) {
    if (!std::isfinite(value)) throw std::invalid_argument("non-finite studio identity coordinate");
    return std::bit_cast<std::uint64_t>(value == 0 ? 0. : value);
}
std::string floatHex(double value) {
    constexpr char digits[] = "0123456789abcdef";
    const auto bits = floatBits(value);
    std::string out = "\"";
    for (int i = 0; i < 8; ++i) {
        const auto byte = (bits >> (8 * i)) & 255;
        out += digits[byte >> 4]; out += digits[byte & 15];
    }
    return out + '"';
}
std::string floatArray(const std::vector<double>& values) {
    std::string out = "[";
    for (double value : values) { if (out.size() > 1) out += ','; out += floatHex(value); }
    return out + ']';
}
std::string domainHash(const std::string& domain, const std::string& bytes) {
    return common::sha256(domain + std::string(1, '\0') + bytes);
}
std::string canonicalParameters(const StudioGeometry& g) {
    std::string stations = "[";
    for (const auto& k : roofStations) {
        if (stations.size() > 1) stations += ',';
        stations += floatArray({k.x, k.z, k.slope});
    }
    return object({{"archEndpointBlendWidthM", floatHex(.005)}, {"capRows", "12"},
        {"diagnosticClearanceM", floatHex(diagnosticClearanceM)}, {"floorZ_M", floatHex(.245)},
        {"roofStations", stations + ']'}, {"sideRows", "12"}, {"source", "\"assumed\""},
        {"tDensity", "16"}, {"tEvents", floatArray(g.tEvents)}, {"tyreRadii", floatArray({.275,.075})},
        {"tyreSamples", "[64,16]"}, {"wellInnerHalfWidthM", floatHex(.68)},
        {"wheelCenter", floatArray({wheelX,wheelY,.35})}, {"xDensity", "24"}, {"xEvents", floatArray(g.xEvents)}});
}
std::string canonicalAssembly(const StudioGeometry& g) {
    std::map<std::string, std::string> sorted;
    for (std::size_t i = 0; i < g.components.size(); ++i) {
        const auto& c = g.components[i];
        const auto part = object({{"id", quotedAscii(c.name)}, {"index", std::to_string(i)},
            {"instantiated", "true"}, {"parent", "\"body-B\""}, {"quaternionWxyz", floatArray({1,0,0,0})},
            {"role", quotedAscii(c.role)}, {"translationM", floatArray({c.translation.x,c.translation.y,c.translation.z})},
            {"version", quotedAscii(engineeringBodyId)}});
        if (!sorted.emplace(c.name, part).second) throw std::invalid_argument("duplicate studio component ID");
    }
    std::string parts = "[";
    for (const auto& [name, part] : sorted) { if (parts.size() > 1) parts += ','; parts += part; }
    return object({{"components", parts + ']'},
        {"contactPolicy", "\"nominal tyre-ground z=0; no other contact exemptions\""},
        {"frame", "\"right-handed B; X forward; Y left; Z up; column vectors; SI m\""},
        {"hoodDegrees", floatHex(0)}, {"motionDomains", object({{"steering", "null"}, {"suspension", "null"}, {"wheelRotationRad", floatArray({0,2*pi})}})},
        {"schema", "\"studio-assembly-1\""}, {"state", "\"studio-closed-hood-assembled-v1\""},
        {"teachingTransformsApplied", "false"}, {"wheelPhaseRad", floatHex(0)}});
}
struct Identity {
    std::map<std::string, std::string> payloads;
    std::map<std::string, std::string> manifest;
};
Identity identity(const StudioGeometry& g, const std::string& appearance) {
    Identity id;
    auto& p = id.payloads;
    auto& vertices = p["vertices.f64le"];
    appendLe(vertices, g.vertices.size(), 8);
    for (const auto& v : g.vertices) for (double value : {v.x,v.y,v.z}) appendLe(vertices, floatBits(value), 8);
    auto& indices = p["triangles.u32le"];
    appendLe(indices, g.faces.size(), 8);
    for (const auto& f : g.faces) for (auto value : {f.vertex[0],f.vertex[1],f.vertex[2],f.component,std::uint32_t(f.patch)}) appendLe(indices, value, 4);
    p["assembly.canonical.json"] = canonicalAssembly(g);
    const auto assemblyHash = domainHash("studio-assembly-1", p.at("assembly.canonical.json"));
    const auto descriptor = [&](const std::string& path, const std::string& encoding) {
        return object({{"byteLength", std::to_string(p.at(path).size())}, {"encoding", quotedAscii(encoding)},
            {"path", quotedAscii(path)}, {"sha256", quotedAscii(common::sha256(p.at(path)))}});
    };
    p["scientific.canonical.json"] = object({{"assemblyHash", quotedAscii(assemblyHash)},
        {"geometryId", quotedAscii(engineeringBodyId)}, {"inputSha256", quotedAscii(VEHICLE_STUDIO_SOURCE_SHA256)},
        {"parameters", canonicalParameters(g)}, {"profile", quotedAscii(geometryProfile)},
        {"railPolicy", "\"one x/t event table; shared indices; no tolerance weld\""},
        {"schema", "\"studio-scientific-1\""},
        {"triangles", descriptor("triangles.u32le", "uint64-le count; uint32-le [a,b,c,component,patch]")},
        {"vertices", descriptor("vertices.f64le", "uint64-le count; binary64-le [x,y,z]; negative zero normalized")}});
    const auto scientificHash = domainHash("studio-scientific-1", p.at("scientific.canonical.json"));
    p["appearance.canonical.json"] = object({{"colorSpace", "\"sRGB\""},
        {"profile", quotedAscii(appearance)}, {"schema", "\"studio-appearance-1\""}});
    const auto appearanceHash = domainHash("studio-appearance-1", p.at("appearance.canonical.json"));
    id.manifest = {{"appearanceHash", quotedAscii(appearanceHash)}, {"assemblyHash", quotedAscii(assemblyHash)},
        {"boundaryRoles", object({{"closed_body", "\"external packaging envelope, not material volume\""},
            {"coolingOpenings", "\"sealed body boundary; decorative grilles excluded\""},
            {"wheelWell", "\"connected lip-roof, inner wall and floor rails\""}})},
        {"build", object({{"compiler", quotedAscii(__VERSION__)}, {"geometryInputSha256", quotedAscii(VEHICLE_STUDIO_SOURCE_SHA256)}})},
        {"engineeringState", "\"closed\""},
        {"excludedFromEngineeringBoundary", "[\"decorative trim, mirrors, exhaust, rims and calipers\",\"cabin, inner skins, hinges and powertrain solids\"]"},
        {"geometryId", quotedAscii(engineeringBodyId)}, {"mapEligible", "false"},
        {"parentDisplayIdentity", quotedAscii(bodyId)}, {"producer", "\"vehicle::studio::makeStudioGeometry\""},
        {"profile", quotedAscii(geometryProfile)},
        {"repair", object({{"archEndpointOriginalJumpM", floatHex(.105)}, {"blendWidthM", floatHex(.005)}, {"topAndWheelCentersMoved", "false"}})},
        {"samplingError", "\"piecewise-planar indexed master; not smooth CAD; sampled deviation in producer tests\""},
        {"schema", "2"}, {"scientificGeometryHash", quotedAscii(scientificHash)},
        {"scientificValidation", "\"unvalidated\""}, {"solverReady", "false"},
        {"source", object({{"header", "\"include/vehicle/studio_geometry.hpp\""}, {"implementation", "\"src/studio_geometry.cpp\""},
            {"inputSha256", quotedAscii(VEHICLE_STUDIO_SOURCE_SHA256)}, {"surfaceParameters", "\"include/vehicle/studio_model.hpp\""}})},
        {"teachingTransformsApplied", "false"}, {"triangleCount", std::to_string(g.faces.size())}, {"vertexCount", std::to_string(g.vertices.size())}};
    std::string files = "[";
    for (const auto& [path, bytes] : p) {
        if (files.size() > 1) files += ',';
        files += object({{"byteLength", std::to_string(bytes.size())}, {"path", quotedAscii(path)}, {"sha256", quotedAscii(common::sha256(bytes))}});
    }
    // Manifest fields are included directly, excluding only the self-referential
    // packageHash. Inspection decimal JSON and screenshots are derived artifacts.
    p["package.canonical.json"] = object({{"files", files + ']'}, {"manifest", object(id.manifest)}, {"schema", "\"studio-package-1\""}});
    id.manifest["packageHash"] = quotedAscii(domainHash("studio-package-1", p.at("package.canonical.json")));
    return id;
}
}

double engineeringArch(double x){
    double z=.245;
    for(double axle:{-wheelX,wheelX}){
        const double d=std::abs(x-axle);
        if(d<.425){const double h=.35+std::sqrt(std::max(0.,.425*.425-d*d));const double t=std::clamp((.425-d)/.005,0.,1.);z=std::max(z,.245+(h-.245)*t*t*(3-2*t));}
    }
    return z;
}
StudioGeometry makeStudioGeometry(){
    StudioGeometry g;
    g.components.push_back({"closed_body","external-packaging-boundary",{}});
    std::vector<double> xs{-2.35,-1.75,-1.65,-1.18,-1.05,-.82,-.45,-.285,-.215,.30,.36,.48,.94,.98,1.02,1.55,1.82,2.26,2.35,-1.82};
    for(double a:{-wheelX,wheelX})for(double d:{-.425,-.424,-.423,-.422,-.421,-.420,-.35,0.,.35,.420,.421,.422,.423,.424,.425})xs.push_back(double(std::llround(a*1000)+std::llround(d*1000))/1000);
    g.xEvents=events(xs,24);g.tEvents=events({-1,-.96,-.78,-.76,-.73,0,.73,.76,.78,.96,1},16);
    // Reuse exact coordinate indices only within each component. No tolerance
    // weld, bucket rounding, or cross-component aggregation is performed.
    std::map<std::tuple<double,double,double>,std::uint32_t> indices;
    auto index=[&](Vec p){auto key=std::tuple{p.x==0?0.:p.x,p.y==0?0.:p.y,p.z==0?0.:p.z};const auto [it,newPoint]=indices.emplace(key,std::uint32_t(g.vertices.size()));if(newPoint)g.vertices.push_back(p);return it->second;};
    std::uint32_t component=0;
    auto triangle=[&](std::uint32_t a,std::uint32_t b,std::uint32_t c,BodyPatch patch){if(a!=b&&b!=c&&a!=c)g.faces.push_back({{a,b,c},component,patch});};
    auto grid=[&](const std::vector<double>& us,const std::vector<double>& vs,auto surface,auto category,bool reverse){
        std::vector<std::uint32_t> ids;for(double u:us)for(double v:vs)ids.push_back(index(surface(u,v)));
        const auto at=[&](std::size_t i,std::size_t j){return ids[i*vs.size()+j];};
        for(std::size_t i=0;i+1<us.size();++i)for(std::size_t j=0;j+1<vs.size();++j){auto a=at(i,j),b=at(i+1,j),c=at(i+1,j+1),d=at(i,j+1);if(reverse)std::swap(b,d);const auto patch=category((us[i]+us[i+1])/2,(vs[j]+vs[j+1])/2);triangle(a,b,c,patch);triangle(a,c,d,patch);}
    };
    const auto category=[](double x,double t){return hoodAt(x,t)?BodyPatch::Hood:glassAt(x,t)?BodyPatch::Glass:BodyPatch::Paint;};
    grid(g.xEvents,g.tEvents,[](double x,double t){return top(x,t);},category,false);
    const auto us=events({0,1},12);
    const auto fixed=[](BodyPatch p){return [=](double,double){return p;};};
    auto flank=[](double x,double u,double sign){if(u==1)return top(x,sign);auto p=side(x,u,sign);p.z=engineeringArch(x)+(shoulder(x)-engineeringArch(x))*u;return p;};
    auto inner=[&](double x,double sign){const auto p=flank(x,0,sign);return Vec{p.x,sign*(.68*(1-endBlend(x))+std::abs(p.y)*endBlend(x)),.245};};
    for(double sign:{-1.,1.}){
        grid(g.xEvents,us,[&](double x,double u){return flank(x,u,sign);},fixed(BodyPatch::Side),sign>0);
        grid(g.xEvents,std::vector<double>{0,1},[&](double x,double u){auto a=flank(x,0,sign),b=inner(x,sign);b.z=a.z;return u==0?a:b;},fixed(BodyPatch::WheelWell),sign<0);
        grid(g.xEvents,std::vector<double>{0,1},[&](double x,double u){auto a=inner(x,sign),b=a;b.z=engineeringArch(x);return u==0?a:b;},fixed(BodyPatch::WheelWell),sign>0);
    }
    auto floor=[&](double x,double t){const auto a=inner(x,1);return Vec{x-std::copysign(endBlend(x)*(.08+.20*std::pow(t,4)),x),a.y*t,.245};};
    // End floor rails coincide exactly with endFace(x,0,t); interior transitions
    // preserve the authored rounded overhang without an isolated bottom box.
    grid(g.xEvents,g.tEvents,floor,fixed(BodyPatch::Floor),true);
    for(double x:{-2.35,2.35})grid(us,g.tEvents,[&](double u,double t){if(u==1)return top(x,t);if(u==0)return floor(x,t);if(t==-1||t==1)return flank(x,u,t);return endFace(x,u,t);},fixed(BodyPatch::End),x>0);
    for(double x:{wheelX,-wheelX})for(double y:{wheelY,-wheelY}){
        component=std::uint32_t(g.components.size());
        g.components.push_back({std::string("tyre_")+(x>0?"F":"R")+(y>0?"L":"R"),"external-tyre-surface",{x,y,.35}});
        indices.clear();
        std::array<std::array<std::uint32_t,16>,64> ids{};
        for(int i=0;i<64;++i)for(int j=0;j<16;++j){const double a=2*pi*i/64,b=2*pi*j/16,r=.275+.075*std::cos(b);ids[i][j]=index({r*std::cos(a),.075*std::sin(b),r*std::sin(a)});}
        for(int i=0;i<64;++i)for(int j=0;j<16;++j){const auto a=ids[i][j],b=ids[(i+1)%64][j],c=ids[(i+1)%64][(j+1)%16],d=ids[i][(j+1)%16];triangle(a,c,b,BodyPatch::Tyre);triangle(a,d,c,BodyPatch::Tyre);}
    }
    return g;
}
const StudioGeometry& studioGeometry(){static const auto g=makeStudioGeometry();return g;}
Vec studioWorldVertex(const StudioGeometry& g,const StudioFace& f,std::uint32_t v){return g.vertices.at(v)+g.components.at(f.component).translation;}
const char* geometryStatusName(GeometryStatus s){switch(s){case GeometryStatus::Pass:return "PASS";case GeometryStatus::Fail:return "FAIL";case GeometryStatus::Unknown:return "UNKNOWN";}throw std::logic_error("invalid geometry status");}
bool StudioGeometryAudit::solverReady()const{return !checks.empty()&&std::all_of(checks.begin(),checks.end(),[](const auto& c){return c.status==GeometryStatus::Pass;});}
GeometryCheck checkStudioWheelDomain(const StudioGeometry& g,double steer,double travel){
    if(!std::isfinite(steer)||!std::isfinite(travel))return {"wheelSweep",GeometryStatus::Fail,"input","non-finite motion"};
    if(steer!=0||travel!=0)return {"wheelSweep",GeometryStatus::Unknown,"steering/suspension","certified joint motion domain and hardpoints missing"};
    if(g.components.size()!=5)return {"wheelSweep",GeometryStatus::Fail,"fixed centres; wheel rotation [0,2pi]","required tyre components missing"};
    // Certificate against an enclosing circular tyre cylinder. For each body
    // triangle, prove either axial separation or radial separation, using exact
    // squared point/segment distances in the XZ projection. This covers the
    // complete triangles and all wheel rotation angles, not sampled poses.
    const Dyadic radius(.35+diagnosticClearanceM),rr=radius*radius;
    for(std::size_t fi=0;fi<g.faces.size();++fi){const auto& f=g.faces[fi];if(f.component!=0)continue;
        for(std::size_t w=1;w<g.components.size();++w){const Vec center=g.components[w].translation;
            std::array<Vec,3> p;bool below=true,above=true;
            for(int k=0;k<3;++k){auto v=studioWorldVertex(g,f,f.vertex[k]);below=below&&v.y<center.y-.075-diagnosticClearanceM;above=above&&v.y>center.y+.075+diagnosticClearanceM;p[k]={v.x,v.z,0};}
            if(below||above)continue;
            const Vec c{center.x,center.z,0};
            if(!inside2(c,p)){
                bool separated=true;
                for(int k=0;k<3;++k){const Vec a=p[k],b=p[(k+1)%3];
                    const auto dx=Dyadic(b.x)-Dyadic(a.x),dy=Dyadic(b.y)-Dyadic(a.y),vx=Dyadic(c.x)-Dyadic(a.x),vy=Dyadic(c.y)-Dyadic(a.y);
                    const auto dd=dx*dx+dy*dy,q=vx*dx+vy*dy;
                    Dyadic margin;
                    if(q.sign<=0)margin=vx*vx+vy*vy-rr;
                    else if((q-dd).sign>=0){const auto ex=Dyadic(c.x)-Dyadic(b.x),ey=Dyadic(c.y)-Dyadic(b.y);margin=ex*ex+ey*ey-rr;}
                    else {const auto area=dx*vy-dy*vx;margin=area*area-rr*dd;}
                    separated=separated&&margin.sign>0;
                }
                if(separated)continue;
            }
            return {"wheelSweep",GeometryStatus::Unknown,"fixed centres; wheel rotation [0,2pi]","circular-envelope separation certificate inconclusive",fi,w};
        }
    }
    return {"wheelSweep",GeometryStatus::Pass,"fixed centres, zero steer/travel; all rotation [0,2pi]","every body triangle clears enclosing radius .35m / halfwidth .075m tyre cylinder by >.001m (assumed diagnostic)"};
}

StudioGeometryAudit auditStudioGeometry(const StudioGeometry& g){
    StudioGeometryAudit r;
    auto record=[&](std::string name,GeometryStatus status,std::string scope,std::string detail,std::size_t a=0,std::size_t b=0){r.checks.push_back({std::move(name),status,std::move(scope),std::move(detail),a,b});};
    bool valid=!g.vertices.empty()&&!g.faces.empty()&&g.components.size()==5;
    for(const auto& v:g.vertices)valid=valid&&std::isfinite(v.x)&&std::isfinite(v.y)&&std::isfinite(v.z)&&std::max({std::abs(v.x),std::abs(v.y),std::abs(v.z)})<=8;
    for(const auto& c:g.components)valid=valid&&std::isfinite(c.translation.x)&&std::isfinite(c.translation.y)&&std::isfinite(c.translation.z);
    for(const auto& f:g.faces){valid=valid&&f.component<g.components.size();for(auto i:f.vertex)valid=valid&&i<g.vertices.size();}
    record("finiteIndicesComponents",valid?GeometryStatus::Pass:GeometryStatus::Fail,"all indexed Float64 coordinates; 5 boundary components; Lref=8m","finite coordinates, index ranges and required component count");
    if(!valid)return r;
    using Edge=std::pair<std::uint32_t,std::uint32_t>;
    struct HalfEdge{std::size_t count=0;int direction=0;};
    std::map<Edge,HalfEdge> edges;
    std::vector<std::map<std::uint32_t,std::set<std::uint32_t>>> links(g.vertices.size());
    std::vector<std::uint32_t> parent(g.vertices.size());std::iota(parent.begin(),parent.end(),0);
    const auto find=[&](std::uint32_t a){while(parent[a]!=a){parent[a]=parent[parent[a]];a=parent[a];}return a;};
    std::set<std::tuple<std::uint32_t,std::array<std::tuple<double,double,double>,3>>> uniqueFaces;
    std::vector<std::array<Vec,3>> triangles;
    std::vector<Bounds> boxes;
    std::vector<long double> volumes(g.components.size()),absoluteVolume(g.components.size()),compensation(g.components.size());
    bool vertexOwnership=true;std::vector<int> owners(g.vertices.size(),-1);
    for(const auto& f:g.faces){
        std::array<Vec,3> t;
        std::array<std::tuple<double,double,double>,3> key;
        for(int i=0;i<3;++i){t[i]=studioWorldVertex(g,f,f.vertex[i]);key[i]={t[i].x,t[i].y,t[i].z};if(owners[f.vertex[i]]>=0&&owners[f.vertex[i]]!=int(f.component))vertexOwnership=false;owners[f.vertex[i]]=int(f.component);}
        std::sort(key.begin(),key.end());if(!uniqueFaces.emplace(f.component,key).second)++r.duplicateFaces;
        const Vec n=cross(t[1]-t[0],t[2]-t[0]);
        const double longest=std::sqrt(std::max({dot(t[1]-t[0],t[1]-t[0]),dot(t[2]-t[1],t[2]-t[1]),dot(t[0]-t[2],t[0]-t[2])}));
        if(longest==0||std::sqrt(dot(n,n))/longest<=1e-9)++r.degenerateFaces;
        for(int i=0;i<3;++i){const auto a=f.vertex[i],b=f.vertex[(i+1)%3],c=f.vertex[(i+2)%3];auto& e=edges[std::minmax(a,b)];++e.count;e.direction+=a<b?1:-1;links[a][b].insert(c);links[a][c].insert(b);parent[find(a)]=find(b);}
        // Local origin, compensated long-double summation; bound includes the
        // product/subtraction/summation rounding at the stated finite scale.
        const Vec a=g.vertices[f.vertex[0]],b=g.vertices[f.vertex[1]],c=g.vertices[f.vertex[2]];
        const long double terms[]{(long double)a.x*b.y*c.z,-(long double)a.x*b.z*c.y,(long double)a.y*b.z*c.x,-(long double)a.y*b.x*c.z,(long double)a.z*b.x*c.y,-(long double)a.z*b.y*c.x};
        for(auto term:terms){const auto y=term-compensation[f.component],sum=volumes[f.component]+y;compensation[f.component]=(sum-volumes[f.component])-y;volumes[f.component]=sum;absoluteVolume[f.component]+=std::abs(term);}
        triangles.push_back(t);Bounds box;for(auto p:t)extend(box,p);boxes.push_back(box);
    }
    for(const auto& [edge,e]:edges){if(e.count==1)++r.boundaryEdges;else if(e.count!=2)++r.nonmanifoldEdges;if(e.count==2&&e.direction!=0)++r.reversedEdges;}
    bool vertexLinks=vertexOwnership;
    for(const auto& link:links){if(link.empty()){vertexLinks=false;continue;}std::set<std::uint32_t> visited;std::vector<std::uint32_t> todo{link.begin()->first};while(!todo.empty()){const auto v=todo.back();todo.pop_back();if(!visited.insert(v).second)continue;const auto it=link.find(v);if(it==link.end()||it->second.size()!=2){vertexLinks=false;break;}for(auto w:it->second)todo.push_back(w);}vertexLinks=vertexLinks&&visited.size()==link.size();}
    std::vector<std::set<std::uint32_t>> shells(g.components.size());for(const auto& f:g.faces)shells[f.component].insert(find(f.vertex[0]));
    const bool components=std::all_of(shells.begin(),shells.end(),[](const auto& s){return s.size()==1;});
    const bool topology=r.boundaryEdges==0&&r.nonmanifoldEdges==0&&r.reversedEdges==0&&vertexLinks&&components;
    record("closedOrientedManifold",topology?GeometryStatus::Pass:GeometryStatus::Fail,"every half-edge, vertex link and component","each edge has two opposite incidences; single cyclic vertex links; exactly one shell per component");
    record("degenerateDuplicate",r.duplicateFaces==0&&r.degenerateFaces==0?GeometryStatus::Pass:GeometryStatus::Fail,"all faces, coordinate keys independent of winding; hmin>1e-9m","duplicate coordinates/faces and minimum triangle height checked");
    bool positive=true;for(std::size_t i=0;i<volumes.size();++i){const auto error=512*std::numeric_limits<long double>::epsilon()*absoluteVolume[i]+std::numeric_limits<long double>::min();positive=positive&&volumes[i]>error;r.signedVolumesM3.push_back(double(volumes[i]/6));}
    record("outwardPositiveVolume",positive&&topology?GeometryStatus::Pass:GeometryStatus::Fail,"each closed component, local origin, compensated sum","geometric enclosed volumes only; no mass or inertia inferred");
    bool collision=false;std::size_t hitA=0,hitB=0;
    if(topology&&r.duplicateFaces==0&&r.degenerateFaces==0){
        std::vector<std::size_t> order(g.faces.size());std::iota(order.begin(),order.end(),0);std::sort(order.begin(),order.end(),[&](auto a,auto b){return boxes[a].low.x<boxes[b].low.x;});
        // Exhaustive sweep-and-prune. Bounds select candidates only. Every
        // overlapping pair, including adjacent faces, reaches exact predicates.
        for(std::size_t i=0;i<order.size()&&!collision;++i){const auto a=order[i];for(std::size_t j=i+1;j<order.size();++j){const auto b=order[j];if(boxes[b].low.x>boxes[a].high.x)break;if(!overlaps(boxes[a],boxes[b]))continue;++r.intersectionCandidates;if(intersects(triangles[a],triangles[b],g.faces[a],g.faces[b])){collision=true;hitA=a;hitB=b;break;}}}
        record("selfAndBoundaryIntersection",collision?GeometryStatus::Fail:GeometryStatus::Pass,"all represented triangles, all components, no candidate budget cut-off","filtered orient2d/orient3d with exact signed dyadic fallback; only shared indexed simplex allowed",hitA,hitB);
    }else record("selfAndBoundaryIntersection",GeometryStatus::Unknown,"all represented triangles","invalid topology/degeneracy must be repaired before intersection certification");
    auto wheel=checkStudioWheelDomain(g,0,0);
    if(collision&&g.faces[hitA].component!=g.faces[hitB].component){wheel.status=GeometryStatus::Fail;wheel.detail="actual component boundary intersection witness";wheel.firstFace=hitA;wheel.secondFace=hitB;}
    r.checks.push_back(wheel);
    // A connected cylinder clear of the body boundary lies entirely on the same
    // side as its centre. Boundary separation alone does not determine that side.
    bool tyreSeparation=true;for(std::size_t i=1;i<g.components.size();++i)for(std::size_t j=i+1;j<g.components.size();++j){const auto a=g.components[i].translation,b=g.components[j].translation;tyreSeparation=tyreSeparation&&(std::abs(a.x-b.x)>.7+diagnosticClearanceM||std::abs(a.y-b.y)>.15+diagnosticClearanceM);}
    auto containment=collision?GeometryStatus::Fail:GeometryStatus::Unknown;
    std::string containmentDetail="boundary separation or valid closed body unavailable; volume classification not certified";
    if(topology&&r.duplicateFaces==0&&r.degenerateFaces==0&&!collision&&wheel.status==GeometryStatus::Pass&&tyreSeparation){
        containment=GeometryStatus::Pass;
        containmentDetail="exact ray parity of cylinder centres plus body-vs-enclosing-cylinder separation; disjoint tyre envelopes; trim, rims and internal packaging excluded";
        for(std::size_t w=1;w<g.components.size();++w){
            const auto side=outsideBody(g.components[w].translation,g,triangles);
            if(side==GeometryStatus::Fail){containment=side;containmentDetail="tyre cylinder centre inside closed body; boundary-clear connected cylinder is contained: "+g.components[w].name;break;}
            if(side==GeometryStatus::Unknown){containment=side;containmentDetail="exact ray classification unresolved at boundary/edge/vertex degeneracy";}
        }
    }
    record("definedStaticClearanceContainment",containment,"closed packaging boundary + four authored tyre surfaces; >1mm assumed diagnostic",containmentDetail);
    record("fullSteeringSuspension",GeometryStatus::Unknown,"joint steering, jounce, camber, toe, hardpoints, hoses and wheel hardware","certified domain, complete components and minimum safe clearance missing");
    record("hoodPowerPackaging",GeometryStatus::Unknown,"hood [0,65] degrees; all powertrain accessories","complete inner skin, hinge/support and continuous distance certification missing");
    record("engine720Cycle",GeometryStatus::Unknown,"all engine solids over [0,720] degrees","task8 engine geometry and full continuous collision validation not provided");
    record("scientificValidation",GeometryStatus::Unknown,"solver / CFD / AeroMap admission","uncalibrated assumed original geometry; scientific review and remaining engineering gates required");
    return r;
}
std::string studioGeometryCoordinates(const StudioGeometry& g){auto s=stream();s<<"{\"verticesFloat64\":[";bool comma=false;for(auto v:g.vertices){if(comma)s<<',';comma=true;s<<'['<<v.x<<','<<v.y<<','<<v.z<<']';}s<<"],\"indexedTriangles\":[";comma=false;for(const auto& f:g.faces){if(comma)s<<',';comma=true;s<<'['<<f.vertex[0]<<','<<f.vertex[1]<<','<<f.vertex[2]<<','<<f.component<<','<<int(f.patch)<<']';}s<<"]}";return s.str();}
std::string studioGeometryManifest(const StudioGeometry& g,const std::string& appearance){
    return object(identity(g, appearance).manifest);
}
std::map<std::string, std::string> studioGeometryPayloads(const StudioGeometry& g,const std::string& appearance){return identity(g, appearance).payloads;}
std::string studioGeometryAuditJson(const StudioGeometryAudit& r){auto s=stream();s<<"{\"profile\":"<<std::quoted(geometryProfile)<<",\"solverReady\":"<<(r.solverReady()?"true":"false")<<",\"boundaryEdges\":"<<r.boundaryEdges<<",\"nonmanifoldEdges\":"<<r.nonmanifoldEdges<<",\"sameDirectionEdges\":"<<r.reversedEdges<<",\"duplicateFaces\":"<<r.duplicateFaces<<",\"degenerateFaces\":"<<r.degenerateFaces<<",\"intersectionCandidates\":"<<r.intersectionCandidates<<",\"signedVolumesM3\":[";bool comma=false;for(auto v:r.signedVolumesM3){if(comma)s<<',';comma=true;s<<v;}s<<"],\"checks\":[";comma=false;for(const auto& c:r.checks){if(comma)s<<',';comma=true;s<<"{\"name\":"<<std::quoted(c.name)<<",\"status\":"<<std::quoted(geometryStatusName(c.status))<<",\"scope\":"<<std::quoted(c.scope)<<",\"detail\":"<<std::quoted(c.detail)<<",\"witnessFaces\":["<<c.firstFace<<','<<c.secondFace<<"]}";}s<<"]}";return s.str();}
} // namespace vehicle::studio
