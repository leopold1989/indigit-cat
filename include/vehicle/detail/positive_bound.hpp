#pragma once
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace vehicle::detail::bound {
// Outward envelopes for nonnegative IEEE binary64 arithmetic. Every operation
// is enclosed, including intermediate products; no global rounding-mode change.
inline double checked(double x) {
    if (!(std::isfinite(x) && x >= 0))
        throw std::invalid_argument("NumericBoundUnrepresentable: NonFinite bound");
    return x;
}
inline double up(double x) {
    checked(x);
    return x == 0 ? 0 : checked(std::nextafter(x, std::numeric_limits<double>::infinity()));
}
inline double add(double a, double b) {
    return up(checked(a) + checked(b));
}
inline double mul(double a, double b) {
    checked(a);
    checked(b);
    const double x = a * b;
    if (a > 0 && b > 0 && x == 0)
        throw std::invalid_argument("NumericBoundUnrepresentable: derivative underflow");
    return up(x);
}
inline double div(double a, double b) {
    if (!(b > 0))
        throw std::invalid_argument("NumericBoundUnrepresentable: denominator");
    checked(a);
    checked(b);
    const double x = a / b;
    if (a > 0 && x == 0)
        throw std::invalid_argument("NumericBoundUnrepresentable: derivative underflow");
    return up(x);
}
inline double lower(double x) {
    checked(x);
    const double y = x == 0 ? 0 : std::nextafter(x, 0.0);
    if (x > 0 && y == 0)
        throw std::invalid_argument("NumericBoundUnrepresentable: positive lower envelope");
    return y;
}
inline double difference(double a, double b) {
    return lower(a - b);
}
inline double absDifference(double a, double b) {
    return up(std::abs(a - b));
}
inline double sqrtUpper(double x) {
    checked(x);
    if (x == 0)
        return 0;
    double r = up(std::sqrt(x));
    // Certify r >= x/r with an outward quotient, rather than assuming libm
    // correct rounding. Bounded correction fails explicitly on a bad library.
    for (int i = 0; i < 8; ++i) {
        if (r >= div(x, r))
            return r;
        r = up(r);
    }
    throw std::invalid_argument("NumericBoundUnrepresentable: sqrt envelope");
}
inline double sqrtLower(double x) {
    return lower(x / sqrtUpper(x));
}
} // namespace vehicle::detail::bound
