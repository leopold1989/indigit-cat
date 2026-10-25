#include "vehicle/smoke_geometry.hpp"
#include <iomanip>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string_view>

namespace d = vehicle::display;
namespace {
void require(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}

d::SmokeObstacles fixture(const d::FlowInput& input, std::uint64_t version = 1, bool far = false) {
    const std::array<d::SmokeBox, 3> boxes{{{{-1.7, -.7, 0}, {1.7, .7, 1.2}},
                                            {{.8, -1.2, 0}, {1.3, 1.2, .6}},
                                            {{.4, -1.1, .8}, {.6, 1.1, 1.0}}}};
    const std::array<d::SmokeBox, 1> distant{{{{100, 100, 0}, {101, 101, .01}}}};
    return d::buildSmokeObstacles({}, far ? std::span<const d::SmokeBox>(distant) : std::span<const d::SmokeBox>(boxes),
                                  d::SmokeSourceIdentity{input.profile, input.internalBody, false, version, 2, 3});
}

void empty(const d::SmokeGeometry& g, d::SmokeStatus status) {
    require(g.status == status && !g.identity && !g.phase && g.ribbons.empty() && g.samples.empty() && g.puffs.empty() &&
                g.ribbonQuads == 0 && g.puffQuads == 0 && g.triangles == 0 && g.reason != d::SmokeReason::None,
            "error retains logical geometry/current identity or lacks reason");
}

void inspect(const d::FlowInput& input, const d::SmokeObstacles& obstacles, const d::SmokeGeometry& g) {
    require(g.status == d::SmokeStatus::Ready && g.reason == d::SmokeReason::None && g.identity && g.phase && g.rejected == 0,
            "generation not Ready");
    const int n = 32 + 12 * (input.density - 1), p = 8 * input.density;
    require(g.identity->input == input && g.identity->obstacleIdentity == obstacles.value->identity &&
                g.identity->source == obstacles.value->source && g.identity->seed == d::smokeSeed &&
                *g.phase == *d::smokePhase(input).value,
            "full current input/obstacle/source/phase identity missing");
    require(g.ribbons.size() == 27 && g.samples.size() == 27 * (n + 1) && g.puffs.size() == 27 * p &&
                g.ribbonQuads == 27 * n && g.puffQuads == 27 * p && g.triangles == 2 * (27 * n + 27 * p),
            "complete inlet-to-outlet channels or budgets wrong");
    require(g.samples.size() <= 1539 && g.ribbonQuads <= 1512 && g.puffQuads <= 648 && g.triangles <= 4320,
            "hard geometry budget exceeded");
    const auto path = d::prepareSmokePath(input, obstacles);
    require(path.value.has_value(), "reference path failed");
    const auto nozzles = d::flowNozzles(input);
    double exit = d::smokeInletM;
    for (const auto& box : path.value->flowBoxes)
        exit = std::max(exit, box.hi.x + path.value->supportUM);
    std::set<std::uint64_t> ids;
    const auto checkSample = [&](const auto& s, int nozzle, int slot, bool puff) {
        const auto base = d::smokePathPoint(path, nozzles[nozzle], s.uM);
        require(base.value.has_value(), "common path point failed");
        const double q = std::clamp((s.uM - exit) / std::max(.1, 9.6 - exit), 0., 1.);
        const double w = q * q * (3 - 2 * q), age = (s.uM + 5.4) / 15.;
        const double width = puff ? .04 + .06 * w : .015 + .025 * w;
        const double life = *d::smokeLifecycle(s.uM);
        require(std::abs(s.age - age) < 1e-14 && std::abs(s.halfWidthM - width) < 1e-14 && s.lifecycle == life,
                "shared age/width/lifecycle disagrees with DES");
        const double theta = 2 * d::pi * d::smokeSeedOffsetM(*d::smokeStableId(input.profile, input.internalBody, d::SmokeKind::Ribbon, nozzle / 9 * 9, 0)) / 15;
        const double endQ = std::clamp(9.6 - s.uM, 0., 1.);
        const double amplitude = .03 * w * endQ * endQ * (3 - 2 * endQ);
        const double wave = 2 * d::pi * (s.uM / 3 - g.phase->wrappedM / 15) + theta;
        const auto expectedCenter = base.value->center + g.phase->side * (amplitude * std::sin(wave)) + d::Point{0, 0, .35 * amplitude * std::cos(wave)};
        require(std::hypot(s.center.x - expectedCenter.x, s.center.y - expectedCenter.y) < 1e-13 &&
                    std::abs(s.center.z - expectedCenter.z) < 1e-13,
                "center disagrees with DES common path/displacement");
        require(std::isfinite(s.center.x) && std::abs(s.center.z - base.value->center.z) <= .0105 + 1e-14 &&
                    std::hypot(s.center.x - base.value->center.x, s.center.y - base.value->center.y) <= .03 + 1e-14,
                "center not on shared path with bounded downstream displacement");
        if (s.uM <= exit)
            require(s.center == base.value->center, "upstream disturbance added");
        const double expectedOpacity = puff ? .12 * life * (.72 + .28 * w) : .18 * life * (.82 + .18 * std::cos(2 * d::pi * (s.uM - g.phase->wrappedM) / 15 + theta));
        require(std::abs(s.opacity - expectedOpacity) < 1e-14 && s.opacity >= 0 && s.opacity <= (puff ? .12 : .18) &&
                    (life != 0 || s.opacity == 0) && (!puff || s.opacity == .12 * life * (.72 + .28 * w)),
                "fade/opacity bounds wrong");
        require(s.stableId == *d::smokeStableId(input.profile, input.internalBody,
                                                puff ? d::SmokeKind::Puff : d::SmokeKind::Ribbon, nozzle, slot) &&
                    ids.insert(s.stableId).second,
                "unstable or duplicate sample identity");
        require(d::smokeSegmentOutside(obstacles, s.center, s.center, puff ? std::sqrt(2.) * s.halfWidthM : s.halfWidthM),
                "complete sample support intersects obstacle/ground");
    };
    for (int nozzle = 0; nozzle < 27; ++nozzle) {
        const auto& ribbon = g.ribbons[nozzle];
        require(ribbon.nozzle == nozzle && ribbon.first == nozzle * (n + 1) && ribbon.count == n + 1,
                "channel range omits/reorders samples");
        for (int i = 0; i <= n; ++i) {
            const auto& s = g.samples[ribbon.first + i];
            require(s.uM == -5.4 + 15. * i / n, "ribbon uses moving/wrapped grid");
            checkSample(s, nozzle, i, false);
            if (i) {
                const auto& a = g.samples[ribbon.first + i - 1];
                require(std::abs((s.uM - a.uM) - 15. / n) < 1e-13 &&
                            d::smokeSegmentOutside(obstacles, a.center, s.center, std::max(a.halfWidthM, s.halfWidthM)),
                        "unsafe middle, omitted gap or wrap-long triangle");
            }
        }
        for (int i = 0; i < p; ++i) {
            const auto& puff = g.puffs[nozzle * p + i];
            const auto slot = d::smokeSlot(input, nozzle, i);
            require(puff.slot == i && puff.nozzle == nozzle && puff.uM == slot.value->uM, "puff did not consume current phase slot");
            checkSample(puff, nozzle, i, true);
        }
    }
}

void geometry() {
    int cases = 0;
    for (auto profile : {d::BodyProfile::Coupe, d::BodyProfile::Fastback, d::BodyProfile::Track})
        for (bool internal : {false, true})
            for (int density : {1, 2, 3})
                for (auto wind : {d::Point{20, 0, 0}, d::Point{-20, 0, 0}, d::Point{0, 20, 0}, d::Point{0, -20, 0}, d::Point{-12, 7, 0}}) {
                    const d::FlowInput input{wind.x, wind.y, 4, 42, density, internal, profile};
                    const auto obstacles = fixture(input);
                    d::SmokeGeometry g, repeat;
                    d::generateSmoke(input, obstacles, g);
                    inspect(input, obstacles, g);
                    d::generateSmoke(input, obstacles, repeat);
                    require(g == repeat, "same input differs by public fields");
                    ++cases;
                    if (profile == d::BodyProfile::Fastback && !internal && wind.x == 20)
                        std::cout << "input=(20,0,4,42," << density << ",0,Fastback) status=Ready ribbons=" << g.ribbons.size()
                                  << " samples=" << g.samples.size() << " ribbonQuads=" << g.ribbonQuads << " puffs=" << g.puffs.size()
                                  << " triangles=" << g.triangles << " capacity=" << g.ribbons.capacity() << '/' << g.samples.capacity()
                                  << '/' << g.puffs.capacity() << '\n';
                }
    d::FlowInput input{20, 0, 0, 0, 3};
    const auto obstacles = fixture(input);
    d::SmokeGeometry before, after;
    for (double boundary : {15., 30., 15 - d::smokeSeedOffsetM(*d::smokeStableId(input.profile, false, d::SmokeKind::Puff, 0, 0))}) {
        input.relativeTravelM = boundary - 1e-7;
        d::generateSmoke(input, obstacles, before);
        inspect(input, obstacles, before);
        input.relativeTravelM = boundary + 1e-7;
        d::generateSmoke(input, obstacles, after);
        inspect(input, obstacles, after);
        for (std::size_t i = 0; i < before.samples.size(); ++i)
            require(before.samples[i].uM == after.samples[i].uM &&
                        std::hypot(before.samples[i].center.x - after.samples[i].center.x,
                                   before.samples[i].center.y - after.samples[i].center.y) < 1e-6,
                    "phase wrap moved ribbon grid or discontinuously displaced center");
        if (boundary != 15 && boundary != 30)
            require(before.puffs[0].uM > 9.59 && after.puffs[0].uM < -5.39 &&
                        before.puffs[0].opacity < 1e-10 && after.puffs[0].opacity < 1e-10,
                    "wrapped puff visible at long jump");
    }
    std::cout << "complete synthetic geometry cases=" << cases << " same-input fields/5 directions/3 densities/wrap PASS; camera absent from API\n";
}

void finalGuards() {
    const d::FlowInput input{20, 0, 0, 0, 1};
    const auto far = fixture(input, 1, true);
    auto path = d::prepareSmokePath(input, far);
    d::SmokeGeometry g;
    d::generateSmoke(input, far, g);
    const auto a = g.samples[0].center, b = g.samples[1].center;
    const d::Point middle = (a + b) * .5;
    path.value->obstacles.value->boxes = {{{middle.x - .001, middle.y - .001, middle.z - .001},
                                           {middle.x + .001, middle.y + .001, middle.z + .001}}};
    require(d::smokeSegmentOutside(path.value->obstacles, a, a, d::smokeSupportRadiusM) &&
                d::smokeSegmentOutside(path.value->obstacles, b, b, d::smokeSupportRadiusM),
            "unsafe-middle fixture endpoints not clear");
    d::smoke_detail::generateGeometry(input, path, *d::smokePhase(input).value, g);
    empty(g, d::SmokeStatus::GeometryRejected);
    require(g.rejected == 1 && g.reason == d::SmokeReason::UnsafeRibbon, "unsafe middle omitted instead of clearing");

    path = d::prepareSmokePath(input, far);
    d::generateSmoke(input, far, g);
    bool exercised = false;
    for (const auto& puff : g.puffs) {
        if (puff.nozzle != 0)
            continue;
        const double fraction = (puff.uM + 5.4) / (15. / 32);
        if (std::abs(fraction - std::round(fraction)) < .36)
            continue;
        const auto c = puff.center;
        const std::array<d::SmokeBox, 1> thin{{{{c.x - .001, c.y + .045, c.z - .001},
                                                {c.x + .001, c.y + .047, c.z + .001}}}};
        path.value->obstacles = d::buildSmokeObstacles({}, thin);
        require(d::smokeSegmentOutside(path.value->obstacles, c, c, 0) &&
                    !d::smokeSegmentOutside(path.value->obstacles, c, c, std::sqrt(2.) * puff.halfWidthM),
                "wide-puff fixture not center-clear/support-unsafe");
        d::smoke_detail::generateGeometry(input, path, *d::smokePhase(input).value, g);
        empty(g, d::SmokeStatus::GeometryRejected);
        require(g.reason == d::SmokeReason::UnsafePuff && g.rejected == 1, "wide puff accepted or wrong rejection");
        exercised = true;
        break;
    }
    require(exercised, "wide puff guard not exercised");
    std::cout << "final guards unsafe-middle/wide-puff: status=GeometryRejected rejected=1 logicalCounts=0 identity=empty PASS\n";
}

void cache() {
    d::SmokeCache cache;
    d::FlowInput input{20, 0, 4, 42, 3};
    auto obstacles = fixture(input, 1, true);
    const auto first = cache.generate(input, obstacles);
    require(first.status == d::SmokeStatus::Ready && cache.pathBuilds() == 1 && cache.generations() == 1, "first cache generation missing");
    require(&cache.generate(input, obstacles) == &cache.current() && cache.current() == first && cache.generations() == 1,
            "same-input cache miss or camera-independent API advances geometry");
    input.flowX = 35;
    input.timeS = 5;
    input.relativeTravelM = 43;
    const auto accelerated = cache.generate(input, obstacles);
    require(cache.pathBuilds() == 1 && cache.generations() == 2 && accelerated.identity->input == input && accelerated != first &&
                *accelerated.phase == *d::smokePhase(input).value && accelerated.puffs[0].uM == d::smokeSlot(input, 0, 0).value->uM,
            "longitudinal acceleration rebuilds static route or cache ignores current input");
    for (int field = 0; field < 3; ++field) {
        const auto old = cache.current();
        const auto generations = cache.generations();
        if (field == 0)
            input.flowX = 50;
        if (field == 1)
            input.timeS = 8;
        if (field == 2)
            input.relativeTravelM = -input.relativeTravelM;
        const auto& changed = cache.generate(input, obstacles);
        require(cache.pathBuilds() == 1 && cache.generations() == generations + 1 &&
                    changed.identity->input == input && changed.identity != old.identity &&
                    changed.samples == old.samples && changed.puffs == old.puffs,
                "full-input field ignored or same direction rebuilt route when phase unchanged");
    }
    input.flowY = 7;
    cache.generate(input, obstacles);
    require(cache.pathBuilds() == 2, "normalized direction missing from path key");
    input.density = 2;
    cache.generate(input, obstacles);
    require(cache.pathBuilds() == 3 && cache.current().puffs.size() == 432, "density missing from cache key");
    input.profile = d::BodyProfile::Track;
    obstacles = fixture(input, 1, true);
    cache.generate(input, obstacles);
    require(cache.pathBuilds() == 4 && cache.current().identity->source == obstacles.value->source, "profile missing from cache key");
    input.internalBody = true;
    obstacles = fixture(input, 1, true);
    cache.generate(input, obstacles);
    require(cache.pathBuilds() == 5, "internal mode missing from cache key");
    obstacles = fixture(input, 2, true);
    cache.generate(input, obstacles);
    require(cache.pathBuilds() == 6, "source geometry version missing from cache key");
    auto revised = obstacles;
    ++revised.value->source->assemblyVersion;
    cache.generate(input, revised);
    require(cache.pathBuilds() == 7, "assembly identity ignored when obstacle hash unchanged");
    revised.value->boxes[0].hi.y += 1;
    cache.generate(input, revised);
    require(cache.pathBuilds() == 8, "changed obstacle content ignored when hash unchanged");
    for (double bad : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()})
        for (int field = 0; field < 4; ++field) {
            auto invalid = input;
            if (field == 0)
                invalid.flowX = bad;
            if (field == 1)
                invalid.flowY = bad;
            if (field == 2)
                invalid.timeS = bad;
            if (field == 3)
                invalid.relativeTravelM = bad;
            empty(cache.generate(invalid, obstacles), d::SmokeStatus::InvalidInput);
            require(cache.generate(input, obstacles).status == d::SmokeStatus::Ready, "invalid->valid cache did not recover");
        }
    for (auto invalid : {d::FlowInput{20, 0, -1, 42, 3}, d::FlowInput{20, 0, 4, 42, 4},
                         d::FlowInput{20, 0, std::numeric_limits<double>::max(), 42, 3},
                         d::FlowInput{0, 0, 0, 0, 1}}) {
        empty(cache.generate(invalid, obstacles), invalid.flowX == 0 ? d::SmokeStatus::EmptyNoFlow : d::SmokeStatus::InvalidInput);
    }
    revised = obstacles;
    revised.value->boxes[0].lo.x = std::numeric_limits<double>::quiet_NaN();
    empty(cache.generate(input, revised), d::SmokeStatus::InvalidObstacles);
    require(cache.generate(input, obstacles).status == d::SmokeStatus::Ready, "invalid obstacles recovery failed");
    std::array<std::size_t, 4> high{};
    for (int cycle = 0; cycle < 1000; ++cycle) {
        input.profile = static_cast<d::BodyProfile>(cycle % 3);
        input.density = 1 + cycle % 3;
        input.internalBody = cycle % 2;
        input.relativeTravelM = cycle * .17;
        obstacles = fixture(input, cycle % 5, true);
        const auto& g = cache.generate(input, obstacles);
        require(g.status == d::SmokeStatus::Ready && g.samples.size() == 27 * (33 + 12 * (input.density - 1)) &&
                    g.identity->input == input && g.identity->source == obstacles.value->source,
                "switch cycle retained stale geometry");
        const std::array<std::size_t, 4> capacity{g.ribbons.capacity(), g.samples.capacity(), g.puffs.capacity(), cache.pathCapacity()};
        for (int i = 0; i < 4; ++i)
            high[i] = std::max(high[i], capacity[i]);
        require(capacity[0] == 27 && capacity[1] == 1539 && capacity[2] == 648 && capacity[3] <= 4 * 320,
                "capacity/history growth exceeds fixed reservation");
        auto invalid = input;
        invalid.density = 0;
        empty(cache.generate(invalid, obstacles), d::SmokeStatus::InvalidInput);
        require(cache.generate(input, obstacles).status == d::SmokeStatus::Ready, "switch invalid->valid failed");
    }
    std::cout << "cache finalInput=(" << input.flowX << ',' << input.flowY << ',' << input.timeS << ',' << input.relativeTravelM << ',' << input.density
              << ',' << input.internalBody << ',' << static_cast<int>(input.profile) << ") status=Ready currentResults=1 switchCycles=1000 highwater(ribbons/samples/puffs/path)=" << high[0] << '/' << high[1] << '/' << high[2] << '/' << high[3]
              << " pathBuilds=" << cache.pathBuilds() << " generations=" << cache.generations()
              << " full-input/source/content invalidation=PASS fresh-acceleration-phase=PASS camera-parameter=absent; far-box allocation fixture, not actual mesh\n";
}

