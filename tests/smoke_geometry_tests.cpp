#include "vehicle/smoke_geometry.hpp"
#include <iomanip>
#include <iostream>
#include <limits>
#include <set>
#include <stdexcept>
#include <string_view>

namespace {
namespace d = vehicle::display;

void require(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}

double dot(d::Point a, d::Point b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

void phaseAndMotion() {
    int scenarios = 0;
    for (auto profile : {d::BodyProfile::Coupe, d::BodyProfile::Fastback, d::BodyProfile::Track})
        for (bool internal : {false, true})
            for (int density : {1, 2, 3})
                for (auto wind : {d::Point{20, 0, 0}, d::Point{-20, 0, 0}, d::Point{0, 20, 0}, d::Point{0, -20, 0}, d::Point{-12, 7, 0}})
                    for (double travel : {-.5, .5}) {
                        const d::FlowInput input{wind.x, wind.y, .2, travel, density, internal, profile};
                        const auto phase = d::smokePhase(input);
                        require(phase.status == d::SmokeStatus::Ready && phase.value.has_value(), "valid phase missing");
                        require(phase == d::smokePhase(input), "same input differs in phase fields");
                        const auto& p = *phase.value;
                        const double speed = std::hypot(wind.x, wind.y);
                        const double w = wind.y * wind.y / (speed * speed);
                        const double expected = (1 - w) * std::abs(travel) + w * 2.5 * input.timeS;
                        require(std::abs(p.phaseM - expected) < 1e-14 && p.wrappedM == p.phaseM, "phase formula or sign wrong");
                        require(dot(p.along, wind) > 0 && std::abs(dot(p.along, p.along) - 1) < 1e-14, "along direction wrong");
                        require(std::abs(dot(p.along, p.side)) < 1e-14 && p.side == d::Point{-p.along.y, p.along.x, 0}, "side frame wrong");

                        auto next = input;
                        next.timeS += .04;
                        next.relativeTravelM = std::copysign(.6, travel);
                        const auto nextPhase = d::smokePhase(next);
                        require(nextPhase.value.has_value(), "advanced phase missing");
                        bool upstream = false;
                        for (int nozzle = 0; nozzle < 27; ++nozzle)
                            for (int slot = 0; slot < 8 * density; ++slot) {
                                const auto a = d::smokeSlot(input, nozzle, slot);
                                const auto b = d::smokeSlot(next, nozzle, slot);
                                require(a == d::smokeSlot(input, nozzle, slot), "same input differs in slot fields");
                                require(a.status == d::SmokeStatus::Ready && a.value && b.value, "valid slot missing");
                                require(a.value->stableId == b.value->stableId && a.value->slot == slot, "slot identity changed with time/travel");
                                if (a.value->uM < -4.8 || a.value->uM > -3.6)
                                    continue;
                                const auto n = d::flowNozzles(input)[nozzle];
                                const auto start = p.along * a.value->uM + p.side * n.lateralM + d::Point{0, 0, n.heightM};
                                const auto end = nextPhase.value->along * b.value->uM + nextPhase.value->side * n.lateralM + d::Point{0, 0, n.heightM};
                                const double advance = dot(end - start, p.along);
                                require(dot(start, p.along) < -3.5 && b.value->uM < -3.4, "sample is not upstream without wrap");
                                require(advance > .099 && advance < .101, "sameID upstream motion must have positive dot(along), direction once");
                                if (!upstream && profile == d::BodyProfile::Fastback && !internal && density == 3 && travel < 0)
                                    std::cout << "motion status=Ready flow=(" << wind.x << ',' << wind.y << ") phase=" << p.phaseM
                                              << " nextPhase=" << nextPhase.value->phaseM << " nozzle=" << nozzle << " slot=" << slot
                                              << " id=" << a.value->stableId << " u=" << a.value->uM << " nextU=" << b.value->uM
                                              << " dot=" << advance << '\n';
                                upstream = true;
                            }
                        require(upstream, "no upstream sameID motion scenario executed");
                        static_cast<void>(d::smokeSlot(next, 0, 0));
                        require(phase == d::smokePhase(input), "repeated evaluation advanced phase");
                        ++scenarios;
                    }
    const d::FlowInput longitudinal{20, 0, 0, -42, 1};
    auto later = longitudinal;
    later.timeS = 4;
    require(d::smokePhase(longitudinal) == d::smokePhase(later), "pure longitudinal phase uses time");
    require(d::smokePhase(later).value->phaseM == 42 && d::smokePhase(later).value->wrappedM == 12, "raw phase lost or wrong wrap");
    auto crosswind = longitudinal;
    crosswind.flowX = 0;
    crosswind.flowY = -20;
    auto crosswindLater = crosswind;
    crosswindLater.timeS = 4;
    require(d::smokePhase(crosswindLater).value->phaseM - d::smokePhase(crosswind).value->phaseM == 10, "stationary travel crosswind does not progress with time");
    require(d::smokePhase(later) == d::smokePhase(longitudinal), "reset did not reproduce snapshot");
    const auto oblique = d::smokePhase({-12, 7, 4, -42, 3});
    require(oblique.value && std::abs(oblique.value->phaseM - (144. * 42 + 49. * 10) / 193.) < 1e-13, "oblique weighted phase oracle failed");
    std::cout << "determinism/motion scenarios=" << scenarios << " PASS\n";
}

void continuityAndLifecycle() {
    for (double x : {-20., 20.})
        for (double sign : {-1., 1.}) {
            const d::FlowInput a{x, sign * .5e-6, 4, 42, 3};
            auto b = a;
            b.flowY = sign * 1.5e-6;
            const auto pa = d::smokePhase(a), pb = d::smokePhase(b);
            require(pa.value && pb.value && std::abs(pa.value->phaseM - pb.value->phaseM) < 1e-10, "old crosswind threshold causes phase jump");
            const auto sa = d::smokeSlot(a, 0, 0), sb = d::smokeSlot(b, 0, 0);
            require(sa.value && sb.value && sa.value->stableId == sb.value->stableId && std::abs(sa.value->uM - sb.value->uM) < 1e-10, "slot jumps across old crosswind threshold");
            std::cout << "continuity flowX=" << x << " flowY=" << a.flowY << '/' << b.flowY << " phase=" << pa.value->phaseM << '/' << pb.value->phaseM << " PASS\n";
        }
    require(d::smokeLifecycle(-5.4) == 0. && d::smokeLifecycle(9.6) == 0., "lifecycle endpoints not transparent");
    require(std::abs(*d::smokeLifecycle(-5.2) - .5) < 1e-14 && std::abs(*d::smokeLifecycle(9.1) - .5) < 1e-14, "fade lengths or smoothstep wrong");
    for (double u : {-5., -3., 0., 8.6})
        require(d::smokeLifecycle(u) == 1., "lifecycle plateau wrong");
    double previous = 0;
    for (int i = 0; i <= 100; ++i) {
        const double value = *d::smokeLifecycle(-5.4 + .4 * i / 100.);
        require(value >= previous && value >= 0 && value <= 1, "entrance fade is not bounded and smooth");
        previous = value;
    }
    previous = 1;
    for (int i = 0; i <= 100; ++i) {
        const double value = *d::smokeLifecycle(8.6 + i / 100.);
        require(value <= previous && value >= 0 && value <= 1, "exit fade is not bounded and smooth");
        previous = value;
    }
    d::FlowInput input{20, 0, 0, 0, 3};
    const auto id = d::smokeStableId(input.profile, false, d::SmokeKind::Puff, 0, 0);
    require(id.has_value(), "wrap identity missing");
    const double boundary = 15 - d::smokeSeedOffsetM(*id);
    input.relativeTravelM = boundary - 1e-7;
    const auto before = d::smokeSlot(input, 0, 0);
    input.relativeTravelM = boundary + 1e-7;
    const auto after = d::smokeSlot(input, 0, 0);
    require(before.value && after.value && before.value->stableId == after.value->stableId, "wrap loses slot identity");
    require(before.value->uM > 9.59 && after.value->uM < -5.39, "wrap test did not cross domain");
    require(before.value->lifecycle < 1e-10 && after.value->lifecycle < 1e-10, "wrap slot is visible at domain jump");
    std::cout << "wrap id=" << *id << " beforeU=" << before.value->uM << " afterU=" << after.value->uM
              << " beforeFade=" << before.value->lifecycle << " afterFade=" << after.value->lifecycle << " PASS\n";
}

void identities() {
    std::set<std::uint64_t> ids;
    for (auto profile : {d::BodyProfile::Coupe, d::BodyProfile::Fastback, d::BodyProfile::Track})
        for (bool internal : {false, true})
            for (auto kind : {d::SmokeKind::Ribbon, d::SmokeKind::Puff})
                for (int nozzle = 0; nozzle < 27; ++nozzle)
                    for (int slot = 0; slot < (kind == d::SmokeKind::Puff ? 24 : 57); ++slot) {
                        const auto id = d::smokeStableId(profile, internal, kind, nozzle, slot);
                        require(id && ids.insert(*id).second, "stable ID collision or missing");
                        require((*id >> 32) == 0x534D4F4Bu, "fixed seed identity changed");
                        const double offset = d::smokeSeedOffsetM(*id);
                        require(offset >= 0 && offset < 15 && offset == d::smokeSeedOffsetM(*id), "seed offset not bounded/deterministic");
                    }
    d::FlowInput input{20, 0, 1, 2, 1};
    for (int slot = 0; slot < 8; ++slot) {
        const auto first = d::smokeSlot(input, 8, slot);
        for (int density : {2, 3}) {
            auto changed = input;
            changed.density = density;
            require(first.value->stableId == d::smokeSlot(changed, 8, slot).value->stableId, "density changes existing slot ID");
        }
    }
    require(!d::smokeStableId(d::BodyProfile::Fastback, false, static_cast<d::SmokeKind>(99), 0, 0), "bad kind accepted");
    require(!d::smokeStableId(d::BodyProfile::Fastback, false, d::SmokeKind::Ribbon, 0, 57), "bad ribbon sample slot accepted");
    std::cout << "identity unique=" << ids.size() << " density retention PASS\n";
}

void rejectionAndClearing() {
    const d::FlowInput valid{20, 0, 4, -42, 3};
    auto phase = d::smokePhase(valid);
    auto slot = d::smokeSlot(valid, 0, 0);
    require(phase.value && slot.value, "stale-state fixture missing");
    int rejected = 0;
    const auto reject = [&](const d::FlowInput& input, d::SmokeStatus expected) {
        phase = d::smokePhase(input);
        slot = d::smokeSlot(input, 0, 0);
        require(phase.status == expected && !phase.value && slot.status == expected && !slot.value, "invalid/empty input retains consumable state or wrong status");
        phase = d::smokePhase(valid);
        slot = d::smokeSlot(valid, 0, 0);
        require(phase == d::smokePhase(valid) && slot == d::smokeSlot(valid, 0, 0), "invalid->valid recovery differs");
        ++rejected;
    };
    for (double bad : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()})
        for (int field = 0; field < 4; ++field) {
            auto input = valid;
            if (field == 0)
                input.flowX = bad;
            if (field == 1)
                input.flowY = bad;
            if (field == 2)
                input.timeS = bad;
            if (field == 3)
                input.relativeTravelM = bad;
            reject(input, d::SmokeStatus::InvalidInput);
        }
    for (int density : {-5, 0, 4, 1000000}) {
        auto input = valid;
        input.density = density;
        reject(input, d::SmokeStatus::InvalidInput);
    }
    for (int profile : {-1, 3, 1000000}) {
        auto input = valid;
        input.profile = static_cast<d::BodyProfile>(profile);
        reject(input, d::SmokeStatus::InvalidInput);
        require(!d::smokeStableId(input.profile, false, d::SmokeKind::Puff, 0, 0), "bad profile ID accepted");
    }
    auto input = valid;
    input.timeS = -1;
    reject(input, d::SmokeStatus::InvalidInput);
    input.timeS = std::numeric_limits<double>::max();
    reject(input, d::SmokeStatus::InvalidInput);
    input.flowX = input.flowY = 0;
    reject(input, d::SmokeStatus::InvalidInput);
    input = valid;
    input.flowX = input.flowY = std::numeric_limits<double>::max();
    reject(input, d::SmokeStatus::InvalidInput);
    input = valid;
    input.flowX = input.flowY = 0;
    reject(input, d::SmokeStatus::EmptyNoFlow);
    input.flowY = .999e-6;
    reject(input, d::SmokeStatus::EmptyNoFlow);
    input.flowY = 1e-6;
    require(d::smokePhase(input).status == d::SmokeStatus::Ready, "dead-zone boundary rejected");
    input = valid;
    input.relativeTravelM = -std::numeric_limits<double>::max();
    require(d::smokePhase(input).value && d::smokePhase(input).value->phaseM == std::numeric_limits<double>::max(), "finite large travel clamped or rejected");
    require(d::smokePhase(input).value->wrappedM >= 0 && d::smokePhase(input).value->wrappedM < 15, "large travel wrap invalid");
    input = valid;
    input.flowX = std::numeric_limits<double>::max();
    require(d::smokePhase(input).status == d::SmokeStatus::Ready, "representable hypot incorrectly rejected");
    for (int nozzle : {-1, 27}) {
        const auto bad = d::smokeSlot(valid, nozzle, 0);
        require(bad.status == d::SmokeStatus::InvalidInput && !bad.value, "invalid nozzle accepted");
    }
    for (int density : {1, 2, 3})
        for (int index : {-1, 8 * density}) {
            input = valid;
            input.density = density;
            const auto bad = d::smokeSlot(input, 0, index);
            require(bad.status == d::SmokeStatus::InvalidInput && !bad.value, "invalid slot accepted");
        }
    for (double u : {-5.40001, 9.60001, std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()})
        require(!d::smokeLifecycle(u), "out-of-domain lifecycle accepted");
    std::cout << "rejection status=InvalidInput/EmptyNoFlow phasePayload=0 slotPayload=0 recovered=Ready cases=" << rejected << " PASS\n";
}
bool covers(const d::SmokeBox& box, d::Point p) {
    return p.x >= box.lo.x && p.x <= box.hi.x && p.y >= box.lo.y && p.y <= box.hi.y && p.z >= box.lo.z && p.z <= box.hi.z;
}

bool covered(const d::SmokeObstacles& obstacles, d::Point point) {
    for (const auto& box : obstacles.value->boxes)
        if (covers(box, point))
            return true;
    return false;
}

void conservativeBounds() {
    const std::array<d::SmokeBox, 1> boxes{{{{-.2, -.2, .8}, {.2, .2, 1.2}}}};
    const auto obstacles = d::buildSmokeObstacles({}, boxes);
    require(obstacles.status == d::SmokeStatus::Ready && obstacles.value, "valid obstacle missing");
    require(d::smokeSegmentOutside(obstacles, {-1, .25, 1}, {1, .25, 1}, 0), "clear centerline rejected");
    require(!d::smokeSegmentOutside(obstacles, {-1, .25, 1}, {1, .25, 1}, .1), "finite-width scrape accepted");
    require(!d::smokeSegmentOutside(obstacles, {-1, 0, 1}, {1, 0, 1}, 0), "clear endpoints hide crossing middle");
    require(!d::smokeSegmentOutside(obstacles, {0, .30, 1}, {0, .30, 1}, std::sqrt(2.) * .1), "puff circumsphere scrape accepted");
    require(d::smokeSegmentOutside(obstacles, {0, .36, 1}, {0, .36, 1}, .1), "undisturbed clear puff rejected");
    require(!d::smokeSegmentOutside(obstacles, {0, .28, 1}, {0, .28, 1}, .1), "disturbed puff intrusion accepted");
    const double tangent = obstacles.value->boxes[0].hi.y + .1;
    require(!d::smokeSegmentOutside(obstacles, {-1, tangent, 1}, {1, tangent, 1}, .1), "closed-box tangency accepted");
    require(!d::smokeSegmentOutside(obstacles, {3, 0, .1}, {4, 0, .1}, .1), "ground tangency accepted");
    require(!d::smokeSegmentOutside(obstacles, {3, 0, .03}, {4, 0, .03}, .04), "ground support penetration accepted");
    require(d::smokeSegmentOutside(obstacles, {3, 0, .1001}, {4, 0, .1001}, .1), "clear ground support rejected");
    const double nan = std::numeric_limits<double>::quiet_NaN();
    for (double radius : {-1., nan, std::numeric_limits<double>::infinity()})
        require(!d::smokeSegmentOutside(obstacles, {3, 0, 1}, {4, 0, 1}, radius), "invalid radius accepted");
    require(!d::smokeSegmentOutside(obstacles, {nan, 0, 1}, {4, 0, 1}, 0), "invalid segment accepted");
    const std::array<d::SmokeBox, 1> cancellationBox{{{{.5, -.2, .8}, {.8, .2, 1.2}}}};
    const auto cancellation = d::buildSmokeObstacles({}, cancellationBox);
    require(!d::smokeSegmentOutside(cancellation, {-1e16, 0, 1}, {1, 0, 1}, 0), "endpoint cancellation hides segment intersection");

    const std::array<d::SmokeTriangle, 1> triangles{{{{-2, -.2, .3}, {2, -.2, .3}, {2, .8, 1.3}}}};
    const auto slabs = d::buildSmokeObstacles(triangles, {});
    require(slabs.status == d::SmokeStatus::Ready && slabs.value && slabs.value->bodySlabCount == 64, "triangle slab construction missing");
    bool interiorSlab = false;
    for (const auto& box : slabs.value->boxes)
        if (box.lo.x < .01 && box.hi.x > .04) {
            require(covers(box, {.01, .3025, .8025}), "cross-slab clipped edge escaped with no source vertex inside");
            require(box.hi.y < .34 && box.hi.z < .84, "whole-triangle global bounds replaced local clipping");
            interiorSlab = true;
        }
    require(interiorSlab, "no empty-original-vertex interior slab tested");
    auto reversed = triangles;
    std::swap(reversed[0].b, reversed[0].c);
    const auto reverseBounds = d::buildSmokeObstacles(reversed, {});
    require(reverseBounds.value && reverseBounds.status == d::SmokeStatus::Ready, "reverse winding invalid");
    for (int i = 0; i <= 80; ++i)
        for (int j = 0; j <= 80 - i; ++j) {
            const auto p = triangles[0].a * (1 - (i + j) / 80.) + triangles[0].b * (i / 80.) + triangles[0].c * (j / 80.);
            require(covered(slabs, p) && covered(reverseBounds, p), "triangle interior escapes slabs");
        }
    const std::array<d::SmokeTriangle, 2> degenerates{{{{-2, .1, .4}, {2, .1, .4}, {2, .1, .4}}, {{0, .3, .7}, {0, .3, .7}, {0, .3, .7}}}};
    const auto degenerateBounds = d::buildSmokeObstacles(degenerates, {});
    require(degenerateBounds.value && covered(degenerateBounds, {0, .3, .7}) && covered(degenerateBounds, {.125, .1, .4}), "degenerate triangle discarded");
    const std::array<d::SmokeTriangle, 1> planar{{{{0, -.3, .2}, {0, .3, .8}, {0, .1, .6}}}};
    const auto planarBounds = d::buildSmokeObstacles(planar, {});
    require(planarBounds.value && covered(planarBounds, {0, 0, .5}), "zero-X-extent triangle discarded");
    const auto rebuilt = d::buildSmokeObstacles(triangles, {});
    require(rebuilt.value && rebuilt.value->boxes == slabs.value->boxes && rebuilt.value->identity == slabs.value->identity, "obstacle rebuild not deterministic");
    std::cout << "support rejects=width/middle/puff/perturbation/tangent/ground; crossSlabs=" << slabs.value->bodySlabCount << " synthetic PASS\n";
}

std::vector<d::SmokeTriangle> syntheticShell(double halfWidth, double top) {
    const std::array<d::Point, 8> p{{{-2, -halfWidth, 0}, {2, -halfWidth, 0}, {2, halfWidth, 0}, {-2, halfWidth, 0}, {-2, -halfWidth, top}, {2, -halfWidth, top}, {2, halfWidth, top}, {-2, halfWidth, top}}};
    std::vector<d::SmokeTriangle> triangles;
    for (const auto face : {std::array{0, 1, 5, 4}, std::array{1, 2, 6, 5}, std::array{2, 3, 7, 6}, std::array{3, 0, 4, 7}, std::array{4, 5, 6, 7}}) {
        triangles.push_back({p[face[0]], p[face[1]], p[face[2]]});
        triangles.push_back({p[face[0]], p[face[2]], p[face[3]]});
    }
    return triangles;
}

void routingBounds() {
    int routes = 0;
    std::size_t segmentsChecked = 0, pointsChecked = 0;
    for (auto profile : {d::BodyProfile::Coupe, d::BodyProfile::Fastback, d::BodyProfile::Track})
        for (bool internal : {false, true}) {
            const auto shell = syntheticShell(.65 + .04 * static_cast<int>(profile), 1.25 + .03 * internal);
            const std::array<d::SmokeBox, 2> parts{{{{.8, -1.25, 0}, {1.4, 1.25, .65}}, {{.45, -1.15, .85}, {.65, 1.15, 1.05}}}};
            d::SmokeSourceIdentity source{profile, internal, false, 11, 7, 3};
            const auto obstacles = d::buildSmokeObstacles(shell, parts, source);
            require(obstacles.value && obstacles.value->boxes.size() == obstacles.value->bodySlabCount + parts.size(), "local parts lost or globally fused");
            for (auto wind : {d::Point{20, 0, 0}, d::Point{-20, 0, 0}, d::Point{0, 20, 0}, d::Point{0, -20, 0}, d::Point{-12, 7, 0}})
                for (int density : {1, 3}) {
                    const d::FlowInput input{wind.x, wind.y, 4, 42, density, internal, profile};
                    const auto path = d::prepareSmokePath(input, obstacles);
                    require(path.status == d::SmokeStatus::Ready && path.value, "synthetic routing rejected");
                    const auto repeated = d::prepareSmokePath(input, obstacles);
                    require(repeated.value && path.value->flowBoxes == repeated.value->flowBoxes && path.value->rampsM == repeated.value->rampsM && path.retries == repeated.retries, "same input routing differs");
                    for (std::size_t box = 0; box < obstacles.value->boxes.size(); ++box)
                        for (int corner = 0; corner < 8; ++corner) {
                            const auto& original = obstacles.value->boxes[box];
                            const d::Point p{corner & 1 ? original.hi.x : original.lo.x, corner & 2 ? original.hi.y : original.lo.y, corner & 4 ? original.hi.z : original.lo.z};
                            require(covers(path.value->flowBoxes[box], {dot(p, path.value->frame.along), dot(p, path.value->frame.side), p.z}), "eight-corner flow transform is not conservative");
                        }
                    const auto nozzles = d::flowNozzles(input);
                    const int count = 32 + 12 * (density - 1);
                    for (const auto& nozzle : nozzles) {
                        auto previous = d::smokePathPoint(path, nozzle, -5.4);
                        require(previous.value && previous.value->center == path.value->frame.along * -5.4 + path.value->frame.side * nozzle.lateralM + d::Point{0, 0, nozzle.heightM}, "nozzle origin moved");
                        for (int i = 1; i <= count; ++i) {
                            const auto point = d::smokePathPoint(path, nozzle, -5.4 + 15. * i / count);
                            require(point.value && d::smokeSegmentOutside(obstacles, previous.value->center, point.value->center, .04), "full grid chord/support unsafe or gap omitted");
                            previous = point;
                            ++segmentsChecked;
                        }
                    }
                    for (int sample = 0; sample <= 80; ++sample) {
                        const double u = -5.4 + 15. * sample / 80;
                        for (int row = 0; row < 3; ++row) {
                            std::array<double, 9> lateral{};
                            for (int col = 0; col < 9; ++col) {
                                const auto& nozzle = nozzles[row * 9 + col];
                                const auto point = d::smokePathPoint(path, nozzle, u);
                                const auto repeat = d::smokePathPoint(repeated, nozzle, u);
                                require(point.value && point == repeat, "point not repeatable or path has missing middle");
                                require(d::smokeSegmentOutside(obstacles, point.value->center, point.value->center, std::sqrt(2.) * .1), "puff full support unsafe");
                                const auto disturbed = d::smokePathPoint(path, nozzle, u, {0, .03, -.0105});
                                if (!disturbed.value)
                                    std::cerr << "disturbance failure profile=" << static_cast<int>(profile) << " internal=" << internal << " density=" << density
                                              << " flow=(" << wind.x << ',' << wind.y << ") row=" << row << " column=" << col << " u=" << u
                                              << " base=(" << point.value->center.x << ',' << point.value->center.y << ',' << point.value->center.z << ")\n";
                                require(disturbed.value && d::smokeSegmentOutside(obstacles, disturbed.value->center, disturbed.value->center, std::sqrt(2.) * .1), "bounded disturbed output unsafe");
                                lateral[col] = dot(point.value->center, path.value->frame.side);
                                if (row < 2)
                                    require(point.value->center.z == nozzle.heightM, "low row silently lifted over body");
                                else
                                    require(std::abs(lateral[col] - nozzle.lateralM) < 1e-12 && point.value->center.z >= nozzle.heightM, "top row not overtop");
                                ++pointsChecked;
                            }
                            for (int col = 1; col < 9; ++col)
                                require(lateral[col] - lateral[col - 1] >= .12 - 1e-12, "channels collapse or reorder");
                        }
                    }
                    if (wind.y == 0 && wind.x > 0) {
                        const auto nearPart = d::smokePathPoint(path, nozzles[4], 1.1);
                        const auto farPart = d::smokePathPoint(path, nozzles[4], -1.5);
                        require(nearPart.value && farPart.value && std::abs(nearPart.value->center.y) > std::abs(farPart.value->center.y) + .3, "local wheel width persists as whole-body funnel");
                    }
                    if (profile == d::BodyProfile::Fastback && !internal && density == 3)
                        std::cout << "routing synthetic flow=(" << wind.x << ',' << wind.y << ") boxes=" << obstacles.value->boxes.size()
                                  << " gridSegments=" << 27 * count << " retries=" << path.retries << " status=Ready PASS\n";
                    ++routes;
                }
        }
    std::cout << "routing synthetic routes=" << routes << " guardedSegments=" << segmentsChecked << " spherePoints=" << pointsChecked << " PASS; real RenderCache NOT tested\n";
    const d::FlowInput retryInput{20, 0, 4, 42, 1};
    const std::array<d::SmokeBox, 1> retryBox{{{{.05, -10, 0}, {.15, 10, .7}}}};
    const auto retryObstacles = d::buildSmokeObstacles({}, retryBox);
    const auto retried = d::prepareSmokePath(retryInput, retryObstacles);
    require(retried.value && retried.retries > 0 && retried.retries <= 4, "grid-chord collision did not exercise bounded repair");
    for (const auto& nozzle : d::flowNozzles(retryInput)) {
        auto previous = d::smokePathPoint(retried, nozzle, -5.4);
        for (int i = 1; i <= 32; ++i) {
            const auto point = d::smokePathPoint(retried, nozzle, -5.4 + 15. * i / 32);
            require(previous.value && point.value && d::smokeSegmentOutside(retryObstacles, previous.value->center, point.value->center, .04), "retry omitted unsafe chord");
            previous = point;
        }
    }
    std::cout << "bounded grid-chord repair retries=" << retried.retries << " synthetic PASS\n";
    const std::array<d::SmokeBox, 1> exhaustedBox{{{{.05, -1000, 0}, {.15, 1000, .7}}}};
    const auto exhausted = d::prepareSmokePath(retryInput, d::buildSmokeObstacles({}, exhaustedBox));
    require(exhausted.status == d::SmokeStatus::GeometryRejected && !exhausted.value && exhausted.retries == 4 && exhausted.rejectedNozzle >= 0 && exhausted.rejectedSegment >= 0 && exhausted.rejectedBox == 0, "exhausted retry leaked geometry or omitted diagnostic");
    std::cout << "bounded rejection retries=" << exhausted.retries << " nozzle=" << exhausted.rejectedNozzle << " segment=" << exhausted.rejectedSegment << " box=" << exhausted.rejectedBox << " payload=0 PASS\n";
}

void invalidBounds() {
    const d::FlowInput input{20, 0, 4, 42, 3};
    const std::array<d::SmokeBox, 1> boxes{{{{-.2, -.2, .8}, {.2, .2, 1.2}}}};
    const auto good = d::buildSmokeObstacles({}, boxes);
    auto path = d::prepareSmokePath(input, good);
    require(path.value.has_value(), "valid-path rejection fixture missing");
    const auto reject = [&](const d::SmokeObstacles& obstacles) {
        require(obstacles.status == d::SmokeStatus::InvalidObstacles && !obstacles.value, "bad obstacle payload retained");
        path = d::prepareSmokePath(input, obstacles);
        require(path.status == d::SmokeStatus::InvalidObstacles && !path.value, "invalid obstacles retain stale path");
        require(!d::smokeSegmentOutside(obstacles, {-1, 0, 1}, {1, 0, 1}, 0), "invalid obstacles treated as empty clear scene");
        path = d::prepareSmokePath(input, good);
        require(path.value.has_value(), "invalid->valid path did not recover");
    };
    reject(d::buildSmokeObstacles({}, {}));
    for (double bad : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()}) {
        auto changed = boxes;
        changed[0].lo.x = bad;
        reject(d::buildSmokeObstacles({}, changed));
        std::array<d::SmokeTriangle, 1> triangles{{{{0, 0, .2}, {1, bad, .3}, {0, 1, .4}}}};
        reject(d::buildSmokeObstacles(triangles, {}));
    }
    auto reversed = boxes;
    reversed[0].lo.y = 1;
    reject(d::buildSmokeObstacles({}, reversed));
    const std::vector<d::SmokeBox> tooManyParts(257, boxes[0]);
    reject(d::buildSmokeObstacles({}, tooManyParts));
    const std::vector<d::SmokeTriangle> tooManyTriangles(65537, {{0, 0, .2}, {1, 0, .3}, {0, 1, .4}});
    reject(d::buildSmokeObstacles(tooManyTriangles, {}));
    const std::vector<d::SmokeBox> maxParts(256, boxes[0]);
    const auto atLimit = d::buildSmokeObstacles(syntheticShell(.7, 1.2), maxParts);
    require(atLimit.value && atLimit.value->boxes.size() == 320, "legal maximum obstacle count rejected");
    const std::array<d::SmokeTriangle, 1> overflow{{{{-std::numeric_limits<double>::max(), 0, .2}, {std::numeric_limits<double>::max(), 0, .3}, {0, 1, .4}}}};
    reject(d::buildSmokeObstacles(overflow, {}));
    auto huge = boxes;
    huge[0].hi.x = std::numeric_limits<double>::max();
    reject(d::buildSmokeObstacles({}, huge));
    for (const auto bad : {d::FlowInput{20, 0, -1, 42, 3}, d::FlowInput{20, 0, 4, 42, 4}}) {
        const auto rejected = d::prepareSmokePath(bad, good);
        require(rejected.status == d::SmokeStatus::InvalidInput && !rejected.value, "invalid flow retains path");
    }
    require(d::prepareSmokePath({0, 0, 0, 0, 1}, good).status == d::SmokeStatus::EmptyNoFlow, "zero flow path not empty");
    d::SmokeSourceIdentity source{d::BodyProfile::Coupe, false, true, 11, 7, 3};
    const auto mismatch = d::buildSmokeObstacles({}, boxes, source);
    require(d::prepareSmokePath(input, mismatch).status == d::SmokeStatus::InvalidObstacles, "source profile identity mismatch accepted");
    auto revised = source;
    ++revised.contentRevision;
    require(mismatch.value->identity != d::buildSmokeObstacles({}, boxes, revised).value->identity, "revision missing from identity");
    const std::array<d::SmokeBox, 1> blockedInlet{{{{-5.3, -.5, 0}, {-4.8, .5, 2}}}};
    const auto blocked = d::prepareSmokePath(input, d::buildSmokeObstacles({}, blockedInlet));
    require(blocked.status == d::SmokeStatus::GeometryRejected && !blocked.value, "inlet-blocked geometry accepted with omitted middle");
    const auto nozzles = d::flowNozzles(input);
    require(!d::smokePathPoint(path, nozzles[0], 10).value, "out-of-domain point accepted");
    require(!d::smokePathPoint(path, nozzles[0], 0, {0, 1, 0}).value, "unbounded disturbance accepted");
    auto alien = nozzles[0];
    alien.heightM = 100;
    require(!d::smokePathPoint(path, alien, 0).value, "alien nozzle accepted");
    std::cout << "invalid obstacles/identity/overlimit/overflow clear; blocked inlet status=GeometryRejected payload=0 PASS\n";
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 2 || (std::string_view(argv[1]) != "phase" && std::string_view(argv[1]) != "bounds")) {
        std::cerr << "expected mode: phase|bounds\n";
        return 2;
    }
    try {
        std::cout << std::setprecision(17);
        if (std::string_view(argv[1]) == "phase") {
            phaseAndMotion();
            continuityAndLifecycle();
            identities();
            rejectionAndClearing();
        } else {
            conservativeBounds();
            routingBounds();
            invalidBounds();
        }
        std::cout << "scene.smoke_" << argv[1] << " PASS\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "scene.smoke_" << argv[1] << " FAIL: " << e.what() << '\n';
        return 1;
    }
}
