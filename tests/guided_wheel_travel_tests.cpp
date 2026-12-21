#include "prototype_session_fixture.hpp"
#include "vehicle/guided_wheel_travel.hpp"
#include "vehicle/prototype_recording.hpp"
#include "vehicle/common/io.hpp"
#include "strict_json.hpp"
#include <cmath>
#include <limits>
#include <sstream>

namespace prototype_session_test {
namespace {
namespace a = vehicle::app;
namespace p = vehicle::prototype;
using V = vehicle::component::Vector3;
void near(double actual, double expected) {
    require(std::isfinite(actual) && std::abs(actual - expected) < 1e-9, "wheel display numerical mismatch");
}
template <class F>
void reject(F action) {
    bool rejected = false;
    try {
        action();
    } catch (const std::exception&) {
        rejected = true;
    }
    require(rejected, "invalid display input accepted");
}
// Reconstruct world values, rather than duplicating the inverse transform in production.
void verify(a::PrototypeInteractiveSession& session, std::size_t sample) {
    const auto& snapshot = *session.journal().samples().at(sample);
    const auto before = snapshot.canonicalBytes();
    const auto state = snapshot.mechanical();
    p::PrototypeDynamics dynamics(session.configuration().mechanical);
    const auto configuration = dynamics.canonicalBytes();
    const auto k = dynamics.deriveKinematics(state, "display-test-oracle");
    const auto frame = a::guidedWheelTravelFrame(session, sample);
    require(frame == a::guidedWheelTravelFrame(session, sample), "repeat display changed frame");
    require(frame.snapshotSha256 == snapshot.sha256() && frame.timeS == snapshot.timeS() &&
                frame.acceptedStep == snapshot.acceptedSteps(),
            "source binding mismatch");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = frame.wheels[i];
        require(w.wheel == static_cast<vehicle::component::WheelId>(i), "wrong wheel");
        near(w.springTravelM, k.lM[i]);
        V delta{};
        for (std::size_t row = 0; row < 3; ++row) {
            double worldCenter = k.O.positionWorldM[row], worldUpper = worldCenter;
            for (std::size_t col = 0; col < 3; ++col) {
                worldCenter += k.bodyToWorld[row * 3 + col] * w.centerBodyM[col];
                worldUpper += k.bodyToWorld[row * 3 + col] * w.springUpperBodyM[col];
            }
            near(worldCenter, k.W[i].positionWorldM[row]);
            near(worldUpper, k.springUpper[i].positionWorldM[row]);
            delta[row] = w.springUpperBodyM[row] - w.centerBodyM[row];
            for (std::size_t axis = 0; axis < 3; ++axis) {
                double worldAxis = 0;
                for (std::size_t col = 0; col < 3; ++col)
                    worldAxis += k.bodyToWorld[row * 3 + col] * w.carrierToBody[col * 3 + axis];
                near(worldAxis, k.carrierToWorld[i][row * 3 + axis]);
            }
        }
        near(std::hypot(delta[0], delta[1], delta[2]), w.installationLengthM - w.springTravelM);
    }
    require(snapshot.canonicalBytes() == before && snapshot.mechanical() == state &&
                dynamics.canonicalBytes() == configuration && dynamics.configurationSha256() == frame.mechanicalSha256,
            "display mutated state or configuration");
}
} // namespace
namespace {
std::unique_ptr<a::PrototypeInteractiveSession> makeSession(unsigned mode) {
    auto d = definition();
    for (auto& velocity : d.initial.v)
        velocity.value = 0;
    if (mode == 1) {
        for (auto [i, value] : {std::pair{0, 1.7}, std::pair{1, -2.3}, std::pair{2, .17}, std::pair{4, .002}, std::pair{5, .003}}) {
            d.initial.q[i].value = value;
            d.initial.q[i].source->valueRangeSI = {{value, value}};
        }
        d.mechanical.program->wheels[0].steerRad.constant = .08;
    }
    if (mode == 2)
        d.mechanical.program->wheels[0].roadHeightM.constant = .001;
    return std::make_unique<a::PrototypeInteractiveSession>(a::preparePrototype(std::move(d)), 4);
}
void badDefinition(unsigned mode) {
    auto d = definition();
    if (mode == 0)
        d.mechanical.wheels[0].wheelId = vehicle::component::WheelId::FR;
    if (mode == 1)
        d.mechanical.wheels[0].installationLengthM.source.reset();
    if (mode == 2)
        d.initial.timeS.value = std::numeric_limits<double>::quiet_NaN();
    reject([&] { (void)a::preparePrototype(std::move(d)); });
}
} // namespace
void guidedWheelTravelTests() {
    namespace fs = std::filesystem;
    // At rest and in the reference geometry (fixture remains explicitly assumed).
    auto levelOwner = makeSession(0);
    auto& level = *levelOwner;
    verify(level, 0);
    reject([&] { (void)a::guidedWheelTravelFrame(level, 1); });
    const auto before = a::guidedWheelTravelFrame(level, 0);
    // An evaluated worker is not published to the journal until commit.
    level.start();
    const auto worker = level.evaluateStep(level.stepToken());
    reject([&] { (void)a::guidedWheelTravelFrame(level, 1); });
    require(a::guidedWheelTravelFrame(level, 0) == before, "uncommitted worker changed frame");
    level.pause();
    require(a::guidedWheelTravelFrame(level, 0) == before, "pause changed frame");
    level.reset();
    reject([&] { level.commitStep(worker); });
    require(a::guidedWheelTravelFrame(level, 0) == before, "stale worker changed frame");
    finish(level);
    verify(level, 3);

    // Nonzero origin, yaw, roll and pitch make R versus R^T and missing O observable.
    auto pitchOwner = makeSession(1);
    auto& pitched = *pitchOwner;
    verify(pitched, 0);
    require(std::abs(a::guidedWheelTravelFrame(pitched, 0).wheels[0].carrierToBody[1]) > .01,
            "steered carrier fixture is trivial");

    auto bumpOwner = makeSession(2);
    auto& bumped = *bumpOwner;
    verify(bumped, 0);
    finish(bumped);
    for (std::size_t i = 1; i < 4; ++i)
        verify(bumped, i); // Compare all wheels; do not assume three stay fixed.
    require(std::abs(a::guidedWheelTravelFrame(bumped, 3).wheels[0].springTravelM -
                     a::guidedWheelTravelFrame(level, 3).wheels[0].springTravelM) > 1e-8,
            "FL bump did not excite spring travel");

    for (unsigned mode = 0; mode < 3; ++mode)
        badDefinition(mode);

    vehicle::common::ScratchDirectory scratch(fs::temp_directory_path());
    const auto output = scratch.file("display");
    reject([&] { a::exportGuidedWheelTravel(pitched, output); });
    require(!fs::exists(output), "incomplete run left output");
    reject([&] { a::exportGuidedWheelTravel(level, output, 99); });
    a::exportGuidedWheelTravel(level, output, 0);
    const auto bytes = vehicle::common::readFileBounded(output / "wheel-travel.obj", 1 << 20);
    std::istringstream obj(bytes);
    std::string line;
    std::size_t vertices = 0, faces = 0;
    std::vector<V> points;
    std::vector<std::string> objects;
    V first{};
    while (std::getline(obj, line)) {
        if (line.starts_with("o "))
            objects.push_back(line.substr(2));
        if (line.starts_with("v ")) {
            std::istringstream values(line.substr(2));
            V point{};
            require(bool(values >> point[0] >> point[1] >> point[2]), "invalid OBJ vertex");
            points.push_back(point);
            if (vertices++ == 0)
                first = point;
        }
        if (line.starts_with("f ")) {
            std::istringstream values(line.substr(2));
            std::size_t x{}, y{}, z{};
            require(bool(values >> x >> y >> z) && x > 0 && y > 0 && z > 0 && x <= vertices && y <= vertices && z <= vertices,
                    "invalid OBJ triangular face");
            const auto base = (x - 1) / 6 * 6;
            V center{}, ab{}, ac{}, outward{};
            for (std::size_t j = 0; j < 3; ++j) {
                for (std::size_t n = 0; n < 6; ++n)
                    center[j] += points[base + n][j] / 6;
                ab[j] = points[y - 1][j] - points[x - 1][j];
                ac[j] = points[z - 1][j] - points[x - 1][j];
                outward[j] = (points[x - 1][j] + points[y - 1][j] + points[z - 1][j]) / 3 - center[j];
            }
            const V normal{ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0]};
            require(normal[0] * outward[0] + normal[1] * outward[1] + normal[2] * outward[2] > 0,
                    "OBJ face points inward or has zero volume");
            ++faces;
        }
    }
    require(vertices == 1224 && faces == 1632, "mesh markers missing faces");
    require(objects.size() == 16, "OBJ must expose exactly four named objects per wheel");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto name = std::array<std::string, 4>{"FL", "FR", "RL", "RR"}[i];
        require(objects[i * 4] == name + "_spring", "spring segments split into separate objects");
        for (std::size_t axis = 0; axis < 3; ++axis)
            require(objects[i * 4 + 1 + axis] == name + "_carrier_" + std::string(1, "XYZ"[axis]),
                    "carrier axis object missing or assigned to wrong wheel");
    }
    for (std::size_t j = 0; j < 3; ++j)
        near(first[j], before.wheels[0].centerBodyM[j] * 1000);
    const auto metadata = vehicle::dynamic_io::parse(vehicle::common::readFileBounded(output / "wheel-travel.json", 1 << 20));
    require(metadata.at("snapshot_sha256").str() == before.snapshotSha256 && metadata.at("wheels").array.size() == 4,
            "export lost source binding");
    const auto journal = level.journal().bytes();
    reject([&] { a::exportGuidedWheelTravel(level, output); });
    require(level.journal().bytes() == journal, "failed export mutated journal");
    fs::remove(output / "wheel-travel.obj");
    fs::remove(output / "wheel-travel.json");
    fs::remove(output);
}
} // namespace prototype_session_test