void publicRejections() {
    const d::FlowInput input{20, 0, 4, 42, 3};
    const auto obstacles = fixture(input);
    d::SmokeGeometry g;
    int rejected = 0;
    const auto reject = [&](const d::FlowInput& flow, const d::SmokeObstacles& boxes, d::SmokeStatus status) {
        d::generateSmoke(input, obstacles, g);
        require(g.status == d::SmokeStatus::Ready, "public rejection fixture failed");
        d::generateSmoke(flow, boxes, g);
        empty(g, status);
        require(g.ribbons.capacity() == 27 && g.samples.capacity() == 1539 && g.puffs.capacity() == 648,
                "failure released reusable bounded capacity");
        d::generateSmoke(input, obstacles, g);
        require(g.status == d::SmokeStatus::Ready, "public invalid->valid failed");
        ++rejected;
    };
    for (double bad : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()})
        for (int field = 0; field < 4; ++field) {
            auto invalid = input;
            if (field == 0)
                invalid.flowX = bad;
            if (field == 1)
                invalid.flowY = bad;
            if (field == 2)
                invalid.timeS = bad;
            if (field == 3)
                invalid.relativeTravelM = bad;
            reject(invalid, obstacles, d::SmokeStatus::InvalidInput);
        }
    for (auto invalid : {d::FlowInput{20, 0, -1, 42, 3}, d::FlowInput{20, 0, 4, 42, 4},
                         d::FlowInput{20, 0, std::numeric_limits<double>::max(), 42, 3},
                         d::FlowInput{std::numeric_limits<double>::max(), std::numeric_limits<double>::max(), 4, 42, 3},
                         d::FlowInput{20, 0, 4, 42, 3, false, static_cast<d::BodyProfile>(99)}})
        reject(invalid, obstacles, d::SmokeStatus::InvalidInput);
    reject({0, 0, 0, 0, 1}, obstacles, d::SmokeStatus::EmptyNoFlow);
    reject(input, {}, d::SmokeStatus::InvalidObstacles);
    auto malformed = obstacles;
    malformed.value->boxes[0].lo.x = std::numeric_limits<double>::quiet_NaN();
    reject(input, malformed, d::SmokeStatus::InvalidObstacles);
    malformed = obstacles;
    malformed.value->source->profile = d::BodyProfile::Track;
    reject(input, malformed, d::SmokeStatus::InvalidObstacles);
    const std::array<d::SmokeBox, 1> blocked{{{{-5.3, -.5, 0}, {-4.8, .5, 2}}}};
    reject(input, d::buildSmokeObstacles({}, blocked), d::SmokeStatus::GeometryRejected);
    d::SmokeCache cache;
    cache.generate(input, obstacles);
    empty(cache.generate(input, d::buildSmokeObstacles({}, blocked)), d::SmokeStatus::GeometryRejected);
    require(cache.current().rejected == 1 && cache.generate(input, obstacles).status == d::SmokeStatus::Ready,
            "cached generation error retained current identity or did not recover");
    std::cout << "public generation rejection cases=" << rejected << " invalid/zero/overflow/obstacles/route clear all counts+identity; capacity retained; recovery=Ready PASS\n";
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 2 || (std::string_view(argv[1]) != "geometry" && std::string_view(argv[1]) != "cache")) {
        std::cerr << "expected mode: geometry|cache\n";
        return 2;
    }
    try {
        std::cout << std::setprecision(17);
        if (std::string_view(argv[1]) == "geometry") {
            geometry();
            finalGuards();
            publicRejections();
        } else {
            cache();
        }
        std::cout << "scene.smoke_" << argv[1] << " PASS\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "scene.smoke_" << argv[1] << " FAIL: " << e.what() << '\n';
        return 1;
    }
}
