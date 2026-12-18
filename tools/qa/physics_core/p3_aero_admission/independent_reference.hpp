#pragma once

// Independent SI arithmetic for PHYS-CORE-1218-P3.
// This header must not include vehicle headers. Callers compare these values
// with admitPrototypeAero / evaluateMappedAero output; they are not that output.

namespace independent {

struct Vec3 {
    double x = 0;
    double y = 0;
    double z = 0;
};

struct Pose {
    double rotation[9]{};
    Vec3 origin;
    Vec3 sourcePoint;
    Vec3 sprungCg;
    Vec3 totalCg;
    Vec3 velocityQ;
    Vec3 angular;
    Vec3 velocityG;
    Vec3 wind;
};

struct Scales {
    double rho = 0;
    double speed = 0;
    double area = 0;
    double length = 0;
    double cx = 0;
    double cy = 0;
    double cz = 0;
    double cmx = 0;
    double cmy = 0;
    double cmz = 0;
};

struct WrenchIndependent {
    double relativeSpeedMps = 0;
    double dynamicPressurePa = 0;
    double forceScaleN = 0;
    double momentScaleNm = 0;
    Vec3 forceSource;
    Vec3 momentSource;
    Vec3 forceBody;
    Vec3 momentQ;
    Vec3 pointB;
    Vec3 momentSprung;
    Vec3 momentTotal;
    Vec3 slip;
    double bodyPowerW = 0;
    double airReferencePowerW = 0;
    double windTranslationPowerW = 0;
    double slipPowerW = 0;
    bool fromDirect = false;
};

struct PlanarWrench {
    double dynamicPressurePa = 0;
    double forceScaleN = 0;
    Vec3 force;
    Vec3 momentAtCg;
};

double relativeSpeed(const Pose& pose);
WrenchIndependent coefficientWrench(const Scales& scales, const Pose& pose);
WrenchIndependent directWrench(const Vec3& forceSource, const Vec3& momentSource, const Pose& pose);
PlanarWrench planarBody(double rho, double speed, double area, double length, double cx, double cy, double cz,
                        double cmx, double cmy, double cmz, double rx, double ry, double rz);

} // namespace independent
