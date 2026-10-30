#include "mean_flow_import.hpp"
#include "../dynamic/strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <locale>
#include <regex>
#include <sstream>
#include <stdexcept>

namespace vehicle::flow_io {
namespace {
constexpr std::size_t byteLimit = 12U * 1024 * 1024, pointLimit = 150000;
constexpr const char* sourceId = "10.17028/rd.lboro.12881213.v1;file=24605960";
struct Source {
    const char* member;
    const char* hash;
};
const Source sources[] = {
    {"FlowField_Mean/ESTATEBACK_Y=-00475_FlowField_Mean.dat", "6022b6f4382ffa986180150a61eeace96dabf9118669511fdf3c7d69a66bf081"},
    {"FlowField_Mean/ESTATEBACK_Y=-0095_FlowField_Mean.dat", "06fa248c27e9588da659e7215279a7377e31a67d3b286bc7f15225cdf57870f4"},
    {"FlowField_Mean/ESTATEBACK_Y=-01425_FlowField_Mean.dat", "e08adb9cca671d78763859cf45e666414b5f0819497deed1e2c8ac1bdb1ad7ff"},
    {"FlowField_Mean/ESTATEBACK_Y=-0190_FlowField_Mean.dat", "f1d420764040554ff32d31f7330dec0e45d1b236f70a98b91d5ed8591742f98f"},
    {"FlowField_Mean/ESTATEBACK_Y=00475_FlowField_Mean.dat", "9c5b35c25b417568df86ea84c2b95403d8048c0b7cf0cd46caa1ca3a5da750e8"},
    {"FlowField_Mean/ESTATEBACK_Y=0095_FlowField_Mean.dat", "f1f51821ca7f8967687dd5f36091ee84b8a106a4835738583b642801987cb891"},
    {"FlowField_Mean/ESTATEBACK_Y=0FRONTEND_FlowField_Mean.dat", "b918ac18624ba2331da1febc70c37a0930a93b41e70afedb46bfede2537c8a41"},
    {"FlowField_Mean/ESTATEBACK_Y=0_FlowField_Mean.dat", "d1f930a83dd0229a1cfd7a47f7f9df9316ecd10a4c99109596c3f55da61b6a35"},
    {"FlowField_Mean/FASTBACK_Y=-00475_FlowField_Mean.dat", "b620adad30692bf078243c8a3199786195a5db3bafa2157ce602a07593d8aecb"},
    {"FlowField_Mean/FASTBACK_Y=-0095_FlowField_Mean.dat", "09e4ff455334934c7729dfa2d9318e644e0fa332a8e08585288d5640da529f74"},
    {"FlowField_Mean/FASTBACK_Y=-01425_FlowField_Mean.dat", "637e27f59b093ee3d0fde35e78dd9947c1793a8eb55d1d8c11121ab90b8d6808"},
    {"FlowField_Mean/FASTBACK_Y=-0190_FlowField_Mean.dat", "85f998561ef8e8d6b027502ecc6c48e1eec7b1ee026561d0b0531e7b60b5bf37"},
    {"FlowField_Mean/FASTBACK_Y=00475_FlowField_Mean.dat", "f05407878c849258f7fe9e4430af40182b60c0ab2867cf5f1c315702385737c9"},
    {"FlowField_Mean/FASTBACK_Y=0095_FlowField_Mean.dat", "8f1063eeadc73db40cd42b4e3c46e0b25603d3b8835309867d1b6c6cadfb7b27"},
    {"FlowField_Mean/FASTBACK_Y=0FRONTEND_FlowField_Mean.dat", "a94d740308a09abad3860d09b3f3778ae168cad04d8774976177449c85d2223e"},
    {"FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat", "25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc"},
    {"FlowField_Mean/NOTCHBACK_Y=-00475_FlowField_Mean.dat", "eee493a2386f1fdef7cdb0dbb51e579f0f9ac34901c66423168527f215734fb6"},
    {"FlowField_Mean/NOTCHBACK_Y=-0095_FlowField_Mean.dat", "72f02a1ba3c8ab195c421fd1a08d6296ccbc76849b9c9071814ec9b8ec0c73b8"},
    {"FlowField_Mean/NOTCHBACK_Y=-01425_FlowField_Mean.dat", "aa6c5005a7d3ec07a690e4d2ff89f5f17a65dfa1c3cbb54f367ba41341f4c381"},
    {"FlowField_Mean/NOTCHBACK_Y=-0190_FlowField_Mean.dat", "e6add9603a3529b51ffe5a298673fe482d930f1562e17d38746bf180c5194fbb"},
    {"FlowField_Mean/NOTCHBACK_Y=00475_FlowField_Mean.dat", "ddd1f9610c7d3210bbc5b242395938990da89bd851486799238d4cb8369f0f4a"},
    {"FlowField_Mean/NOTCHBACK_Y=0095_FlowField_Mean.dat", "b15154134d2a0937352217b9d6f7daf714b7322ca0f06829db5707bb7d525345"},
    {"FlowField_Mean/NOTCHBACK_Y=0FRONTEND_FlowField_Mean.dat", "bc59e829f0147ab59ddf8a0389dce211d44d226d78e731b1306cf3ecaa12d5f2"},
    {"FlowField_Mean/NOTCHBACK_Y=0_FlowField_Mean.dat", "4c3cae025ec6407d3e457526f70cb8c192d998274ca6a91147f0ac78110ca720"},
};
void require(bool ok, const char* reason) {
    if (!ok)
        throw std::runtime_error(std::string("mean-flow: ") + reason);
}
void bounded(double v) {
    require(std::isfinite(v) && std::abs(v) <= 1e6, "nonfinite or out-of-budget value");
}
double spacing(const std::vector<double>& x, const std::vector<double>& z) {
    double result = std::numeric_limits<double>::infinity();
    for (const auto* axis : {&x, &z}) {
        require(axis->size() >= 2 && axis->size() <= pointLimit, "axis dimensions");
        for (std::size_t i = 0; i < axis->size(); ++i) {
            bounded((*axis)[i]);
            if (i) {
                const double d = (*axis)[i] - (*axis)[i - 1];
                require(d >= 1e-12, "axis must increase, spacing >= 1e-12 m");
                result = std::min(result, d);
            }
        }
    }
    require(x.size() <= pointLimit / z.size(), "point budget");
    return result;
}
double speed(const MeanFlow& f) {
    require(f.u.size() == f.x.size() * f.z.size() && f.w.size() == f.u.size() && f.valid.size() == f.u.size(), "grid array sizes");
    bounded(f.yM);
    double result = 0;
    for (std::size_t i = 0; i < f.u.size(); ++i) {
        bounded(f.u[i]);
        bounded(f.w[i]);
        if (f.valid[i])
            result = std::max(result, std::hypot(f.u[i], f.w[i]));
    }
    return result;
}
const Source& admitted(const std::string& hash) {
    const auto it = std::find_if(std::begin(sources), std::end(sources), [&](const Source& s) { return hash == s.hash; });
    require(it != std::end(sources), "source SHA256 is not registered");
    return *it;
}
std::string body(const std::string& member) {
    if (member == "assumed software fixture")
        return member;
    const auto begin = member.find('/') + 1;
    return "Varney 1:4 reference " + member.substr(begin, member.find('_', begin) - begin) + " (not current vehicle geometry)";
}
bool outside(const MeanFlow& f, Point2 p) {
    return p.x < f.x.front() || p.x > f.x.back() || p.z < f.z.front() || p.z > f.z.back();
}
void finitePoint(Point2 p) {
    require(std::isfinite(p.x) && std::isfinite(p.z), "nonfinite trace/sample point");
}
std::size_t cell(const std::vector<double>& axis, double v) {
    auto it = std::upper_bound(axis.begin(), axis.end(), v);
    return std::min(static_cast<std::size_t>(it - axis.begin() - 1), axis.size() - 2);
}
// Segment-grid intersections check every traversed cell, including short corner
// crossings which endpoint/midpoint sampling alone would miss.
TraceStatus segment(const MeanFlow& f, Point2 a, Point2 b) {
    if (outside(f, b))
        return TraceStatus::OutsideDomain;
    std::vector<double> cuts{0, 1};
    const auto add = [&](const std::vector<double>& axis, double v0, double v1) {
        if (v0 == v1)
            return;
        auto it = std::upper_bound(axis.begin(), axis.end(), std::min(v0, v1));
        for (; it != axis.end() && *it < std::max(v0, v1); ++it)
            cuts.push_back((*it - v0) / (v1 - v0));
    };
    add(f.x, a.x, b.x);
    add(f.z, a.z, b.z);
    std::sort(cuts.begin(), cuts.end());
    if (!sample(f, b))
        return TraceStatus::Masked;
    for (std::size_t i = 1; i < cuts.size(); ++i) {
        const double t = (cuts[i - 1] + cuts[i]) / 2;
        if (!sample(f, {a.x + t * (b.x - a.x), a.z + t * (b.z - a.z)}))
            return TraceStatus::Masked;
    }
    return TraceStatus::Complete;
}
using dynamic_io::Json;
std::vector<double> numbers(const Json& j) {
    require(j.kind == Json::Kind::Array && j.array.size() <= pointLimit, "numeric array budget/type");
    std::vector<double> out;
    out.reserve(j.array.size());
    for (const auto& v : j.array)
        out.push_back(v.real());
    return out;
}
struct Grid {
    std::vector<double> x, z, u, w;
    std::vector<bool> valid;
    double y = 0;
};
Grid jsonGrid(const Json& j) {
    dynamic_io::keys(j, {"schema", "source", "scientificState", "map_eligible", "frame", "units", "x", "z", "u", "w", "valid", "y_m"});
    require(j.at("schema").str() == "mean-flow-2d-1" && j.at("scientificState").str() == "unvalidated" && !j.at("map_eligible").bit() && j.at("frame").str() == "source_xz", "schema/frame/scientific state");
    const auto& units = j.at("units");
    dynamic_io::keys(units, {"position", "velocity"});
    require(units.at("position").str() == "m" && units.at("velocity").str() == "m/s", "SI units required");
    const auto& s = j.at("source");
    dynamic_io::keys(s, {"id", "sha256", "member", "url", "license", "authors", "provenance"});
    const auto sourceHash = s.at("sha256").str();
    const auto& registered = admitted(sourceHash);
    // The existing JSON dialect is frozen to the original central FASTBACK plane.
    require(s.at("sha256").str() == "25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc" && s.at("member").str() == registered.member && s.at("id").str() == sourceId && s.at("url").str() == "https://ndownloader.figshare.com/files/24605960" && s.at("license").str() == "CC-BY-NC-4.0" && s.at("provenance").str() == "measured", "registered source metadata required");
    const auto& authors = s.at("authors");
    require(authors.kind == Json::Kind::Array && authors.array.size() == 4, "authors");
    const std::array<const char*, 4> expected{"Varney", "Passmore", "Wittmeier", "Kuthada"};
    for (std::size_t i = 0; i < 4; ++i)
        require(authors.array[i].str() == expected[i], "authors");
    Grid g;
    g.x = numbers(j.at("x"));
    g.z = numbers(j.at("z"));
    g.y = j.at("y_m").real();
    require(g.y == 0, "JSON central plane y=0 required");
    const auto& valid = j.at("valid");
    const auto& u = j.at("u");
    const auto& w = j.at("w");
    require(valid.kind == Json::Kind::Array && u.kind == Json::Kind::Array && w.kind == Json::Kind::Array && valid.array.size() <= pointLimit && valid.array.size() == u.array.size() && u.array.size() == w.array.size(), "velocity/mask arrays");
    for (std::size_t i = 0; i < valid.array.size(); ++i) {
        bool ok = valid.array[i].bit();
        g.valid.push_back(ok);
        if (ok) {
            g.u.push_back(u.array[i].real());
            g.w.push_back(w.array[i].real());
        } else {
            require(u.array[i].kind == Json::Kind::Null && w.array[i].kind == Json::Kind::Null, "masked velocity must be null");
            g.u.push_back(0);
            g.w.push_back(0);
        }
    }
    return g;
}
Grid datGrid(const std::string& bytes, bool frontend) {
    require(bytes.find('\0') == std::string::npos, "DAT NUL");
    std::istringstream input(bytes);
    input.imbue(std::locale::classic());
    std::string line;
    std::getline(input, line);
    require(line.starts_with("TITLE = \""), "DAT title");
    std::getline(input, line);
    if (!line.empty() && line.back() == '\r')
        line.pop_back();
    require(line == "VARIABLES = \"x (m)\", \"y (m)\", \"z (m)\", \"u_mean (m/s)\", \"w_mean (m/s)\", \"RMS_u_prime (m/s)\", \"RMS_w_prime (m/s)\", \"velocity_magnitude (m/s)\"", "DAT variables/units");
    std::getline(input, line);
    std::smatch m;
    require(std::regex_match(line, m, std::regex("ZONE T=\"[^\"]*\", I=([0-9]+), J=([0-9]+), K=1\\r?")), "DAT zone");
    const auto ni = std::stoull(m[1]), nj = std::stoull(m[2]);
    const auto nx = frontend ? ni : nj, nz = frontend ? nj : ni;
    require(nx >= 2 && nz >= 2 && nx <= pointLimit / nz, "DAT dimensions");
    struct Row {
        double x, z, u, w;
        bool valid;
    };
    std::vector<Row> rows;
    Grid g;
    while (std::getline(input, line)) {
        require(line.size() <= 513 && rows.size() < nx * nz, "DAT line/row budget");
        std::istringstream row(line);
        row.imbue(std::locale::classic());
        std::array<double, 8> values{};
        for (auto& v : values) {
            require(bool(row >> v), "DAT eight numbers required");
            bounded(v);
        }
        std::string extra;
        require(!(row >> extra), "DAT extra field");
        if (rows.empty())
            g.y = values[1];
        require(values[1] == g.y, "DAT inconsistent Y plane");
        int sentinel = 0;
        for (std::size_t i = 3; i < 8; ++i)
            sentinel += values[i] == -9999;
        require(sentinel == 0 || sentinel == 5, "DAT partial missing sentinel");
        rows.push_back({values[0], values[2], sentinel ? 0 : values[3], sentinel ? 0 : values[4], sentinel == 0});
        g.x.push_back(values[0]);
        g.z.push_back(values[2]);
    }
    require(rows.size() == nx * nz, "DAT missing rows");
    for (auto* axis : {&g.x, &g.z}) {
        std::sort(axis->begin(), axis->end());
        axis->erase(std::unique(axis->begin(), axis->end()), axis->end());
    }
    require(g.x.size() == nx && g.z.size() == nz, "DAT rectangular dimensions");
    g.u.resize(rows.size());
    g.w.resize(rows.size());
    g.valid.resize(rows.size());
    std::vector<bool> seen(rows.size());
    for (const auto& row : rows) {
        const auto ix = std::lower_bound(g.x.begin(), g.x.end(), row.x) - g.x.begin();
        const auto iz = std::lower_bound(g.z.begin(), g.z.end(), row.z) - g.z.begin();
        const auto i = iz * g.x.size() + ix;
        require(!seen[i], "DAT duplicate coordinate");
        seen[i] = true;
        g.u[i] = row.u;
        g.w[i] = row.w;
        g.valid[i] = row.valid;
    }
    return g;
}
} // namespace
MeanFlow::MeanFlow(std::vector<double> xx, std::vector<double> zz, std::vector<double> uu, std::vector<double> ww, std::vector<bool> mask, double yy)
    : MeanFlow(std::move(xx), std::move(zz), std::move(uu), std::move(ww), std::move(mask), yy, "assumed software fixture", "", "assumed", "", false) {}
MeanFlow::MeanFlow(std::vector<double> xx, std::vector<double> zz, std::vector<double> uu, std::vector<double> ww, std::vector<bool> mask, double yy, std::string member, std::string hash, std::string id, std::string package, bool verified)
    : x(std::move(xx)), z(std::move(zz)), u(std::move(uu)), w(std::move(ww)), valid(std::move(mask)), yM(yy), sourceMember(std::move(member)), sourceHash(std::move(hash)), sourceId(std::move(id)), bodyIdentity(body(sourceMember)), packageHash(std::move(package)), sourceBytesVerified(verified), minSpacing(spacing(x, z)), maxSpeed(speed(*this)) {}
MeanFlow loadMeanFlow(const std::filesystem::path& path) {
    const auto bytes = common::readFileBounded(path, byteLimit);
    const auto hash = common::sha256(bytes);
    const auto first = bytes.find_first_not_of(" \t\r\n");
    if (first != std::string::npos && bytes[first] == '{') {
        const auto j = dynamic_io::parse(bytes);
        auto g = jsonGrid(j);
        const auto& s = j.at("source");
        return MeanFlow(std::move(g.x), std::move(g.z), std::move(g.u), std::move(g.w), std::move(g.valid), g.y, s.at("member").str(), s.at("sha256").str(), sourceId, hash, false);
    }
    const auto& s = admitted(hash);
    auto g = datGrid(bytes, std::string_view(s.member).find("FRONTEND") != std::string_view::npos);
    return MeanFlow(std::move(g.x), std::move(g.z), std::move(g.u), std::move(g.w), std::move(g.valid), g.y, s.member, hash, sourceId, hash, true);
}
std::optional<Velocity2> sample(const MeanFlow& f, Point2 p) {
    finitePoint(p);
    if (outside(f, p))
        return std::nullopt;
    const auto ix = cell(f.x, p.x), iz = cell(f.z, p.z), i = iz * f.x.size() + ix;
    const std::array<std::size_t, 4> nodes{i, i + 1, i + f.x.size(), i + f.x.size() + 1};
    for (auto n : nodes)
        if (!f.valid[n])
            return std::nullopt;
    const double tx = (p.x - f.x[ix]) / (f.x[ix + 1] - f.x[ix]), tz = (p.z - f.z[iz]) / (f.z[iz + 1] - f.z[iz]);
    const auto interp = [&](const auto& a) { return (1 - tz) * std::lerp(a[nodes[0]], a[nodes[1]], tx) + tz * std::lerp(a[nodes[2]], a[nodes[3]], tx); };
    return Velocity2{interp(f.u), interp(f.w)};
}
TraceResult trace(const MeanFlow& f, Point2 start, double durationS, std::size_t maxSteps) {
    finitePoint(start);
    require(std::isfinite(durationS) && durationS >= 0, "duration must be finite and nonnegative");
    require(maxSteps <= 1000000, "trace step budget exceeds hard limit");
    TraceResult result{{start}, 0, TraceStatus::Complete, {0}};
    if (outside(f, start)) {
        result.status = TraceStatus::OutsideDomain;
        return result;
    }
    if (!sample(f, start)) {
        result.status = TraceStatus::Masked;
        return result;
    }
    const double ceiling = f.maxSpeed == 0 ? durationS : f.minSpacing / (4 * f.maxSpeed);
    for (std::size_t i = 0; result.elapsedS < durationS; ++i) {
        if (i == maxSteps) {
            result.status = TraceStatus::BudgetExceeded;
            return result;
        }
        const double h = std::min(ceiling, durationS - result.elapsedS);
        if (h <= 0 || result.elapsedS + h == result.elapsedS) {
            result.status = TraceStatus::BudgetExceeded;
            return result;
        }
        const auto p = result.points.back();
        const auto v = *sample(f, p);
        const Point2 mid{p.x + .5 * h * v.u, p.z + .5 * h * v.w};
        result.status = segment(f, p, mid);
        if (result.status != TraceStatus::Complete)
            return result;
        const auto vm = *sample(f, mid);
        const Point2 end{p.x + h * vm.u, p.z + h * vm.w};
        result.status = segment(f, p, end);
        if (result.status != TraceStatus::Complete)
            return result;
        result.points.push_back(end);
        result.elapsedS += h;
        result.timesS.push_back(result.elapsedS);
    }
    return result;
}
} // namespace vehicle::flow_io
