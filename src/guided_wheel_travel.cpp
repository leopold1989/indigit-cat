#include "vehicle/guided_wheel_travel.hpp"
#include "vehicle/prototype_recording.hpp"
#include "vehicle/common/io.hpp"
#include "strict_json.hpp"
#include <cmath>
#include <fstream>
#include <iomanip>
#include <sstream>

namespace vehicle::app {
namespace {
using V = component::Vector3;
using T = component::Tensor3;
using J = dynamic_io::Json;
V sub(V a, V b) {
    return {a[0] - b[0], a[1] - b[1], a[2] - b[2]};
}
V inverseRotate(const T& r, V v) {
    V out{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            out[i] += r[j * 3 + i] * v[j];
    return out;
}
void require(bool ok, const char* message) {
    if (!ok)
        throw std::invalid_argument(std::string("guided wheel travel: ") + message);
}
J vector(V v) {
    return J::list({J::number(v[0]), J::number(v[1]), J::number(v[2])});
}
void write(const std::filesystem::path& path, const std::string& bytes) {
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(path, std::ios::binary);
    out << bytes;
    out.flush();
    out.close();
}
// Closed triangular octahedron around a segment: faces survive mesh-only OBJ import.
// Width 0.012 m is assumed illustration thickness, unrelated to suspension hardpoints.
void segment(std::ostream& out, V a, V b, std::size_t& vertex, const std::string& name) {
    auto d = sub(b, a);
    const double n = std::hypot(d[0], d[1], d[2]);
    require(std::isfinite(n) && n > 0, "degenerate display segment");
    for (auto& x : d)
        x /= n;
    V u = std::abs(d[2]) < .9 ? V{-d[1], d[0], 0} : V{0, -d[2], d[1]};
    const double un = std::hypot(u[0], u[1], u[2]);
    for (auto& x : u)
        x *= .012 / un;
    V v{d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]};
    V mid{};
    for (std::size_t j = 0; j < 3; ++j)
        mid[j] = (a[j] + b[j]) * .5;
    if (!name.empty())
        out << "o " << name << '\n';
    for (auto p : {a, b, V{mid[0] + u[0], mid[1] + u[1], mid[2] + u[2]}, V{mid[0] + v[0], mid[1] + v[1], mid[2] + v[2]}, V{mid[0] - u[0], mid[1] - u[1], mid[2] - u[2]}, V{mid[0] - v[0], mid[1] - v[1], mid[2] - v[2]}})
        out << "v " << p[0] * 1000 << ' ' << p[1] * 1000 << ' ' << p[2] * 1000 << '\n';
    for (std::size_t j = 0; j < 4; ++j) {
        const auto c = vertex + 2 + j, next = vertex + 2 + (j + 1) % 4;
        out << "f " << vertex << ' ' << next << ' ' << c << '\n';
        out << "f " << vertex + 1 << ' ' << c << ' ' << next << '\n';
    }
    vertex += 6;
}
void spring(std::ostream& out, V lower, V upper, std::size_t& vertex, const std::string& name) {
    auto axis = sub(upper, lower);
    const auto length = std::hypot(axis[0], axis[1], axis[2]);
    require(std::isfinite(length) && length > 0, "degenerate spring marker");
    for (auto& x : axis)
        x /= length;
    V u = std::abs(axis[2]) < .9 ? V{-axis[1], axis[0], 0} : V{0, -axis[2], axis[1]};
    const auto norm = std::hypot(u[0], u[1], u[2]);
    for (auto& x : u)
        x /= norm;
    const V v{axis[1] * u[2] - axis[2] * u[1], axis[2] * u[0] - axis[0] * u[2], axis[0] * u[1] - axis[1] * u[0]};
    V previous = lower;
    out << "o " << name << '\n';
    // Assumed 0.04 m radius, three turns; only the endpoints and length come from mechanics.
    constexpr std::size_t pieces = 48;
    for (std::size_t i = 1; i <= pieces; ++i) {
        const double t = static_cast<double>(i) / pieces, angle = t * 6 * std::acos(-1.);
        V next{};
        for (std::size_t j = 0; j < 3; ++j)
            next[j] = lower[j] + t * (upper[j] - lower[j]) + .04 * (u[j] * (std::cos(angle) - 1) + v[j] * std::sin(angle));
        if (i == pieces)
            next = upper;
        segment(out, previous, next, vertex, {});
        previous = next;
    }
}
} // namespace
GuidedWheelTravelFrame guidedWheelTravelFrame(const PrototypeInteractiveSession& session, std::size_t sample) {
    const auto& samples = session.journal().samples();
    require(sample < samples.size(), "accepted sample index out of range");
    const auto& snapshot = *samples.at(sample);
    const auto& state = snapshot.mechanical();
    require(state.configurationSha256 == session.identity().mechanicalSha256, "configuration mismatch");
    require(snapshot.acceptedSteps() == sample, "accepted step mismatch");
    prototype::PrototypeDynamics dynamics(session.configuration().mechanical);
    require(dynamics.configurationSha256() == state.configurationSha256, "mechanical configuration mismatch");
    // Exactly one kinematic evaluation of this same immutable accepted state; no advance/trial.
    const auto k = dynamics.deriveKinematics(state, "guided-wheel-travel-display");
    GuidedWheelTravelFrame result{session.identity().canonicalSha256, state.configurationSha256, snapshot.sha256(), snapshot.acceptedSteps(), snapshot.timeS(), {}};
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& def = dynamics.definition().wheels[i];
        require(def.wheelId == static_cast<component::WheelId>(i), "wheel order mismatch");
        auto& wheel = result.wheels[i];
        wheel.wheel = *def.wheelId;
        wheel.centerBodyM = k.W[i].pointBFromO_m;
        wheel.springUpperBodyM = k.springUpper[i].pointBFromO_m;
        for (std::size_t axis = 0; axis < 3; ++axis) {
            const auto v = inverseRotate(k.bodyToWorld, {k.carrierToWorld[i][axis], k.carrierToWorld[i][3 + axis], k.carrierToWorld[i][6 + axis]});
            for (std::size_t j = 0; j < 3; ++j)
                wheel.carrierToBody[j * 3 + axis] = v[j];
        }
        wheel.springTravelM = k.lM[i];
        wheel.installationLengthM = *def.installationLengthM.value;
        const auto d = sub(wheel.springUpperBodyM, wheel.centerBodyM);
        require(std::isfinite(wheel.springTravelM) && std::abs(std::hypot(d[0], d[1], d[2]) - (wheel.installationLengthM - wheel.springTravelM)) < 1e-9,
                "spring length inconsistent with accepted kinematics");
    }
    return result;
}
void exportGuidedWheelTravel(const PrototypeInteractiveSession& session, const std::filesystem::path& output,
                             std::optional<std::size_t> sample) {
    namespace fs = std::filesystem;
    require(session.state().recordingComplete && session.journal().sealed(), "complete accepted journal required");
    require(!output.empty(), "empty output directory");
    const auto frame = guidedWheelTravelFrame(session, sample.value_or(session.journal().samples().size() - 1));
    const auto final = fs::absolute(output).lexically_normal();
    require(!fs::exists(final), "output directory already exists");
    common::ScratchDirectory scratch(final.parent_path());
    J root;
    root.object["display_identity"] = J::string(std::string(guidedWheelTravelIdentity));
    root.object["configuration_sha256"] = J::string(frame.configurationSha256);
    root.object["mechanical_configuration_sha256"] = J::string(frame.mechanicalSha256);
    root.object["snapshot_sha256"] = J::string(frame.snapshotSha256);
    root.object["accepted_step"] = J::integer(frame.acceptedStep);
    root.object["time_s"] = J::number(frame.timeS);
    root.object["frame"] = J::string("B: O_body, X forward, Y left, Z up; right-handed");
    root.object["json_length_unit"] = J::string("m");
    root.object["obj_length_unit"] = J::string("mm");
    root.object["spring_travel_sign"] = J::string("positive shortens spring; signed relative lM, excludes static preload compression");
    root.object["scientific_validation"] = J::string("unvalidated");
    root.object["geometry_role"] = J::string("assumed carrier-axis and spring-length markers; no body parent, hardpoint or engineering mesh binding");
    root.object["wheels"] = J::list({});
    std::ostringstream obj;
    obj << std::setprecision(17) << "# " << guidedWheelTravelIdentity << "\n# units mm; frame B O_body; display markers only\n";
    obj << "# configuration_sha256 " << frame.configurationSha256 << "\n# snapshot_sha256 " << frame.snapshotSha256
        << "\n# accepted_step " << frame.acceptedStep << " time_s " << frame.timeS << '\n';
    std::size_t vertex = 1;
    const std::array<std::string, 4> names{"FL", "FR", "RL", "RR"};
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = frame.wheels[i];
        J wheel;
        wheel.object["wheel"] = J::string(names[i]);
        wheel.object["center_body_m"] = vector(w.centerBodyM);
        wheel.object["spring_upper_body_m"] = vector(w.springUpperBodyM);
        wheel.object["spring_lower_body_m"] = vector(w.centerBodyM);
        wheel.object["spring_travel_m"] = J::number(w.springTravelM);
        wheel.object["installation_length_m"] = J::number(w.installationLengthM);
        wheel.object["carrier_to_body_row_major"] = J::list({});
        for (auto x : w.carrierToBody)
            wheel.object["carrier_to_body_row_major"].array.push_back(J::number(x));
        root.object["wheels"].array.push_back(std::move(wheel));
        spring(obj, w.centerBodyM, w.springUpperBodyM, vertex, names[i] + "_spring");
        for (std::size_t axis = 0; axis < 3; ++axis) {
            auto end = w.centerBodyM;
            for (std::size_t j = 0; j < 3; ++j)
                end[j] += .20 * w.carrierToBody[j * 3 + axis]; // assumed 0.20 m axis marker
            segment(obj, w.centerBodyM, end, vertex, names[i] + "_carrier_" + std::string(1, "XYZ"[axis]));
        }
    }
    write(scratch.file("wheel-travel.obj"), obj.str());
    write(scratch.file("wheel-travel.json"), dynamic_io::compact(root) + "\n");
    fs::rename(scratch.path(), final);
}
} // namespace vehicle::app
