#include "vehicle/prototype_aero.hpp"
#include <algorithm>
#include <cmath>

namespace vehicle::prototype {
namespace {
using component::Tensor3;
using component::Vector3;
void check(bool ok, AeroErrorCode code, std::string path, std::string reason) {
    if (!ok)
        throw AeroError(code, std::move(path), std::move(reason));
}
Vector3 add(Vector3 a, const Vector3& b) {
    for (std::size_t i = 0; i < 3; ++i)
        a[i] += b[i];
    return a;
}
Vector3 sub(Vector3 a, const Vector3& b) {
    for (std::size_t i = 0; i < 3; ++i)
        a[i] -= b[i];
    return a;
}
Vector3 mv(const Tensor3& r, const Vector3& v) {
    Vector3 out{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            out[i] += r[3 * i + j] * v[j];
    return out;
}
Tensor3 transpose(const Tensor3& r) {
    return {r[0], r[3], r[6], r[1], r[4], r[7], r[2], r[5], r[8]};
}
Vector3 cross(const Vector3& a, const Vector3& b) {
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
double dot(const Vector3& a, const Vector3& b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
void finite(const auto& values) {
    for (double x : values)
        check(std::isfinite(x), AeroErrorCode::NonFiniteEvaluation, "stage", "nonfinite kinematics or wrench");
}
} // namespace
AeroEvaluation PrototypeAero::evaluate(const component_suspension::FullKinematics& k, const AeroEnvironment& env) const {
    const auto& m = definition_;
    check(!env.stageId.empty() && env.geometrySha256 == m.geometrySha256, AeroErrorCode::IdentityMismatch, "stage", "missing stage ID or geometry mismatch");
    check(env.uniformWindWorldMps && env.groundPointWorldM && env.groundNormalWorld && env.densityKgM3 && env.kinematicViscosityM2S, AeroErrorCode::MissingData, "environment", "explicit uniform air, ground and fluid properties required");
    finite(k.bodyToWorld);
    finite(k.O.positionWorldM);
    finite(k.O.linearVelocityWorldMps);
    finite(k.S.positionWorldM);
    finite(k.S.linearVelocityWorldMps);
    finite(k.G.positionWorldM);
    finite(k.G.linearVelocityWorldMps);
    finite(k.body.velocityWorldRadS);
    finite(*env.uniformWindWorldMps);
    finite(*env.groundPointWorldM);
    finite(*env.groundNormalWorld);
    check(*env.groundNormalWorld == Vector3{0, 0, 1}, AeroErrorCode::UnsupportedAir, "ground", "only horizontal Z-up ground supported");
    check(*env.densityKgM3 == *m.densityKgM3 && *env.kinematicViscosityM2S == *m.kinematicViscosityM2S, AeroErrorCode::UnsupportedAir, "fluid", "density/viscosity outside frozen source domain");
    const auto& r = k.bodyToWorld;
    const auto rt = transpose(r);
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j) {
            double s = 0;
            for (std::size_t a = 0; a < 3; ++a)
                s += r[3 * a + i] * r[3 * a + j];
            check(std::abs(s - (i == j ? 1 : 0)) <= 1e-10, AeroErrorCode::InvalidFrame, "bodyToWorld", "nonorthogonal pose");
        }
    check(dot(Vector3{r[0], r[3], r[6]}, cross(Vector3{r[1], r[4], r[7]}, Vector3{r[2], r[5], r[8]})) > 0, AeroErrorCode::InvalidFrame, "bodyToWorld", "reflected pose");
    AeroEvaluation out;
    out.stageId = env.stageId;
    out.modelSha256 = hash_;
    out.pointBodyM = pointBodyM_;
    const auto offset = mv(r, pointBodyM_);
    out.pointWorldM = add(k.O.positionWorldM, offset);
    out.pointVelocityWorldMps = add(k.O.linearVelocityWorldMps, cross(k.body.velocityWorldRadS, offset));
    out.relativeVelocityBodyMps = mv(rt, sub(out.pointVelocityWorldMps, *env.uniformWindWorldMps));
    const auto& u = out.relativeVelocityBodyMps;
    const double speed = std::hypot(u[0], u[1], u[2]);
    check(speed > 0 && std::isfinite(speed), AeroErrorCode::ZeroRelativeSpeed, "relativeWind", "zero/invalid speed has no beta/alpha map query");
    const double reducedRate = *m.lengthM * std::hypot(k.body.velocityWorldRadS[0], k.body.velocityWorldRadS[1], k.body.velocityWorldRadS[2]) / speed;
    check(reducedRate <= *m.maxReducedAngularRate, AeroErrorCode::UnsupportedRate, "angularRate", "outside explicit quasi-steady rate domain");
    const auto heightPoint = add(k.O.positionWorldM, mv(r, *m.heightPointBodyM));
    out.condition = {speed, std::atan2(u[1], u[0]), heightPoint[2] - (*env.groundPointWorldM)[2], std::atan2(-r[6], std::hypot(r[0], r[3])), std::atan2(r[7], r[8]), std::atan2(u[2], std::hypot(u[0], u[1]))};
    finite(out.condition);
    const double horizontal = std::hypot(u[0], u[1]);
    check(horizontal > 0, AeroErrorCode::UnsupportedAir, "relativeWind", "vertical flow has undefined beta");
    std::array<std::size_t, 6> start{};
    AeroSix fractions{};
    std::size_t active = 0;
    for (std::size_t axis = 0; axis < 6; ++axis) {
        const auto& values = m.axes[axis];
        const double x = out.condition[axis];
        if (values.size() == 1) {
            check(x == values[0], axis >= 3 ? AeroErrorCode::UnsupportedAttitude : AeroErrorCode::OutsideCell, "axis[" + std::to_string(axis) + "]", "fixed axis mismatch");
        } else {
            check(x >= values.front() && x <= values.back(), AeroErrorCode::OutsideCell, "axis[" + std::to_string(axis) + "]", "outside cell; no extrapolation");
            const auto upper = std::upper_bound(values.begin(), values.end(), x);
            start[axis] = std::min(static_cast<std::size_t>(upper - values.begin() - 1), values.size() - 2);
            fractions[axis] = (x - values[start[axis]]) / (values[start[axis] + 1] - values[start[axis]]);
            ++active;
        }
    }
    std::array<double, 36> coefficientGradient{};
    for (std::size_t mask = 0; mask < (std::size_t{1} << active); ++mask) {
        std::size_t bit = 0, index = 0;
        double weight = 1;
        for (std::size_t axis = 0; axis < 6; ++axis) {
            std::size_t offsetIndex = 0;
            if (m.axes[axis].size() > 1) {
                offsetIndex = (mask >> bit++) & 1u;
                weight *= offsetIndex ? fractions[axis] : 1 - fractions[axis];
            }
            index = index * m.axes[axis].size() + start[axis] + offsetIndex;
        }
        out.nodeIds.push_back(m.nodes[index].id);
        for (std::size_t j = 0; j < 6; ++j)
            out.coefficientsSource[j] += weight * coefficients_[index][j];
        for (std::size_t a = 0; a < 6; ++a) {
            if (m.axes[a].size() == 1)
                continue;
            std::size_t derivativeBit = 0;
            double derivative = 1;
            for (std::size_t b = 0; b < 6; ++b) {
                if (m.axes[b].size() == 1)
                    continue;
                const bool upper = (mask >> derivativeBit++) & 1u;
                derivative *= a == b ? (upper ? 1 : -1) / (m.axes[b][start[b] + 1] - m.axes[b][start[b]]) : upper ? fractions[b]
                                                                                                                  : 1 - fractions[b];
            }
            for (std::size_t j = 0; j < 6; ++j)
                coefficientGradient[j * 6 + a] += derivative * coefficients_[index][j];
        }
    }
    const double qA = .5 * *m.densityKgM3 * speed * speed * *m.areaM2;
    Vector3 sourceForce{}, sourceMoment{};
    for (std::size_t i = 0; i < 3; ++i) {
        sourceForce[i] = qA * out.coefficientsSource[i];
        sourceMoment[i] = qA * *m.lengthM * out.coefficientsSource[i + 3];
    }
    out.forceBodyN = mv(*m.sourceToBody, sourceForce);
    out.momentAtPointBodyNm = mv(*m.sourceToBody, sourceMoment);
    for (std::size_t a = 0; a < 6; ++a)
        for (std::size_t group = 0; group < 2; ++group) {
            Vector3 derivative{};
            for (std::size_t j = 0; j < 3; ++j)
                derivative[j] = qA * (group ? *m.lengthM : 1) * (coefficientGradient[(3 * group + j) * 6 + a] + (a == 0 ? 2 * out.coefficientsSource[3 * group + j] / speed : 0));
            derivative = mv(*m.sourceToBody, derivative);
            for (std::size_t j = 0; j < 3; ++j)
                out.wrenchJacobianCondition[(group * 3 + j) * 6 + a] = derivative[j];
        }
    const std::array<Vector3, 3> queryGradient{{{u[0] / speed, u[1] / speed, u[2] / speed}, {-u[1] / (horizontal * horizontal), u[0] / (horizontal * horizontal), 0}, {-u[2] * u[0] / (speed * speed * horizontal), -u[2] * u[1] / (speed * speed * horizontal), horizontal / (speed * speed)}}};
    for (std::size_t j = 0; j < 6; ++j)
        for (std::size_t a = 0; a < 3; ++a)
            out.wrenchJacobianRelativeWindBody[j * 3 + a] = out.wrenchJacobianCondition[j * 6] * queryGradient[0][a] + out.wrenchJacobianCondition[j * 6 + 1] * queryGradient[1][a] + out.wrenchJacobianCondition[j * 6 + 5] * queryGradient[2][a];
    const auto forceWorld = mv(r, out.forceBodyN), momentWorld = mv(r, out.momentAtPointBodyNm);
    out.momentAtSprungBodyNm = add(out.momentAtPointBodyNm, cross(mv(rt, sub(out.pointWorldM, k.S.positionWorldM)), out.forceBodyN));
    out.momentAtTotalCgBodyNm = add(out.momentAtPointBodyNm, cross(mv(rt, sub(out.pointWorldM, k.G.positionWorldM)), out.forceBodyN));
    out.bodyPowerW = dot(forceWorld, out.pointVelocityWorldMps) + dot(momentWorld, k.body.velocityWorldRadS);
    const auto velocityBody = mv(rt, out.pointVelocityWorldMps), omegaBody = mv(rt, k.body.velocityWorldRadS);
    for (std::size_t a = 0; a < 6; ++a)
        for (std::size_t j = 0; j < 3; ++j)
            out.bodyPowerJacobianCondition[a] += out.wrenchJacobianCondition[j * 6 + a] * velocityBody[j] + out.wrenchJacobianCondition[(j + 3) * 6 + a] * omegaBody[j];
    out.bodyPowerJacobianPointVelocityBody = out.forceBodyN;
    out.bodyPowerJacobianAngularVelocityBody = out.momentAtPointBodyNm;
    out.airReferencePowerW = dot(forceWorld, sub(out.pointVelocityWorldMps, *env.uniformWindWorldMps)) + dot(momentWorld, k.body.velocityWorldRadS);
    out.windTranslationPowerW = dot(forceWorld, *env.uniformWindWorldMps);
    out.totalCgSlipPowerW = dot(forceWorld, sub(sub(out.pointVelocityWorldMps, k.G.linearVelocityWorldMps), cross(k.body.velocityWorldRadS, sub(out.pointWorldM, k.G.positionWorldM))));
    finite(out.forceBodyN);
    finite(out.momentAtPointBodyNm);
    finite(out.momentAtSprungBodyNm);
    finite(out.momentAtTotalCgBodyNm);
    finite(out.wrenchJacobianCondition);
    finite(out.wrenchJacobianRelativeWindBody);
    finite(out.bodyPowerJacobianCondition);
    finite(std::array{out.bodyPowerW, out.airReferencePowerW, out.windTranslationPowerW, out.totalCgSlipPowerW});
    return out;
}
} // namespace vehicle::prototype
