#pragma once

#include "vehicle/model_identity.hpp"
#include <array>
#include <cmath>
#include <stdexcept>

namespace vehicle {
inline constexpr double standardGravity = 9.80665;
inline constexpr const char* gradeCsvSchema = identity::legacyGrade.csvSchema;
inline constexpr const char* gradeModelVersion = identity::legacyGrade.version;
inline constexpr const char* extendedGradeCsvSchema = identity::extendedGrade.csvSchema;
inline constexpr const char* extendedGradeModelVersion = identity::extendedGrade.version;

// Assumed constant plane, DES-011. Distances s are arc length along +t;
// height is normal offset, not a second road attitude. No contact solver.
class ConstantGradeRoad {
  public:
    explicit ConstantGradeRoad(double grade)
        : grade_(grade == 0 ? 0 : grade) {
        if (!std::isfinite(grade) || std::abs(grade) > .30)
            throw std::invalid_argument("roadGrade must be finite rise/run in [-0.30,+0.30]");
        c_ = 1 / std::sqrt(1 + grade_ * grade_);
        q_ = grade_ * c_;
    }
    double grade() const { return grade_; }
    double angleRad() const { return std::atan(grade_); }
    double cosAngle() const { return c_; }
    double sinAngle() const { return q_; }
    std::array<double, 3> tangent() const { return {c_, 0, q_}; }
    std::array<double, 3> normal() const { return {-q_, 0, c_}; }
    std::array<double, 3> point(double s, double height = 0) const {
        return {s * c_ - height * q_, 0, s * q_ + height * c_};
    }

  private:
    double grade_, c_ = 1, q_ = 0;
};
} // namespace vehicle
