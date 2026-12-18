#include "independent_reference.hpp"

#include <cmath>

namespace independent {
namespace {

Vec3 add(Vec3 a, Vec3 b) {
    return {a.x + b.x, a.y + b.y, a.z + b.z};
}
Vec3 sub(Vec3 a, Vec3 b) {
    return {a.x - b.x, a.y - b.y, a.z - b.z};
}
double dot(Vec3 a, Vec3 b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
Vec3 cross(Vec3 a, Vec3 b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
Vec3 rotate(const double rotation[9], Vec3 value) {
    return {rotation[0] * value.x + rotation[1] * value.y + rotation[2] * value.z,
            rotation[3] * value.x + rotation[4] * value.y + rotation[5] * value.z,
            rotation[6] * value.x + rotation[7] * value.y + rotation[8] * value.z};
}

// DES-036 §2.1: q_air = rho * U^2 / 2. Association is the written formula,
// not a call into the implementation.
double dynamicPressure(double rho, double speed) {
    return (rho * speed * speed) / 2.0;
}

WrenchIndependent finish(Vec3 forceSource, Vec3 momentSource, const Pose& pose, double dynamicPressurePa,
                         double forceScaleN, double momentScaleNm, bool fromDirect) {
    WrenchIndependent out;
    out.fromDirect = fromDirect;
    out.relativeSpeedMps = relativeSpeed(pose);
    out.dynamicPressurePa = dynamicPressurePa;
    out.forceScaleN = forceScaleN;
    out.momentScaleNm = momentScaleNm;
    out.forceSource = forceSource;
    out.momentSource = momentSource;
    out.forceBody = rotate(pose.rotation, forceSource);
    out.momentQ = rotate(pose.rotation, momentSource);
    out.pointB = add(pose.origin, rotate(pose.rotation, pose.sourcePoint));
    const Vec3 sprungArm = sub(out.pointB, pose.sprungCg);
    const Vec3 totalArm = sub(out.pointB, pose.totalCg);
    out.momentSprung = add(out.momentQ, cross(sprungArm, out.forceBody));
    out.momentTotal = add(out.momentQ, cross(totalArm, out.forceBody));
    out.slip = sub(sub(pose.velocityQ, pose.velocityG), cross(pose.angular, totalArm));
    out.bodyPowerW = dot(out.forceBody, pose.velocityQ) + dot(out.momentQ, pose.angular);
    out.windTranslationPowerW = dot(out.forceBody, pose.wind);
    out.airReferencePowerW = dot(out.forceBody, sub(pose.velocityQ, pose.wind)) + dot(out.momentQ, pose.angular);
    out.slipPowerW = dot(out.forceBody, out.slip);
    return out;
}

} // namespace

double relativeSpeed(const Pose& pose) {
    const Vec3 relative = sub(pose.velocityQ, pose.wind);
    return std::sqrt(relative.x * relative.x + relative.y * relative.y + relative.z * relative.z);
}

WrenchIndependent coefficientWrench(const Scales& scales, const Pose& pose) {
    const double pressure = dynamicPressure(scales.rho, scales.speed);
    const double forceScale = pressure * scales.area;
    const double momentScale = forceScale * scales.length;
    const Vec3 force{forceScale * scales.cx, forceScale * scales.cy, forceScale * scales.cz};
    const Vec3 moment{momentScale * scales.cmx, momentScale * scales.cmy, momentScale * scales.cmz};
    return finish(force, moment, pose, pressure, forceScale, momentScale, false);
}

WrenchIndependent directWrench(const Vec3& forceSource, const Vec3& momentSource, const Pose& pose) {
    return finish(forceSource, momentSource, pose, 0, 0, 0, true);
}

PlanarWrench planarBody(double rho, double speed, double area, double length, double cx, double cy, double cz,
                        double cmx, double cmy, double cmz, double rx, double ry, double rz) {
    const double pressure = dynamicPressure(rho, speed);
    const double forceScale = pressure * area;
    PlanarWrench out;
    out.dynamicPressurePa = pressure;
    out.forceScaleN = forceScale;
    out.force = {forceScale * cx, forceScale * cy, forceScale * cz};
    const double momentScale = forceScale * length;
    const Vec3 aboutReference{momentScale * cmx, momentScale * cmy, momentScale * cmz};
    const Vec3 lever{rx, ry, rz};
    out.momentAtCg = add(aboutReference, cross(lever, out.force));
    return out;
}

} // namespace independent
