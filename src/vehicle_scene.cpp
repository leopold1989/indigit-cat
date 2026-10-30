#include "vehicle/smoke_geometry.hpp"
#include "vehicle_scene.hpp"
#include "vehicle/tunnel_geometry.hpp"
#include "model_studio.hpp"
#include "vehicle/studio_model.hpp"
#include "desktop_theme.hpp"
#include "vehicle/display_geometry.hpp"
#include "vehicle/neutral_body.hpp"
#include "vehicle/road.hpp"

#include <QApplication>
#include <QBuffer>
#include <QDateTime>
#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QImage>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLinearGradient>
#include <QOpenGLFunctions_2_1>
#include <QOpenGLExtraFunctions>
#include <QOpenGLFramebufferObject>
#include <QOpenGLVersionFunctionsFactory>
#include <QOpenGLTimerQuery>
#include <QEventLoop>
#include <QElapsedTimer>
#include <QPointer>
#include <QSaveFile>
#include <QTimer>
#include <QThread>
#include <QFont>
#include <QKeyEvent>
#include <QMatrix4x4>
#include <QMouseEvent>
#include <QOpenGLContext>
#include <QOpenGLFunctions>
#include <QPainter>
#include <functional>
#include <initializer_list>
#include <limits>
#include <QSurfaceFormat>
#include <QWheelEvent>
#include <QVector4D>
#ifdef Q_OS_WIN
#include <QtCore/qt_windows.h>
#endif
#include <GL/gl.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstddef>
#include <numbers>
#include <vector>

namespace {
constexpr double pi = std::numbers::pi_v<double>;
constexpr double sceneNearPlane = .15, sceneFarPlane = 450;
constexpr double wheelX = vehicle::display::neutralWheelX;
constexpr double wheelY = 1.00;
constexpr double wheelZ = vehicle::display::neutralWheelZ;
constexpr double tireRadius = 0.35;
QString partText(std::string_view text);
QJsonArray partVector(const std::array<double, 3>& p);
std::pair<QString, QString> hotspotPart(const QString& id);

struct Vec {
    double x, y, z;
    Vec operator+(Vec b) const { return {x + b.x, y + b.y, z + b.z}; }
    Vec operator-(Vec b) const { return {x - b.x, y - b.y, z - b.z}; }
    Vec operator*(double s) const { return {x * s, y * s, z * s}; }
};
double dot(Vec a, Vec b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
Vec cross(Vec a, Vec b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
Vec unit(Vec a) {
    const double length = std::sqrt(dot(a, a));
    return length > 1e-12 ? a * (1 / length) : Vec{0, 0, 1};
}
void vertex(Vec v) {
    glVertex3d(v.x, v.y, v.z);
}
void normal(Vec v) {
    glNormal3d(v.x, v.y, v.z);
}
double wrap(double x, double period) {
    double result = std::fmod(x, period);
    return result < 0 ? result + period : result;
}
bool validTemperature(double k) {
    return std::isfinite(k) && k > 0;
}

struct Color {
    float r, g, b, a = 1;
};
constexpr Color blue{0.062f, 0.235f, 0.520f};   // metallic paint base
constexpr Color neutralPaint{.40f, .43f, .46f}; // assumed satin titanium, display only
constexpr Color dark{0.035f, 0.046f, 0.060f};
constexpr Color metal{0.58f, 0.65f, 0.71f};
constexpr Color glass{.085f, .135f, .18f}; // blue-grey glazing, no measured optical model
void color(Color c) {
    glColor4f(c.r, c.g, c.b, c.a);
}
void material(Color c, float shine = 48) {
    color(c);
    const GLfloat specular[]{0.55f, 0.60f, 0.66f, c.a};
    glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, specular);
    glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, shine);
}
QColor qcolor(Color c) {
    return QColor::fromRgbF(c.r, c.g, c.b, c.a);
}
// A display palette, NOT a calibrated grip, safety, damage, or radiation model.
// Glyphs are annotations; road tires never emit light, flame, or smoke.
Color temperatureColor(double k, bool engine = false) {
    const double c = k - 273.15;
    const double t = std::clamp((c - (engine ? 40.0 : 20.0)) / 80.0, 0.0, 1.0);
    constexpr std::array<Color, 4> stops{{{0.20f, 0.65f, 0.94f}, {0.21f, 0.79f, 0.66f}, {0.98f, 0.72f, 0.25f}, {0.96f, 0.34f, 0.27f}}};
    const double p = t * 3;
    const int i = std::min(2, static_cast<int>(p));
    const float f = static_cast<float>(p - i);
    return {stops[i].r * (1 - f) + stops[i + 1].r * f,
            stops[i].g * (1 - f) + stops[i + 1].g * f,
            stops[i].b * (1 - f) + stops[i + 1].b * f};
}
void quad(Vec a, Vec b, Vec c, Vec d) {
    normal(unit(cross(b - a, c - a)));
    vertex(a);
    vertex(b);
    vertex(c);
    vertex(d);
}
void box(Vec p, Vec h, Color c, float shine = 32) {
    const Vec v[]{
        {p.x - h.x, p.y - h.y, p.z - h.z}, {p.x + h.x, p.y - h.y, p.z - h.z}, {p.x + h.x, p.y + h.y, p.z - h.z}, {p.x - h.x, p.y + h.y, p.z - h.z}, {p.x - h.x, p.y - h.y, p.z + h.z}, {p.x + h.x, p.y - h.y, p.z + h.z}, {p.x + h.x, p.y + h.y, p.z + h.z}, {p.x - h.x, p.y + h.y, p.z + h.z}};
    constexpr int faces[][4]{{0, 3, 2, 1}, {0, 1, 5, 4}, {1, 2, 6, 5}, {2, 3, 7, 6}, {3, 0, 4, 7}, {4, 5, 6, 7}};
    material(c, shine);
    glBegin(GL_QUADS);
    for (const auto& f : faces)
        quad(v[f[0]], v[f[1]], v[f[2]], v[f[3]]);
    glEnd();
}
// Small generic cylinder in world/body coordinates, with explicit normals.
void cylinder(Vec a, Vec b, double radius, Color c, int segments = 16) {
    const Vec axis = unit(b - a);
    const Vec u = unit(cross(axis, std::abs(axis.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0}));
    const Vec v = cross(axis, u);
    material(c);
    glBegin(GL_QUAD_STRIP);
    for (int i = 0; i <= segments; ++i) {
        const double t = 2 * pi * i / segments;
        const Vec n = u * std::cos(t) + v * std::sin(t);
        normal(n);
        vertex(b + n * radius);
        vertex(a + n * radius);
    }
    glEnd();
    for (int end = 0; end < 2; ++end) {
        const Vec center = end ? b : a;
        normal(axis * (end ? 1 : -1));
        glBegin(GL_TRIANGLE_FAN);
        vertex(center);
        for (int i = 0; i <= segments; ++i) {
            const double t = (end ? 1 : -1) * 2 * pi * i / segments;
            vertex(center + (u * std::cos(t) + v * std::sin(t)) * radius);
        }
        glEnd();
    }
}
// Smooth solids are compiled into context-owned display lists.
void ellipsoid(Vec p, Vec radii, Color c, int rings = 16, int segments = 32,
               bool setMaterial = true) {
    if (setMaterial)
        material(c);
    for (int j = 0; j < rings; ++j) {
        glBegin(GL_QUAD_STRIP);
        for (int i = 0; i <= segments; ++i)
            for (int k : {j, j + 1}) {
                const double a = 2 * pi * i / segments, b = -pi / 2 + pi * k / rings;
                const Vec n{std::cos(b) * std::cos(a), std::cos(b) * std::sin(a), std::sin(b)};
                normal(unit({n.x / radii.x, n.y / radii.y, n.z / radii.z}));
                vertex(p + Vec{radii.x * n.x, radii.y * n.y, radii.z * n.z});
            }
        glEnd();
    }
}
void roundedHousing(Vec p, Vec h, Color c, double exponent = .45,
                    bool setMaterial = true) {
    auto signedPower = [](double a, double e) {
        return std::copysign(std::pow(std::abs(a), e), a);
    };
    if (setMaterial)
        material(c);
    constexpr int rings = 20, segments = 40;
    for (int j = 0; j < rings; ++j) {
        glBegin(GL_QUAD_STRIP);
        for (int i = 0; i <= segments; ++i)
            for (int k : {j, j + 1}) {
                const double a = 2 * pi * i / segments, b = -pi / 2 + pi * k / rings;
                const double cb = signedPower(std::cos(b), exponent);
                const Vec q{cb * signedPower(std::cos(a), exponent),
                            cb * signedPower(std::sin(a), exponent),
                            signedPower(std::sin(b), exponent)};
                normal(unit({signedPower(q.x, 2 / exponent - 1) / h.x,
                             signedPower(q.y, 2 / exponent - 1) / h.y,
                             signedPower(q.z, 2 / exponent - 1) / h.z}));
                vertex(p + Vec{h.x * q.x, h.y * q.y, h.z * q.z});
            }
        glEnd();
    }
}
void torus(Vec p, Vec axis, double radius, double tube, Color c,
           int rings = 48, int sides = 10) {
    const Vec w = unit(axis);
    const Vec u = unit(cross(w, std::abs(w.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0}));
    const Vec v = cross(w, u);
    material(c);
    for (int j = 0; j < rings; ++j) {
        glBegin(GL_QUAD_STRIP);
        for (int i = 0; i <= sides; ++i)
            for (int k : {j, j + 1}) {
                const double a = 2 * pi * k / rings, b = 2 * pi * i / sides;
                const Vec radial = u * std::cos(a) + v * std::sin(a);
                const Vec n = radial * std::cos(b) + w * std::sin(b);
                normal(n);
                vertex(p + radial * radius + n * tube);
            }
        glEnd();
    }
}
void hose(std::initializer_list<Vec> points, double radius, Color c) {
    auto previous = points.begin();
    for (auto next = previous + 1; next != points.end(); ++next) {
        cylinder(*previous, *next, radius, c, 12);
        ellipsoid(*next, {radius, radius, radius}, c, 6, 12);
        previous = next;
    }
}
void lineStrip(const Vec* points, std::size_t count, Color c, float width = 1) {
    glDisable(GL_LIGHTING);
    glLineWidth(width);
    color(c);
    glBegin(GL_LINE_STRIP);
    for (std::size_t i = 0; i < count; ++i)
        vertex(points[i]);
    glEnd();
    glLineWidth(1);
    glEnable(GL_LIGHTING);
}
void ellipse(Vec center, double rx, double ry, Color c) {
    color(c);
    glBegin(GL_TRIANGLE_FAN);
    vertex(center);
    for (int i = 0; i <= 40; ++i) {
        const double a = 2 * pi * i / 40;
        vertex({center.x + rx * std::cos(a), center.y + ry * std::sin(a), center.z});
    }
    glEnd();
}
void lookAt(Vec eye, Vec target) {
    const Vec f = unit(target - eye);
    const Vec s = unit(cross(f, {0, 0, 1}));
    const Vec u = cross(s, f);
    const GLdouble matrix[]{s.x, u.x, -f.x, 0, s.y, u.y, -f.y, 0,
                            s.z, u.z, -f.z, 0, 0, 0, 0, 1};
    glMultMatrixd(matrix);
    glTranslated(-eye.x, -eye.y, -eye.z);
}

struct MeshVertex {
    GLfloat position[3], normal[3];
};
struct Face {
    std::array<MeshVertex, 4> vertices;
    Vec center;
    bool window;
};
using Shell = std::vector<Face>;
#if VEHICLE_INTERNAL_ORIGINAL_BODY
double hoodHeight(double x) {
    return 1.045 - .165 * std::pow(std::clamp((x - 1.10) / 1.35, 0., 1.), 1.35);
}
double bodyWidth(double x) {
    const double f = std::exp(-std::pow((x - wheelX) / .55, 2));
    const double r = std::exp(-std::pow((x + wheelX) / .60, 2));
    return .956 + .104 * (f + r) - .046 * std::pow(std::abs(x) / 2.45, 8);
}
double archBottom(double x) {
    double z = .30;
    for (double axle : {-wheelX, wheelX}) {
        const double dx = x - axle;
        if (std::abs(dx) < .475)
            z = std::max(z, wheelZ + std::sqrt(.475 * .475 - dx * dx));
    }
    return z;
}
double deckHeight(double x) {
    return x > 1.10 ? hoodHeight(x) : 1.045 - .090 * std::pow(std::max(0., (-x - 1.55) / .90), 1.5);
}
// Original fastback roofline (A0 redesign): cowl x=1.10 z=1.045 -> roof front
// x=0.44 z=1.42 -> gentle peak 1.44 near x=-0.38 -> tail x=-2.30 z=1.00.
// Bold modern proportions, NOT a copy of any protected production shape.
double fastbackZ(double x) {
    return vehicle::display::internalFastbackZ(x);
}
Vec bodySurface(double x, double t) {
    const double w = bodyWidth(x), low = archBottom(x), top = deckHeight(x);
    double y = 0, z = 0;
    if (t < .25 || t > .75) {
        const double u = t < .25 ? t * 4 : (1 - t) * 4;
        const double side = t < .25 ? -1. : 1.;
        y = side * w * (.974 + .026 * std::sin(pi * u / 2));
        // Restrained concave lower door surfacing; wheel arches remain open.
        y -= side * .025 * std::sin(pi * u) * std::exp(-std::pow(x / .85, 4));
        z = low + (top - .065 - low) * u;
    } else {
        const double a = (t - .25) * 2 * pi;
        y = -w * std::cos(a);
        z = top - .065 + .125 * std::sin(a);
        // Two actual bonnet ridges, not just painted straight lines.
        if (x > 1.10)
            z += .018 * std::exp(-std::pow((std::abs(y) - .40) / .075, 2)) *
                 std::sin(pi * std::clamp((x - 1.10) / 1.35, 0., 1.));
    }
    return {x, y, z};
}
#endif
template <class Surface>
void patch(Shell& shell, int rows, int columns, Surface surface, bool window = false,
           bool reverse = false) {
    auto makeVertex = [&](double u, double v) {
        constexpr double h = 1e-4;
        const Vec p = surface(u, v);
        const double u0 = std::max(0., u - h), u1 = std::min(1., u + h);
        const double v0 = std::max(0., v - h), v1 = std::min(1., v + h);
        Vec n = unit(cross(surface(u1, v) - surface(u0, v),
                           surface(u, v1) - surface(u, v0)));
        if (reverse)
            n = n * -1;
        return MeshVertex{{static_cast<float>(p.x), static_cast<float>(p.y), static_cast<float>(p.z)},
                          {static_cast<float>(n.x), static_cast<float>(n.y), static_cast<float>(n.z)}};
    };
    for (int i = 0; i < rows; ++i)
        for (int j = 0; j < columns; ++j) {
            const double u0 = static_cast<double>(i) / rows, u1 = static_cast<double>(i + 1) / rows;
            const double v0 = static_cast<double>(j) / columns, v1 = static_cast<double>(j + 1) / columns;
            Face face{{makeVertex(u0, v0), makeVertex(u1, v0),
                       makeVertex(u1, v1), makeVertex(u0, v1)},
                      (surface(u0, v0) + surface(u1, v0) + surface(u1, v1) + surface(u0, v1)) * .25,
                      window};
            if (reverse)
                std::reverse(face.vertices.begin(), face.vertices.end());
            shell.push_back(face);
        }
}
#if VEHICLE_INTERNAL_ORIGINAL_BODY
// 9,760 cached quads / 39,040 vertices. Curved sides, bonnet and roof have
// per-vertex finite-difference normals. There is a real cabin opening below the
// greenhouse: no opaque bonnet/deck spans the seats in inspection mode.
// Dimensions are authored assumptions, not an exact G80 mesh or factory CAD.
const Shell& shellGeometry() {
    static const Shell shell = [] {
        Shell result;
        result.reserve(16000);
        constexpr std::array<double, 4> ends{{-2.45, -1.55, 1.10, 2.45}};
        constexpr std::array<int, 3> counts{{34, 104, 46}};
        for (std::size_t band = 0; band < counts.size(); ++band) {
            for (int strip = 0; strip < 48; ++strip) {
                if (band == 1 && strip >= 16 && strip < 32)
                    continue;
                patch(result, counts[band], 1, [=](double u, double v) {
                    return bodySurface(ends[band] + (ends[band + 1] - ends[band]) * u,
                                       (strip + v) / 48.);
                });
            }
        }
        // Crown roof: 52 longitudinal x 30 lateral samples, no coarse rings.
        patch(result, 52, 30, [](double u, double v) {
            const double lateral = 2 * v - 1;
            const double x = -1.06 + 1.50 * u;
            return Vec{x, lateral * (.70 + .025 * std::sin(pi * u)),
                       fastbackZ(x) + .050 * (1 - lateral * lateral)};
        });
        patch(result, 24, 30, [](double u, double v) {
            const double lateral=2*v-1;
            const double x=.44+.66*u;
            return Vec{x,lateral*(.70+.14*u),
                fastbackZ(x)-.01+(.048-.018*u)*(1-lateral*lateral)+.018*std::sin(pi*u)}; }, true);
        patch(result, 26, 30, [](double u, double v) {
            const auto p=vehicle::display::internalRearGlass(u,v);
            return Vec{p.x,p.y,p.z}; }, true);
        for (double s : {-1., 1.}) {
            for (int door = 0; door < 2; ++door) {
                patch(result, 30, 16, [=](double u, double v) {
                    const Vec lower=door==0 ?
                        Vec{-.24+1.23*u,s*(.87-.04*u),1.045} :
                        Vec{-1.42+1.08*u,s*(.835+.035*u),1.045};
                    const double x=door==0 ? -.24+.65*u : -.99+.65*u;
                    const Vec upper=door==0 ?
                        Vec{x,s*(.723-.019*u),fastbackZ(x)-.02} :
                        Vec{x,s*(.704+.019*u),fastbackZ(x)-.02};
                    return lower*(1-v)+upper*v+Vec{0,s*.012*std::sin(pi*u)*std::sin(pi*v),0}; }, true, s > 0);
            }
        }
        for (double x : {-2.45, 2.45}) {
            patch(result, 14, 56, [=](double u, double v) {
                const Vec edge=bodySurface(x,v);
                return Vec{x,edge.y,.30+(edge.z-.30)*u}; }, false, x > 0);
        }
        return result;
    }();
    return shell;
}
#endif
// REQ-019: original modern sedan; roof/deck/shoulders are continuous authored
// surfaces. The pure display helper also supplies the conservative flow envelope.
const Shell& neutralShellGeometry() {
    static const Shell shell = [] {
        Shell result;
        result.reserve(12000);
        vehicle::display::visitNeutralBodyPatches([&](const char*, int rows, int columns, auto surface, bool window = false, bool reverse = false) {
            patch(result, rows, columns, [surface](double u, double v) {
                const auto p = surface(u, v);
                return Vec{p.x, p.y, p.z}; }, window, reverse);
        });
        return result;
    }();
    return shell;
}
const Shell& neutralShellGeometry(vehicle::display::BodyProfile profile) {
    static const auto profiles = [] {
        std::array<Shell, 3> result;
        for (int i = 0; i < 3; ++i) {
            auto& shell = result[i];
            shell = neutralShellGeometry();
            for (auto& face : shell) {
                Vec center{};
                for (auto& v : face.vertices) {
                    const vehicle::display::Point original{v.position[0], v.position[1], v.position[2]};
                    const auto transform = [i](vehicle::display::Point p) { return vehicle::display::profilePoint(p, static_cast<vehicle::display::BodyProfile>(i)); };
                    const auto p = transform(original);
                    // Cofactor transform preserves the authored smooth normals
                    // and their orientation, including reversed glass patches.
                    constexpr double epsilon = 1e-5;
                    const auto dx = (transform(original + vehicle::display::Point{epsilon, 0, 0}) - transform(original - vehicle::display::Point{epsilon, 0, 0})) * (.5 / epsilon);
                    const auto dy = (transform(original + vehicle::display::Point{0, epsilon, 0}) - transform(original - vehicle::display::Point{0, epsilon, 0})) * (.5 / epsilon);
                    const auto dz = (transform(original + vehicle::display::Point{0, 0, epsilon}) - transform(original - vehicle::display::Point{0, 0, epsilon})) * (.5 / epsilon);
                    const auto nv = vehicle::pressure::cross(dy, dz) * v.normal[0] + vehicle::pressure::cross(dz, dx) * v.normal[1] + vehicle::pressure::cross(dx, dy) * v.normal[2];
                    const auto n = unit({nv.x, nv.y, nv.z});
                    v.normal[0] = static_cast<float>(n.x);
                    v.normal[1] = static_cast<float>(n.y);
                    v.normal[2] = static_cast<float>(n.z);
                    v.position[0] = static_cast<float>(p.x);
                    v.position[1] = static_cast<float>(p.y);
                    v.position[2] = static_cast<float>(p.z);
                    center = center + Vec{p.x, p.y, p.z} * .25;
                }
                face.center = center;
            }
        }
        return result;
    }();
    return profiles[std::clamp(static_cast<int>(profile), 0, 2)];
}
void drawNeutralTrim(bool electric, vehicle::display::BodyProfile profile = vehicle::display::BodyProfile::Fastback) {
    namespace d = vehicle::display;
    const auto transform = [profile](Vec p) { const auto v=d::profilePoint({p.x,p.y,p.z},profile);return Vec{v.x,v.y,v.z}; };
    const auto width = [profile](double x) { return d::profilePoint({x, d::sedanWidth(x), .9}, profile).y; };
    const Color satin{.34f, .40f, .45f}, lamp{.81f, .89f, .94f}, rearLamp{.56f, .055f, .045f};
    box({2.405, 0, .24}, {.018, .84, .024}, dark);
    box({2.368, 0, .335}, {.030, .88, .092}, dark);
    for (int bar = 0; bar < 3; ++bar)
        box({2.375, 0, .315 + bar * .038}, {.008, .80, .010}, satin);
    if (electric) {
        // Closed EV nose; a narrow cooling slot remains below the body shoulder.
        roundedHousing({2.36, 0, .555}, {.046, .76, .165}, neutralPaint);
        box({2.408, 0, .45}, {.008, .58, .023}, dark);
        box({2.397, 0, .784}, {.009, .75, .010}, lamp, 64);
    } else {
        roundedHousing({2.36, 0, .555}, {.062, .50, .165}, dark);
        box({2.388, 0, .555}, {.020, .44, .145}, {.08f, .10f, .12f});
        for (int rib = -5; rib <= 5; ++rib)
            box({2.392, rib * .070, .555}, {.009, .010, .125}, satin);
    }
    box({2.38, 0, .725}, {.014, .32, .030}, neutralPaint);
    for (double side : {-1., 1.}) {
        box({2.355, side * .575, .755}, {.028, .205, .052}, dark);
        box({2.384, side * .575, .768}, {.008, .185, .030}, lamp, 84);
        box({2.384, side * .745, .735}, {.007, .028, .105}, lamp, 82);
        box({2.384, side * .605, .792}, {.007, .165, .020}, lamp, 82);
    }
    box({-2.34, 0, d::sedanDeck(-2.34) + .014}, {.030, .88, .018}, dark);
    box({-2.355, 0, .52}, {.010, .36, .12}, dark);
    for (double side : {-1., 1.}) {
        box({-2.352, side * .58, .815}, {.022, .205, .055}, dark);
        box({-2.374, side * .58, .826}, {.008, .185, .030}, rearLamp, 88);
        box({-2.374, side * .755, .755}, {.008, .034, .095}, rearLamp, 88);
        if (!electric)
            for (double dy : {.30, .62}) {
                roundedHousing({-2.372, side * dy, .245}, {.048, .058, .058}, satin);
                box({-2.378, side * dy, .245}, {.012, .034, .034}, {.07f, .07f, .07f});
            }
    }
    box({-2.29, 0, .285}, {.10, .92, .035}, dark);
    for (int fin = -3; fin <= 3; ++fin)
        box({-2.25, fin * .19, .232}, {.15, .012, .057}, satin);
    for (double side : {-1., 1.}) {
        roundedHousing({0, side * (width(0) + .012), .268}, {.92, .030, .040}, dark);
        box({0, side * (width(0) + .020), .232}, {1.05, .010, .018}, dark);
        for (double x : {-1.4, 1.4}) {
            std::array<Vec, 49> arch;
            for (std::size_t i = 0; i < arch.size(); ++i) {
                const double angle = pi * i / (arch.size() - 1);
                const double xx = x + d::sedanArchRadius * std::cos(angle);
                arch[i] = {xx, side * (width(xx) + .008), .35 + d::sedanArchRadius * std::sin(angle)};
            }
            lineStrip(arch.data(), arch.size(), satin, 1.8f);
            std::array<Vec, 49> flare;
            for (std::size_t i = 0; i < flare.size(); ++i) {
                const double angle = pi * i / (flare.size() - 1);
                const double xx = x + (d::sedanArchRadius + .013) * std::cos(angle);
                flare[i] = {xx, side * (width(xx) + .020), .345 + (d::sedanArchRadius + .013) * std::sin(angle)};
            }
            lineStrip(flare.data(), flare.size(), satin, 1.0f);
        }
        std::array<Vec, 81> character;
        for (std::size_t i = 0; i < character.size(); ++i) {
            const double x = 1.30 - 3.10 * i / (character.size() - 1);
            const double rise = .12 * std::clamp((1.30 - x) / 2.8, 0., 1.);
            const double bow = .012 * std::exp(-std::pow((x + 1.78) / .24, 2));
            character[i] = {x, side * (width(x) + .013 + bow), d::sedanArchBottom(x) + .28 + rise};
        }
        lineStrip(character.data(), character.size(), satin, 1.4f);
        roundedHousing({1.63, side * (width(1.63) + .024), .72}, {.105, .010, .052}, dark);
        box({1.66, side * (width(1.63) + .027), .72}, {.008, .006, .044}, satin);
        box({1.58, side * (width(1.63) + .027), .72}, {.008, .006, .044}, satin);
        std::array<Vec, 81> shoulder;
        for (std::size_t i = 0; i < shoulder.size(); ++i) {
            const double x = -2.22 + 4.44 * i / (shoulder.size() - 1);
            shoulder[i] = {x, side * (width(x) + .006), d::sedanDeck(x) - .047};
        }
        lineStrip(shoulder.data(), shoulder.size(), satin, 1.2f);
        for (double x : {-.29, .94, -1.00}) {
            const double bottom = d::sedanArchBottom(x) + .045;
            const Vec seam[]{{x, side * (width(x) + .009), bottom}, {x, side * (width(x) + .010), d::sedanDeck(x) - .065}, {x - .025, side * .855, d::sedanDeck(x) + .010}};
            lineStrip(seam, 3, dark, 1.3f);
        }
        for (double x : {.05, -.76})
            if (!electric || x > 0)
                roundedHousing({x, side * (width(x) + .019), .876}, {.091, .014, .014}, satin);
        cylinder({.72, side * .87, 1.03}, {.64, side * 1.05, 1.10}, .022, dark, 14);
        roundedHousing({.61, side * 1.105, 1.115}, {.125, .100, .058}, neutralPaint);
        box({.50, side * 1.105, 1.115}, {.009, .080, .038}, satin, 90);
        cylinder(transform({-.255, side * .855, d::sedanDeck(-.255) + .004}), transform({-.255, side * .694, d::sedanRoof(-.255) - .025}), .020, dark, 12);
        const Vec upper[]{transform({-1.32, side * .831, d::sedanDeck(-1.32) + .008}), transform({-.73, side * .696, d::sedanRoof(-.73)}), transform({.42, side * .696, d::sedanRoof(.42)}), transform({1.02, side * .838, d::sedanDeck(1.02) + .008})};
        lineStrip(upper, 4, dark, 2.2f);
    }
    // Roof is the actual curved shell patch, not a 3.24 m floating trim box.
    if (electric)
        box({-2.379, 0, .827}, {.008, .74, .009}, rearLamp, 64);
    roundedHousing(transform({-.62, 0, d::sedanRoof(-.62) + .028}), {.115, .026, .032}, dark);
    if (profile == d::BodyProfile::Track) {
        const auto boxes = d::trackTrimBoxes();
        for (std::size_t i = 0; i < boxes.size(); ++i) {
            const auto& b = boxes[i];
            box({b.center.x, b.center.y, b.center.z}, {b.halfSize.x, b.halfSize.y, b.halfSize.z}, i == 1 || i == 2 ? metal : dark);
        }
    }
}
void drawMesh(const MeshVertex* vertices, std::size_t count) {
    glEnableClientState(GL_VERTEX_ARRAY);
    glEnableClientState(GL_NORMAL_ARRAY);
    glVertexPointer(3, GL_FLOAT, sizeof(MeshVertex), vertices->position);
    glNormalPointer(GL_FLOAT, sizeof(MeshVertex), vertices->normal);
    glDrawArrays(GL_QUADS, 0, static_cast<GLsizei>(count));
    glDisableClientState(GL_NORMAL_ARRAY);
    glDisableClientState(GL_VERTEX_ARRAY);
}
#if VEHICLE_INTERNAL_ORIGINAL_BODY
void drawTrim(bool structure) {
    const Color trim = structure ? Color{.40f, .56f, .66f} : dark;
    // Four arched lips follow the exact side-panel cutout, not a dark box.
    for (double x : {-wheelX, wheelX})
        for (double s : {-1., 1.}) {
            std::array<Vec, 33> lip{};
            for (std::size_t i = 0; i < lip.size(); ++i) {
                const double a = pi * i / (lip.size() - 1);
                const double xx = x + .479 * std::cos(a);
                lip[i] = {xx, s * (bodyWidth(xx) + .004), wheelZ + .479 * std::sin(a)};
            }
            lineStrip(lip.data(), lip.size(), trim, 2);
        }
    for (double s : {-1., 1.}) {
        // Continuous sill and two separate door outlines/handles per side.
        roundedHousing({0, s * .957, .32}, {.91, .045, .046}, blue);
        for (double seam : {-1.18, -.27, .86}) {
            const double w = bodyWidth(seam) + .009;
            const Vec points[]{{seam, s * w, 1.00}, {seam, s * w, .70}, {seam - .035, s * w, .43}};
            lineStrip(points, 3, trim);
        }
        const Vec belt[]{{-1.50, s * .85, 1.046}, {-.30, s * .88, 1.050}, {.82, s * .85, 1.049}, {1.10, s * .84, 1.045}};
        lineStrip(belt, 4, metal, 1.5f);
        for (double x : {-.79, .22})
            roundedHousing({x, s * (bodyWidth(x) + .01), .90}, {.095, .018, .018}, metal);
        // A/B/C pillars, window borders, mirrors; no badges or branded trim.
        cylinder({1.10, s * .84, 1.045}, {.44, s * .70, 1.42}, .024, blue);
        cylinder({-1.55, s * .84, 1.045}, {-1.06, s * .70, 1.285}, .037, blue);
        cylinder({-.29, s * .874, 1.045}, {-.29, s * .727, 1.427}, .036, dark);
        const Vec topRail[]{{-1.06, s * .70, 1.275}, {-.66, s * .719, 1.367}, {-.29, s * .725, 1.417}, {.08, s * .719, 1.430}, {.44, s * .70, 1.410}};
        lineStrip(topRail, 5, trim, 2);
        cylinder({.72, s * .86, 1.05}, {.65, s * 1.06, 1.08}, .025, dark);
        ellipsoid({.62, s * 1.115, 1.105}, {.15, .13, .062}, blue, 12, 24);
        ellipsoid({.493, s * 1.13, 1.105}, {.013, .090, .040}, glass, 10, 24);
        // Restrained surface reflection rather than an external texture.
        const Vec reflection[]{{-.88, s * .719, 1.30}, {-.50, s * .745, 1.36}, {-.37, s * .748, 1.37}};
        lineStrip(reflection, 3, {.30f, .47f, .58f}, 1);
    }
    // Bonnet crease pair and trunk spoiler.
    for (double s : {-1., 1.}) {
        std::array<Vec, 17> crease{};
        for (std::size_t i = 0; i < crease.size(); ++i) {
            const double x = 1.13 + 1.20 * i / (crease.size() - 1);
            crease[i] = {x, s * .40, hoodHeight(x) + .055};
        }
        lineStrip(crease.data(), crease.size(), {.12f, .39f, .68f});
    }
    roundedHousing({-2.24, 0, 1.007}, {.085, .84, .024}, blue);
    roundedHousing({2.41, 0, .305}, {.10, .95, .038}, dark);
    for (double s : {-1., 1.}) {
        // Original tall twin openings: stretched superellipse borders,
        // horizontal slats + fine crossed mesh, deliberately no badges.
        roundedHousing({2.46, s * .245, .640}, {.050, .221, .296}, blue);
        roundedHousing({2.499, s * .245, .642}, {.010, .200, .273}, dark);
        glDisable(GL_LIGHTING);
        color({.11f, .15f, .18f});
        glBegin(GL_LINES);
        for (int row = 0; row < 14; ++row)
            for (int col = 0; col < 9; ++col) {
                const double yy = -.16 + col * .04, zz = .414 + row * .034;
                if (std::pow(std::abs(yy) / .19, 4) + std::pow(std::abs(zz - .642) / .258, 4) > 1)
                    continue;
                vertex({2.511, s * .245 + yy - .012, zz - .012});
                vertex({2.511, s * .245 + yy + .012, zz + .012});
                vertex({2.511, s * .245 + yy - .012, zz + .012});
                vertex({2.511, s * .245 + yy + .012, zz - .012});
            }
        glEnd();
        glEnable(GL_LIGHTING);
        for (int rib = 0; rib < 8; ++rib) {
            const double z = .417 + rib * .061;
            const double half = .186 * std::pow(1 - std::pow(std::abs(z - .642) / .265, 4), .25);
            roundedHousing({2.518, s * .245, z}, {.009, half, .008}, {.23f, .28f, .32f});
        }
        // Broad side air scoop bounded by swept blue bumper cheeks.
        roundedHousing({2.441, s * .748, .503}, {.055, .230, .151}, blue);
        roundedHousing({2.493, s * .758, .503}, {.009, .180, .111}, dark);
        for (int rib = 0; rib < 4; ++rib)
            box({2.506, s * .758, .437 + rib * .043}, {.008, .162, .004}, {.14f, .18f, .21f});
        hose({{2.49, s * .56, .63}, {2.51, s * .55, .42}, {2.46, s * .62, .33}},
             .026, blue);
        roundedHousing({2.459, s * .741, .832}, {.027, .219, .053}, dark);
        roundedHousing({2.480, s * .742, .835}, {.012, .200, .035}, glass);
        for (double y : {.625, .825}) {
            const Vec led[]{{2.501, s * (y - .060), .853}, {2.502, s * (y - .050), .813}, {2.502, s * (y + .041), .814}, {2.501, s * (y + .061), .850}};
            lineStrip(led, 4, {.88f, .96f, 1.f}, 2.5f);
        }
        const Vec brow[]{{2.502, s * .555, .865}, {2.503, s * .724, .873}, {2.49, s * .937, .850}};
        lineStrip(brow, 3, {.68f, .84f, .93f}, 1.5f);
        // Rear hooked light signature and subtle rear-deck shut line.
        roundedHousing({-2.455, s * .70, .873}, {.025, .241, .050}, {.21f, .025f, .035f});
        const Vec rearLed[]{{-2.483, s * .925, .886}, {-2.487, s * .73, .896}, {-2.487, s * .50, .880}, {-2.487, s * .50, .852}, {-2.487, s * .67, .852}};
        lineStrip(rearLed, 5, {.98f, .13f, .12f}, 3);
    }
    // Full-width light bars (A0 bold modern signature, display glyphs only):
    // front daytime running bar and rear tail bar spanning the full width.
    roundedHousing({2.492, 0, .845}, {.006, .885, .014}, {.86f, .94f, 1.f}, 96);
    roundedHousing({-2.490, 0, .888}, {.006, .885, .014}, {.88f, .10f, .12f}, 96);
    roundedHousing({-2.40, 0, .38}, {.10, .91, .10}, dark);
    for (double y : {-.63, -.44, .44, .63}) {
        cylinder({-2.35, y, .34}, {-2.53, y, .34}, .064, metal, 20);
        cylinder({-2.532, y, .34}, {-2.538, y, .34}, .048, dark, 20);
    }
    for (double y : {-.28, 0., .28})
        box({-2.43, y, .31}, {.11, .012, .08}, dark);
}
#endif

void drawWheelGeometry() {
    constexpr auto& profile = vehicle::display::wheelProfile;
    material({.065f, .073f, .082f}, 16);
    for (std::size_t j = 1; j < profile.size(); ++j) {
        const double dr = profile[j][0] - profile[j - 1][0];
        const double dy = profile[j][1] - profile[j - 1][1];
        glBegin(GL_QUAD_STRIP);
        for (int i = 0; i <= 72; ++i) {
            const double a = 2 * pi * i / 72;
            normal(unit({dy * std::cos(a), -dr, dy * std::sin(a)}));
            for (std::size_t k : {j - 1, j})
                vertex({profile[k][0] * std::cos(a), profile[k][1],
                        profile[k][0] * std::sin(a)});
        }
        glEnd();
    }
    // Narrow groove rings/short tread bars emphasize rotation without texture.
    glDisable(GL_LIGHTING);
    color({.018f, .024f, .03f});
    glBegin(GL_LINES);
    for (int i = 0; i < 72; ++i) {
        const double a = 2 * pi * i / 72;
        for (double lane : {-.061, 0., .061}) {
            vertex({.351 * std::cos(a), lane - .020, .351 * std::sin(a)});
            vertex({.351 * std::cos(a + .025), lane + .018, .351 * std::sin(a + .025)});
        }
    }
    glEnd();
    glEnable(GL_LIGHTING);
    // Hollow barrel: no solid cylinder front face hiding discs/spoke voids.
    material({.23f, .27f, .31f}, 72);
    glBegin(GL_QUAD_STRIP);
    for (int i = 0; i <= 72; ++i) {
        const double a = 2 * pi * i / 72;
        normal({-std::cos(a), 0, -std::sin(a)});
        vertex({.237 * std::cos(a), -.145, .237 * std::sin(a)});
        vertex({.237 * std::cos(a), .145, .237 * std::sin(a)});
    }
    glEnd();
    for (double s : {-1., 1.}) {
        cylinder({0, s * .100, 0}, {0, s * .111, 0}, .207, {.46f, .50f, .54f}, 64);
        glDisable(GL_LIGHTING);
        color({.13f, .16f, .19f});
        glPointSize(2);
        glBegin(GL_POINTS);
        for (int i = 0; i < 24; ++i) {
            const double a = 2 * pi * i / 24;
            vertex({.175 * std::cos(a), s * .113, .175 * std::sin(a)});
            vertex({.147 * std::cos(a + .052), s * .113, .147 * std::sin(a + .052)});
        }
        glEnd();
        glPointSize(1);
        glEnable(GL_LIGHTING);
        material(metal, 84);
        glBegin(GL_QUADS);
        for (int spoke = 0; spoke < 5; ++spoke)
            for (double split : {-.105, .105}) {
                const double a = 2 * pi * spoke / 5 + split;
                // Tapered swept split spokes with depth, not ten round sticks.
                auto p = [&](double r, double da, double depth) {
                    return Vec{r * std::cos(a + da), s * depth, r * std::sin(a + da)};
                };
                const Vec a0 = p(.055, -.065, .162), b0 = p(.233, .060, .156);
                const Vec c0 = p(.233, .136, .156), d0 = p(.055, .115, .162);
                quad(a0, b0, c0, d0);
                quad(a0 + Vec{0, -s * .017, 0}, a0, d0, d0 + Vec{0, -s * .017, 0});
                quad(b0, c0, c0 + Vec{0, -s * .017, 0}, b0 + Vec{0, -s * .017, 0});
            }
        glEnd();
        cylinder({0, s * .163, 0}, {0, s * .177, 0}, .055, {.32f, .40f, .46f}, 20);
        for (int lug = 0; lug < 5; ++lug) {
            const double a = 2 * pi * lug / 5;
            cylinder({.037 * std::cos(a), s * .179, .037 * std::sin(a)},
                     {.037 * std::cos(a), s * .184, .037 * std::sin(a)}, .008, metal, 8);
        }
        torus({0, s * .156, 0}, {0, 1, 0}, .240, .009, metal, 72, 8);
        torus({0, s * .144, 0}, {0, 1, 0}, .224, .004, {.29f, .36f, .42f}, 72, 6);
    }
}
void drawTireThermal(double x, double y, double k) {
    if (!validTemperature(k))
        return;
    glDisable(GL_LIGHTING);
    color(temperatureColor(k));
    glLineWidth(2);
    glBegin(GL_LINES);
    const double side = y + std::copysign(.178, y);
    for (int i = 0; i < 48; ++i) {
        if (i % 4 == 3)
            continue;
        for (int end = 0; end < 2; ++end) {
            const double a = 2 * pi * (i + end) / 48;
            vertex({x + .379 * std::cos(a), side, wheelZ + .379 * std::sin(a)});
        }
    }
    glEnd();
    glLineWidth(1);
    glEnable(GL_LIGHTING);
}
void drawSuspension() {
    for (double x : {-wheelX, wheelX})
        for (double s : {-1., 1.}) {
            const Vec hub{x, s * .86, wheelZ};
            const Vec tower{x - .055, s * .70, .92};
            cylinder({x, s * .81, .37}, tower, .029, metal, 16);
            cylinder({x, s * .81, .52}, tower, .044, {.26f, .32f, .36f}, 16);
            // Static coil and wishbones; no claimed hardpoints or articulation.
            std::array<Vec, 121> coil{};
            for (std::size_t i = 0; i < coil.size(); ++i) {
                const double u = static_cast<double>(i) / (coil.size() - 1);
                const Vec p = Vec{x, s * .80, .52} * (1 - u) + tower * u;
                coil[i] = p + Vec{.072 * std::cos(u * 12 * pi), .072 * std::sin(u * 12 * pi), 0};
            }
            lineStrip(coil.data(), coil.size(), {.63f, .70f, .73f}, 2);
            cylinder({x - .23, s * .38, .30}, hub, .025, {.32f, .39f, .44f}, 12);
            cylinder({x + .22, s * .38, .30}, hub, .025, {.32f, .39f, .44f}, 12);
            cylinder({x - .14, s * .48, .48}, {x, s * .80, .48}, .018, metal, 12);
            roundedHousing({x, s * .855, .35}, {.055, .032, .095}, {.28f, .34f, .39f});
        }
}
void drawCabin() {
    const Color leather{.105f, .123f, .142f}, bolster{.055f, .070f, .082f};
    roundedHousing({-.25, 0, .43}, {1.20, .76, .035}, dark);
    for (double s : {-1., 1.}) {
        // Two sculpted bucket seats: rake, bolsters, shoulder wings/headrests.
        glPushMatrix();
        glTranslated(-.08, s * .46, .57);
        roundedHousing({0, 0, 0}, {.255, .255, .075}, leather, .65);
        ellipsoid({.03, -.222, .040}, {.24, .047, .074}, bolster, 12, 24);
        ellipsoid({.03, .222, .040}, {.24, .047, .074}, bolster, 12, 24);
        glPushMatrix();
        glTranslated(-.205, 0, .265);
        glRotated(-12, 0, 1, 0);
        roundedHousing({0, 0, 0}, {.070, .230, .285}, leather, .65);
        ellipsoid({.035, -.215, .03}, {.09, .075, .25}, bolster, 16, 24);
        ellipsoid({.035, .215, .03}, {.09, .075, .25}, bolster, 16, 24);
        roundedHousing({-.005, 0, .345}, {.065, .144, .105}, leather, .68);
        for (double y : {-.105, .105}) {
            roundedHousing({.073, y, .198}, {.008, .036, .029}, dark);
            const Vec stitch[]{{.077, y, -.19}, {.081, y, .08}, {.075, y, .16}};
            lineStrip(stitch, 3, {.32f, .39f, .43f});
        }
        glPopMatrix();
        glPopMatrix();
        // Rear bench has sculpted paired pads, seatbelt detail, and headrests.
        roundedHousing({-.97, s * .44, .57}, {.27, .27, .070}, leather, .65);
        roundedHousing({-1.21, s * .43, .80}, {.082, .27, .235}, leather, .65);
        roundedHousing({-1.25, s * .43, 1.095}, {.066, .12, .074}, leather, .70);
        const Vec belt[]{{-1.29, s * .62, 1.03}, {-1.12, s * .47, .76}, {-.95, s * .28, .61}};
        lineStrip(belt, 3, {.21f, .24f, .27f}, 2);
        roundedHousing({-.27, s * .802, .75}, {.98, .028, .21}, bolster, .55);
        roundedHousing({-.03, s * .774, .745}, {.22, .020, .035}, leather);
        cylinder({.02, s * .759, .83}, {.12, s * .759, .86}, .011, metal, 10);
    }
    // Low central tunnel/console with controls and circular cupholder wells.
    roundedHousing({.03, 0, .62}, {.55, .142, .090}, bolster);
    roundedHousing({-.30, 0, .735}, {.20, .151, .045}, leather);
    for (double x : {-.03, .12})
        torus({x, 0, .718}, {0, 0, 1}, .053, .008, metal, 24, 8);
    roundedHousing({.37, 0, .765}, {.040, .045, .048}, metal, .70);
    cylinder({.29, .073, .716}, {.29, .073, .728}, .031, metal, 16);
    // Curved dashboard/screen surfaces, original graphics, Japan RHD.
    roundedHousing({.73, 0, .995}, {.19, .735, .072}, leather, .55);
    roundedHousing({.588, -.15, 1.075}, {.022, .445, .095}, dark);
    roundedHousing({.561, -.15, 1.075}, {.007, .418, .072}, {.09f, .20f, .26f});
    for (double y : {-.60, .10, .55}) {
        roundedHousing({.555, y, .969}, {.012, .10, .018}, dark);
        for (int fin = 0; fin < 4; ++fin)
            box({.539, y - .075 + fin * .05, .969}, {.004, .003, .011}, metal);
    }
    // Steering is on body -Y (right), never mirrored into a left-hand layout.
    cylinder({.68, -.46, .89}, {.44, -.46, 1.025}, .028, dark, 16);
    const Vec center{.395, -.46, 1.065};
    torus(center, {1, 0, .28}, .145, .018, bolster, 48, 10);
    roundedHousing(center, {.030, .061, .045}, leather, .70);
    for (Vec end : {Vec{.395, -.33, 1.065}, Vec{.395, -.59, 1.065}, Vec{.421, -.46, .941}})
        cylinder(center, end, .015, {.36f, .42f, .46f}, 12);
    for (double y : {-.51, -.42}) {
        const Vec tick[]{{.548, y, 1.116}, {.548, y + .03, 1.113}, {.548, y + .05, 1.090}};
        lineStrip(tick, 3, {.37f, .75f, .82f});
    }
}
enum class StructurePart { All,
                           Engine,
                           Drivetrain,
                           Suspension };
void drawStructure(bool electric, bool awd, StructurePart part = StructurePart::All) {
    const bool engine = part == StructurePart::All || part == StructurePart::Engine;
    const bool drive = part == StructurePart::All || part == StructurePart::Drivetrain;
    if (drive) {
        box({0, 0, .29}, {1.82, .69, .045}, {.17f, .21f, .25f});
        for (double y : {-.64, .64})
            box({0, y, .38}, {1.87, .035, .055}, metal);
    }
    if (electric && engine) {
        box({-.10, 0, .38}, {1.28, .56, .065}, {.20f, .39f, .45f});
        cylinder({-1.39, -.28, .43}, {-1.39, .28, .43}, .16, {.29f, .46f, .54f}, 24);
        for (int module = 0; module < 8; ++module) {
            const double x = -1.18 + module * .30;
            box({x, 0, .452}, {.006, .54, .008}, dark);
            for (double y : {-.50, .50})
                cylinder({x, y, .458}, {x, y, .474}, .014, metal, 8);
        }
        roundedHousing({-1.10, .40, .62}, {.21, .17, .09}, metal);
        for (int rib = 0; rib < 10; ++rib)
            box({-1.28 + rib * .04, .40, .716}, {.009, .15, .012}, dark);
        for (double side : {-1., 1.}) {
            hose({{-.85, side * .47, .50}, {-1.05, side * .54, .58}, {-1.35, side * .31, .59}}, .018, {.95f, .31f, .035f});
            roundedHousing({-1.05, side * .54, .58}, {.045, .030, .030}, dark);
            hose({{-1.33, side * .30, .47}, {-1.50, side * .48, .48}, {.8, side * .57, .44}}, .013, {.10f, .42f, .54f});
        }
    } else if (!electric) {
        if (engine) {
            // Longitudinal inline-six crankcase + cylinder bank and layered cover.
            roundedHousing({1.11, 0, .60}, {.54, .215, .135}, {.40f, .46f, .49f});
            for (int i = 0; i < 6; ++i) {
                const double x = .66 + i * .18;
                cylinder({x, 0, .62}, {x, 0, .80}, .080, {.47f, .52f, .55f}, 20);
                // Curved intake runners and six warm-metal exhaust branches.
                hose({{x, .14, .79}, {x, .28, .86}, {x, .39, .80}, {x, .43, .70}},
                     .028, {.29f, .36f, .40f});
                hose({{x, -.15, .73}, {x, -.28, .67}, {x, -.36, .61}},
                     .023, {.48f, .39f, .29f});
            }
            roundedHousing({1.11, .43, .70}, {.51, .090, .080}, {.22f, .28f, .32f});
            roundedHousing({1.11, 0, .835}, {.555, .224, .065}, dark);
            roundedHousing({1.11, 0, .892}, {.495, .183, .028}, {.29f, .35f, .40f});
            for (double y : {-.085, 0., .085})
                cylinder({.72, y, .924}, {1.48, y, .924}, .008, metal, 12);
            // Cached original harness/coil connectors, rail clips and service bolts.
            hose({{.55, .24, .86}, {.66, .26, .94}, {1.55, .26, .94}, {1.68, .43, .80}}, .012, {.14f, .18f, .21f});
            for (int i = 0; i < 6; ++i) {
                const double x = .66 + i * .18;
                roundedHousing({x, .13, .938}, {.038, .032, .018}, dark);
                hose({{x, .25, .94}, {x, .20, .955}, {x, .13, .955}}, .008, {.22f, .35f, .39f});
                box({x, .26, .948}, {.009, .023, .009}, metal);
                for (double y : {-.18, .18})
                    cylinder({x, y, .923}, {x, y, .940}, .012, metal, 6);
            }
            for (double side : {-1., 1.}) {
                box({1.65, side * .57, .45}, {.11, .042, .024}, metal);
                for (double x : {1.58, 1.72})
                    cylinder({x, side * .57, .47}, {x, side * .57, .485}, .015, dark, 6);
                torus({1.73, side * .58, .81}, {1, 0, 0}, .043, .005, metal, 20, 6);
            }
            cylinder({1.50, .11, .927}, {1.50, .11, .942}, .030, dark, 16);
            for (double x : {.86, 1.39}) {
                torus({x, -.435, .68}, {0, 1, 0}, .080, .036, {.51f, .47f, .42f}, 32, 12);
                ellipsoid({x, -.445, .73}, {.105, .100, .081}, metal, 16, 24);
                cylinder({x, -.52, .73}, {x, -.555, .73}, .062, dark, 24);
                torus({x, -.557, .73}, {0, 1, 0}, .059, .010, metal, 32, 8);
                for (int blade = 0; blade < 7; ++blade) {
                    const double a = 2 * pi * blade / 7;
                    cylinder({x, -.558, .73}, {x + .047 * std::cos(a), -.558, .73 + .047 * std::sin(a)},
                             .006, metal, 8);
                }
                hose({{x, -.46, .64}, {x + .15, -.57, .59}, {x + .26, -.51, .48}},
                     .031, {.46f, .40f, .32f});
            }
            // Radiator/fan, airbox, bent boost/coolant hoses and strut braces.
            roundedHousing({1.88, 0, .685}, {.055, .63, .22}, dark);
            for (int rib = 0; rib < 23; ++rib)
                cylinder({1.943, -.575 + rib * .052, .49}, {1.943, -.575 + rib * .052, .88},
                         .006, {.36f, .43f, .46f}, 8);
            for (double y : {-.30, .30}) {
                torus({1.809, y, .685}, {1, 0, 0}, .174, .012, metal, 40, 8);
                cylinder({1.80, y, .685}, {1.78, y, .685}, .037, dark, 16);
                for (int blade = 0; blade < 8; ++blade) {
                    const double a = 2 * pi * blade / 8;
                    cylinder({1.791, y, .685}, {1.791, y + .15 * std::cos(a), .685 + .15 * std::sin(a)},
                             .014, {.25f, .31f, .34f}, 8);
                }
            }
            roundedHousing({1.59, .66, .73}, {.23, .13, .095}, dark);
            hose({{1.63, .56, .79}, {1.78, .42, .82}, {1.69, .23, .81}, {1.55, .18, .83}}, .048, dark);
            hose({{1.55, -.48, .77}, {1.73, -.58, .81}, {1.93, -.50, .69}}, .042, {.23f, .29f, .33f});
            hose({{1.82, .49, .59}, {1.65, .53, .52}, {1.46, .24, .55}}, .026, dark);
            for (double s : {-1., 1.}) {
                cylinder({wheelX, s * .69, .94}, {.68, 0, .97}, .017, metal, 16);
                cylinder({wheelX, s * .69, .94}, {1.01, s * .27, .98}, .016, metal, 16);
                torus({wheelX, s * .69, .936}, {0, 0, 1}, .074, .014, metal, 24, 8);
            }
        }
        if (drive) {
            // Bellhousing, tapered gearbox, rear shaft with universal joints.
            roundedHousing({.45, 0, .57}, {.15, .14, .12}, {.40f, .46f, .50f}, .70);
            roundedHousing({.13, 0, .51}, {.20, .115, .090}, {.31f, .38f, .44f}, .70);
            cylinder({-.10, 0, .44}, {-1.39, 0, .44}, .032, metal, 20);
            for (double x : {-.16, -.66, -1.20})
                torus({x, 0, .44}, {1, 0, 0}, .042, .009, metal, 20, 8);
            if (awd) {
                roundedHousing({-.08, -.13, .46}, {.105, .16, .080}, {.40f, .45f, .48f}, .70);
                cylinder({-.04, -.23, .44}, {wheelX, -.23, .44}, .027, metal, 20);
                roundedHousing({wheelX, 0, .43}, {.11, .19, .090}, {.35f, .42f, .46f}, .70);
                cylinder({wheelX, -.23, .44}, {wheelX, -.13, .43}, .039, metal, 16);
                for (double s : {-1., 1.}) {
                    cylinder({wheelX, s * .15, .43}, {wheelX, s * .89, wheelZ}, .031, metal, 16);
                    for (double y : {.28, .78})
                        cylinder({wheelX, s * (y - .035), .39}, {wheelX, s * (y + .035), .39},
                                 .049, dark, 16);
                }
            }
        }
    }
    if (drive) {
        roundedHousing({-wheelX, 0, .43}, {.16, .20, .11}, {.30f, .36f, .43f}, .65);
        for (double s : {-1., 1.})
            cylinder({-wheelX, s * .12, .43}, {-wheelX, s * .92, wheelZ}, .038, metal);
        // Crossmember is not a driven axle for legacy ICE or the RWD EV.
        cylinder({wheelX, -.87, .38}, {wheelX, .87, .38}, .026, {.24f, .29f, .33f});
    }
    if (part == StructurePart::All || part == StructurePart::Suspension)
        drawSuspension();
}
void drawEngineHeatSurface(Color c) {
    // Material remains dynamic; the rounded single-node annotation geometry
    // is cached. Does not infer cylinder/fuel/air chemistry or temperature fields.
    roundedHousing({1.11, 0, .898}, {.486, .175, .028}, c, .45, false);
}

void drawSky(bool tunnel) {
    glDisable(GL_LIGHTING);
    glDisable(GL_DEPTH_TEST);
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    glOrtho(-1, 1, -1, 1, -1, 1);
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    glBegin(GL_QUADS);
    // Three-band gradient: pale ground haze, warm horizon, deep zenith.
    glColor3f(tunnel ? .055f : .86f, tunnel ? .073f : .90f, tunnel ? .095f : .93f);
    glVertex2d(-1, -1);
    glVertex2d(1, -1);
    glColor3f(tunnel ? .080f : .80f, tunnel ? .10f : .83f, tunnel ? .13f : .86f);
    glVertex2d(1, -.30);
    glVertex2d(-1, -.30);
    glColor3f(tunnel ? .065f : .52f, tunnel ? .085f : .63f, tunnel ? .11f : .75f);
    // Keep the upper quad wound around its perimeter. The old crossed
    // vertices left a triangular hole showing the clear color through it.
    glVertex2d(-1, -.30);
    glVertex2d(1, -.30);
    glColor3f(tunnel ? .020f : .16f, tunnel ? .033f : .31f, tunnel ? .050f : .49f);
    glVertex2d(1, 1);
    glVertex2d(-1, 1);
    glEnd();
    glEnable(GL_DEPTH_TEST);
}
void drawTree(double x, double y, double height) {
    cylinder({x, y, 0}, {x, y, height * .65}, .105, {.25f, .23f, .19f}, 8);
    for (int layer = 0; layer < 3; ++layer) {
        const double z = height * (.35 + .18 * layer);
        const double radius = height * (.25 - .045 * layer);
        material({.13f + .015f * layer, .26f + .02f * layer, .21f}, 4);
        glBegin(GL_TRIANGLE_FAN);
        normal({0, 0, 1});
        vertex({x, y, z + height * .38});
        for (int i = 0; i <= 12; ++i) {
            const double a = 2 * pi * i / 12;
            normal(unit({std::cos(a), std::sin(a), radius / (height * .38)}));
            vertex({x + radius * std::cos(a), y + radius * std::sin(a), z});
        }
        glEnd();
    }
}
void drawRoad(double position) {
    // Render-origin rebasing: camera and car never jump. Every road marking,
    // post and tree is tied to longitudinal world position, not paint count.
    // All driving surfaces stay at Z=0, matching the flat-road solver.
    material({.20f, .29f, .25f}, 2);
    glBegin(GL_QUADS);
    quad({-900, -900, -.025}, {900, -900, -.025}, {900, 900, -.025}, {-900, 900, -.025});
    glEnd();
    material({.32f, .34f, .35f}, 3);
    glBegin(GL_QUADS);
    quad({-900, -7.3, -.012}, {900, -7.3, -.012}, {900, 7.3, -.012}, {-900, 7.3, -.012});
    glEnd();
    material({.15f, .165f, .18f}, 5);
    glBegin(GL_QUADS);
    quad({-900, -5.4, 0}, {900, -5.4, 0}, {900, 5.4, 0}, {-900, 5.4, 0});
    glEnd();
    glDisable(GL_LIGHTING);
    color({.74f, .76f, .73f});
    glBegin(GL_QUADS);
    for (double y : {-5.25, 5.25})
        quad({-900, y - .045, .007}, {900, y - .045, .007},
             {900, y + .045, .007}, {-900, y + .045, .007});
    const double dash = wrap(position, 9);
    for (int i = -35; i <= 35; ++i)
        for (double y : {-1.8, 1.8}) {
            const double x = i * 9 - dash;
            quad({x, y - .065, .008}, {x + 4, y - .065, .008},
                 {x + 4, y + .065, .008}, {x, y + .065, .008});
        }
    glEnd();
    // Sparse deterministic aggregate speckles, not a third-party texture.
    glPointSize(1);
    color({.25f, .27f, .28f});
    glBegin(GL_POINTS);
    const double grain = wrap(position, 6);
    const double grainTile = std::floor(position / 6);
    for (int i = -20; i <= 20; ++i)
        for (int j = 0; j < 18; ++j) {
            const auto tile = static_cast<std::uint32_t>(wrap(grainTile + i, 65536));
            const auto hash = tile * 917u + static_cast<std::uint32_t>(j) * 313u;
            vertex({i * 6 - grain + (hash % 53) * .10, -5.05 + (hash % 101) * .10, .004});
        }
    glEnd();
    glEnable(GL_LIGHTING);
    for (double s : {-1., 1.}) {
        box({0, s * 7.75, .71}, {315, .07, .10}, {.46f, .51f, .53f});
        box({0, s * 7.75, .49}, {315, .05, .025}, {.36f, .41f, .44f});
        const double post = wrap(position, 6);
        for (int i = -30; i <= 30; ++i) {
            const double x = i * 6 - post;
            box({x, s * 7.78, .34}, {.045, .045, .34}, {.39f, .44f, .46f});
            box({x, s * 7.67, .81}, {.045, .014, .042}, {.86f, .87f, .75f});
        }
        const double treePhase = wrap(position, 22);
        // Small, bounded hashed variation follows each world tile through
        // rebasing. fmod before integer conversion also handles huge positions.
        const double tile = std::floor(position / 22);
        for (int i = -11; i <= 11; ++i) {
            const auto id = static_cast<std::uint32_t>(wrap(tile + i, 65536));
            const auto hash = id * 1664525u + 1013904223u;
            drawTree(i * 22 - treePhase, s * (12.5 + (hash % 43) * .19), 3.5 + (hash % 29) * .06);
            drawTree(i * 22 - treePhase + 8, s * (30 + (hash % 31) * .31), 5.0 + (hash % 19) * .09);
        }
    }
}
void drawContactShadows(double halfTrack) {
    // Planar presentation occlusion, not a physics contact/pressure solution.
    // Tire footprints lie on the actual flat ground below the four wheels.
    glDisable(GL_LIGHTING);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glDepthMask(GL_FALSE);
    for (int layer = 5; layer >= 0; --layer)
        ellipse({-.08, 0, .010}, 2.08 + .08 * layer, .82 + .045 * layer, {.02f, .035f, .05f, .035f});
    for (double x : {-wheelX, wheelX})
        for (double y : {-halfTrack, halfTrack})
            ellipse({x, y, .011}, .20, .16, {.015f, .023f, .03f, .30f});
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
    glEnable(GL_LIGHTING);
}

struct ForceGlyph {
    const char* name;
    double force;
    Vec anchor, axis;
    Color tint;
};
std::array<ForceGlyph, 6> forces(const vehicle::Snapshot& s,
                                 const std::optional<vehicle::ExtendedSnapshot>& extended) {
    const Vec worldUpLocal{std::sin(s.roadAngleRad), 0, std::cos(s.roadAngleRad)};
    if (extended)
        return {{{"Front tire +t", extended->axles[0].longitudinalForceN, {wheelX, -1.52, .16}, {1, 0, 0}, {.27f, .87f, .65f}},
                 {"Rear tire +t", extended->axles[1].longitudinalForceN, {-wheelX, -1.91, .16}, {1, 0, 0}, {.97f, .65f, .32f}},
                 {"Domain +t", extended->domainReactionN, {0, -2.30, .16}, {1, 0, 0}, {.90f, .72f, .48f}},
                 {"Aero +t", s.aeroForceN, {.20, 1.53, 1.10}, {1, 0, 0}, {.30f, .74f, 1.f}},
                 {"Weight world Z", s.gravityForceN, {-.30, 2.02, 1.40}, worldUpLocal, {1.f, .78f, .30f}},
                 {"Support +n", s.normalForceN, {-.30, 2.43, .08}, {0, 0, 1}, {.74f, .63f, .98f}}}};
    return {{{"Drive +t", s.driveForceN, {0, -1.52, .16}, {1, 0, 0}, {.27f, .87f, .65f}},
             {"Brake +t", s.brakeForceN, {0, -1.91, .16}, {1, 0, 0}, {.97f, .43f, .32f}},
             {"Roll +t", s.rollingForceN, {0, -2.30, .16}, {1, 0, 0}, {.90f, .72f, .48f}},
             {"Aero +t", s.aeroForceN, {.20, 1.53, 1.10}, {1, 0, 0}, {.30f, .74f, 1.f}},
             {"Weight world Z", s.gravityForceN, {-.30, 2.02, 1.40}, worldUpLocal, {1.f, .78f, .30f}},
             {"Support +n", s.normalForceN, {-.30, 2.43, .08}, {0, 0, 1}, {.74f, .63f, .98f}}}};
}
void drawForce(const ForceGlyph& f) {
    if (!std::isfinite(f.force) || std::abs(f.force) < 1)
        return;
    const double length = std::clamp(f.force / 5000., -3., 3.);
    const Vec tip = f.anchor + f.axis * length;
    const Vec direction = f.axis * std::copysign(1., length);
    const Vec u = unit(cross(direction, std::abs(direction.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0}));
    const Vec v = cross(direction, u);
    const double head = std::min(.18, std::abs(length) * .4);
    color(f.tint);
    glLineWidth(2);
    glBegin(GL_LINES);
    vertex(f.anchor);
    vertex(tip - direction * head);
    glEnd();
    glBegin(GL_TRIANGLE_FAN);
    vertex(tip);
    for (int i = 0; i <= 12; ++i) {
        const double a = 2 * pi * i / 12;
        vertex(tip - direction * head + (u * std::cos(a) + v * std::sin(a)) * (head * .40));
    }
    glEnd();
    glPointSize(4);
    glBegin(GL_POINTS);
    vertex(f.anchor);
    glEnd();
    glPointSize(1);
    glLineWidth(1);
}

void applySectionClip(bool enabled, int axis, double offsetM, bool retainPositive) {
    if (!enabled) {
        glDisable(GL_CLIP_PLANE0);
        return;
    }
    GLdouble plane[4]{0, 0, 0, 0};
    plane[std::clamp(axis, 0, 2)] = retainPositive ? 1 : -1;
    plane[3] = retainPositive ? -offsetM : offsetM;
    glClipPlane(GL_CLIP_PLANE0, plane);
    glEnable(GL_CLIP_PLANE0);
}

void drawSectionOutline(int axis, double offsetM) {
    const double y0 = -1.28, y1 = 1.28, z0 = .04, z1 = 1.48;
    const double x0 = -2.55, x1 = 2.55;
    Vec corners[4];
    switch (std::clamp(axis, 0, 2)) {
    case 0:
        corners[0] = {offsetM, y0, z0};
        corners[1] = {offsetM, y1, z0};
        corners[2] = {offsetM, y1, z1};
        corners[3] = {offsetM, y0, z1};
        break;
    case 1:
        corners[0] = {x0, offsetM, z0};
        corners[1] = {x1, offsetM, z0};
        corners[2] = {x1, offsetM, z1};
        corners[3] = {x0, offsetM, z1};
        break;
    default:
        corners[0] = {x0, y0, offsetM};
        corners[1] = {x1, y0, offsetM};
        corners[2] = {x1, y1, offsetM};
        corners[3] = {x0, y1, offsetM};
        break;
    }
    glPushAttrib(GL_ENABLE_BIT | GL_LINE_BIT);
    glDisable(GL_LIGHTING);
    glDisable(GL_DEPTH_TEST);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glColor4f(.30f, .82f, .95f, .62f);
    glLineWidth(1.6f);
    glBegin(GL_LINE_LOOP);
    for (const auto& p : corners)
        vertex(p);
    glEnd();
    glColor4f(.30f, .82f, .95f, .24f);
    glBegin(GL_LINES);
    for (int i = 0; i <= 4; ++i) {
        const double u = i / 4.;
        vertex(corners[0] + (corners[1] - corners[0]) * u);
        vertex(corners[3] + (corners[2] - corners[3]) * u);
        vertex(corners[0] + (corners[3] - corners[0]) * u);
        vertex(corners[1] + (corners[2] - corners[1]) * u);
    }
    glEnd();
    glPopAttrib();
}

void flowTube(Vec a, Vec b, Color c, double phase) {
    cylinder(a, b, .018, c, 10);
    for (int i = 0; i < 3; ++i) {
        const double u = std::fmod(phase + i / 3., 1.);
        const Vec p = a + (b - a) * u;
        ellipsoid(p, {.027, .027, .027}, c, 8, 14);
    }
}

void drawPowerFlow(const vehicle::Snapshot& s, const std::optional<vehicle::ExtendedSnapshot>& ext, bool electric) {
    const double powerW = ext ? ext->sourcePowerW : s.mechanicalPowerW;
    if (!std::isfinite(powerW))
        return;
    const bool regenerative = powerW < -1.;
    const bool active = std::abs(powerW) > 1.;
    const Color flow = regenerative ? Color{.20f, .74f, .96f} : active ? Color{.98f, .66f, .22f}
                                                                       : Color{.50f, .58f, .64f};
    const double phase = regenerative ? 1. - wrap(s.timeS * .75, 1.) : wrap(s.timeS * .75, 1.);
    const auto tube = [&](Vec a, Vec b) { flowTube(a, b, flow, phase); };
    if (electric) {
        const Vec source{-.10, 0, .40}, drive{-1.00, 0, .54};
        tube(source, drive);
        tube(drive, {-wheelX, -.94, wheelZ});
        tube(drive, {-wheelX, .94, wheelZ});
        return;
    }
    const Vec engine{1.10, 0, .63}, gearbox{.22, 0, .54}, rearDrive{-1.02, 0, .48};
    tube(engine, gearbox);
    tube(gearbox, rearDrive);
    tube(rearDrive, {-wheelX, -.94, wheelZ});
    tube(rearDrive, {-wheelX, .94, wheelZ});
    if (ext && ext->gearIndexApplicable) {
        tube(gearbox, {wheelX, -.94, wheelZ});
        tube(gearbox, {wheelX, .94, wheelZ});
    }
}

void drawAirflow(const std::vector<vehicle::display::FlowSegment>& lines) {
    glDisable(GL_LIGHTING);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glDepthMask(GL_FALSE);
    glLineWidth(1.05f);
    glBegin(GL_LINES);
    for (const auto& line : lines) {
        color({.56f, .78f, .96f, static_cast<float>(line.opacity)});
        vertex({line.a.x, line.a.y, line.a.z});
        vertex({line.b.x, line.b.y, line.b.z});
    }
    glEnd();
    glLineWidth(1);
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
    glEnable(GL_LIGHTING);
}
// Original assumed display geometry, metres; local +X follows the air stream.
// Neither dimensions nor animation define pressure, shaft speed, power or force.
void drawTunnelParts(const std::vector<vehicle::display::tunnel::Part>& parts, double phase, int rotorFilter = -1) {
    namespace t = vehicle::display::tunnel;
    glPushAttrib(GL_ENABLE_BIT | GL_LIGHTING_BIT | GL_CURRENT_BIT);
    glEnable(GL_NORMALIZE);
    for (const auto& part : parts) {
        if (rotorFilter >= 0 && part.rotor != bool(rotorFilter))
            continue;
        Color tint{.20f, .27f, .31f};
        switch (part.material) {
        case t::Material::Floor:
            tint = {.065f, .08f, .10f};
            break;
        case t::Material::Shell:
            tint = {.32f, .40f, .44f};
            break;
        case t::Material::Metal:
            tint = {.45f, .52f, .55f};
            break;
        case t::Material::Accent:
            tint = {.25f, .65f, .74f};
            break;
        case t::Material::Dark:
            tint = {.06f, .09f, .11f};
            break;
        }
        material(tint, 36);
        glPushMatrix();
        if (part.rotor)
            glRotated(phase * 180 / pi, 1, 0, 0);
        glBegin(GL_TRIANGLES);
        for (const auto index : part.mesh.indices) {
            const auto& v = part.mesh.vertices[index];
            glNormal3d(v.normal.x, v.normal.y, v.normal.z);
            glVertex3d(v.position.x, v.position.y, v.position.z);
        }
        glEnd();
        glPopMatrix();
    }
    glPopAttrib();
}
void drawTunnelTurbine(const vehicle::display::FlowInput& flow, double phase, GLuint fixedList, GLuint rotorList) {
    (void)flow;
    // Fixed assumed mounting; crosswind never moves hardware off its base.
    const double yaw = pi;
    glPushMatrix();
    glTranslated(-6.15 * std::cos(yaw), -6.15 * std::sin(yaw), 1.70);
    glRotated(yaw * 180 / pi, 0, 0, 1);
    glCallList(fixedList);
    glRotated(phase * 180 / pi, 1, 0, 0);
    glCallList(rotorList);
    glPopMatrix();
}
void drawTunnel(const vehicle::display::FlowInput&, double roadPositionM, GLuint chamberList) {
    glCallList(chamberList);
    glPushAttrib(GL_ENABLE_BIT | GL_CURRENT_BIT | GL_LINE_BIT);
    glDisable(GL_LIGHTING);
    color({.22f, .32f, .37f});
    glBegin(GL_LINES);
    const double shift = std::fmod(roadPositionM, 1.);
    for (int i = -6; i <= 6; ++i) {
        glVertex3d(i - shift, -1.15, .015);
        glVertex3d(i - shift, 1.15, .015);
    }
    glEnd();
    glPopAttrib();
}
void drawTunnelParticles(const std::vector<vehicle::display::FlowParticle>& particles) {
    if (!particles.empty()) {
        const Color cool{.54f, .76f, .98f}, hot{.88f, .95f, 1.f}; // display-only wake blend
        const auto mix = [&](double w, double alpha) {
            return Color{static_cast<float>(cool.r + (hot.r - cool.r) * w),
                         static_cast<float>(cool.g + (hot.g - cool.g) * w),
                         static_cast<float>(cool.b + (hot.b - cool.b) * w),
                         static_cast<float>(alpha)};
        };
        glDisable(GL_LIGHTING);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        glDepthMask(GL_FALSE);
        glLineWidth(1.1f);
        glBegin(GL_LINES);
        for (const auto& p : particles) {
            color(mix(std::clamp(p.warm, 0., 1.), p.opacity));
            vertex({p.tail.x, p.tail.y, p.tail.z});
            vertex({p.head.x, p.head.y, p.head.z});
        }
        glEnd();
        glLineWidth(1);
        // Sparse white tips; points are display pixels, never physical sizes.
        glPointSize(2);
        glBegin(GL_POINTS);
        for (std::size_t i = 0; i < particles.size(); i += 4) {
            const auto& p = particles[i];
            color(mix(1., p.opacity * .65));
            vertex({p.head.x, p.head.y, p.head.z});
        }
        glEnd();
        glPointSize(1);
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
        glEnable(GL_LIGHTING);
    }
}
void drawEngineThermal(double time, double k) {
    if (!validTemperature(k) || !std::isfinite(time))
        return;
    const double level = std::clamp((k - 303.15) / 100., 0., 1.);
    if (level <= 0)
        return;
    Color c = temperatureColor(k, true);
    glDisable(GL_LIGHTING);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glDepthMask(GL_FALSE);
    // Thin instructional iso-contours, NOT emission, smoke, or gas temperature.
    for (int band = 0; band < 3; ++band) {
        const double p = wrap(time * .35 + band / 3., 1);
        c.a = static_cast<float>(.28 * level * (1 - p));
        color(c);
        glBegin(GL_LINE_LOOP);
        for (int i = 0; i < 40; ++i) {
            const double a = 2 * pi * i / 40;
            vertex({1.11 + (.52 + .08 * p) * std::cos(a),
                    (.30 + .035 * p) * std::sin(a), 1.08 + .30 * p});
        }
        glEnd();
    }
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
    glEnable(GL_LIGHTING);
}

QString number(double value, int decimals = 1) {
    return std::isfinite(value) ? QString::number(value, 'f', decimals) : QStringLiteral("INVALID");
}
QString temperatureText(double k) {
    return validTemperature(k) ? number(k - 273.15) + QStringLiteral(" °C") : QStringLiteral("不可用 / invalid");
}
QString statusText(vehicle::RunStatus status) {
    switch (status) {
    case vehicle::RunStatus::Ready:
        return QStringLiteral("READY");
    case vehicle::RunStatus::Running:
        return QStringLiteral("RUN");
    case vehicle::RunStatus::Paused:
        return QStringLiteral("PAUSED");
    case vehicle::RunStatus::Completed:
        return QStringLiteral("COMPLETED ≠ validated");
    case vehicle::RunStatus::Failed:
        return QStringLiteral("FAILED · last accepted state");
    }
    return QStringLiteral("INVALID STATUS");
}
QPointF project(Vec v, const GLdouble* model, const GLdouble* projection,
                int width, int height) {
    const double input[]{v.x, v.y, v.z, 1};
    double eye[4]{}, clip[4]{};
    for (int row = 0; row < 4; ++row)
        for (int col = 0; col < 4; ++col)
            eye[row] += model[col * 4 + row] * input[col];
    for (int row = 0; row < 4; ++row)
        for (int col = 0; col < 4; ++col)
            clip[row] += projection[col * 4 + row] * eye[col];
    if (clip[3] <= 0 || !std::isfinite(clip[3]))
        return {-10000, -10000};
    return {(clip[0] / clip[3] + 1) * width * .5, (1 - clip[1] / clip[3]) * height * .5};
}
// Native translucent paint; values are published shaft kinematics, never a
// wind-linked tachometer or inferred engine idle/redline. The bar's auto range
// is explicitly a display scale and carries no physical limit semantics.
int drawTunnelTelemetry(QPainter& p, int w, const vehicle::Snapshot& s, bool electric,
                        double relativeX, double flowY, bool validMotion, QJsonObject& evidence) {
    namespace ui = vehicle::desktop::tokens;
    p.save();
    p.setRenderHint(QPainter::Antialiasing);
    const QRect panel(ui::hudMargin, ui::hudMargin, std::min(292, w - 24), 180);
    p.setPen(QPen(QColor(166, 195, 214, 55), 1));
    p.setBrush(QColor(12, 21, 30, 205));
    p.drawRoundedRect(panel, 9, 9);
    const int x = panel.x() + 14, width = panel.width() - 28;
    const auto text = [&](int y, int height, const QString& label, double pt, const QColor& color, bool bold = false) {
        QFont font = p.font();
        font.setPointSizeF(pt);
        font.setBold(bold);
        p.setFont(font);
        p.setPen(color);
        p.drawText(QRect(x, panel.y() + y, width, height), Qt::AlignLeft | Qt::AlignVCenter, label);
    };
    const QColor primary = ui::hudText.color(), secondary = QColor(177, 195, 208), accent(143, 211, 225);
    const QString unavailable = QStringLiteral("不可用");
    const double rpm = s.shaftSpeedRadS * (60. / (2. * pi));
    const bool rpmValid = validMotion && std::isfinite(rpm) && rpm >= 0;
    const bool speedValid = validMotion && std::isfinite(s.speedMps * 3.6);
    const double airMps = std::hypot(relativeX, flowY);
    const bool airValid = validMotion && std::isfinite(airMps);
    const double rangeRpm = rpmValid ? std::max(2000., std::ceil(rpm / 2000.) * 2000.) : 0.;
    text(7, 20, validMotion ? statusText(s.status) : QStringLiteral("无效运动输入 / unavailable"), 11,
         !validMotion || s.status == vehicle::RunStatus::Failed ? QColor("#ff867a") : secondary);
    text(31, 18, electric ? QStringLiteral("电机轴端转速 / rpm") : QStringLiteral("发动机轴端转速 / rpm"), 11, secondary);
    text(49, 36, rpmValid ? QString::number(rpm, 'f', 0) : unavailable, 24, primary, true);
    const QRectF bar(x, panel.y() + 91, width, 5);
    p.setPen(Qt::NoPen);
    p.setBrush(QColor(147, 177, 196, 48));
    p.drawRoundedRect(bar, 2.5, 2.5);
    if (rpmValid) {
        p.setBrush(accent);
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * (rpm / rangeRpm), bar.height()), 2.5, 2.5);
    }
    text(99, 18, rpmValid ? QStringLiteral("显示量程 0–%1 rpm · 非红线").arg(rangeRpm, 0, 'f', 0) : QStringLiteral("转速缺失 · 量程不可用"), 11, secondary);
    const int column = width / 2;
    const auto metric = [&](int dx, const QString& label, const QString& value) {
        QFont font = p.font();
        font.setPointSizeF(11);
        font.setBold(false);
        p.setFont(font);
        p.setPen(secondary);
        p.drawText(QRect(x + dx, panel.y() + 127, column, 18), Qt::AlignVCenter, label);
        font.setPointSizeF(18);
        font.setBold(true);
        p.setFont(font);
        p.setPen(primary);
        p.drawText(QRect(x + dx, panel.y() + 146, column, 29), Qt::AlignVCenter, value);
    };
    metric(0, QStringLiteral("车辆 / km/h"), speedValid ? QString::number(s.speedMps * 3.6, 'f', 1) : unavailable);
    metric(column + 4, QStringLiteral("相对气流 / m/s"), airValid ? QString::number(airMps, 'f', 1) : unavailable);
    evidence = {{"shaft", electric ? "motor" : "engine"}, {"rpm", rpmValid ? QJsonValue(rpm) : QJsonValue()}, {"vehicleKmh", speedValid ? QJsonValue(s.speedMps * 3.6) : QJsonValue()}, {"relativeAirMps", airValid ? QJsonValue(airMps) : QJsonValue()}, {"displayRangeRpm", rpmValid ? QJsonValue(rangeRpm) : QJsonValue()}, {"x", panel.x()}, {"y", panel.y()}, {"width", panel.width()}, {"height", panel.height()}, {"backgroundAlpha", 205}, {"redlineAvailable", false}};
    p.restore();
    return panel.bottom() + 1;
}

int drawHud(QPainter& p, int w, int h, const vehicle::Snapshot& s,
            const std::optional<vehicle::ExtendedSnapshot>& ext, bool airflow,
            double relativeSpeed, bool validMotion, bool tunnel, double flowY,
            bool annotations, bool pressure, QJsonArray* evidence, bool header = true) {
    namespace ui = vehicle::desktop::tokens;
    p.setRenderHint(QPainter::Antialiasing);
    QFont font = p.font();
    font.setPointSizeF(11);
    p.setFont(font);
    const int line = p.fontMetrics().lineSpacing();
    const int textWidth = std::max(1, w - 48);
    int y = 12;
    const auto textBand = [&](const QString& text, const QColor& color) {
        const QRect bounds = p.fontMetrics().boundingRect(QRect(0, 0, textWidth, 1000),
                                                          Qt::TextWordWrap, text);
        const QRect box(12, y, w - 24, bounds.height() + 16);
        p.fillRect(box, ui::hudBackground.color());
        p.setPen(color);
        const QRect ink = box.adjusted(12, 8, -12, -8);
        p.drawText(ink, Qt::AlignLeft | Qt::AlignVCenter | Qt::TextWordWrap, text);
        if (evidence)
            evidence->append(QJsonObject{{"text", text}, {"x", box.x()}, {"y", box.y()}, {"width", box.width()}, {"height", box.height()}, {"fontPt", font.pointSizeF()}, {"fontHeight", p.fontMetrics().height()}, {"foreground", color.name()}, {"background", ui::hudBackground.color().name()}, {"fits", QRect(0, 0, w, h).contains(box)}});
        y = box.bottom() + 1;
    };
    if (header) {
        textBand(statusText(s.status) + QStringLiteral(" · %1 km/h · t=%2 s")
                                            .arg(s.speedMps * 3.6, 0, 'g', 5)
                                            .arg(s.timeS, 0, 'g', 5),
                 s.status == vehicle::RunStatus::Failed ? QColor("#ff867a") : ui::hudText.color());
        textBand(QStringLiteral("assumed / 未校准 · 未验证 / 非 CFD · 整车下压力 / Cp：缺失"),
                 ui::hudWarning.color());
        if (!validMotion) {
            textBand(QStringLiteral("无效运动输入：已隐藏道路运动、轮转、气流及力 glyph；不是成功状态"),
                     QColor("#ff867a"));
        } else if (airflow) {
            const QString flow = !std::isfinite(relativeSpeed)             ? QStringLiteral("INVALID / unavailable")
                                 : std::hypot(relativeSpeed, flowY) < 1e-6 ? QStringLiteral("0 · 无相对流 / 无 tracers")
                                                                           : number(-relativeSpeed) + QStringLiteral(" m/s");
            textBand((tunnel ? QStringLiteral("参数化风洞 / ") : QStringLiteral("道路 / ")) +
                         QStringLiteral("AIR body X: ") + flow + QStringLiteral(" / Y: %1 m/s").arg(flowY, 0, 'f', 1),
                     ui::secondaryText.color());
        }
    }
    if (annotations) {
        const auto glyphs = forces(s, ext);
        const int height = line * (static_cast<int>((glyphs.size() + 1) / 2) + 3) + 16;
        const int bottom = h - (pressure ? line * 5 + 46 : 36);
        const QRect box(12, bottom - height, w - 24, height);
        // Dense detail text lives in the scrollable evidence page. This band
        // owns only accepted force readouts; scalar maps/forces are unchanged.
        p.fillRect(box, ui::hudBackground.color());
        p.setPen(ui::secondaryText.color());
        p.drawText(box.adjusted(12, 8, -12, -8), Qt::AlignTop,
                   QStringLiteral("沿坡 t / 支承 n / 重力世界 Z，N · 锚点仅示意，无力臂"));
        for (std::size_t i = 0; i < glyphs.size(); ++i) {
            const auto& f = glyphs[i];
            p.setPen(ui::hudText.color());
            p.drawText(box.x() + 12 + static_cast<int>(i % 2) * (box.width() - 24) / 2,
                       box.y() + 8 + line * (2 + static_cast<int>(i / 2)),
                       QString::fromLatin1(f.name) + QStringLiteral("  ") + number(f.force, 0) + QStringLiteral(" N"));
        }
        p.setPen(ui::secondaryText.color());
        p.drawText(box.adjusted(12, height - line * 2 - 8, -12, -8), Qt::TextWordWrap,
                   QStringLiteral("1 m = 5 kN，±15 kN 截断；数值不截断。扭矩 ") +
                       number(ext ? ext->driveTorqueNm : s.shaftTorqueNm, 0) + QStringLiteral(" N·m (标量)"));
        if (evidence)
            evidence->append(QJsonObject{{"text", "accepted-force-readouts"}, {"x", box.x()}, {"y", box.y()}, {"width", box.width()}, {"height", box.height()}, {"fontPt", 11}, {"fits", box.top() >= y && QRect(0, 0, w, h).contains(box)}});
    }
    return y;
}

QJsonObject lifecycleSnapshot(const vehicle::Snapshot& s) {
    return {{"timeS", s.timeS}, {"positionM", s.positionM}, {"speedMps", s.speedMps}, {"accelerationMps2", s.accelerationMps2}, {"driveForceN", s.driveForceN}, {"brakeForceN", s.brakeForceN}, {"aeroForceN", s.aeroForceN}, {"rollingForceN", s.rollingForceN}, {"normalForceN", s.normalForceN}, {"gravityForceN", s.gravityForceN}, {"shaftSpeedRadS", s.shaftSpeedRadS}, {"shaftTorqueNm", s.shaftTorqueNm}, {"wheelAngleRad", s.wheelAngleRad}, {"mechanicalPowerW", s.mechanicalPowerW}, {"kineticEnergyJ", s.kineticEnergyJ}, {"workJ", s.workJ}, {"dissipatedEnergyJ", s.dissipatedEnergyJ}, {"energyResidualJ", s.energyResidualJ}, {"roadGrade", s.roadGrade}, {"roadAngleRad", s.roadAngleRad}, {"worldXPositionM", s.worldXPositionM}, {"worldZPositionM", s.worldZPositionM}, {"gravityAlongRoadForceN", s.gravityAlongRoadForceN}, {"potentialEnergyJ", s.potentialEnergyJ}, {"domainReactionN", s.domainReactionN}, {"status", static_cast<int>(s.status)}};
}
QString lifecyclePixels(const QImage& input) {
    const auto image = input.convertToFormat(QImage::Format_RGBA8888);
    return QString::fromLatin1(QCryptographicHash::hash(QByteArrayView(reinterpret_cast<const char*>(image.constBits()), image.sizeInBytes()), QCryptographicHash::Sha256).toHex());
}
QJsonObject lifecycleDifference(const QImage& a, const QImage& b) {
    if (a.size() != b.size())
        return {{"sameSize", false}};
    int count = 0, interior = 0, left = a.width(), top = a.height(), right = -1, bottom = -1;
    for (int y = 0; y < a.height(); ++y)
        for (int x = 0; x < a.width(); ++x)
            if (a.pixel(x, y) != b.pixel(x, y)) {
                ++count;
                if (x > 3 && x < a.width() - 4 && y > 3 && y < a.height() - 4)
                    ++interior;
                left = std::min(left, x);
                top = std::min(top, y);
                right = std::max(right, x);
                bottom = std::max(bottom, y);
            }
    return {{"sameSize", true}, {"changedPixels", count}, {"interiorChangedPixels", interior}, {"bbox", QJsonArray{left, top, right, bottom}}};
}
class HudOverlay final : public QWidget {
  public:
    explicit HudOverlay(QWidget* parent)
        : QWidget(parent) {
        setAttribute(Qt::WA_TransparentForMouseEvents);
        setAttribute(Qt::WA_TranslucentBackground);
        setAutoFillBackground(false);
        setStyleSheet("background:transparent;");
    }
    std::function<void(QPainter&)> draw;

  protected:
    void paintEvent(QPaintEvent*) override {
        QPainter painter(this);
        if (draw)
            draw(painter);
    }
};
} // namespace

struct VehicleScene::RenderCache {
    enum List : unsigned { NeutralBody,
                           NeutralIceTrim,
                           NeutralEvTrim,
                           CoupeBody,
                           CoupeIceTrim,
                           CoupeEvTrim,
                           TrackBody,
                           TrackIceTrim,
                           TrackEvTrim,
                           Cabin,
                           Wheel,
                           Caliper,
                           EvStructure,
                           RwdStructure,
                           AwdStructure,
                           EvEngine,
                           IceEngine,
                           EvDrivetrain,
                           RwdDrivetrain,
                           AwdDrivetrain,
                           Suspension,
                           Heat,
                           SculptIce,
                           SculptEv,
                           SculptCabin,
                           SculptWheelLeft,
                           SculptWheelRight,
#if VEHICLE_INTERNAL_ORIGINAL_BODY
                           Body,
                           Trim,
                           GhostTrim,
#endif
                           TunnelChamber,
                           TunnelFixed,
                           TunnelRotor,
                           Count };
    GLuint base = 0;
    struct Boundary {
        Vec lo{1e9, 1e9, 1e9}, hi{-1e9, -1e9, -1e9};
        std::vector<std::array<Vec, 3>> triangles;
        std::size_t vertices = 0;
        void add(Vec p) {
            lo = {std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z)};
            hi = {std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z)};
            ++vertices;
        }
        Vec pivot() const { return (lo + hi) * .5; }
        double radius() const {
            const auto d = hi - lo;
            return std::sqrt(dot(d, d)) * .5;
        }
    };
    std::array<Boundary, Count> boundaries;
    std::array<Boundary, 8> partBoundaries;
    std::size_t suspensionArmTriangles = 0;
    Boundary bodyBoundary, glassBoundary;
    QJsonArray transparentDepths;
    // Read back the EXISTING display list in compatibility feedback mode.
    // This records its emitted boundary/triangles, including nested transforms;
    // it does not manufacture geometry or change any source vertex.
    bool capture(List list) {
        auto& out = boundaries[list];
        if (out.vertices)
            return true;
        std::vector<GLfloat> feedback(4 * 1024 * 1024);
        GLint mode;
        glGetIntegerv(GL_MATRIX_MODE, &mode);
        GLint program;
        glGetIntegerv(GL_CURRENT_PROGRAM, &program);
        auto* functions = QOpenGLContext::currentContext()->functions();
        functions->glUseProgram(0);
        glPushAttrib(GL_ALL_ATTRIB_BITS);
        glViewport(0, 0, 2000, 2000);
        glDisable(GL_CULL_FACE);
        glDisable(GL_CLIP_PLANE0);
        glMatrixMode(GL_PROJECTION);
        glPushMatrix();
        glLoadIdentity();
        glOrtho(-10, 10, -10, 10, -10, 10);
        glMatrixMode(GL_MODELVIEW);
        glPushMatrix();
        glLoadIdentity();
        glFeedbackBuffer(static_cast<GLsizei>(feedback.size()), GL_3D, feedback.data());
        glRenderMode(GL_FEEDBACK);
        call(list);
        const GLint size = glRenderMode(GL_RENDER);
        glPopMatrix();
        glMatrixMode(GL_PROJECTION);
        glPopMatrix();
        glMatrixMode(mode);
        glPopAttrib();
        functions->glUseProgram(static_cast<GLuint>(program));
        // Detach the buffer before its storage is destroyed.
        glFeedbackBuffer(0, GL_3D, nullptr);
        if (size <= 0)
            return false;
        Boundary captured;
        for (int i = 0; i < size;) {
            const int token = static_cast<int>(feedback[i++]);
            int count = 0;
            if (token == GL_POLYGON_TOKEN)
                count = static_cast<int>(feedback[i++]);
            else if (token == GL_LINE_TOKEN || token == GL_LINE_RESET_TOKEN)
                count = 2;
            else if (token == GL_POINT_TOKEN)
                count = 1;
            else
                return false;
            if (count < 1 || i + count * 3 > size)
                return false;
            Vec first{}, previous{};
            for (int j = 0; j < count; ++j) {
                const Vec p{feedback[i] / 100. - 10., feedback[i + 1] / 100. - 10., 10. - feedback[i + 2] * 20.};
                i += 3;
                captured.add(p);
                if (token == GL_POLYGON_TOKEN && j > 1)
                    captured.triangles.push_back({first, previous, p});
                if (!j)
                    first = p;
                previous = p;
            }
        }
        out = std::move(captured);
        return out.vertices && glGetError() == GL_NO_ERROR;
    }
    void shellBoundaries(bool neutral, vehicle::display::BodyProfile profile) {
        bodyBoundary = {};
        glassBoundary = {};
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        const auto& faces = neutral ? neutralShellGeometry(profile) : shellGeometry();
#else
        const auto& faces = neutralShellGeometry(profile);
#endif
        for (const auto& face : faces) {
            auto& boundary = face.window ? glassBoundary : bodyBoundary;
            std::array<Vec, 4> p;
            for (int i = 0; i < 4; ++i) {
                const auto& v = face.vertices[i];
                p[i] = {v.position[0], v.position[1], v.position[2]};
                boundary.add(p[i]);
            }
            boundary.triangles.push_back({p[0], p[1], p[2]});
            boundary.triangles.push_back({p[0], p[2], p[3]});
        }
    }
    std::array<std::vector<MeshVertex>, 3> profileOpaque;
    std::vector<MeshVertex> sorted;
    std::optional<vehicle::display::FlowInput> lastFlow;
    std::vector<vehicle::display::FlowSegment> flowSegments;
    std::vector<vehicle::display::FlowParticle> flowParticles;
#if VEHICLE_INTERNAL_ORIGINAL_BODY
    std::vector<MeshVertex> opaque;
#endif
    std::vector<std::size_t> order;
    bool transparentValid = false, lastStructure = false, lastNeutral = false;
    vehicle::display::BodyProfile lastProfile = vehicle::display::BodyProfile::Fastback;
    static List profileBody(vehicle::display::BodyProfile p) { return p == vehicle::display::BodyProfile::Coupe ? CoupeBody : p == vehicle::display::BodyProfile::Track ? TrackBody
                                                                                                                                                                        : NeutralBody; }
    static List profileTrim(vehicle::display::BodyProfile p, bool electric) { return static_cast<List>(profileBody(p) + (electric ? 2 : 1)); }
    Vec lastEye{}, lastForward{};

    bool initialize() {
        const auto& neutral = neutralShellGeometry();
        const Shell* geometries[]{&neutral, &neutralShellGeometry(vehicle::display::BodyProfile::Coupe), &neutralShellGeometry(vehicle::display::BodyProfile::Track),
#if VEHICLE_INTERNAL_ORIGINAL_BODY
                                  &shellGeometry()
#endif
        };
        std::size_t capacity = 0;
        // Local display-geometry invariants, not a vehicle validation test.
        // Invalid cached surfaces must fail initialization, not become an
        // apparently successful empty or malformed scientific viewport.
        for (const auto* geometry : geometries) {
            if (geometry->empty())
                return false;
            capacity = std::max(capacity, geometry->size());
            for (const auto& face : *geometry)
                for (const auto& v : face.vertices) {
                    for (float p : v.position)
                        if (!std::isfinite(p))
                            return false;
                    const Vec n{v.normal[0], v.normal[1], v.normal[2]};
                    if (!std::isfinite(dot(n, n)) || std::abs(dot(n, n) - 1) > 1e-4)
                        return false;
                }
        }
        if (capacity > static_cast<std::size_t>(std::numeric_limits<GLsizei>::max()) / 4)
            return false;
        base = glGenLists(Count);
        if (!base)
            return false;
        order.resize(capacity);
        sorted.resize(capacity * 4);
        colors.resize(capacity * 4);
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        const auto& shell = shellGeometry();
        opaque.reserve(shell.size() * 4);
        for (const auto& f : shell)
            if (!f.window)
                opaque.insert(opaque.end(), f.vertices.begin(), f.vertices.end());
#endif
        for (int i = 0; i < 3; ++i)
            for (const auto& f : neutralShellGeometry(static_cast<vehicle::display::BodyProfile>(i)))
                if (!f.window)
                    profileOpaque[i].insert(profileOpaque[i].end(), f.vertices.begin(), f.vertices.end());
        auto compile = [&](List id, auto draw) {
            glNewList(base + id, GL_COMPILE);
            draw();
            glEndList();
        };
        compile(TunnelChamber, [] { drawTunnelParts(vehicle::display::tunnel::chamberGeometry(), 0); });
        const auto turbine = vehicle::display::tunnel::turbineGeometry();
        compile(TunnelFixed, [&] { drawTunnelParts(turbine, 0, 0); });
        compile(TunnelRotor, [&] { drawTunnelParts(turbine, 0, 1); });
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        compile(Body, [&] {
            // Glossier automotive paint: stronger, tighter specular highlight.
            color(blue);
            const GLfloat spec[]{0.74f, 0.78f, 0.84f, 1.f};
            glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, spec);
            glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, 104);
            drawMesh(opaque.data(), opaque.size());
        });
        compile(Trim, [] { drawTrim(false); });
        compile(GhostTrim, [] { drawTrim(true); });
#endif
        for (int i = 0; i < 3; ++i) {
            const auto p = static_cast<vehicle::display::BodyProfile>(i);
            compile(profileBody(p), [&] {
                material(neutralPaint, 72);
                // A clearcoat-like specular lobe, not a calibrated BRDF.
                const GLfloat coat[]{.48f, .51f, .55f, 1.f};
                glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, coat);
                drawMesh(profileOpaque[i].data(), profileOpaque[i].size());
            });
            compile(profileTrim(p, false), [p] { drawNeutralTrim(false, p); });
            compile(profileTrim(p, true), [p] { drawNeutralTrim(true, p); });
        }
        compile(Cabin, [] { drawCabin(); });
        compile(Wheel, [] { drawWheelGeometry(); });
        compile(Caliper, [] {
            for (double s : {-1., 1.}) {
                roundedHousing({-.13, s * .125, .12}, {.048, .031, .084}, {.18f, .42f, .64f});
                cylinder({-.13, s * .160, .10}, {-.13, s * .160, .15}, .010, metal, 10);
            }
        });
        compile(EvStructure, [] { drawStructure(true, false); });
        compile(RwdStructure, [] { drawStructure(false, false); });
        compile(AwdStructure, [] { drawStructure(false, true); });
        compile(EvEngine, [] { drawStructure(true, false, StructurePart::Engine); });
        compile(IceEngine, [] { drawStructure(false, false, StructurePart::Engine); });
        compile(EvDrivetrain, [] { drawStructure(true, false, StructurePart::Drivetrain); });
        compile(RwdDrivetrain, [] { drawStructure(false, false, StructurePart::Drivetrain); });
        compile(AwdDrivetrain, [] { drawStructure(false, true, StructurePart::Drivetrain); });
        compile(Suspension, [] { drawSuspension(); });
        compile(Heat, [] { drawEngineHeatSurface({}); });
        // The authored studio body is immutable display geometry. Compile it
        // once per GL context; per-frame transforms and simulation remain live.
        compile(SculptIce, [] { vehicle::studio::renderDisplayBody(false); });
        compile(SculptEv, [] { vehicle::studio::renderDisplayBody(true); });
        compile(SculptCabin, [] { vehicle::studio::renderDisplayCabin(); });
        compile(SculptWheelLeft, [] { vehicle::studio::renderDisplayWheel(1); });
        compile(SculptWheelRight, [] { vehicle::studio::renderDisplayWheel(-1); });
        return glGetError() == GL_NO_ERROR;
    }
    void call(List list) const { glCallList(base + list); }
    void opaqueShell(bool structure, bool neutral, vehicle::display::BodyProfile profile) const {
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        if (!structure)
            call(neutral ? profileBody(profile) : Body);
#else
        if (!structure)
            call(profileBody(profile));
#endif
    }
    void shell(bool structure, bool neutral, Vec eye, Vec forward, vehicle::display::BodyProfile profile, bool opaquePass = true) {
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        if (opaquePass && !structure)
            call(neutral ? profileBody(profile) : Body);
        const auto& faces = neutral ? neutralShellGeometry(profile) : shellGeometry();
#else
        if (opaquePass && !structure)
            call(profileBody(profile));
        const auto& faces = neutralShellGeometry(profile);
#endif
        // Mesh-sized retained buffers: no fixed768 overflow and no allocation
        // or normal/geometry recomputation during painting. Only camera/mode
        // changes re-sort; pause and ordinary snapshot updates reuse the order.
        if (!transparentValid || lastStructure != structure || lastNeutral != neutral || lastProfile != profile ||
            dot(eye - lastEye, eye - lastEye) > 1e-18 ||
            dot(forward - lastForward, forward - lastForward) > 1e-18) {
            std::size_t count = 0;
            for (std::size_t i = 0; i < faces.size(); ++i)
                if (structure || faces[i].window)
                    order[count++] = i;
            std::sort(order.begin(), order.begin() + count, [&](std::size_t a, std::size_t b) {
                const double da = dot(faces[a].center - eye, forward);
                const double db = dot(faces[b].center - eye, forward);
                return da == db ? a < b : da > db;
            });
            sorted.resize(count * 4); // Never exceeds initial reserved size.
            std::size_t offset = 0;
            for (std::size_t j = 0; j < count; ++j) {
                Color c = faces[order[j]].window ? glass : blue;
                c.a = faces[order[j]].window ? .045f : .085f;
                for (const auto& v : faces[order[j]].vertices) {
                    sorted[offset] = v;
                    colors[offset] = c;
                    ++offset;
                }
            }
            lastEye = eye;
            lastForward = forward;
            lastStructure = structure;
            lastNeutral = neutral;
            lastProfile = profile;
            transparentValid = true;
        }
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        glDepthMask(GL_FALSE);
        if (!structure) {
            Color c = glass;
            c.a = neutral ? .78f : .36f;
            material(c, 108);
            drawMesh(sorted.data(), sorted.size());
        } else {
            // A single translucent draw with per-vertex material colors keeps
            // the cabin/drivetrain opaque below a faint roof/bonnet/windows.
            // Colors follow precisely the same sorted face order.
            material(blue, 64);
            glEnableClientState(GL_COLOR_ARRAY);
            glColorPointer(4, GL_FLOAT, sizeof(Color), colors.data());
            drawMesh(sorted.data(), sorted.size());
            glDisableClientState(GL_COLOR_ARRAY);
        }
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
    }
    std::vector<Color> colors;
    void partShell(bool structure, bool neutral, Vec eye, Vec forward, vehicle::display::BodyProfile profile,
                   const vehicle::display::PartTransform& body, const vehicle::display::PartTransform& cabin, bool diagnostics) {
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        const auto& faces = neutral ? neutralShellGeometry(profile) : shellGeometry();
#else
        const auto& faces = neutralShellGeometry(profile);
#endif
        const auto transformPoint = [&](const auto& transform, Vec p) {
            const auto q = transform.point({p.x, p.y, p.z});
            return Vec{q[0], q[1], q[2]};
        };
        std::size_t count = 0;
        for (std::size_t i = 0; i < faces.size(); ++i)
            if (structure || faces[i].window)
                order[count++] = i;
        const auto depth = [&](std::size_t i) { return dot(transformPoint(faces[i].window ? cabin : body, faces[i].center) - eye, forward); };
        std::sort(order.begin(), order.begin() + count, [&](auto a, auto b) { const auto da = depth(a), db = depth(b); return da == db ? a < b : da > db; });
        transparentDepths = {};
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        glDepthMask(GL_FALSE);
        for (std::size_t j = 0; j < count; ++j) {
            const auto i = order[j];
            const auto& face = faces[i];
            const auto& transform = face.window ? cabin : body;
            if (diagnostics)
                transparentDepths.append(depth(i));
            Color c = face.window ? glass : blue;
            c.a = structure ? (face.window ? .045f : .085f) : (neutral ? .78f : .36f);
            material(c, structure ? 64 : 108);
            glBegin(GL_QUADS);
            for (const auto& v : face.vertices) {
                const auto n = transform.normal({v.normal[0], v.normal[1], v.normal[2]});
                normal({n[0], n[1], n[2]});
                vertex(transformPoint(transform, {v.position[0], v.position[1], v.position[2]}));
            }
            glEnd();
        }
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
    }
};

void VehicleScene::clearPressure(const QString& reason) {
    pressure_.reset();
    pressureVertices_.clear();
    pressureScale_ = {};
    pressureStatus_ = reason;
    update();
}
void VehicleScene::checkPressureCompatibility() {
    if (!pressure_)
        return;
    const auto& s = extendedState ? extendedState->motion : state;
    if (!vehicle::pressure::matches(pressure_->field, bodyProfile, !neutralBody))
        clearPressure(QStringLiteral("局部压力已失效：外壳/几何声明不匹配，需重新导入"));
    else if (!std::isfinite(s.roadGrade) || s.roadGrade != 0 || !std::isfinite(s.timeS) || s.timeS < 0 || !std::isfinite(s.speedMps) ||
             !std::isfinite(s.positionM) || !std::isfinite(s.roadAngleRad) || !std::isfinite(s.wheelAngleRad) ||
             (extendedState && (!std::isfinite(extendedState->axles[0].wheelAngleRad) || !std::isfinite(extendedState->axles[1].wheelAngleRad))))
        clearPressure(QStringLiteral("局部压力已失效：坡度或快照无效，需重新导入"));
}
void VehicleScene::importPressure(const QString& path) {
    clearPressure(QStringLiteral("局部压力：读取中"));
    try {
        const auto imported = importPressureSurface(path);
        if (!vehicle::pressure::matches(imported->field, bodyProfile, !neutralBody))
            throw std::invalid_argument("bodyId/geometryVersion does not match selected public body");
        const auto scale = vehicle::display::scientific::makeScale(imported->result.minimumPa, imported->result.maximumPa);
        if (!scale.valid())
            throw std::invalid_argument("invalid pressure display range");
        std::vector<PressureVertex> vertices;
        vertices.reserve(imported->field.triangles.size() * 3);
        for (const auto& t : imported->field.triangles) {
            const auto mapped = vehicle::display::scientific::map(t.pressurePa, scale);
            if (mapped.status != vehicle::display::scientific::Status::Valid)
                throw std::invalid_argument("pressure face outside display range");
            const auto color = mapped.color;
            for (const auto p : {t.a, t.b, t.c})
                vertices.push_back({static_cast<float>(p.x), static_cast<float>(p.y), static_cast<float>(p.z), color.red, color.green, color.blue});
        }
        pressureVertices_ = std::move(vertices);
        pressureScale_ = scale;
        pressure_ = imported;
        pressureStatus_ = QStringLiteral("局部压力已载入 · 声明匹配 / 未验证");
        checkPressureCompatibility();
    } catch (const std::exception& e) {
        clearPressure(QStringLiteral("局部压力导入拒绝：") + QString::fromUtf8(e.what()));
    }
    update();
}
QString VehicleScene::pressureSummary() {
    checkPressureCompatibility();
    const QString missing = QStringLiteral("整车下压力 / Cp：缺失 · 当前模型未提供垂向气动力 · 黏性载荷/分子碰撞：缺失");
    if (!pressure_)
        return pressureStatus_ + '\n' + missing;
    const auto& f = pressure_->field;
    const auto& r = pressure_->result;
    return pressureStatus_ + QStringLiteral("\n导入静态工况 / 与当前求解工况独立：来流 (%1, %2) m/s · 记录 t=%3 s\n局部 Fbody=(%4, %5, %6) N · 导入局部压力向下分量 -Fz=%7 N\nM=(%8, %9, %10) N·m，关于显示基准点 (%11, %12, %13) m\n差压 %14 … %15 Pa · 参考绝对压 %16 Pa · %17 面元\n%18 / 未验证 · 几何声明，未经核验 · %19\n文件 %20 · SHA256 %21\n%22")
                                 .arg(f.flowXMps, 0, 'g', 6)
                                 .arg(f.flowYMps, 0, 'g', 6)
                                 .arg(f.recordedTimeS, 0, 'g', 6)
                                 .arg(r.forceN.x, 0, 'g', 6)
                                 .arg(r.forceN.y, 0, 'g', 6)
                                 .arg(r.forceN.z, 0, 'g', 6)
                                 .arg(-r.forceN.z, 0, 'g', 6)
                                 .arg(r.momentNm.x, 0, 'g', 6)
                                 .arg(r.momentNm.y, 0, 'g', 6)
                                 .arg(r.momentNm.z, 0, 'g', 6)
                                 .arg(f.referencePointM.x, 0, 'g', 6)
                                 .arg(f.referencePointM.y, 0, 'g', 6)
                                 .arg(f.referencePointM.z, 0, 'g', 6)
                                 .arg(r.minimumPa, 0, 'g', 6)
                                 .arg(r.maximumPa, 0, 'g', 6)
                                 .arg(f.gaugeReferencePa, 0, 'g', 6)
                                 .arg(f.triangles.size())
                                 .arg(QString::fromStdString(f.provenance), QString::fromStdString(f.sourceReference), pressure_->fileName, pressure_->sha256, missing);
}
std::optional<vehicle::display::scientific::Scale> VehicleScene::pressureScale() {
    checkPressureCompatibility();
    return pressure_ ? std::optional{pressureScale_} : std::nullopt;
}
std::optional<vehicle::display::scientific::Color> VehicleScene::pressureFaceColor(std::size_t face) {
    checkPressureCompatibility();
    if (!pressure_ || face >= pressureVertices_.size() / 3)
        return {};
    const auto& v = pressureVertices_[face * 3];
    return vehicle::display::scientific::Color{v.r, v.g, v.b};
}
QString VehicleScene::displayDetailsText() const {
    const auto& ext = extendedState;
    const bool dynamicMechanical = ext && !ext->gearIndexApplicable &&
                                   !std::holds_alternative<vehicle::FuelNotSelected>(ext->fuel);
    const QString model = state.roadGrade != 0
                              ? QStringLiteral("assumed / unvalidated · 恒坡 %1% · 前向域约束，不模拟倒溜；沿坡 t / 法向 n / 世界 Z").arg(state.roadGrade * 100, 0, 'f', 1)
                          : ext ? QStringLiteral("assumed / 未校准 · 平路纵向 + 线性横向 · 橙线=已接受轨迹 · 世界 X 前 / Y 左 / Z 上")
                                : QStringLiteral("assumed / 未校准 · 平路 1D · 侧向仅扩展模型 · 世界 X 前 / Y 左 / Z 上");
    const QString structure = dynamicMechanical
                                  ? QStringLiteral("假设机械源 / 固定后驱示意\n无发动机热 / boost；非直六或涡轮模型\n右舵座舱 / 悬架几何非工程数据")
                              : electric                        ? QStringLiteral("RWD EV 示意：电池托盘 / 后电驱\n右舵座舱 / 悬架几何非工程数据")
                              : ext && ext->gearIndexApplicable ? QStringLiteral("assumed AWD 示意：纵向直六 / 双涡轮\n分动 / 前后差速器 / 半轴；非真实中差\n右舵座舱 · 未验证；不定义物理参数")
                                                                : QStringLiteral("legacy RWD 示意：纵向直六 / 双涡轮\n后传动轴 / 后差速器；不声称 AWD\n右舵座舱 / 悬架几何非工程数据");
    const QString engine = ext && !ext->engineThermalAndBoostSupported ? QStringLiteral("不支持 / 固定地图非热解")
                           : electric                                  ? QStringLiteral("不可用 / EV (无 ICE)")
                           : ext                                       ? temperatureText(ext->engineTemperatureK)
                                                                       : QStringLiteral("不可用 / no thermal model");
    return model + QStringLiteral("\n\n") + structure +
           QStringLiteral("\n\n烟丝为显示几何 · 局部压力输入见工况面板\n展示尺寸与照明均为示意，不用于车辆参数、接触载荷或科研验收\n\nTHERMAL · 快照读数 / 教学色标\n前轴轮胎  ") +
           (ext ? temperatureText(ext->axles[0].tireTemperatureK) : QStringLiteral("不可用 / no thermal model")) +
           QStringLiteral("\n后轴轮胎  ") + (ext ? temperatureText(ext->axles[1].tireTemperatureK) : QStringLiteral("不可用 / no thermal model")) +
           QStringLiteral("\n发动机  ") + engine + QStringLiteral("\n") +
           (ext && !ext->engineThermalAndBoostSupported ? QStringLiteral("胎 20 / 60 / 100 °C · 无发动机热解")
                                                        : QStringLiteral("胎 20 / 60 / 100 °C · 发动机 40–120 °C")) +
           QStringLiteral("\n色环/等值线非发光、烟气或安全阈值\n下方教学色标与原温度映射一致。\n\nFocus viewport: R/Home reset | 1-6 views | arrows orbit | +/- zoom");
}
QImage VehicleScene::thermalLegendImage() const {
    QImage image(210, 8, QImage::Format_RGB32);
    for (int x = 0; x < image.width(); ++x) {
        const double k = 293.15 + 80. * (x / 3) / 69.;
        for (int y = 0; y < image.height(); ++y)
            image.setPixelColor(x, y, qcolor(temperatureColor(k)));
    }
    return image;
}
std::shared_ptr<const ImportedPressure> VehicleScene::pressureField() const {
    return pressure_;
}
void VehicleScene::drawSmokeLegend(QPainter& painter) const {
    if (!windTunnel)
        return;
    namespace ui = vehicle::desktop::tokens;
    painter.save();
    const int margin = ui::hudMargin;
    const int pressureLegendHeight = painter.fontMetrics().lineSpacing() * 4 + 40;
    QFont font = painter.font();
    font.setPointSizeF(ui::captionPointSize);
    painter.setFont(font);
    const int bottom = showPressure && pressure_ ? height() - margin - pressureLegendHeight - 8 : height() - 16;
    const int lineHeight = painter.fontMetrics().lineSpacing() + 4;
    const int boxHeight = lineHeight * (smokeOnly ? 2 : 3);
    const QRect box(margin, bottom - boxHeight, std::min(smokeOnly ? 290 : 420, width() - 190), boxHeight);
    painter.fillRect(box, ui::hudBackground.color());
    painter.setPen(ui::hudText.color());
    painter.drawText(QRect(box.left() + 10, box.top(), box.width() - 20, lineHeight), Qt::AlignVCenter,
                     QStringLiteral("示意气流 · 非 CFD / 未验证"));
    painter.setPen(ui::secondaryText.color());
    painter.drawText(QRect(box.left() + 10, box.top() + lineHeight, box.width() - 20, lineHeight), Qt::AlignVCenter,
                     QStringLiteral("assumed · 整车下压力 / Cp：缺失"));
    if (!smokeOnly)
        painter.drawText(QRect(box.left() + 10, box.top() + 2 * lineHeight, box.width() - 20, lineHeight), Qt::AlignVCenter,
                         QStringLiteral("涡轮示意 · 非 CFD / 非实物模型"));
    painter.restore();
}
void VehicleScene::drawPressureLegend(QPainter& painter) const {
    if (!showPressure || !pressure_)
        return;
    namespace scalar = vehicle::display::scientific;
    namespace ui = vehicle::desktop::tokens;
    painter.save();
    const int margin = ui::hudMargin;
    const int line = painter.fontMetrics().lineSpacing();
    const int legendHeight = line * 4 + 40;
    const QRect box(margin, height() - margin - legendHeight, std::max(1, std::min(600, width() - 190)), legendHeight);
    painter.setClipRect(box);
    painter.fillRect(box, ui::hudBackground.color());
    painter.setPen(ui::hudText.color());
    const QRect title(box.left() + 8, box.top() + 4, box.width() - 16, line);
    painter.drawText(title, Qt::AlignVCenter, QStringLiteral("局部差压 / Pa · 静态 / 未验证"));
    painter.setPen(ui::hudWarning.color());
    const QString range = pressureScale_.constant()     ? QStringLiteral("恒值 %1 Pa · 中性色 / 无变化").arg(pressureScale_.minimum, 0, 'g', 6)
                          : pressureScale_.zeroCentered ? QStringLiteral("自动范围（仅此视口）· 0 Pa 居中")
                                                        : QStringLiteral("自动范围（仅此视口）· 线性 / 中点");
    painter.drawText(QRect(box.left() + 8, box.top() + line + 8, box.width() - 16, line), Qt::AlignVCenter, range);
    const QRect bar(box.left() + 8, box.top() + line * 2 + 12, std::max(1, box.width() - 16), 10);
    // Sample each logical pixel through the same scale/map used by faces.
    // Constants call map(actualValue), producing a single neutral strip.
    for (int x = 0; x < bar.width(); ++x) {
        const double u = bar.width() == 1 ? .5 : static_cast<double>(x) / (bar.width() - 1);
        const auto color = scalar::map(scalar::valueAt(pressureScale_, u), pressureScale_).color;
        painter.fillRect(QRect(bar.left() + x, bar.top(), 1, bar.height()), QColor::fromRgbF(color.red, color.green, color.blue));
    }
    painter.setPen(ui::hudText.color());
    for (int i = 0; i < 3; ++i) {
        const int column = std::max(1, bar.width() / 3);
        const QRect label(bar.left() + column * i, bar.bottom() + 3, column, line);
        const auto value = scalar::valueAt(pressureScale_, i / 2.);
        painter.drawText(label, (i == 0 ? Qt::AlignLeft : i == 1 ? Qt::AlignHCenter
                                                                 : Qt::AlignRight) |
                                    Qt::AlignVCenter,
                         QString::number(value, 'g', 6));
    }
    painter.setPen(ui::mutedText.color());
    painter.drawText(QRect(box.left() + 8, box.bottom() - line - 5, box.width() - 16, line), Qt::AlignVCenter,
                     QStringLiteral("assumed 色标 · 力 / 力矩 / 来源见数据"));
    painter.restore();
}
void VehicleScene::drawInspectionOverlay(QPainter& painter, int w, int h, int top) const {
    namespace ui = vehicle::desktop::tokens;
    painter.save();
    painter.setRenderHint(QPainter::Antialiasing);
    if (showPartHotspots) {
        for (std::size_t i = 0; i < hotspots_.size(); ++i) {
            const auto& hotspot = hotspots_[i];
            if (!hotspot.visible)
                continue;
            const bool selected = selectedHotspot_ == static_cast<int>(i);
            const QPointF point = hotspot.screen;
            painter.setPen(QPen(selected ? QColor("#ffc15b") : QColor("#8fe4ff"), 2));
            painter.setBrush(QColor(8, 20, 30, 225));
            painter.drawEllipse(point, 9, 9);
            painter.setPen(selected ? QColor("#ffd58a") : QColor("#d9eaf5"));
            painter.drawText(QRectF(point.x() - 9, point.y() - 9, 18, 18), Qt::AlignCenter, QString::number(i + 1));
            if (w >= 1000) {
                const QRectF tag(point.x() + 13, point.y() - 12, 154, 24);
                painter.setPen(Qt::NoPen);
                painter.setBrush(QColor(8, 19, 28, 205));
                painter.drawRoundedRect(tag, 4, 4);
                painter.setPen(selected ? QColor("#ffd58a") : QColor("#c9deea"));
                painter.drawText(tag.adjusted(7, 0, -4, 0), Qt::AlignVCenter, hotspot.label);
            }
        }
    }
    const auto projectLocal = [&](const std::array<double, 3>& p) {
        return project({p[0], p[1], p[2]}, lastModel_.data(), lastProjection_.data(), w, h);
    };
    if (measureMode || measureA_ || measureB_) {
        const bool haveA = measureA_.has_value();
        const bool haveB = measureB_.has_value();
        const QPointF a = haveA ? projectLocal(displayPoint(*measureA_, measurePartA_, measureInstanceA_)) : QPointF{};
        const QPointF b = haveB ? projectLocal(displayPoint(*measureB_, measurePartB_, measureInstanceB_)) : QPointF{};
        if (haveA) {
            painter.setPen(QPen(QColor("#ffc15b"), 2));
            painter.setBrush(QColor(10, 23, 36, 220));
            painter.drawEllipse(a, 5, 5);
        }
        if (haveB) {
            painter.setPen(QPen(QColor("#ffc15b"), 2));
            painter.setBrush(QColor(10, 23, 36, 220));
            painter.drawEllipse(b, 5, 5);
            painter.setPen(QPen(QColor(255, 193, 91, 210), 2, Qt::DashLine));
            painter.drawLine(a, b);
            const QPointF midpoint((a.x() + b.x()) * .5, (a.y() + b.y()) * .5);
            const QRectF box(midpoint.x() - 115, midpoint.y() - 24, 230, 24);
            painter.fillRect(box, QColor(9, 19, 28, 225));
            painter.setPen(QColor("#ffd58a"));
            painter.drawText(box, Qt::AlignCenter, QStringLiteral("原始几何距离 %1 m").arg(measureDistanceM_, 0, 'f', 3));
        }
    }
    if (showPartHotspots && selectedHotspot_ >= 0) {
        const auto& hotspot = hotspots_[static_cast<std::size_t>(selectedHotspot_)];
        if (w >= 820 && h >= 620) {
            const QFont bodyFont = painter.font();
            const int line = painter.fontMetrics().lineSpacing();
            const auto bodyBounds = painter.fontMetrics().boundingRect(QRect(0, 0, 326, 1000), Qt::TextWordWrap, hotspot.detail);
            const int cardHeight = bodyBounds.height() + line * 2 + 32;
            const QRectF card(w - 374, h - cardHeight - 60, 350, cardHeight);
            painter.setPen(QPen(QColor(255, 193, 91, 170), 1));
            painter.setBrush(ui::hudBackground.color());
            painter.drawRoundedRect(card, 8, 8);
            QFont title = painter.font();
            title.setBold(true);
            title.setPointSizeF(11);
            painter.setFont(title);
            painter.setPen(QColor("#ffd58a"));
            painter.drawText(QRectF(card.left() + 12, card.top() + 8, 326, line), Qt::AlignVCenter, hotspot.label);
            painter.setFont(bodyFont);
            painter.setPen(QColor("#c9deea"));
            painter.drawText(QRectF(card.left() + 12, card.top() + line + 16, 326, bodyBounds.height()), Qt::TextWordWrap, hotspot.detail);
            painter.setPen(QColor("#8fa9bb"));
            painter.drawText(QRectF(card.left() + 12, card.bottom() - line - 8, 326, line), Qt::AlignRight | Qt::AlignVCenter, QStringLiteral("显示检查 · 非物理量"));
        } else {
            const QRectF line(12, top, w - 24, painter.fontMetrics().lineSpacing() * 2 + 16);
            painter.fillRect(line, ui::hudBackground.color());
            painter.setPen(QColor("#ffd58a"));
            painter.drawText(line.adjusted(8, 4, -8, -4), Qt::TextWordWrap,
                             hotspot.label + QStringLiteral(" · ") + hotspot.detail);
        }
    }
    if (measureMode || measureA_ || measureB_) {
        const QRectF status(12, h - 34, std::min(w - 24, 430), 24);
        painter.fillRect(status, QColor(9, 19, 28, 218));
        painter.setPen(QColor(measureDistanceM_ >= 0 ? "#ffd58a" : "#c9deea"));
        painter.drawText(status.adjusted(7, 0, -7, 0), Qt::AlignVCenter, measureStatus_);
    }
    QStringList modes;
    if (partsActive_)
        modes << QStringLiteral("显示层拆解 · 非 CAD/BOM/工程验证");
    if (displayDisplaced())
        modes << QStringLiteral("压力/气流/无归属叠层：拆解中不可用");
    if (explodedView)
        modes << QStringLiteral("分解 %1%").arg(explodeFraction * 100, 0, 'f', 0);
    if (sectionEnabled && !explodedView)
        modes << QStringLiteral("剖切 %1 %2 %3 m").arg(sectionAxis == 0 ? QStringLiteral("X") : sectionAxis == 1 ? QStringLiteral("Y")
                                                                                                                 : QStringLiteral("Z"))
                     .arg(sectionRetainPositive ? QStringLiteral("≥") : QStringLiteral("≤"))
                     .arg(sectionOffsetM, 0, 'f', 2);
    if (showPowerFlow) {
        const QString direction = powerFlowW_ < -1. ? QStringLiteral("回收") : powerFlowW_ > 1. ? QStringLiteral("驱动")
                                                                                                : QStringLiteral("零/静止");
        modes << QStringLiteral("轮端功率流 %1 kW · %2").arg(powerFlowW_ / 1000., 0, 'f', 1).arg(direction);
    }
    if (turntable_)
        modes << QStringLiteral("自动环绕");
    if (property("uiQaDiagnostics").toBool())
        hud_->setProperty("inspectionModes", modes.join(QStringLiteral(" · ")));
    if (!modes.isEmpty() && h >= 420) {
        const QRectF badge(12, top + painter.fontMetrics().lineSpacing() * 2 + 20, w - 24, painter.fontMetrics().lineSpacing() * 2 + 8);
        painter.fillRect(badge, ui::hudBackground.color());
        painter.setPen(QColor("#9fdff0"));
        painter.drawText(badge.adjusted(8, 0, -8, 0), Qt::AlignVCenter | Qt::TextWordWrap, modes.join(QStringLiteral(" · ")));
    }
    if (partsActive_ && !displayParts_.selectedPart().empty()) {
        const auto corners = displayBoundsCorners(partText(displayParts_.selectedPart()), partText(displayParts_.selectedInstance()));
        if (!corners.empty()) {
            QRectF bounds;
            bool first = true;
            for (const auto& p : corners) {
                const auto screen = projectLocal(p);
                if (first) {
                    bounds = QRectF(screen, QSizeF(1, 1));
                    first = false;
                } else
                    bounds |= QRectF(screen, QSizeF(1, 1));
            }
            painter.setPen(QPen(QColor("#ffc15b"), 1, Qt::DashLine));
            painter.setBrush(Qt::NoBrush);
            painter.drawRect(bounds.intersected(QRectF(8, 8, w - 16, h - 16)));
        }
    }
    if (showOrientation && w >= 580 && h >= 420) {
        const int line = painter.fontMetrics().lineSpacing();
        const QPointF center(w - 56, h - line - 46);
        const double az = azimuthDeg_ * pi / 180., el = elevationDeg_ * pi / 180.;
        const Vec eyeDirection{std::cos(el) * std::cos(az), std::cos(el) * std::sin(az), std::sin(el)};
        const Vec forward = eyeDirection * -1.;
        const Vec right = unit(cross(forward, {0, 0, 1}));
        const Vec up = cross(right, forward);
        painter.setPen(QPen(QColor(145, 181, 205, 90), 1));
        painter.setBrush(QColor(9, 19, 28, 190));
        painter.drawEllipse(center, 34, 34);
        const auto drawAxis = [&](Vec axis, const QColor& color, const QString& label) {
            const QPointF end(center.x() + dot(axis, right) * 28., center.y() - dot(axis, up) * 28.);
            painter.setPen(QPen(color, 2));
            painter.drawLine(center, end);
            painter.drawText(QRectF(end.x() - line / 2., end.y() - line / 2., line, line), Qt::AlignCenter, label);
        };
        drawAxis({1, 0, 0}, QColor("#ff887a"), QStringLiteral("X"));
        drawAxis({0, 1, 0}, QColor("#8fe4a8"), QStringLiteral("Y"));
        drawAxis({0, 0, 1}, QColor("#8fc8ff"), QStringLiteral("Z"));
        painter.setPen(QColor("#8fa9bb"));
        const QRect axisLabel(w - 164, h - line - 6, 152, line);
        painter.fillRect(axisLabel, ui::hudBackground.color());
        painter.drawText(axisLabel, Qt::AlignRight | Qt::AlignVCenter, QStringLiteral("X前 · Y左 · Z上"));
    }
    if (!showHud && !windTunnel) {
        painter.save();
        QFont compactFont = painter.font();
        compactFont.setPointSizeF(11);
        painter.setFont(compactFont);
        const QString caption = QStringLiteral("未验证 / 非 CFD\n整车下压力 / Cp：缺失");
        const QRect textBounds = painter.fontMetrics().boundingRect(QRect(0, 0, std::max(1, w - 48), h), Qt::TextWordWrap, caption);
        const QRectF badge(12, 12, std::min(w - 24, textBounds.width() + 24), textBounds.height() + 16);
        painter.setPen(Qt::NoPen);
        painter.setBrush(ui::hudBackground.color());
        painter.drawRoundedRect(badge, 6, 6);
        painter.setPen(ui::hudWarning.color());
        painter.drawText(badge.adjusted(12, 8, -12, -8), Qt::AlignLeft | Qt::AlignTop | Qt::TextWordWrap, caption);
        painter.restore();
    }
    painter.restore();
}

void VehicleScene::drawPressure() const {
    if (!showPressure || !pressure_)
        return;
    // Draw after glass/smoke so translucent layers cannot recolor the scalar.
    // Preserve both server and client state, including current color/arrays.
    auto* functions = context()->functions();
    GLint program = 0;
    glGetIntegerv(GL_CURRENT_PROGRAM, &program);
    functions->glUseProgram(0);
    glPushAttrib(GL_ALL_ATTRIB_BITS);
    glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
    glDisableClientState(GL_COLOR_ARRAY);
    glDisable(GL_LIGHTING);
    glDisable(GL_COLOR_MATERIAL);
    glDisable(GL_BLEND);
    glDisable(GL_FOG);
    glDisable(GL_ALPHA_TEST);
    glDisable(GL_COLOR_LOGIC_OP);
    glDisable(GL_DITHER);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glDisable(GL_POLYGON_STIPPLE);
    GLint textureUnits = 1;
    glGetIntegerv(GL_MAX_TEXTURE_UNITS, &textureUnits);
    for (GLint unit = 0; unit < textureUnits; ++unit) {
        functions->glActiveTexture(GL_TEXTURE0 + unit);
        glDisable(GL_TEXTURE_1D);
        glDisable(GL_TEXTURE_2D);
        glDisable(GL_TEXTURE_3D);
        glDisable(GL_TEXTURE_CUBE_MAP);
    }
    glEnable(GL_DEPTH_TEST);
    glDepthMask(GL_TRUE);
    glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
    glEnable(GL_POLYGON_OFFSET_FILL);
    glPolygonOffset(-1, -1);
    glBegin(GL_TRIANGLES);
    for (const auto& v : pressureVertices_) {
        glColor3f(v.r, v.g, v.b);
        glVertex3f(v.x, v.y, v.z);
    }
    glEnd();
    glPopClientAttrib();
    glPopAttrib();
    functions->glUseProgram(static_cast<GLuint>(program));
}
QRect VehicleScene::powerInspectorRect() const {
    if (!showPowerInspector || (windTunnel && smokeOnly) || width() < 760 || height() < 420)
        return {};
    const int h = std::min(static_cast<int>(height() * .42), height() - 254);
    return QRect(width() - width() / 3 - 14, 94, width() / 3, h);
}
void VehicleScene::drawPowerInspector() {
    const auto logical = powerInspectorRect();
    if (logical.isEmpty())
        return;
    GLint viewport[4]{}, mode = GL_MODELVIEW;
    glGetIntegerv(GL_VIEWPORT, viewport);
    glGetIntegerv(GL_MATRIX_MODE, &mode);
    const double sx = static_cast<double>(viewport[2]) / width(), sy = static_cast<double>(viewport[3]) / height();
    const int x = viewport[0] + static_cast<int>(std::lround(logical.x() * sx));
    const int y = viewport[1] + viewport[3] - static_cast<int>(std::lround((logical.y() + logical.height()) * sy));
    const int w = static_cast<int>(std::lround(logical.width() * sx)), h = static_cast<int>(std::lround(logical.height() * sy));
    glPushAttrib(GL_ALL_ATTRIB_BITS);
    glViewport(x, y, w, h);
    glScissor(x, y, w, h);
    glEnable(GL_SCISSOR_TEST);
    glDepthMask(GL_TRUE);
    glClear(GL_DEPTH_BUFFER_BIT);
    glMatrixMode(GL_PROJECTION);
    glPushMatrix();
    glLoadIdentity();
    glOrtho(-1, 1, -1, 1, -1, 1);
    glMatrixMode(GL_MODELVIEW);
    glPushMatrix();
    glLoadIdentity();
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_LIGHTING);
    glDisable(GL_FOG);
    glDisable(GL_BLEND);
    glColor3f(.035f, .055f, .07f);
    glBegin(GL_QUADS);
    glVertex2f(-1, -1);
    glVertex2f(1, -1);
    glVertex2f(1, 1);
    glVertex2f(-1, 1);
    glEnd();
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    const double aspect = static_cast<double>(w) / std::max(1, h);
    glFrustum(-.08 * aspect, .08 * aspect, -.08, .08, .15, 30);
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    lookAt({3.5, -3.1, 3.2}, {.15, 0, .52});
    glEnable(GL_DEPTH_TEST);
    glEnable(GL_LIGHTING);
    glEnable(GL_COLOR_MATERIAL);
    glEnable(GL_NORMALIZE);
    if (neutralBody)
        glScaled(1, vehicle::display::neutralWheelY / wheelY, 1);
    // The exact same cached list is used by the main cutaway above.
    renderCache_->call(electric ? RenderCache::EvStructure : extendedState && extendedState->gearIndexApplicable ? RenderCache::AwdStructure
                                                                                                                 : RenderCache::RwdStructure);
    glPopMatrix();
    glMatrixMode(GL_PROJECTION);
    glPopMatrix();
    glMatrixMode(mode);
    glPopAttrib();
}

namespace {
// Compatibility stacks preserve fixed arrays, textures, materials and lighting;
// bindings outside those stacks are restored explicitly at the same pass boundary.
struct SmokeGLScope {
    QOpenGLFunctions_2_1* f;
    QOpenGLFunctions* basic;
    GLint program{}, array{}, element{}, active{}, client{}, read{}, draw{};
    bool blit = QOpenGLFramebufferObject::hasOpenGLFramebufferBlit();
    explicit SmokeGLScope(QOpenGLFunctions_2_1* functions) : f(functions), basic(QOpenGLContext::currentContext()->functions()) {
        glGetIntegerv(GL_CURRENT_PROGRAM, &program);
        glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &array);
        glGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING, &element);
        glGetIntegerv(GL_ACTIVE_TEXTURE, &active);
        glGetIntegerv(GL_CLIENT_ACTIVE_TEXTURE, &client);
        glGetIntegerv(GL_FRAMEBUFFER_BINDING, &draw);
        read = draw;
        if (blit)
            glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
        glPushAttrib(GL_ALL_ATTRIB_BITS);
        glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
    }
    ~SmokeGLScope() {
        if (blit) {
            basic->glBindFramebuffer(GL_READ_FRAMEBUFFER, read);
            basic->glBindFramebuffer(GL_DRAW_FRAMEBUFFER, draw);
        } else
            basic->glBindFramebuffer(GL_FRAMEBUFFER, draw);
        glPopClientAttrib();
        glPopAttrib();
        basic->glUseProgram(program);
        basic->glBindBuffer(GL_ARRAY_BUFFER, array);
        basic->glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, element);
        basic->glActiveTexture(active);
        f->glClientActiveTexture(client);
    }
};
} // namespace

struct VehicleScene::SmokeRenderResources {
    struct Vertex {
        float x, y, z, u, v, opacity, puff;
    };
    QPointer<QOpenGLContext> owner;
    GLuint program = 0, vbo = 0;
    GLuint depthTexture = 0, depthFbo = 0;
    GLint viewport[4]{}, attachmentWidth = 0, attachmentHeight = 0, samples = 0;
    bool depthValid = false, queueSorted = true;
    unsigned depthGeneration = 0, batches = 0, materialTransitions = 0;
    struct TransparentItem {
        double distance;
        std::uint64_t id;
        const Face* face;
        std::size_t offset;
        int material;
    };
    std::vector<TransparentItem> queue;
    std::vector<Vertex> upload;
    std::size_t queueLimit = 0;
    QString reason, shaderLog;
    bool enhanced = false, fallback = false, inputCurrent = false, stateRestored = true, diagnostic = false;
    float smokeTimeS = 0.f;
    unsigned enhancedDraws = 0, legacyDraws = 0, glError = 0, creates = 0, deletes = 0;
    std::vector<Vertex> vertices;
    std::vector<std::uint64_t> quadIds;
    vehicle::display::SmokeCache cache;
    vehicle::display::SmokeObstacles obstacles;
    std::optional<vehicle::display::SmokeSourceIdentity> source;

    void releaseDepth() {
        if (owner && QOpenGLContext::currentContext() == owner) {
            auto* f = owner->functions();
            if (depthFbo) {
                f->glDeleteFramebuffers(1, &depthFbo);
                ++deletes;
            }
            if (depthTexture) {
                glDeleteTextures(1, &depthTexture);
                ++deletes;
            }
        }
        depthTexture = depthFbo = 0;
        attachmentWidth = attachmentHeight = 0;
        depthValid = false;
    }
    void release() {
        releaseDepth();
        if (owner && QOpenGLContext::currentContext() == owner) {
            auto* f = owner->functions();
            if (vbo) {
                f->glDeleteBuffers(1, &vbo);
                ++deletes;
            }
            if (program) {
                f->glDeleteProgram(program);
                ++deletes;
            }
        } else if (vbo || program) {
            reason = QStringLiteral("Smoke context lost before cleanup");
        }
        vbo = program = 0;
        vertices.clear();
        quadIds.clear();
        queue.clear();
        upload.clear();
        enhanced = false;
    }

    bool initialize(QOpenGLContext* context, bool badShader, bool badLink = false) {
        owner = context;
        auto* f = context->functions();
        const char* vertexSource = R"(#version 120
varying vec4 smokeData;
varying float smokeDistance;
varying float smokeWorldZ;
varying vec3 smokeWorld;
void main() {
    gl_Position = gl_ModelViewProjectionMatrix * gl_Vertex;
    smokeData = gl_MultiTexCoord0;
    smokeDistance = -(gl_ModelViewMatrix * gl_Vertex).z;
    smokeWorldZ = gl_Vertex.z;
    smokeWorld = gl_Vertex.xyz;
}
)";
        const char* fragmentSource = R"(#version 120
varying vec4 smokeData;
varying float smokeDistance;
varying float smokeWorldZ;
varying vec3 smokeWorld;
uniform sampler2D opaqueDepth;
uniform vec4 depthViewport;
uniform vec2 depthPlanes;
uniform float smokeTime;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}
float valueNoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}
float fbm(vec2 p) {
    float v = 0.0, a = 0.5;
    for (int i = 0; i < 4; ++i) {
        v += a * valueNoise(p);
        p = p * 2.03 + vec2(17.1, 9.2);
        a *= 0.5;
    }
    return v;
}
void main() {
    float radius = mix(abs(smokeData.y), length(smokeData.xy), smokeData.w);
    float filament = 1.0 - smoothstep(0.10, 1.0, radius);
    float cloud = 1.0 - smoothstep(0.02, 1.0, radius);
    float mask = mix(filament, cloud, smokeData.w);
    vec2 uv = (gl_FragCoord.xy - depthViewport.xy) / depthViewport.zw;
    float zNdc = 2.0 * texture2D(opaqueDepth, uv).r - 1.0;
    float n = depthPlanes.x, f = depthPlanes.y;
    float sceneDistance = 2.0 * n * f / (f + n - zNdc * (f - n));
    float behind = sceneDistance - smokeDistance;
    if (behind < -0.012) discard;
    float depthFade = clamp(behind / 0.05, 0.0, 1.0);
    vec2 q = vec2(smokeWorld.x * 1.1 + smokeWorld.z * 0.7, smokeWorld.y * 1.35 + smokeWorld.z * 0.9);
    float wisp = fbm(q * 2.6 + vec2(smokeTime * 0.55, -smokeTime * 0.31));
    float fine = fbm(q * 7.0 - vec2(smokeTime * 0.8, smokeTime * 0.4));
    float detail = smoothstep(0.20, 0.80, wisp * 0.85 + fine * 0.15);
    float height = clamp(smokeWorldZ / 2.2, 0.0, 1.0);
    float light = 0.50 + 0.30 * height + 0.28 * detail;
    vec3 cool = vec3(0.68, 0.75, 0.84);
    vec3 warm = vec3(1.0, 0.99, 0.96);
    vec3 tint = mix(cool, warm, clamp(light, 0.0, 1.0));
    float texture = mix(0.55 + 0.45 * detail, 0.28 + 0.42 * detail, smokeData.w);
    float alpha = min(0.92, smokeData.z * 3.0 * mask * depthFade * texture);
    float edge = smoothstep(0.15, 0.95, radius);
    alpha *= 1.0 - 0.12 * edge;
    gl_FragColor = vec4(tint * alpha, alpha);
}
)";
        const GLuint vs = f->glCreateShader(GL_VERTEX_SHADER), fs = f->glCreateShader(GL_FRAGMENT_SHADER);
        const auto compile = [&](GLuint shader, const char* text) {
            if (!shader)
                return false;
            f->glShaderSource(shader, 1, &text, nullptr);
            f->glCompileShader(shader);
            GLint ok = 0, length = 0;
            f->glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
            f->glGetShaderiv(shader, GL_INFO_LOG_LENGTH, &length);
            if (length > 1) {
                QByteArray log(length, '\0');
                f->glGetShaderInfoLog(shader, length, nullptr, log.data());
                shaderLog += QString::fromUtf8(log.constData());
            }
            return ok != 0;
        };
        const bool vertexOk = compile(vs, vertexSource);
        const bool fragmentOk = compile(fs, badShader ? "#version 120\nintentional_invalid_shader\n" : badLink ? "#version 120\nvarying vec3 smokeDistance; void main(){gl_FragColor=vec4(smokeDistance,1.0);}"
                                                                                                               : fragmentSource);
        GLint linked = 0;
        if (vertexOk && fragmentOk) {
            program = f->glCreateProgram();
            if (program) {
                ++creates;
                f->glAttachShader(program, vs);
                f->glAttachShader(program, fs);
                f->glLinkProgram(program);
                GLint length = 0;
                f->glGetProgramiv(program, GL_LINK_STATUS, &linked);
                f->glGetProgramiv(program, GL_INFO_LOG_LENGTH, &length);
                if (length > 1) {
                    QByteArray log(length, '\0');
                    f->glGetProgramInfoLog(program, length, nullptr, log.data());
                    shaderLog += QString::fromUtf8(log.constData());
                }
            }
        }
        if (vs)
            f->glDeleteShader(vs);
        if (fs)
            f->glDeleteShader(fs);
        if (!linked) {
            reason = QStringLiteral("Smoke GLSL120 compile/link failed");
            fallback = true;
            release();
            return false;
        }
        GLint previous = 0;
        glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &previous);
        f->glGenBuffers(1, &vbo);
        if (vbo) {
            ++creates;
            f->glBindBuffer(GL_ARRAY_BUFFER, vbo);
            f->glBufferData(GL_ARRAY_BUFFER, 32768 * sizeof(Vertex), nullptr, GL_DYNAMIC_DRAW);
        }
        f->glBindBuffer(GL_ARRAY_BUFFER, previous);
        const GLenum error = glGetError();
        if (!vbo || error != GL_NO_ERROR) {
            glError = error;
            reason = QStringLiteral("Smoke VBO allocation failed: %1").arg(error);
            fallback = true;
            release();
            return false;
        }
        vertices.reserve(32768);
        upload.reserve(32768);
        quadIds.reserve(8192);
        return true;
    }

    bool captureDepth(int failure) {
        depthValid = false;
        auto* f = owner->functions();
        glGetIntegerv(GL_VIEWPORT, viewport);
        glGetIntegerv(GL_SAMPLES, &samples);
        const bool resized = attachmentWidth != viewport[2] || attachmentHeight != viewport[3];
        const auto fail = [&](const QString& message) {
            reason = message;
            fallback = true;
            release();
            return false;
        };
        if (resized) {
            releaseDepth();
            if (failure == 4)
                return fail(QStringLiteral("Smoke depth resize failed (QA injection)"));
        }
        if (viewport[2] <= 0 || viewport[3] <= 0)
            return fail(QStringLiteral("Smoke depth viewport is empty"));
        f->glActiveTexture(GL_TEXTURE0);
        if (!depthTexture) {
            if (failure == 1)
                return fail(QStringLiteral("Smoke depth texture creation failed (QA injection)"));
            glGenTextures(1, &depthTexture);
            if (!depthTexture)
                return fail(QStringLiteral("Smoke depth texture creation failed"));
            ++creates;
            glBindTexture(GL_TEXTURE_2D, depthTexture);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_COMPARE_MODE, GL_NONE);
            glTexImage2D(GL_TEXTURE_2D, 0, GL_DEPTH24_STENCIL8, viewport[2], viewport[3], 0,
                         GL_DEPTH_STENCIL, GL_UNSIGNED_INT_24_8, nullptr);
            GLint w = 0, h = 0, format = 0;
            glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_WIDTH, &w);
            glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_HEIGHT, &h);
            glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_INTERNAL_FORMAT, &format);
            if (glGetError() != GL_NO_ERROR || w != viewport[2] || h != viewport[3] || format != GL_DEPTH24_STENCIL8)
                return fail(QStringLiteral("Smoke depth texture allocation/format failed"));
            attachmentWidth = w;
            attachmentHeight = h;
            if (failure == 2)
                return fail(QStringLiteral("Smoke depth FBO creation failed (QA injection)"));
            f->glGenFramebuffers(1, &depthFbo);
            if (!depthFbo)
                return fail(QStringLiteral("Smoke depth FBO creation failed"));
            ++creates;
        }
        GLint source = 0;
        glGetIntegerv(GL_FRAMEBUFFER_BINDING, &source);
        f->glBindFramebuffer(GL_FRAMEBUFFER, depthFbo);
        f->glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_TEXTURE_2D, depthTexture, 0);
        glDrawBuffer(GL_NONE);
        glReadBuffer(GL_NONE);
        const bool complete = f->glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;
        f->glBindFramebuffer(GL_FRAMEBUFFER, source);
        if (!complete)
            return fail(QStringLiteral("Smoke depth FBO is incomplete"));
        if (failure == 3)
            return fail(QStringLiteral("Smoke depth resolve failed (QA injection)"));
        glBindTexture(GL_TEXTURE_2D, depthTexture);
        if (samples > 0) {
            if (!QOpenGLFramebufferObject::hasOpenGLFramebufferBlit())
                return fail(QStringLiteral("Smoke MSAA depth resolve is unavailable"));
            f->glBindFramebuffer(GL_READ_FRAMEBUFFER, source);
            f->glBindFramebuffer(GL_DRAW_FRAMEBUFFER, depthFbo);
            owner->extraFunctions()->glBlitFramebuffer(viewport[0], viewport[1], viewport[0] + viewport[2], viewport[1] + viewport[3],
                                                       0, 0, attachmentWidth, attachmentHeight, GL_DEPTH_BUFFER_BIT, GL_NEAREST);
            f->glBindFramebuffer(GL_FRAMEBUFFER, source);
        } else
            glCopyTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, viewport[0], viewport[1], viewport[2], viewport[3]);
        const auto error = glGetError();
        if (error != GL_NO_ERROR) {
            glError = error;
            return fail(QStringLiteral("Smoke depth copy/resolve failed: %1").arg(error));
        }
        depthValid = true;
        ++depthGeneration;
        return true;
    }

    void prepareObstacles(vehicle::display::BodyProfile profile, bool internal, bool electric, bool sculpted) {
        namespace d = vehicle::display;
        // Different display bodies must invalidate the cached obstacle set.
        const d::SmokeSourceIdentity identity{profile, internal, electric, sculpted ? 2u : 1u, 1, 1};
        if (source == identity)
            return;
        source = identity;
        std::vector<d::SmokeTriangle> triangles;
        std::vector<d::SmokeBox> parts;
        const auto point = [](vehicle::studio::Vec p) { return d::Point{p.x, p.y, p.z}; };
        const auto triangle = [&](vehicle::studio::Vec a, vehicle::studio::Vec b, vehicle::studio::Vec c) {
            triangles.push_back({point(a), point(b), point(c)});
        };
        if (sculpted) {
            // Sample the same original display surfaces used by the studio body.
            // This is display collision/occlusion geometry, not a solver mesh.
            constexpr int nx = 48, nt = 18, nu = 12;
            for (int i = 0; i < nx; ++i) {
                const double x0 = -2.35 + 4.70 * i / nx, x1 = -2.35 + 4.70 * (i + 1) / nx;
                for (int j = 0; j < nt; ++j) {
                    const double t0 = -1. + 2. * j / nt, t1 = -1. + 2. * (j + 1) / nt;
                    const auto a = vehicle::studio::top(x0, t0), b = vehicle::studio::top(x1, t0);
                    const auto c = vehicle::studio::top(x1, t1), e = vehicle::studio::top(x0, t1);
                    triangle(a, b, c);
                    triangle(a, c, e);
                }
                for (double s : {-1., 1.})
                    for (int j = 0; j < nu; ++j) {
                        const double u0 = double(j) / nu, u1 = double(j + 1) / nu;
                        const auto a = vehicle::studio::side(x0, u0, s), b = vehicle::studio::side(x1, u0, s);
                        const auto c = vehicle::studio::side(x1, u1, s), e = vehicle::studio::side(x0, u1, s);
                        triangle(a, b, c);
                        triangle(a, c, e);
                    }
            }
            for (double x : {-2.35, 2.35})
                for (int i = 0; i < nt; ++i)
                    for (int j = 0; j < nu; ++j) {
                        const double u0 = double(j) / nu, u1 = double(j + 1) / nu;
                        const double t0 = -1. + 2. * i / nt, t1 = -1. + 2. * (i + 1) / nt;
                        const auto a = vehicle::studio::endFace(x, u0, t0), b = vehicle::studio::endFace(x, u1, t0);
                        const auto c = vehicle::studio::endFace(x, u1, t1), e = vehicle::studio::endFace(x, u0, t1);
                        triangle(a, b, c);
                        triangle(a, c, e);
                    }
            const auto box = [&](d::Point center, d::Point half) { parts.push_back({center - half, center + half}); };
            for (double x : {-wheelX, wheelX})
                for (double side : {-1., 1.})
                    box({x, side * vehicle::studio::wheelY, wheelZ}, {.40, .18, .36});
            const double track = vehicle::studio::wheelY;
            for (double side : {-1., 1.}) {
                box({.62, side * 1.03, 1.02}, {.13, .10, .065});
                box({.68, side * .90, .98}, {.065, .11, .055});
            }
            (void)track;
        } else {
#if VEHICLE_INTERNAL_ORIGINAL_BODY
            const auto& shell = internal ? shellGeometry() : neutralShellGeometry(profile);
#else
            const auto& shell = neutralShellGeometry(profile);
#endif
            triangles.reserve(shell.size() * 2);
            for (const auto& face : shell) {
                const auto p = [&](int i) { const auto& q = face.vertices[i].position; return d::Point{q[0], q[1], q[2]}; };
                triangles.push_back({p(0), p(1), p(2)});
                triangles.push_back({p(0), p(2), p(3)});
            }
            const auto box = [&](d::Point center, d::Point half) { parts.push_back({center - half, center + half}); };
            const double track = internal ? wheelY : d::neutralWheelY;
            double radius = .351, halfWidth = .17;
            for (const auto& section : d::wheelProfile) {
                radius = std::max(radius, section[0]);
                halfWidth = std::max(halfWidth, std::abs(section[1]));
            }
            for (double x : {-wheelX, wheelX})
                for (double side : {-1., 1.})
                    box({x, side * track, wheelZ}, x > 0 ? d::Point{std::hypot(radius, halfWidth), std::hypot(radius, halfWidth), radius}
                                                         : d::Point{radius, halfWidth, radius});
            for (double side : {-1., 1.}) {
                box({.62, side * 1.115, 1.11}, internal ? d::Point{.15, .145, .07} : d::Point{.135, .11, .065});
                box({.68, side * .975, 1.07}, {.065, .14, .055});
            }
            if (!internal && profile == d::BodyProfile::Track)
                for (const auto& trim : d::trackTrimBoxes())
                    box(trim.center, trim.halfSize);
        }
        obstacles = d::buildSmokeObstacles(triangles, parts, identity);
    }

    void expand(const vehicle::display::SmokeGeometry& geometry) {
        vertices.clear();
        quadIds.clear();
        GLdouble model[16];
        glGetDoublev(GL_MODELVIEW_MATRIX, model);
        const Vec right = unit({model[0], model[4], model[8]});
        const Vec up = unit({model[1], model[5], model[9]});
        const Vec view = unit({model[2], model[6], model[10]});
        const auto point = [](const auto& s) { return Vec{s.center.x, s.center.y, s.center.z}; };

        const std::size_t puffCount = geometry.puffs.size();

        // Dense white smoke: wider, softer traces that remain inside the already
        // validated support radius; no centre/phase/path change.
        const auto wakeFraction = [](const auto& sample, bool puff) {
            return std::clamp((sample.halfWidthM - (puff ? .04 : .015)) / (puff ? .06 : .025), 0., 1.);
        };
        const auto widthFactor = [&](const auto& sample, bool puff) {
            return (puff ? .95 + .40 * wakeFraction(sample, puff) : 1.25 + .95 * wakeFraction(sample, puff)) *
                   (.94 + .03 * (sample.nozzle / 9));
        };
        const auto opacity = [&](const auto& sample, bool puff) {
            const double wake = wakeFraction(sample, puff);
            const double row = .90 + .07 * (sample.nozzle / 9) + .025 * (sample.nozzle % 4);
            const auto smooth = [](double t) {
                t = std::clamp(t, 0., 1.);
                return t * t * (3. - 2. * t);
            };
            // Spatial fades in flow coordinates work for reverse and crosswind
            // too. Every layer shares them; no detached downstream emitter.
            const double boundary = smooth((sample.uM - vehicle::display::smokeInletM) / 1.4) *
                                    smooth((vehicle::display::smokeOutletM - sample.uM) / 2.4);
            return sample.opacity * row * boundary * (puff ? .55 + .45 * wake : 1.35 - .15 * wake);
        };
        const auto alongFade = [](std::size_t index, std::size_t count) {
            const double t = count <= 1 ? 1. : static_cast<double>(index) / static_cast<double>(count - 1);
            const double head = std::min(1., t / .04);
            const double tail = .70 + .30 * (1. - t);
            return head * tail;
        };
        const auto append = [&](Vec p, float u, float v, double alpha, bool puff) {
            vertices.push_back({static_cast<float>(p.x), static_cast<float>(p.y), static_cast<float>(p.z), u, v,
                                static_cast<float>(alpha), puff ? 1.f : 0.f});
        };
        const auto quad = [&](Vec a, Vec b, Vec c, Vec d, double alphaA, double alphaB, bool puff, std::uint64_t id) {
            append(a, -1, -1, alphaA, puff);
            append(b, -1, 1, alphaA, puff);
            append(c, 1, 1, alphaB, puff);
            append(a, -1, -1, alphaA, puff);
            append(c, 1, 1, alphaB, puff);
            append(d, 1, -1, alphaB, puff);
            quadIds.push_back(id);
        };
        for (const auto& ribbon : geometry.ribbons) {
            const auto spread = [&](std::size_t i) {
                const auto first = ribbon.first, last = first + ribbon.count - 1;
                const Vec tangent = unit(point(geometry.samples[std::min(i + 1, last)]) - point(geometry.samples[i == first ? i : i - 1]));
                Vec side = cross(view, tangent);
                if (dot(side, side) < 1e-12)
                    side = up - tangent * dot(up, tangent);
                if (dot(side, side) < 1e-12)
                    side = right - tangent * dot(right, tangent);
                return unit(side) * (geometry.samples[i].halfWidthM * widthFactor(geometry.samples[i], false));
            };
            for (std::size_t i = ribbon.first + 1; i < ribbon.first + ribbon.count; ++i) {
                const auto& a = geometry.samples[i - 1];
                const auto& b = geometry.samples[i];
                const auto sa = spread(i - 1), sb = spread(i);
                const auto fa = alongFade(i - 1 - ribbon.first, ribbon.count);
                const auto fb = alongFade(i - ribbon.first, ribbon.count);
                quad(point(a) - sa, point(a) + sa, point(b) + sb, point(b) - sb,
                     opacity(a, false) * fa, opacity(b, false) * fb, false, a.stableId);
            }
            // Wide soft volumetric shell around the tested stream tube.
            const std::uint64_t shellSeed = geometry.samples[ribbon.first].stableId;
            const double ox = (static_cast<double>((shellSeed >> 5) & 15) / 15. - .5) * .05;
            const double oy = (static_cast<double>((shellSeed >> 9) & 15) / 15. - .5) * .04;
            const Vec shellOffset = right * ox + up * oy;
            const auto shellSpread = [&](std::size_t i) { return spread(i) * 2.15; };
            for (std::size_t i = ribbon.first + 1; i < ribbon.first + ribbon.count; ++i) {
                const auto& a = geometry.samples[i - 1];
                const auto& b = geometry.samples[i];
                const auto sa = shellSpread(i - 1), sb = shellSpread(i);
                const auto fa = alongFade(i - 1 - ribbon.first, ribbon.count);
                const auto fb = alongFade(i - ribbon.first, ribbon.count);
                quad(point(a) + shellOffset - sa, point(a) + shellOffset + sa, point(b) + shellOffset + sb,
                     point(b) + shellOffset - sb, opacity(a, false) * fa * .30, opacity(b, false) * fb * .30, false,
                     a.stableId ^ (std::uint64_t{1} << 60));
            }
        }
        for (std::size_t i = 0; i < puffCount; ++i) {
            const auto& puff = geometry.puffs[i];
            const double halfWidth = puff.halfWidthM * widthFactor(puff, true);
            const Vec center = point(puff), r = right * halfWidth, u = up * halfWidth;
            quad(center - r - u, center - r + u, center + r + u, center + r - u,
                 opacity(puff, true), opacity(puff, true), true, puff.stableId);
            // Large, very soft halo: overlaps neighbours into a volumetric billow.
            const double halo = halfWidth * 2.6;
            const Vec hr = right * halo, hu = up * halo;
            const std::uint64_t haloId = puff.stableId ^ (std::uint64_t{1} << 61);
            quad(center - hr - hu, center - hr + hu, center + hr + hu, center + hr - hu,
                 opacity(puff, true) * .22, opacity(puff, true) * .22, true, haloId);
        }
    }
};

namespace {
std::vector<GLint> smokeGLState(QOpenGLFunctions_2_1* f) {
    std::vector<GLint> state;
    for (GLenum name : {GL_CURRENT_PROGRAM, GL_ARRAY_BUFFER_BINDING, GL_ELEMENT_ARRAY_BUFFER_BINDING,
                        GL_ACTIVE_TEXTURE, GL_CLIENT_ACTIVE_TEXTURE, GL_FRAMEBUFFER_BINDING, GL_TEXTURE_BINDING_2D,
                        GL_BLEND_SRC_RGB, GL_BLEND_DST_RGB, GL_BLEND_SRC_ALPHA, GL_BLEND_DST_ALPHA,
                        GL_BLEND_EQUATION_RGB, GL_BLEND_EQUATION_ALPHA, GL_DEPTH_FUNC, GL_DEPTH_WRITEMASK,
                        GL_VERTEX_ARRAY_SIZE, GL_VERTEX_ARRAY_TYPE, GL_VERTEX_ARRAY_STRIDE, GL_VERTEX_ARRAY_BUFFER_BINDING,
                        GL_TEXTURE_COORD_ARRAY_SIZE, GL_TEXTURE_COORD_ARRAY_TYPE, GL_TEXTURE_COORD_ARRAY_STRIDE,
                        GL_TEXTURE_COORD_ARRAY_BUFFER_BINDING}) {
        GLint value = 0;
        glGetIntegerv(name, &value);
        state.push_back(value);
    }
    for (GLenum name : {GL_BLEND, GL_DEPTH_TEST, GL_LIGHTING, GL_FOG, GL_CULL_FACE, GL_ALPHA_TEST, GL_SCISSOR_TEST,
                        GL_TEXTURE_2D, GL_VERTEX_ARRAY, GL_NORMAL_ARRAY, GL_COLOR_ARRAY, GL_TEXTURE_COORD_ARRAY})
        state.push_back(glIsEnabled(name));
    for (GLenum name : {GL_VIEWPORT, GL_SCISSOR_BOX, GL_COLOR_WRITEMASK}) {
        GLint value[4];
        glGetIntegerv(name, value);
        state.insert(state.end(), value, value + 4);
    }
    for (GLenum name : {GL_VERTEX_ARRAY_POINTER, GL_TEXTURE_COORD_ARRAY_POINTER}) {
        void* pointer = nullptr;
        f->glGetPointerv(name, &pointer);
        const auto value = reinterpret_cast<std::uintptr_t>(pointer);
        state.push_back(static_cast<GLint>(value));
        state.push_back(static_cast<GLint>(value >> 32));
    }
    return state;
}
} // namespace

bool VehicleScene::drawSmoke(const vehicle::display::FlowInput& flow) {
    auto& r = *smoke_;
    if (!r.program || !r.vbo) {
        GLint viewport[4];
        glGetIntegerv(GL_VIEWPORT, viewport);
        if (qaBadShader_ || qaBadLink_ || qaDepthFailure_ ||
            (viewport[2] == r.viewport[2] && viewport[3] == r.viewport[3]) || !r.initialize(context(), false))
            return false;
    }
    r.prepareObstacles(bodyProfile, !neutralBody, electric, sculptedBody);
    r.smokeTimeS = static_cast<float>(flow.timeS);
    const auto& geometry = r.cache.generate(flow, r.obstacles);
    r.inputCurrent = geometry.identity && geometry.identity->input == flow;
    r.vertices.clear();
    r.quadIds.clear();
    if (geometry.status != vehicle::display::SmokeStatus::Ready) {
        r.reason = QStringLiteral("Smoke geometry status=%1 reason=%2").arg(static_cast<int>(geometry.status)).arg(static_cast<int>(geometry.reason));
        return false;
    }
    r.expand(geometry);
    auto* f = QOpenGLVersionFunctionsFactory::get<QOpenGLFunctions_2_1>(context());
    if (!f || r.vertices.size() > 32768) {
        r.reason = QStringLiteral("Smoke compatibility functions or vertex budget unavailable");
        r.fallback = true;
        r.release();
        return false;
    }
    const auto before = r.diagnostic ? smokeGLState(f) : std::vector<GLint>{};
    bool captured = false;
    GLenum error = GL_NO_ERROR;
    {
        SmokeGLScope scope(f);
        captured = r.captureDepth(qaDepthFailure_);
        if (captured) {
            GLdouble model[16];
            glGetDoublev(GL_MODELVIEW_MATRIX, model);
            const auto distance = [&](Vec p) { return -(model[2] * p.x + model[6] * p.y + model[10] * p.z + model[14]); };
            r.queue.clear();
            r.upload.clear();
#if VEHICLE_INTERNAL_ORIGINAL_BODY
            const auto& faces = neutralBody ? neutralShellGeometry(bodyProfile) : shellGeometry();
#else
            const auto& faces = neutralShellGeometry(bodyProfile);
#endif
            for (std::size_t i = 0; i < faces.size(); ++i)
                if (!sculptedBody && !smokeOnly && (showStructure || faces[i].window))
                    r.queue.push_back({distance(faces[i].center), i, &faces[i], 0, faces[i].window ? 1 : 2});
            for (std::size_t i = 0; i < r.quadIds.size(); ++i) {
                Vec center{};
                for (int corner : {0, 1, 2, 5}) {
                    const auto& v = r.vertices[6 * i + corner];
                    center = center + Vec{v.x, v.y, v.z} * .25;
                }
                r.queue.push_back({distance(center), r.quadIds[i] | (std::uint64_t{1} << 63), nullptr, 6 * i, 0});
            }
            const auto farther = [](const auto& a, const auto& b) {
                return a.distance == b.distance ? a.id < b.id : a.distance > b.distance;
            };
            std::sort(r.queue.begin(), r.queue.end(), farther);
            r.queueSorted = r.queue.size() <= r.queueLimit && std::is_sorted(r.queue.begin(), r.queue.end(), farther);
            for (auto& item : r.queue)
                if (item.material == 0) {
                    const auto offset = item.offset;
                    item.offset = r.upload.size();
                    r.upload.insert(r.upload.end(), r.vertices.begin() + offset, r.vertices.begin() + offset + 6);
                }
            f->glActiveTexture(GL_TEXTURE0);
            f->glClientActiveTexture(GL_TEXTURE0);
            glDisable(GL_TEXTURE_2D);
            f->glBindBuffer(GL_ARRAY_BUFFER, r.vbo);
            f->glBufferSubData(GL_ARRAY_BUFFER, 0, r.upload.size() * sizeof(SmokeRenderResources::Vertex), r.upload.data());
            glDisable(GL_FOG);
            glDisable(GL_CULL_FACE);
            glDisable(GL_ALPHA_TEST);
            glDisable(GL_SCISSOR_TEST);
            glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
            glEnable(GL_BLEND);
            f->glBlendEquation(GL_FUNC_ADD);
            glEnable(GL_DEPTH_TEST);
            glDepthFunc(GL_LEQUAL);
            glDepthMask(GL_FALSE);
            glEnableClientState(GL_VERTEX_ARRAY);
            glEnableClientState(GL_TEXTURE_COORD_ARRAY);
            glVertexPointer(3, GL_FLOAT, sizeof(SmokeRenderResources::Vertex), nullptr);
            glTexCoordPointer(4, GL_FLOAT, sizeof(SmokeRenderResources::Vertex), reinterpret_cast<void*>(offsetof(SmokeRenderResources::Vertex, u)));
            r.batches = r.materialTransitions = 0;
            for (std::size_t first = 0; first < r.queue.size();) {
                auto last = first + 1;
                while (last < r.queue.size() && r.queue[last].material == r.queue[first].material)
                    ++last;
                ++r.batches;
                if (first)
                    ++r.materialTransitions;
                if (r.queue[first].material == 0) {
                    f->glUseProgram(r.program);
                    glDisable(GL_LIGHTING);
                    glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
                    glBindTexture(GL_TEXTURE_2D, r.depthTexture);
                    f->glUniform1i(f->glGetUniformLocation(r.program, "opaqueDepth"), 0);
                    f->glUniform4f(f->glGetUniformLocation(r.program, "depthViewport"), r.viewport[0], r.viewport[1], r.viewport[2], r.viewport[3]);
                    f->glUniform2f(f->glGetUniformLocation(r.program, "depthPlanes"), sceneNearPlane, sceneFarPlane);
                    f->glUniform1f(f->glGetUniformLocation(r.program, "smokeTime"), r.smokeTimeS);
                    glDrawArrays(GL_TRIANGLES, static_cast<GLint>(r.queue[first].offset), static_cast<GLsizei>((last - first) * 6));
                } else {
                    f->glUseProgram(0);
                    glEnable(GL_LIGHTING);
                    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
                    Color c = r.queue[first].material == 1 ? glass : blue;
                    c.a = showStructure ? (r.queue[first].material == 1 ? .045f : .085f) : (neutralBody ? .78f : .36f);
                    material(c, showStructure ? 64 : 108);
                    glBegin(GL_QUADS);
                    for (auto i = first; i < last; ++i)
                        for (const auto& v : r.queue[i].face->vertices) {
                            glNormal3fv(v.normal);
                            glVertex3fv(v.position);
                        }
                    glEnd();
                }
                first = last;
            }
            error = glGetError();
        }
    }
    if (r.diagnostic)
        r.stateRestored = r.stateRestored && before == smokeGLState(f);
    if (!captured)
        return false;
    if (error != GL_NO_ERROR) {
        r.glError = error;
        r.reason = QStringLiteral("Smoke VBO draw failed: %1").arg(error);
        r.fallback = true;
        r.release();
        return false;
    }
    r.enhanced = true;
    r.enhancedDraws = 1;
    r.fallback = false;
    r.reason.clear();
    return true;
}

struct VehicleScene::GpuTiming {
    struct Slot {
        std::unique_ptr<QOpenGLTimerQuery> query;
        std::size_t frame = 0;
        unsigned generation = 0;
        bool pending = false;
    };
    std::array<Slot, 8> ring;
    QPointer<QOpenGLContext> owner;
    int active = -1;
    bool supported = false;
    QString reason = QStringLiteral("缺失：GPU 查询尚未初始化");
    QString vendor, renderer, version;
};

void VehicleScene::beginFrameTiming(std::size_t limit) {
    ++timingGeneration_;
    renderStartMs.clear();
    renderTimesMs.clear();
    gpuTimesMs.clear();
    frameContents.clear();
    timingLimit_ = limit;
    recordFrameTiming_ = true;
}
void VehicleScene::stopFrameTiming() {
    recordFrameTiming_ = false;
}

void VehicleScene::collectGpuTiming() {
    if (!gpuTiming_ || gpuTiming_->owner != QOpenGLContext::currentContext())
        return;
    for (auto& slot : gpuTiming_->ring) {
        if (!slot.pending || !slot.query->isResultAvailable())
            continue;
        // The availability test is mandatory: never wait for unfinished GPU work.
        const double ms = static_cast<double>(slot.query->waitForResult()) / 1e6;
        if (slot.generation == timingGeneration_ && slot.frame < gpuTimesMs.size() && std::isfinite(ms) && ms >= 0)
            gpuTimesMs[slot.frame] = ms;
        slot.pending = false;
    }
}
void VehicleScene::pollGpuTiming() {
    if (!context() || !context()->isValid() || !gpuTiming_)
        return;
    const bool wasCurrent = QOpenGLContext::currentContext() == context();
    if (!wasCurrent)
        makeCurrent();
    collectGpuTiming();
    if (!wasCurrent)
        doneCurrent();
}
void VehicleScene::beginGpuFrame(std::size_t frame) {
    if (!gpuTiming_) {
        gpuTiming_ = std::make_unique<GpuTiming>();
        auto& timing = *gpuTiming_;
        timing.owner = context();
        timing.vendor = QString::fromLatin1(reinterpret_cast<const char*>(glGetString(GL_VENDOR)));
        timing.renderer = QString::fromLatin1(reinterpret_cast<const char*>(glGetString(GL_RENDERER)));
        timing.version = QString::fromLatin1(reinterpret_cast<const char*>(glGetString(GL_VERSION)));
        const auto format = context()->format();
        const bool capability = format.majorVersion() > 3 || (format.majorVersion() == 3 && format.minorVersion() >= 3) ||
                                context()->hasExtension(QByteArrayLiteral("GL_ARB_timer_query"));
        if (qaNoGpuTiming_ || !capability) {
            timing.reason = qaNoGpuTiming_ ? QStringLiteral("缺失：QA 注入不支持 GPU 计时") : QStringLiteral("缺失：需要 OpenGL 3.3 或 ARB_timer_query");
            return;
        }
        for (auto& slot : timing.ring) {
            slot.query = std::make_unique<QOpenGLTimerQuery>();
            if (!slot.query->create()) {
                for (auto& created : timing.ring)
                    created.query.reset(); // Same current context owns every query.
                timing.reason = QStringLiteral("缺失：GPU 查询创建失败");
                return;
            }
        }
        timing.supported = true;
        timing.reason.clear();
    }
    auto& timing = *gpuTiming_;
    if (!timing.supported || timing.owner != QOpenGLContext::currentContext())
        return;
    collectGpuTiming();
    for (std::size_t i = 0; i < timing.ring.size(); ++i) {
        auto& slot = timing.ring[i];
        if (slot.pending)
            continue;
        slot.frame = frame;
        slot.generation = timingGeneration_;
        slot.query->begin();
        timing.active = static_cast<int>(i);
        return;
    }
    // All eight slots are busy. Keep the CPU sample and a null GPU sample.
}
void VehicleScene::endGpuFrame() {
    if (!gpuTiming_ || gpuTiming_->active < 0)
        return;
    auto& slot = gpuTiming_->ring[static_cast<std::size_t>(gpuTiming_->active)];
    slot.query->end();
    slot.pending = true;
    gpuTiming_->active = -1;
}
QJsonObject VehicleScene::frameTimingInfo() const {
    const auto resolved = std::count_if(gpuTimesMs.begin(), gpuTimesMs.end(), [](auto value) { return value.has_value(); });
    int pending = 0;
    if (gpuTiming_)
        for (const auto& slot : gpuTiming_->ring)
            pending += slot.pending && slot.generation == timingGeneration_;
    return {{"supported", gpuTiming_ && gpuTiming_->supported},
            {"reason", gpuTiming_ ? gpuTiming_->reason : QStringLiteral("缺失：未初始化或上下文已释放")},
            {"samples", static_cast<int>(gpuTimesMs.size())},
            {"resolved", static_cast<int>(resolved)},
            {"missing", static_cast<int>(gpuTimesMs.size() - resolved)},
            {"pending", pending},
            {"ring_capacity", 8},
            {"gl_vendor", gpuTiming_ ? gpuTiming_->vendor : QString{}},
            {"gl_renderer", gpuTiming_ ? gpuTiming_->renderer : QString{}},
            {"gl_version", gpuTiming_ ? gpuTiming_->version : QString{}},
            {"scope", "GPU OpenGL commands inside paintGL; excludes child HUD/composition/present/OS input"}};
}

namespace {
QString partText(std::string_view text) {
    return QString::fromUtf8(text.data(), static_cast<qsizetype>(text.size()));
}
QJsonArray partVector(const std::array<double, 3>& p) {
    return {p[0], p[1], p[2]};
}
std::pair<QString, QString> hotspotPart(const QString& id) {
    if (id == "front-axle")
        return {"wheels", "FL"};
    if (id == "rear-axle")
        return {"wheels", "RL"};
    if (id == "ev-drive")
        return {"engine", {}};
    if (id == "aero")
        return {"aeroTrim", {}};
    return {id, {}};
}
} // namespace

void VehicleScene::configureDisplayParts() {
    if (!glReady_)
        return;
    const bool awd = extendedState && extendedState->gearIndexApplicable;
    const double steerRad = extendedState && std::isfinite(extendedState->steerAngleRad) ? extendedState->steerAngleRad : 0.;
    if (configuredProfile_ == static_cast<int>(bodyProfile) && configuredElectric_ == electric &&
        configuredNeutral_ == neutralBody && configuredAwd_ == awd && configuredSteerRad_ == steerRad)
        return;
    using C = RenderCache;
    auto& cache = *renderCache_;
    const C::List lists[]{C::profileBody(bodyProfile), C::profileBody(bodyProfile), C::Wheel,
                          electric ? C::EvEngine : C::IceEngine,
                          electric ? C::EvDrivetrain : awd ? C::AwdDrivetrain
                                                           : C::RwdDrivetrain,
                          C::Suspension, C::profileTrim(bodyProfile, electric), C::Cabin};
    for (std::size_t i = 2; i < 8; ++i)
        if (!cache.capture(lists[i])) {
            partDiagnostic_ = QStringLiteral("真实绘制边界读取失败；部件分析不可用");
            return;
        }
    if (!cache.capture(C::Caliper)) {
        partDiagnostic_ = QStringLiteral("Caliper drawing boundary capture failed");
        return;
    }
    cache.shellBoundaries(neutralBody, bodyProfile);
    cache.partBoundaries[0] = cache.bodyBoundary;
    cache.partBoundaries[1] = cache.glassBoundary;
    const double scaleY = neutralBody ? vehicle::display::neutralWheelY / wheelY : 1.;
    for (std::size_t i = 2; i < 8; ++i) {
        auto boundary = cache.boundaries[lists[i]];
        if (i == 3 || i == 4 || i == 5) {
            boundary.lo.y *= scaleY;
            boundary.hi.y *= scaleY;
            for (auto& triangle : boundary.triangles)
                for (auto& p : triangle)
                    p.y *= scaleY;
        }
        cache.partBoundaries[i] = std::move(boundary);
    }
    // Calipers belong to suspension, including their knuckle steering, but
    // never tire rolling. Their local geometry is not scaled with the track.
    auto& suspension = cache.partBoundaries[5];
    cache.suspensionArmTriangles = suspension.triangles.size();
    for (std::size_t axle = 0; axle < 2; ++axle)
        for (double side : {-1., 1.}) {
            const auto pose = *vehicle::display::PartTransform::make({}, {axle ? -wheelX : wheelX, side * (neutralBody ? vehicle::display::neutralWheelY : wheelY), wheelZ}, 2, axle ? 0. : steerRad);
            const auto& caliper = cache.boundaries[C::Caliper];
            const auto count = suspension.vertices;
            for (double x : {caliper.lo.x, caliper.hi.x})
                for (double y : {caliper.lo.y, caliper.hi.y})
                    for (double z : {caliper.lo.z, caliper.hi.z}) {
                        const auto p = pose.point({x, y, z});
                        suspension.add({p[0], p[1], p[2]});
                    }
            suspension.vertices = count + caliper.vertices;
            for (const auto& triangle : caliper.triangles) {
                std::array<Vec, 3> posed;
                for (int i = 0; i < 3; ++i) {
                    const auto p = pose.point({triangle[i].x, triangle[i].y, triangle[i].z});
                    posed[i] = {p[0], p[1], p[2]};
                }
                suspension.triangles.push_back(posed);
            }
        }
    for (std::size_t i = 0; i < 8; ++i) {
        auto p = cache.partBoundaries[i].pivot();
        if (i == 2)
            p = {0, 0, wheelZ};
        displayParts_.configure(vehicle::display::DisplayParts::canonicalIds[i], {p.x, p.y, p.z}, true);
    }
    const double track = neutralBody ? vehicle::display::neutralWheelY : wheelY;
    for (std::size_t i = 0; i < 4; ++i)
        displayParts_.configure("wheels", {i < 2 ? wheelX : -wheelX, i % 2 == 0 ? track : -track, wheelZ}, true, {},
                                vehicle::display::DisplayParts::wheelIds[i]);
    configuredElectric_ = electric;
    configuredNeutral_ = neutralBody;
    configuredAwd_ = awd;
    configuredSteerRad_ = steerRad;
    configuredProfile_ = static_cast<int>(bodyProfile);
    partDiagnostic_.clear();
}

bool VehicleScene::displayDisplaced() const {
    if (!partsActive_)
        return explodedView && explodeFraction > 1e-6;
    return std::any_of(displayParts_.entries().begin(), displayParts_.entries().end(), [](const auto& p) {
        return p.progress > 1e-9 || p.spinEnabled || (p.canonicalPart != "wheels" && p.spinAngleRad != 0);
    });
}

void VehicleScene::syncLegacyDisplayEdits() {
    // Widgets still publish these fields directly. Read them before the timer
    // can overwrite a legacy edit as well as before a paint consumes it.
    if (partsActive_ && (explodedView != publishedExploded_ || explodeFraction != publishedExplodeFraction_)) {
        clearDisplayFocus(false);
        displayParts_.reset();
        partsActive_ = false;
    }
}

vehicle::display::PartTransform VehicleScene::partTransform(const QString& id, const QString& instance) const {
    if (partsActive_) {
        if (const auto transform = displayParts_.transform(id.toStdString(), instance.toStdString()))
            return *transform;
    }
    const double e = explodedView ? std::clamp(explodeFraction, 0., 1.) : 0;
    std::array<double, 3> offset{};
    if (id == "body" || id == "aeroTrim")
        offset = {0, 0, .55 * e};
    if (id == "cabin" || id == "interior")
        offset = {-.30 * e, 0, 1.05 * e};
    if (id == "wheels")
        offset = {instance.startsWith('F') ? .10 * e : -.10 * e, .42 * e, 0};
    return *vehicle::display::PartTransform::make({}, offset, 2, 0);
}

double VehicleScene::sourceWheelAngle(const QString& instance) const {
    const auto& s = extendedState ? extendedState->motion : state;
    // Preserve the original invalid-motion rendering policy across all consumers.
    const bool valid = std::isfinite(s.timeS) && s.timeS >= 0 && std::isfinite(s.positionM) && std::isfinite(s.speedMps) &&
                       std::isfinite(s.roadAngleRad) && std::isfinite(s.roadGrade) && std::isfinite(s.wheelAngleRad) &&
                       (!extendedState || (std::isfinite(extendedState->axles[0].wheelAngleRad) && std::isfinite(extendedState->axles[1].wheelAngleRad)));
    return valid ? (extendedState ? extendedState->axles[instance.startsWith('F') ? 0 : 1].wheelAngleRad : s.wheelAngleRad) : 0;
}

std::array<double, 3> VehicleScene::displayPoint(const std::array<double, 3>& point, const QString& id, const QString& instance) const {
    auto source = point;
    if (partsActive_ && id == "wheels" && !instance.isEmpty()) {
        const auto* p = displayParts_.part("wheels", instance.toStdString());
        if (!p->spinEnabled)
            source = vehicle::display::PartTransform::make(p->pivot, {}, 1, sourceWheelAngle(instance))->point(source);
        if (instance.startsWith('F') && extendedState && std::isfinite(extendedState->steerAngleRad))
            source = vehicle::display::PartTransform::make(p->pivot, {}, 2, extendedState->steerAngleRad)->point(source);
    }
    return id.isEmpty() ? source : partTransform(id, instance).point(source);
}

std::vector<vehicle::display::PartVector> VehicleScene::displayBoundsCorners(const QString& id, const QString& instance) const {
    const auto ids = vehicle::display::DisplayParts::canonicalIds;
    const auto it = std::find(ids.begin(), ids.end(), id.toStdString());
    if (it == ids.end())
        return {};
    const auto& b = renderCache_->partBoundaries[static_cast<std::size_t>(it - ids.begin())];
    std::vector<vehicle::display::PartVector> result;
    if (!b.vertices)
        return result;
    const auto append = [&](const QString& child) {
        const auto* p = displayParts_.part(id.toStdString(), child.toStdString());
        const Vec center = id == "wheels" ? Vec{p->pivot[0], p->pivot[1], p->pivot[2]} : Vec{};
        for (double x : {b.lo.x, b.hi.x})
            for (double y : {b.lo.y, b.hi.y})
                for (double z : {b.lo.z, b.hi.z})
                    result.push_back(displayPoint({x + center.x, y + center.y, z + center.z}, id, child));
    };
    if (id == "wheels" && instance.isEmpty())
        for (auto child : vehicle::display::DisplayParts::wheelIds)
            append(partText(child));
    else
        append(instance);
    return result;
}

void VehicleScene::wakeDisplayClock() {
    if (!displayTimer_) {
        displayTimer_ = new QTimer(this);
        displayTimer_->setInterval(33);
        displayTimer_->setTimerType(Qt::PreciseTimer);
        connect(displayTimer_, &QTimer::timeout, this, [this] {
            const auto now = std::chrono::steady_clock::now();
            const double dt = std::chrono::duration<double>(now - displayLast_).count();
            displayLast_ = now;
            advanceDisplayParts(dt);
        });
    }
    if (!displayTimer_->isActive()) {
        displayLast_ = std::chrono::steady_clock::now();
        displayTimer_->start();
    }
}

void VehicleScene::clearDisplayFocus(bool overview) {
    const auto saved = enteringCamera_;
    enteringCamera_.reset();
    displayParts_.clear();
    cameraTarget_ = {0, 0, .72};
    focusElapsedS_ = .4;
    if (saved && !overview)
        setCameraState(*saved); // Restoration is local, never a linked-view notification.
}

void VehicleScene::focusDisplayPart() {
    if (!enteringCamera_)
        enteringCamera_ = cameraState();
    focusFrom_ = cameraState();
    focusFromTarget_ = cameraTarget_;
    focusElapsedS_ = 0;
    focusYawDeg_ = azimuthDeg_;
    if (!displayParts_.selectedInstance().empty())
        focusYawDeg_ = displayParts_.selectedInstance().ends_with('L') ? 90. : -90.;
    setTurntable(false);
    std::size_t index = 0;
    const auto ids = vehicle::display::DisplayParts::canonicalIds;
    while (index + 1 < ids.size() && ids[index] != displayParts_.selectedPart())
        ++index;
    double radius = renderCache_->partBoundaries[index].radius();
    if (index == 2 && displayParts_.selectedInstance().empty()) {
        const auto& b = renderCache_->partBoundaries[2];
        const auto hi = b.hi + Vec{wheelX, neutralBody ? vehicle::display::neutralWheelY : wheelY, 0};
        radius = std::sqrt(dot(hi, hi));
    }
    focusDistanceM_ = std::max(1.2, 2.2 * radius);
    wakeDisplayClock();
}

void VehicleScene::advanceDisplayParts(double seconds) {
    if (QThread::currentThread() != thread()) {
        qWarning("Display parts require GUI thread");
        return;
    }
    syncLegacyDisplayEdits();
    if (!displayParts_.advance(seconds)) {
        partDiagnostic_ = partText(displayParts_.diagnostic());
        return;
    }
    const double dt = std::min(seconds, .25);
    if (enteringCamera_) {
        lastProjectionValid_ = false;
        const auto* p = displayParts_.part(displayParts_.selectedPart(), displayParts_.selectedInstance());
        const auto pivot = displayPoint(p->pivot, partText(p->canonicalPart), partText(p->instance));
        focusElapsedS_ = std::min(.4, focusElapsedS_ + dt);
        const double u = focusElapsedS_ / .4;
        const double f = u < .5 ? 4 * u * u * u : 1 - std::pow(-2 * u + 2, 3) / 2;
        for (int i = 0; i < 3; ++i)
            cameraTarget_[i] = focusFromTarget_[i] + (pivot[i] - focusFromTarget_[i]) * f;
        if (focusElapsedS_ < .4)
            distanceM_ = focusFrom_.distanceM + (focusDistanceM_ - focusFrom_.distanceM) * f;
        else if (u == 1 && focusFrom_.distanceM != focusDistanceM_) {
            distanceM_ = focusDistanceM_;
            focusFrom_.distanceM = focusDistanceM_;
        }
        if (focusElapsedS_ < .4 || focusFrom_.azimuthDeg != focusYawDeg_) {
            azimuthDeg_ = std::remainder(focusFrom_.azimuthDeg + std::remainder(focusYawDeg_ - focusFrom_.azimuthDeg, 360.) * f, 360.);
            if (focusElapsedS_ >= .4)
                focusFrom_.azimuthDeg = focusYawDeg_;
        }
    }
    const bool spinning = std::any_of(displayParts_.entries().begin(), displayParts_.entries().end(), [](const auto& p) { return p.spinEnabled; });
    if (displayTimer_ && !displayParts_.timelinePlaying() && !spinning && (!enteringCamera_ || focusElapsedS_ >= .4))
        displayTimer_->stop();
    if (partsActive_) {
        explodedView = displayDisplaced();
        explodeFraction = displayParts_.explodeProgress();
        publishedExploded_ = explodedView;
        publishedExplodeFraction_ = explodeFraction;
    }
    update();
    hud_->update();
    if (inspectionStateChanged)
        inspectionStateChanged();
}

bool VehicleScene::selectDisplayPart(const QString& id) {
    return displayPartCommand("select", id, {});
}

bool VehicleScene::displayPartCommand(const QString& action, const QString& id, const QVariantMap& values) {
    if (QThread::currentThread() != thread()) {
        qWarning("Display parts require GUI thread");
        return false;
    }
    const auto reject = [&](const QString& reason) { partDiagnostic_ = reason; update(); if (inspectionStateChanged) inspectionStateChanged(); return false; };
    const QString instance = values.value("instance").toString();
    if (values.contains("instance") && values.value("instance").metaType().id() != QMetaType::QString)
        return reject(QStringLiteral("instance 必须为 FL/FR/RL/RR 字符串"));
    const bool global = action == "clear" || action == "playExpand" || action == "playCollapse" || action == "pause" || action == "continue" || action == "reset" || action == "progress";
    if ((global && (!id.isEmpty() || !instance.isEmpty())) || (!global && !displayParts_.part(id.toStdString(), instance.toStdString())))
        return reject(QStringLiteral("未知部件/轮实例或全局动作带部件 ID"));
    QStringList keys;
    if (action == "progress")
        keys = {"value"};
    else if (action == "vector")
        keys = {"x", "y", "z"};
    else if (action == "spin")
        keys = {"enabled"};
    else if (action == "axis")
        keys = {"axis"};
    else if (action == "spinRate")
        keys = {"rateDegPerSec"};
    else if (action != "select" && action != "clear" && action != "playExpand" && action != "playCollapse" && action != "pause" && action != "continue" && action != "reset" && action != "beginVector" && action != "cancelVector" && action != "defaultVector")
        return reject(QStringLiteral("未知部件动作"));
    for (const auto& key : keys)
        if (!values.contains(key))
            return reject(QStringLiteral("缺少部件参数：") + key);
    for (auto it = values.begin(); it != values.end(); ++it)
        if (!keys.contains(it.key()) && it.key() != "instance")
            return reject(QStringLiteral("未知部件参数：") + it.key());
    const auto number = [&](const QString& key) {
        const auto& v = values[key];
        const int type = v.metaType().id();
        return (type == QMetaType::Double || type == QMetaType::Float || type == QMetaType::Int || type == QMetaType::LongLong || type == QMetaType::UInt || type == QMetaType::ULongLong) && std::isfinite(v.toDouble());
    };
    for (const auto& key : keys)
        if (key != "enabled" && key != "axis" && !number(key))
            return reject(QStringLiteral("参数必须为有限数值：") + key);
    if (action == "spin" && values["enabled"].metaType().id() != QMetaType::Bool)
        return reject(QStringLiteral("enabled 必须为 bool"));
    const QString axis = values.value("axis").toString();
    if (action == "axis" && (values["axis"].metaType().id() != QMetaType::QString || (axis != "X" && axis != "Y" && axis != "Z")))
        return reject(QStringLiteral("axis 必须为 X/Y/Z"));
    if (!glReady_)
        return reject(QStringLiteral("OpenGL 真实绘制边界尚不可用"));
    makeCurrent();
    configureDisplayParts();
    doneCurrent();
    if (configuredProfile_ != static_cast<int>(bodyProfile) || configuredElectric_ != electric || configuredNeutral_ != neutralBody ||
        configuredAwd_ != static_cast<bool>(extendedState && extendedState->gearIndexApplicable))
        return reject(partDiagnostic_);
    // Validate on a value copy; malformed input cannot activate modes or change camera.
    auto candidate = displayParts_;
    const auto name = id.toStdString(), child = instance.toStdString();
    bool accepted = true;
    if (action == "select")
        accepted = candidate.select(name, child);
    else if (action == "clear")
        candidate.clear();
    else if (action == "playExpand")
        candidate.playExpand();
    else if (action == "playCollapse")
        candidate.playCollapse();
    else if (action == "pause")
        candidate.pause();
    else if (action == "continue")
        candidate.continuePlayback();
    else if (action == "reset")
        candidate.reset();
    else if (action == "progress")
        accepted = candidate.setProgress(values["value"].toDouble());
    else if (action == "beginVector")
        accepted = candidate.beginVector(name, child);
    else if (action == "vector")
        accepted = candidate.setVector(name, {values["x"].toDouble(), values["y"].toDouble(), values["z"].toDouble()}, child);
    else if (action == "cancelVector") {
        const auto& entries = candidate.entries();
        for (std::size_t i = 0; i < entries.size(); ++i)
            if (entries[i].canonicalPart == name && (child.empty() || entries[i].instance == child))
                if (!vectorEditBefore_[i])
                    return reject(QStringLiteral("没有匹配的向量编辑可取消"));
        accepted = candidate.cancelVector(name, child);
        if (accepted)
            for (std::size_t i = 0; i < entries.size(); ++i)
                if (entries[i].canonicalPart == name && (child.empty() || entries[i].instance == child))
                    candidate.setVector(name, *vectorEditBefore_[i], entries[i].instance);
    } else if (action == "defaultVector")
        accepted = candidate.defaultVector(name, child);
    else if (action == "spin")
        accepted = candidate.setSpin(name, values["enabled"].toBool(), child);
    else if (action == "axis")
        accepted = candidate.setAxis(name, axis == "X" ? 0 : axis == "Y" ? 1
                                                                         : 2,
                                     child);
    else if (action == "spinRate")
        accepted = candidate.setSpinRate(name, values["rateDegPerSec"].toDouble(), child);
    if (!accepted)
        return reject(partText(candidate.diagnostic()));
    if (action == "reset")
        vectorEditBefore_.fill(std::nullopt);
    if (action == "beginVector" || action == "cancelVector")
        for (std::size_t i = 0; i < candidate.entries().size(); ++i) {
            const auto& p = candidate.entries()[i];
            if (p.canonicalPart == name && (child.empty() || p.instance == child))
                vectorEditBefore_[i] = action == "beginVector" ? std::optional{displayParts_.entries()[i].offsetM} : std::nullopt;
        }
    if (action == "clear" || action == "reset")
        clearDisplayFocus(action == "reset");
    displayParts_ = std::move(candidate);
    partsActive_ = true;
    partDiagnostic_.clear();
    sectionEnabled = false;
    if (action == "select")
        focusDisplayPart();
    if (action == "reset") {
        selectedHotspot_ = -1;
        vectorDragging_ = false;
        setInspectionView(0);
    }
    explodedView = displayDisplaced();
    explodeFraction = displayParts_.explodeProgress();
    publishedExploded_ = explodedView;
    publishedExplodeFraction_ = explodeFraction;
    wakeDisplayClock();
    update();
    hud_->update();
    if (inspectionStateChanged)
        inspectionStateChanged();
    return true;
}

QJsonObject VehicleScene::partStateJson() const {
    QJsonArray parts;
    for (const auto& p : displayParts_.entries()) {
        const auto transform = partTransform(partText(p.canonicalPart), partText(p.instance));
        QJsonArray matrix;
        auto posedMatrix = transform.matrix();
        const auto origin = displayPoint({}, partText(p.canonicalPart), partText(p.instance));
        for (int column = 0; column < 3; ++column) {
            std::array<double, 3> basis{};
            basis[column] = 1;
            const auto point = displayPoint(basis, partText(p.canonicalPart), partText(p.instance));
            for (int row = 0; row < 3; ++row)
                posedMatrix[4 * column + row] = point[row] - origin[row];
            posedMatrix[12 + column] = origin[column];
        }
        for (const double x : posedMatrix)
            matrix.append(x);
        QJsonObject row{{"id", partText(p.id)}, {"canonicalPart", partText(p.canonicalPart)}, {"instance", partText(p.instance)}, {"displayName", partText(p.displayName)}, {"separable", p.separable}, {"mergedInto", partText(p.mergedInto)}, {"progress", p.progress}, {"pivot", partVector(p.pivot)}, {"defaultOffsetM", partVector(p.defaultOffsetM)}, {"offsetM", partVector(p.offsetM)}, {"appliedOffsetM", partVector(p.appliedOffsetM())}, {"spinAxis", p.spinAxis}, {"spinAngleRad", p.spinAngleRad}, {"spinEnabled", p.spinEnabled}, {"rateDegPerSec", p.spinRateDegPerSec}, {"matrix", matrix}, {"displayPivot", partVector(transform.point(p.pivot))}, {"wheelRotationSource", p.canonicalPart == "wheels" ? (p.spinEnabled ? "analysis" : "snapshot") : "analysis"}};
        row["spinRateDegPerSec"] = p.spinRateDegPerSec;
        if (lastProjectionValid_) {
            const auto point = displayPoint(p.pivot, partText(p.canonicalPart), partText(p.instance));
            const auto screen = project({point[0], point[1], point[2]}, lastModel_.data(), lastProjection_.data(), width(), height());
            row["screenPivot"] = QJsonArray{screen.x(), screen.y()};
        }
        const auto ids = vehicle::display::DisplayParts::canonicalIds;
        const auto it = std::find(ids.begin(), ids.end(), p.canonicalPart);
        const auto& b = renderCache_->partBoundaries[static_cast<std::size_t>(it - ids.begin())];
        row["renderVertexCount"] = static_cast<qint64>(b.vertices);
        if (b.vertices) {
            auto lo = b.lo, hi = b.hi;
            if (!p.instance.empty()) {
                lo = lo + Vec{p.pivot[0], p.pivot[1], p.pivot[2]};
                hi = hi + Vec{p.pivot[0], p.pivot[1], p.pivot[2]};
            } else if (p.canonicalPart == "wheels") {
                const double track = neutralBody ? vehicle::display::neutralWheelY : wheelY;
                lo = lo + Vec{-wheelX, -track, wheelZ};
                hi = hi + Vec{wheelX, track, wheelZ};
            }
            row["sourceBoundsM"] = QJsonArray{QJsonArray{lo.x, lo.y, lo.z}, QJsonArray{hi.x, hi.y, hi.z}};
            QJsonArray corners;
            for (const auto& corner : displayBoundsCorners(partText(p.canonicalPart), partText(p.instance)))
                corners.append(partVector(corner));
            if (p.canonicalPart == "wheels" && p.instance.empty()) {
                // The controller row has four real draw instances. Their
                // default offsets have opposite Y signs; use each actual M.
                row["renderVertexCount"] = static_cast<qint64>(b.vertices * 4);
                row["transformKind"] = "perInstance";
            } else {
                row["transformKind"] = "rigid";
            }
            row["displayBoundsCornersM"] = corners;
            const Vec extent = hi - lo;
            row["radiusM"] = std::sqrt(dot(extent, extent)) * .5;
        }
        parts.append(row);
    }
    return {{"parts", parts}, {"selectedPart", partText(displayParts_.selectedPart())}, {"selectedInstance", partText(displayParts_.selectedInstance())}, {"timelinePlaying", displayParts_.timelinePlaying()}, {"explodeProgress", displayParts_.explodeProgress()}, {"diagnostic", partDiagnostic_}, {"displayTimeS", displayParts_.displayTimeS()}, {"focused", enteringCamera_.has_value()}, {"focusElapsedS", focusElapsedS_}, {"camera", QJsonObject{{"azimuthDeg", azimuthDeg_}, {"elevationDeg", elevationDeg_}, {"distanceM", distanceM_}, {"target", partVector(cameraTarget_)}}}, {"pressureAvailable", !displayDisplaced()}, {"fieldOverlayDiagnostic", displayDisplaced() ? QStringLiteral("拆解/自转中：压力、气流及无部件归属叠层不可用，仅装配态显示") : QString{}}, {"transparentDepths", property("displayPartDiagnostics").toBool() ? renderCache_->transparentDepths : QJsonArray{}}, {"inspection", inspectionState()}, {"scientificStatus", "unvalidated"}};
}

VehicleScene::VehicleScene(QWidget* parent)
    : QOpenGLWidget(parent),
      renderCache_(std::make_unique<RenderCache>()) {
    hud_ = new HudOverlay(this);
    QSurfaceFormat format = QSurfaceFormat::defaultFormat();
    format.setRenderableType(QSurfaceFormat::OpenGL);
    format.setVersion(2, 1);
    format.setProfile(QSurfaceFormat::NoProfile);
    format.setDepthBufferSize(24);
    format.setStencilBufferSize(8);
    // MSAA resolve varied glass pixels by one channel level on repeated frames.
    format.setSamples(0);
    setFormat(format);
    setMinimumSize(580, 420);
    setFocusPolicy(Qt::StrongFocus);
    setAccessibleName(QStringLiteral("三维车辆视口"));
    setAccessibleDescription(QStringLiteral("拖动旋转，滚轮缩放；焦点位于视口时，1 至 6 切换视角，R 复位；E 分解，C 剖切，H 热点，M 测量，P 功率流，T 环绕，F2 精简 HUD，F1 显示帮助。"));
    setToolTip(accessibleDescription() + QStringLiteral("\n") + QStringLiteral("原创钛灰概念外壳；动力身份来自当前快照。非厂家 CAD；外形、烟丝和传动示意未验证。左键环绕、滚轮缩放。"));
}
void VehicleScene::setTunnelMode(vehicle::display::TunnelMode mode) {
    if (mode != tunnelMode_) {
        playMeanFlow(false);
        tunnelMode_ = mode;
        roadFan_.reset();
        measuredFan_.reset();
        for (auto& hotspot : hotspots_)
            hotspot.visible = false;
    }
    update();
}
void VehicleScene::playMeanFlow(bool playing) {
    sliceClock_.playing = playing && windTunnel &&
                          tunnelMode_ == vehicle::display::TunnelMode::MeasuredSlice && selectedMeanFlow_ >= 0;
    if (!sliceTimer_) {
        sliceTimer_ = new QTimer(this);
        sliceTimer_->setInterval(33);
        connect(sliceTimer_, &QTimer::timeout, this, [this] {
            if (!windTunnel || tunnelMode_ != vehicle::display::TunnelMode::MeasuredSlice || !isVisible()) {
                playMeanFlow(false);
                return;
            }
            const auto now = std::chrono::steady_clock::now();
            // Assumed display slow motion; trace timestamps remain physical SI seconds.
            sliceClock_.advance(.05 * std::chrono::duration<double>(now - sliceLast_).count());
            sliceLast_ = now;
            const auto& field = *measuredSlices_[selectedMeanFlow_].field;
            measuredFanPhaseRad_ = measuredFan_.update(sliceClock_.timeS, field.maxSpeed, 0);
            update();
        });
    }
    if (sliceClock_.playing) {
        measuredFanPhaseRad_ = measuredFan_.update(sliceClock_.timeS, measuredSlices_[selectedMeanFlow_].field->maxSpeed, 0);
        sliceLast_ = std::chrono::steady_clock::now();
        sliceTimer_->start();
    } else {
        sliceTimer_->stop();
    }
    update();
}
void VehicleScene::resetMeanFlow() {
    playMeanFlow(false);
    sliceClock_.reset();
    measuredFan_.reset();
    measuredFanPhaseRad_ = 0;
    update();
}
void VehicleScene::clearMeanFlows() {
    cancelMeanFlowImport();
    resetMeanFlow();
    measuredSlices_.clear();
    selectedMeanFlow_ = -1;
    meanFlowDiagnostic_.clear();
    update();
    if (meanFlowChanged)
        meanFlowChanged();
}
QStringList VehicleScene::meanFlowSlices() const {
    QStringList result;
    for (const auto& slice : measuredSlices_)
        result.append(QStringLiteral("%1 · y=%2 m").arg(QString::fromStdString(slice.field->sourceMember)).arg(slice.field->yM));
    return result;
}
void VehicleScene::selectMeanFlow(int index) {
    if (index < 0 || index >= static_cast<int>(measuredSlices_.size()))
        return;
    resetMeanFlow();
    selectedMeanFlow_ = index;
    update();
}
void VehicleScene::cancelMeanFlowImport() {
    ++meanFlowGeneration_;
    pendingMeanFlowPaths_.clear();
    if (meanFlowCancel_)
        meanFlowCancel_->store(true);
    if (meanFlowWorker_)
        meanFlowWorker_->requestInterruption();
    meanFlowDiagnostic_ = QStringLiteral("导入已取消，保留原场");
    update();
    if (meanFlowChanged)
        meanFlowChanged();
}
void VehicleScene::importMeanFlows(const QStringList& paths) {
    if (paths.empty())
        return;
    ++meanFlowGeneration_;
    pendingMeanFlowPaths_.clear();
    if (meanFlowCancel_)
        meanFlowCancel_->store(true);
    if (meanFlowWorker_)
        meanFlowWorker_->requestInterruption();
    if (paths.size() > 24) {
        meanFlowDiagnostic_ = QStringLiteral("导入失败，保留原场：每批最多24个切片");
    } else {
        pendingMeanFlowPaths_ = paths;
        meanFlowDiagnostic_ = QStringLiteral("正在后台导入并准备切片；原场保持可用，可取消");
        if (!meanFlowWorker_)
            startMeanFlowImport();
    }
    update();
    if (meanFlowChanged)
        meanFlowChanged();
}
void VehicleScene::startMeanFlowImport() {
    // Only the GUI thread owns scheduling and the current scene. Workers never
    // capture this or access QObjects/widgets, except their own interruption flag.
    if (meanFlowWorker_ || pendingMeanFlowPaths_.empty())
        return;
    std::vector<std::filesystem::path> paths;
    for (const auto& path : pendingMeanFlowPaths_)
        paths.emplace_back(path.toStdWString());
    pendingMeanFlowPaths_.clear();
    const auto generation = meanFlowGeneration_;
    struct Result {
        std::vector<MeasuredSlice> candidate;
        std::string error;
    };
    auto result = std::make_shared<Result>();
    auto cancel = std::make_shared<std::atomic_bool>(false);
    meanFlowCancel_ = cancel;
    auto* worker = QThread::create([result, cancel, paths = std::move(paths)] {
        // The atomic also covers cancellation before QThread has begun running.
        const auto cancelled = [&cancel] { return cancel->load() || QThread::currentThread()->isInterruptionRequested(); };
        try {
            for (const auto& path : paths) {
                if (cancelled())
                    return;
                auto field = std::make_shared<const vehicle::flow_io::MeanFlow>(
                    vehicle::flow_io::loadMeanFlow(path));
                if (cancelled())
                    return;
                MeasuredSlice slice;
                slice.field = field;
                slice.displayScale = std::min(10. / (field->x.back() - field->x.front()), 2.6 / (field->z.back() - field->z.front()));
                if (std::abs(field->yM) > 0)
                    slice.displayScale = std::min(slice.displayScale, 2.8 / std::abs(field->yM));
                slice.durationS = field->maxSpeed > 0 ? std::min(2., (field->x.back() - field->x.front()) / field->maxSpeed) : 1.;
                // Bounded display samples and traces are prepared once, never in paint.
                const auto strideX = std::max<std::size_t>(1, (field->x.size() + 95) / 96);
                const auto strideZ = std::max<std::size_t>(1, (field->z.size() + 63) / 64);
                for (std::size_t iz = 0; iz < field->z.size(); iz += strideZ)
                    for (std::size_t ix = 0; ix < field->x.size(); ix += strideX) {
                        const auto i = iz * field->x.size() + ix;
                        if (field->valid[i])
                            slice.glyphs.push_back({field->x[ix], field->z[iz], std::hypot(field->u[i], field->w[i])});
                        else
                            slice.maskedGlyphs.push_back({field->x[ix], field->z[iz]});
                    }
                for (int iz = 0; iz < 18; ++iz) {
                    const double z = field->z.front() + (field->z.back() - field->z.front()) * (iz + .5) / 18.;
                    for (double fraction : {.02, .50, .98}) {
                        if (cancelled())
                            return;
                        slice.traces.push_back(vehicle::flow_io::trace(*field,
                                                                       {field->x.front() + (field->x.back() - field->x.front()) * fraction, z}, slice.durationS, 512));
                    }
                }
                if (cancelled())
                    return;
                result->candidate.push_back(std::move(slice));
            }

        } catch (const std::exception& error) {
            result->error = error.what();
        }
    });
    meanFlowWorker_ = worker;
    worker->setParent(this); // GUI-thread object; destructor joins before child cleanup.
    connect(worker, &QThread::finished, this, [this, worker, result, generation] {
        // Explicit queued delivery and join publish all candidate writes before
        // GUI access. A cancelled/superseded generation never replaces old data.
        worker->wait();
        meanFlowWorker_=nullptr;
        meanFlowCancel_.reset();
        worker->deleteLater();
        if (generation==meanFlowGeneration_) {
            if (!result->error.empty())
                meanFlowDiagnostic_=QStringLiteral("导入失败，保留原场：")+QString::fromUtf8(result->error.c_str());
            else {
                resetMeanFlow();
                measuredSlices_=std::move(result->candidate);
                selectedMeanFlow_=0;
                meanFlowDiagnostic_.clear();
            }
        }
        if (!pendingMeanFlowPaths_.empty()) startMeanFlowImport();
        update();
        if (meanFlowChanged) meanFlowChanged(); }, Qt::QueuedConnection);
    worker->start();
}
QString VehicleScene::meanFlowSummary() const {
    QString text = QStringLiteral("measured · unvalidated · 1:4 参考模型\n源坐标：X 下游 / Z 向上，坐标 m，u/w m/s；v 缺失，不跨切片插值\n参考几何未加载 / 非当前车身流场\n试验来流速度：缺失；道路速度 / 轮速：不适用\n");
    if (selectedMeanFlow_ < 0)
        text += QStringLiteral("实测数据：缺失");
    else {
        const auto& f = *measuredSlices_[selectedMeanFlow_].field;
        text += QStringLiteral("%1\n%2\nSHA256 %3\nX [%4, %5] m · Z [%6, %7] m · y=%8 m\n局部速度模长上限 %9 m/s · 字节核验 %10\n显示示踪：二维平均场，固定地面；风机比例 assumed，非设备 RPM")
                    .arg(QString::fromStdString(f.sourceId), QString::fromStdString(f.bodyIdentity), QString::fromStdString(f.sourceHash))
                    .arg(f.x.front())
                    .arg(f.x.back())
                    .arg(f.z.front())
                    .arg(f.z.back())
                    .arg(f.yM)
                    .arg(f.maxSpeed)
                    .arg(f.sourceBytesVerified ? QStringLiteral("是") : QStringLiteral("否"));
        int budget = 0;
        for (const auto& trace : measuredSlices_[selectedMeanFlow_].traces)
            if (trace.status == vehicle::flow_io::TraceStatus::BudgetExceeded)
                ++budget;
        text += QStringLiteral("\n示踪预算耗尽 %1 条（已截停）").arg(budget);
        text += QStringLiteral("\n源X下游→场景-X，源Y→场景-Y，源Z→场景+Z（绕Z旋转180°）；仅整体展示缩放 %1× / 平移，源单位不变\n颜色：局部两分量模长，青低 / 橙高；红叉：采样遮罩节点\n独立示踪时间 %2 s；到末点停止，播放不循环，重置重新示踪")
                    .arg(measuredSlices_[selectedMeanFlow_].displayScale)
                    .arg(sliceClock_.timeS, 0, 'f', 3);
    }
    text += QStringLiteral("\n作者：Varney / Passmore / Wittmeier / Kuthada\n许可：CC-BY-NC-4.0\n来源：https://doi.org/10.17028/rd.lboro.12881213.v1");
    if (selectedMeanFlow_ >= 0) {
        const auto& f = *measuredSlices_[selectedMeanFlow_].field;
        text += QStringLiteral("\npackageHash（本次输入字节 SHA256）：%1\nsourceHash（源DAT身份声明）：%2\nsourceBytesVerified=%3；JSON源声明不等于本次重新验真DAT")
                    .arg(QString::fromStdString(f.packageHash), QString::fromStdString(f.sourceHash), f.sourceBytesVerified ? QStringLiteral("true") : QStringLiteral("false"));
    }
    if (!meanFlowDiagnostic_.isEmpty())
        text += '\n' + meanFlowDiagnostic_;
    return text;
}
void VehicleScene::drawMeasuredPlane() const {
    if (selectedMeanFlow_ < 0)
        return;
    const auto& slice = measuredSlices_[selectedMeanFlow_];
    const auto& f = *slice.field;
    const auto point = [&](double x, double z) {
        const auto p = vehicle::display::sourceToTunnelPoint({x, f.yM, z},
                                                             {(f.x.front() + f.x.back()) * .5, 0, f.z.front()}, slice.displayScale, {0, 0, .20});
        return Vec{p[0], p[1], p[2]};
    };
    glPushAttrib(GL_ENABLE_BIT | GL_CURRENT_BIT | GL_POINT_BIT | GL_LINE_BIT | GL_DEPTH_BUFFER_BIT);
    glDisable(GL_LIGHTING);
    glDepthMask(GL_FALSE);
    color({.42f, .62f, .69f});
    glBegin(GL_LINE_LOOP);
    vertex(point(f.x.front(), f.z.front()));
    vertex(point(f.x.back(), f.z.front()));
    vertex(point(f.x.back(), f.z.back()));
    vertex(point(f.x.front(), f.z.back()));
    glEnd();
    glPointSize(2);
    glBegin(GL_POINTS);
    for (const auto& g : slice.glyphs) {
        const float level = f.maxSpeed > 0 ? static_cast<float>(g[2] / f.maxSpeed) : 0;
        color({.18f + .65f * level, .65f, .95f - .60f * level});
        vertex(point(g[0], g[1]));
    }
    glEnd();
    // Discrete mask crosses, not interpolated velocity or a reconstructed body.
    color({.9f, .36f, .3f});
    glBegin(GL_LINES);
    for (const auto& g : slice.maskedGlyphs) {
        const auto p = point(g[0], g[1]);
        vertex(p + Vec{-.012, 0, -.012});
        vertex(p + Vec{.012, 0, .012});
        vertex(p + Vec{-.012, 0, .012});
        vertex(p + Vec{.012, 0, -.012});
    }
    glEnd();
    color({.36f, .57f, .66f});
    glBegin(GL_LINES);
    for (const auto& trace : slice.traces)
        for (std::size_t i = 1; i < trace.points.size(); ++i) {
            vertex(point(trace.points[i - 1].x, trace.points[i - 1].z));
            vertex(point(trace.points[i].x, trace.points[i].z));
        }
    glEnd();
    color({.83f, .98f, 1.f});
    glPointSize(5);
    glBegin(GL_POINTS);
    for (const auto& trace : slice.traces) {
        if (trace.elapsedS == 0 && trace.status != vehicle::flow_io::TraceStatus::Complete)
            continue;
        const auto cursor = vehicle::display::traceCursor(trace.timesS, sliceClock_.timeS);
        if (!cursor)
            continue;
        auto p = trace.points[cursor->index];
        if (cursor->fraction > 0) {
            const auto q = trace.points[cursor->index + 1];
            p.x = std::lerp(p.x, q.x, cursor->fraction);
            p.z = std::lerp(p.z, q.z, cursor->fraction);
        }
        vertex(point(p.x, p.z));
    }
    glEnd();
    glPopAttrib();
}
void VehicleScene::drawMeasuredSlice(QPainter& painter) const {
    painter.save();
    QFont font = painter.font();
    font.setPointSizeF(11);
    painter.setFont(font);
    QString text = QStringLiteral("实测切片 · measured / unvalidated\n");
    if (selectedMeanFlow_ < 0) {
        text += QStringLiteral("1:4参考模型 · 数据 / 源y：缺失\nu/w：缺失；v：缺失\n示踪未开始 · 独立显示时钟\n预算 / 遮罩：不适用；导入详情见面板");
    } else {
        const auto& slice = measuredSlices_[selectedMeanFlow_];
        const auto& f = *slice.field;
        int budget = 0, masked = 0;
        for (const auto& trace : slice.traces) {
            if (trace.status == vehicle::flow_io::TraceStatus::BudgetExceeded)
                ++budget;
            if (trace.status == vehicle::flow_io::TraceStatus::Masked)
                ++masked;
        }
        text += QStringLiteral("1:4参考模型 · 源y=%1 m\nu/w (m/s)；v缺失 · 平均场\n示踪 %2 s · %3 · 0.05×慢放\n预算截停 %4 / 遮罩 %5 条 · 末点停止")
                    .arg(f.yM)
                    .arg(sliceClock_.timeS, 0, 'f', 3)
                    .arg(sliceClock_.playing ? QStringLiteral("播放") : QStringLiteral("暂停"))
                    .arg(budget)
                    .arg(masked);
    }
    text += QStringLiteral("\n参考几何未加载 / 非当前车身流场");
    const int panelWidth = std::min(width() - 24, 420);
    const auto bounds = painter.fontMetrics().boundingRect(QRect(0, 0, panelWidth - 20, 1000), Qt::TextWordWrap, text);
    const QRect box(12, 12, panelWidth, std::min(height() - 24, bounds.height() + 16));
    painter.fillRect(box, vehicle::desktop::tokens::hudBackground.color());
    painter.setPen(vehicle::desktop::tokens::hudText.color());
    painter.drawText(box.adjusted(10, 8, -10, -8), Qt::TextWordWrap, text);
    painter.restore();
}
int VehicleScene::tunnelTurbineQa(const QString& directory) {
    QApplication::setQuitOnLastWindowClosed(false);
    VehicleScene scene;
    scene.resize(1200, 850);
    scene.setProperty("turbineQaDiagnostics", true);
    scene.windTunnel = true;
    scene.windMps = -20;
    scene.state = vehicle::Experiment(vehicle::Config{}).snapshot();
    scene.state.timeS = 2;
    scene.showThermal = false;
    scene.setCameraState({-38, 18, 18});
    scene.show();
    QTimer::singleShot(300, &scene, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            QJsonArray frames;
            const auto capture = [&](const QString& name) {
                const auto before = lifecycleSnapshot(scene.state);
                scene.repaint();
                QApplication::processEvents();
                const auto image = scene.grab().toImage();
                require(scene.glReady_ && image.save(QDir(directory).filePath(name + ".png")), "turbine capture failed");
                require(before == lifecycleSnapshot(scene.state), "turbine modified snapshot");
                auto data = QJsonObject::fromVariantMap(scene.property("turbineState").toMap());
                data["name"] = name;
                data["png"] = name + ".png";
                frames.append(data);
                return image;
            };
            const auto first = capture("turbine-forward");
            require(frames.last().toObject()["upstreamX"].toDouble() > 6., "forward inlet not upstream");
            require(capture("turbine-paused") == first, "paused turbine moved");
            scene.showAirflow = false;
            const auto rotor = capture("turbine-rotor-start");
            scene.state.timeS += .5;
            require(capture("turbine-rotor-next") != rotor, "rotor animation frozen");
            scene.showAirflow = true;
            scene.windMps = 20;
            capture("turbine-reverse");
            require(frames.last().toObject()["upstreamX"].toDouble() == 6.15, "reverse flow moved fixed hardware");
            scene.crossWindMps = 5;
            capture("turbine-crossflow");
            require(frames.last().toObject()["upstreamY"].toDouble() == 0., "crossflow moved fixed hardware");
            scene.windMps = scene.crossWindMps = 0;
            const auto zero = capture("turbine-zero");
            require(!frames.last().toObject()["moving"].toBool(), "zero air marked moving");
            scene.state.timeS += .5;
            require(capture("turbine-zero-next") == zero, "zero air rotor moved");
            scene.windMps = -20;
            scene.smokeOnly = true;
            capture("turbine-smoke-only");
            require(!frames.last().toObject()["visible"].toBool() && scene.smoke_->enhanced, "smoke-only semantics changed");
            scene.smokeOnly = false;
            scene.windTunnel = false;
            capture("turbine-off");
            require(!frames.last().toObject()["visible"].toBool(), "road contains turbine");
            QSaveFile file(QDir(directory).filePath("turbine.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"passed", true}, {"frames", frames}, {"scope", "synthetic display QA; not CFD or engineering validation"}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "turbine report failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            qCritical("Turbine QA failed: %s", error.what());
            QApplication::exit(2);
        }
    });
    return QApplication::exec();
}
int VehicleScene::tunnelQa(const QStringList& arguments) {
    const int dirArg = arguments.indexOf("--tunnel-qa-dir"), caseArg = arguments.indexOf("--tunnel-qa-case");
    if (arguments.size() != 5 || arguments.count("--tunnel-qa-dir") != 1 || arguments.count("--tunnel-qa-case") != 1 ||
        dirArg < 1 || caseArg < 1 || dirArg + 1 >= arguments.size() || caseArg + 1 >= arguments.size() ||
        arguments[dirArg + 1].startsWith("--") ||
        (arguments[caseArg + 1] != "shader" && arguments[caseArg + 1] != "depth" && arguments[caseArg + 1] != "presentation" &&
         arguments[caseArg + 1] != "matrix" && arguments[caseArg + 1] != "lifecycle" && arguments[caseArg + 1] != "paired" &&
         arguments[caseArg + 1] != "fallback" && arguments[caseArg + 1] != "timing" && arguments[caseArg + 1] != "hud" && arguments[caseArg + 1] != "turbine")) {
        qCritical("tunnel QA requires --tunnel-qa-dir DIR --tunnel-qa-case shader|depth|presentation|matrix|lifecycle|paired|fallback|timing|hud|turbine");
        return 4;
    }
    const QDir directory(arguments[dirArg + 1]);
    if (!QDir().mkpath(directory.absolutePath())) {
        qCritical("Cannot create tunnel QA directory");
        return 4;
    }
    QFile marker(directory.filePath(".tunnel-qa-owner"));
    if (QFileInfo::exists(directory.filePath(arguments[caseArg + 1] + ".json")) || !directory.entryList({"*.png"}, QDir::Files).empty() ||
        !marker.open(QIODevice::WriteOnly | QIODevice::NewOnly)) {
        qCritical("Tunnel QA requires fresh output; stale or unwritable directory");
        return 4;
    }
    marker.write(arguments.join('\n').toUtf8());
    marker.close();
    QFile executable(QCoreApplication::applicationFilePath());
    QCryptographicHash executableHash(QCryptographicHash::Sha256);
    QSaveFile processRecord(directory.filePath("native-start.json"));
    if (!executable.open(QIODevice::ReadOnly) || !executableHash.addData(&executable)) {
        qCritical("Cannot bind native QA executable identity");
        return 4;
    }
    const auto processBytes = QJsonDocument(QJsonObject{{"pid", static_cast<double>(QCoreApplication::applicationPid())},
                                                        {"observedStartUtc", QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs)},
                                                        {"program", QCoreApplication::applicationFilePath()},
                                                        {"argv", QJsonArray::fromStringList(arguments.mid(1))},
                                                        {"cwd", QDir::currentPath()},
                                                        {"binarySha256", QString::fromLatin1(executableHash.result().toHex())}});
    auto processMetadata = processBytes.object();
#ifdef Q_OS_WIN
    FILETIME creation{}, termination{}, kernel{}, user{};
    if (!GetProcessTimes(GetCurrentProcess(), &creation, &termination, &kernel, &user)) {
        qCritical("Cannot read owned native QA process creation time");
        return 4;
    }
    ULARGE_INTEGER ticks{};
    ticks.LowPart = creation.dwLowDateTime;
    ticks.HighPart = creation.dwHighDateTime;
    processMetadata["creationFileTime100ns"] = QString::number(ticks.QuadPart);
    processMetadata["creationTimeUtc"] = QDateTime::fromMSecsSinceEpoch(static_cast<qint64>(ticks.QuadPart / 10000) - 11644473600000LL).toUTC().toString(Qt::ISODateWithMs);
#endif
    const auto processJson = QJsonDocument(processMetadata).toJson();
    if (!processRecord.open(QIODevice::WriteOnly) || processRecord.write(processJson) != processJson.size() || !processRecord.commit()) {
        qCritical("Cannot persist native QA process identity");
        return 4;
    }
    if (arguments[caseArg + 1] == "turbine")
        return tunnelTurbineQa(directory.absolutePath());
    if (arguments[caseArg + 1] == "depth")
        return tunnelDepthQa(directory.absolutePath());
    if (arguments[caseArg + 1] == "presentation")
        return tunnelPresentationQa(directory.absolutePath());
    if (arguments[caseArg + 1] == "hud")
        return tunnelHudQa(directory.absolutePath());
    if (arguments[caseArg + 1] == "matrix")
        return tunnelMatrixQa(directory.absolutePath());
    if (arguments[caseArg + 1] == "lifecycle")
        return tunnelLifecycleQa(directory.absolutePath());
    if (arguments[caseArg + 1] == "paired")
        return tunnelPairedQa(directory.absolutePath());
    if (arguments[caseArg + 1] == "fallback")
        return tunnelFallbackQa(directory.absolutePath());
    if (arguments[caseArg + 1] == "timing")
        return tunnelTimingQa(directory.absolutePath());
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(1200, 850);
    std::array<std::unique_ptr<VehicleScene>, 3> scenes;
    vehicle::Experiment experiment(vehicle::Config{});
    const auto snapshot = experiment.snapshot();
    for (int i = 0; i < 3; ++i) {
        scenes[i] = std::make_unique<VehicleScene>(&host);
        auto& scene = *scenes[i];
        scene.setProperty("tunnelQa", true);
        scene.qaBadShader_ = i == 1;
        scene.setGeometry(host.rect());
        scene.state = snapshot;
        scene.windTunnel = true;
        scene.windMps = -20;
        scene.airflowDensity = 3;
        scene.setInspectionView(0);
        scene.showThermal = false;
        scene.show();
    }
    host.show();
    QJsonArray frames;
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            for (auto& scene : scenes) {
                scene->raise();
                require(!scene->grab().isNull() && scene->glReady_ && scene->smoke_, "native GL widget did not initialize");
            }
            require(scenes[0]->context()->shareGroup() == scenes[2]->context()->shareGroup(), "QA widgets did not exercise shared namespace");
            require(scenes[0]->smoke_->program && scenes[2]->smoke_->program &&
                        scenes[0]->smoke_->program != scenes[2]->smoke_->program && scenes[0]->smoke_->vbo != scenes[2]->smoke_->vbo,
                    "widgets reused smoke resources");
            for (int i = 0; i < 3; ++i) {
                auto& scene = *scenes[i];
                scene.raise();
                const auto png = QStringLiteral("shader-%1.png").arg(i);
                const auto image = scene.grab().toImage();
                require(!image.isNull() && image.save(directory.filePath(png)), "native PNG write failed");
                auto& r = *scene.smoke_;
                require(i == 1 ? (!r.enhanced && r.fallback && !r.enhancedDraws && r.legacyDraws == 3 &&
                                  r.vertices.empty() && !r.reason.isEmpty() && !r.shaderLog.isEmpty())
                               : (r.enhanced && !r.fallback && r.enhancedDraws == 1 && !r.legacyDraws && !r.vertices.empty()),
                        "shader mode/draw counts did not match the real scenario");
                scene.makeCurrent();
                auto* f = QOpenGLVersionFunctionsFactory::get<QOpenGLFunctions_2_1>(scene.context());
                require(f, "GL2.1 functions unavailable");
                const auto glText = [](GLenum name) { return QString::fromLatin1(reinterpret_cast<const char*>(glGetString(name))); };
                QJsonObject frame{{"png", png}, {"glVersion", glText(GL_VERSION)}, {"glVendor", glText(GL_VENDOR)}, {"glRenderer", glText(GL_RENDERER)}, {"glProfile", QString::number(scene.context()->format().profile())}, {"glslVersion", glText(GL_SHADING_LANGUAGE_VERSION)}, {"shaderLog", r.shaderLog}, {"reason", r.reason}, {"enhanced", r.enhanced}, {"fallback", r.fallback}, {"enhancedDraws", static_cast<int>(r.enhancedDraws)}, {"legacyDraws", static_cast<int>(r.legacyDraws)}, {"vertices", static_cast<int>(r.vertices.size())}, {"vertexCapacity", static_cast<int>(r.vertices.capacity())}, {"quadIds", static_cast<int>(r.quadIds.size())}, {"stateRestored", r.stateRestored}, {"widget", QString::number(reinterpret_cast<quintptr>(&scene), 16)}, {"context", QString::number(reinterpret_cast<quintptr>(scene.context()), 16)}, {"program", static_cast<int>(r.program)}, {"vbo", static_cast<int>(r.vbo)}, {"frameCount", static_cast<int>(scene.frameCount)}, {"width", image.width()}, {"height", image.height()}, {"dpr", scene.devicePixelRatioF()}, {"snapshotTimeS", snapshot.timeS}, {"snapshotPositionM", snapshot.positionM}, {"flowX", -20}, {"flowY", 0}, {"density", 3}, {"profile", "Fastback"}, {"electric", true}, {"cameraAzimuth", scene.azimuthDeg_}, {"cameraElevation", scene.elevationDeg_}, {"cameraDistanceM", scene.distanceM_}};
                const GLenum priorError = glGetError();
                const auto original = r.cache.current();
                const auto vertices = r.vertices;
                const auto ids = r.quadIds;
                const vehicle::display::FlowInput input{-20, 0, snapshot.timeS, snapshot.positionM + 20 * snapshot.timeS, 3, false, scene.bodyProfile};
                glPushAttrib(GL_ALL_ATTRIB_BITS);
                glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT);
                f->glActiveTexture(GL_TEXTURE1);
                f->glClientActiveTexture(GL_TEXTURE1);
                glEnable(GL_BLEND);
                glBlendFunc(GL_DST_COLOR, GL_ONE_MINUS_SRC_ALPHA);
                glDepthMask(GL_TRUE);
                const auto dirty = smokeGLState(f);
                scene.drawSmoke(input);
                const bool dirtyRestored = dirty == smokeGLState(f);
                glPopClientAttrib();
                glPopAttrib();
                f->glActiveTexture(GL_TEXTURE0);
                f->glClientActiveTexture(GL_TEXTURE0);
                frame["dirtyStateRestored"] = dirtyRestored;
                require(dirtyRestored, "dirty GL state leaked from smoke pass");
                if (i != 1) {
                    require(r.cache.current() == original && r.quadIds == ids && r.vertices.size() == vertices.size() &&
                                std::equal(vertices.begin(), vertices.end(), r.vertices.begin(), [](const auto& a, const auto& b) {
                                    return a.x == b.x && a.y == b.y && a.z == b.z && a.u == b.u && a.v == b.v && a.opacity == b.opacity && a.puff == b.puff;
                                }),
                            "repeated expansion changed vertices or stable IDs");
                    scene.setInspectionView(2);
                    scene.grab();
                    require(r.cache.current() == original, "camera changed pure smoke centers");
                    scene.setInspectionView(0);
                    require(scene.grab().toImage() == image, "camera restore or repeat changed native pixels");
                    frame["repeatAndCameraStable"] = true;
                }
                scene.makeCurrent();
                const auto error = glGetError();
                frame["glErrorBefore"] = static_cast<int>(priorError);
                frame["glError"] = static_cast<int>(error ? error : r.glError);
                require(priorError == GL_NO_ERROR && error == GL_NO_ERROR && r.glError == GL_NO_ERROR, "native diagnostic GL error");
                const auto program = r.program, vbo = r.vbo;
                scene.hide();
                scene.releaseGL();
                scene.makeCurrent();
                const bool released = !r.program && !r.vbo && (!program || !f->glIsProgram(program)) && (!vbo || !f->glIsBuffer(vbo));
                scene.releaseGL();
                frame["resourcesReleased"] = released && r.creates == r.deletes;
                frame["resourceCreates"] = static_cast<int>(r.creates);
                frame["resourceDeletes"] = static_cast<int>(r.deletes);
                require(released && r.creates == r.deletes, "scoped resource cleanup failed");
                if (i == 0) {
                    scenes[2]->makeCurrent();
                    require(f->glIsProgram(scenes[2]->smoke_->program) && f->glIsBuffer(scenes[2]->smoke_->vbo), "cleanup destroyed peer resources");
                    scenes[2]->doneCurrent();
                    frame["peerSurvivedCleanup"] = true;
                }
                frames.append(frame);
            }
            QSaveFile file(directory.filePath("shader.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"case", "shader"}, {"completed", frames.size()}, {"frames", frames}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "shader JSON write failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            qCritical("Tunnel QA failed: %s", error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(10000, &host, [] {
        qCritical("Tunnel QA timed out");
        QApplication::exit(5);
    });
    return QApplication::exec();
}
int VehicleScene::tunnelDepthQa(const QString& output) {
    const QDir directory(output);
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(800, 600);
    host.show();
    QJsonArray frames;
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            for (int i = 0; i < 10; ++i) {
                VehicleScene scene(&host);
                scene.setProperty("tunnelQa", true);
                scene.qaDepthFailure_ = i >= 4 && i <= 6 ? i - 3 : 0;
                scene.qaBadLink_ = i == 9;
                if (i == 3) {
                    auto format = scene.format();
                    format.setSamples(4);
                    scene.setFormat(format);
                    scene.showStructure = true;
                }
                scene.resize(i == 1 ? 1920 : 1000, i == 1 ? 1080 : 700);
                scene.state = vehicle::Experiment(vehicle::Config{}).snapshot();
                scene.state.timeS = 2;
                scene.windTunnel = true;
                scene.windMps = -20;
                scene.airflowDensity = 3;
                scene.showThermal = false;
                scene.setInspectionView(i == 1 ? 1 : 0);
                if (i == 2)
                    scene.setCameraState({-65, 28, 5.9});
                scene.show();
                scene.raise();
                QApplication::processEvents();
                require(!scene.grab().isNull() && scene.glReady_ && scene.smoke_, "depth widget did not initialize");
                if (i == 7 || i == 8) {
                    require(scene.smoke_->depthValid, "resize did not start with valid depth");
                    scene.qaDepthFailure_ = i == 7 ? 4 : 0;
                    scene.resize(1920, 1080);
                    QApplication::processEvents();
                }
                const auto png = QStringLiteral("depth-%1.png").arg(i);
                const auto image = scene.grab().toImage();
                require(!image.isNull() && image.save(directory.filePath(png)), "depth PNG write failed");
                auto& r = *scene.smoke_;
                const bool failure = (i >= 4 && i <= 7) || i == 9;
                require(failure ? (!r.enhanced && r.fallback && !r.depthValid && !r.depthTexture && !r.depthFbo &&
                                   !r.enhancedDraws && r.legacyDraws == 3 && !r.reason.isEmpty())
                                : (r.enhanced && !r.fallback && r.depthValid && r.enhancedDraws == 1 && !r.legacyDraws),
                        "depth mode/draw/resource state mismatch");
                require(failure || (r.queueSorted && r.queue.size() <= r.queueLimit && r.materialTransitions > 1),
                        "transparent queue was not bounded/sorted/interleaved");
                require(i != 3 || r.samples > 0, "requested MSAA context was not exercised");
                scene.makeCurrent();
                auto* f = QOpenGLVersionFunctionsFactory::get<QOpenGLFunctions_2_1>(scene.context());
                require(f, "depth GL2.1 functions unavailable");
                const auto glText = [](GLenum name) { return QString::fromLatin1(reinterpret_cast<const char*>(glGetString(name))); };
                QJsonObject frame{{"case", "depth"}, {"png", png}, {"glVersion", glText(GL_VERSION)}, {"glProfile", QString::number(scene.context()->format().profile())}, {"glVendor", glText(GL_VENDOR)}, {"glRenderer", glText(GL_RENDERER)}, {"attachmentWidth", r.attachmentWidth}, {"attachmentHeight", r.attachmentHeight}, {"attachmentFormat", "GL_DEPTH24_STENCIL8"}, {"viewportWidth", r.viewport[2]}, {"viewportHeight", r.viewport[3]}, {"logicalWidth", scene.width()}, {"logicalHeight", scene.height()}, {"devicePixelRatio", scene.devicePixelRatioF()}, {"enhanced", r.enhanced}, {"fallback", r.fallback}, {"reason", r.reason}, {"shaderLog", r.shaderLog}, {"depthSofteningActive", r.enhanced && r.depthValid}, {"depthGeneration", static_cast<int>(r.depthGeneration)}, {"samples", r.samples}, {"enhancedDraws", static_cast<int>(r.enhancedDraws)}, {"legacyDraws", static_cast<int>(r.legacyDraws)}, {"queueSorted", r.queueSorted}, {"queueSize", static_cast<int>(r.queue.size())}, {"queueCapacity", static_cast<int>(r.queue.capacity())}, {"queueLimit", static_cast<int>(r.queueLimit)}, {"maxTransparentFaces", static_cast<int>(scene.renderCache_->order.size())}, {"materialTransitions", static_cast<int>(r.materialTransitions)}, {"batches", static_cast<int>(r.batches)}, {"nearPlaneM", sceneNearPlane}, {"farPlaneM", sceneFarPlane}, {"softnessM", .10}};
                const auto prior = glGetError();
                {
                    SmokeGLScope outer(f);
                    GLuint textures[2]{}, buffers[2]{};
                    glGenTextures(2, textures);
                    f->glGenBuffers(2, buffers);
                    for (int unit = 0; unit < 2; ++unit) {
                        f->glActiveTexture(GL_TEXTURE0 + unit);
                        f->glClientActiveTexture(GL_TEXTURE0 + unit);
                        glBindTexture(GL_TEXTURE_2D, textures[unit]);
                        glEnable(GL_TEXTURE_2D);
                        f->glBindBuffer(GL_ARRAY_BUFFER, buffers[unit]);
                        f->glBufferData(GL_ARRAY_BUFFER, 256, nullptr, GL_STATIC_DRAW);
                        glVertexPointer(3, GL_FLOAT, 16, reinterpret_cast<void*>(16));
                        glTexCoordPointer(2, GL_FLOAT, 16, reinterpret_cast<void*>(32));
                        glEnableClientState(GL_TEXTURE_COORD_ARRAY);
                    }
                    f->glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, buffers[0]);
                    glEnable(GL_BLEND);
                    f->glBlendEquationSeparate(GL_FUNC_REVERSE_SUBTRACT, GL_FUNC_SUBTRACT);
                    f->glBlendFuncSeparate(GL_DST_COLOR, GL_ONE_MINUS_SRC_ALPHA, GL_SRC_ALPHA, GL_ONE);
                    glDepthMask(GL_TRUE);
                    glDepthFunc(GL_GREATER);
                    glDisable(GL_LIGHTING);
                    glEnable(GL_FOG);
                    glEnable(GL_CULL_FACE);
                    glEnable(GL_ALPHA_TEST);
                    glEnable(GL_SCISSOR_TEST);
                    glScissor(7, 9, 101, 103);
                    const auto dirty = smokeGLState(f);
                    const vehicle::display::FlowInput input{-20, 0, 2, 40, 3, false, scene.bodyProfile};
                    scene.drawSmoke(input);
                    frame["dirtyStateRestored"] = dirty == smokeGLState(f);
                    require(dirty == smokeGLState(f), "depth pass leaked dirty state");
                    glDeleteTextures(2, textures);
                    f->glDeleteBuffers(2, buffers);
                }
                frame["stateRestored"] = r.stateRestored;
                const auto error = glGetError();
                frame["glErrorBefore"] = static_cast<int>(prior);
                frame["glError"] = static_cast<int>(error ? error : r.glError);
                require(!prior && !error && !r.glError && r.stateRestored, "depth pass GL error/state leak");
                const auto texture = r.depthTexture, framebuffer = r.depthFbo, program = r.program, buffer = r.vbo;
                scene.hide();
                scene.releaseGL();
                scene.makeCurrent();
                const bool released = !r.depthTexture && !r.depthFbo && !r.program && !r.vbo &&
                                      (!texture || !glIsTexture(texture)) && (!framebuffer || !scene.context()->functions()->glIsFramebuffer(framebuffer)) &&
                                      (!program || !f->glIsProgram(program)) && (!buffer || !f->glIsBuffer(buffer));
                scene.releaseGL();
                frame["resourcesReleased"] = released && r.creates == r.deletes;
                frame["resourceCreates"] = static_cast<int>(r.creates);
                frame["resourceDeletes"] = static_cast<int>(r.deletes);
                require(released && r.creates == r.deletes, "depth resources leaked");
                frames.append(frame);
            }
            QSaveFile file(directory.filePath("depth.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"case", "depth"}, {"completed", frames.size()}, {"frames", frames}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "depth JSON write failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            qCritical("Tunnel depth QA failed: %s", error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(10000, &host, [] { QApplication::exit(5); });
    return QApplication::exec();
}
int VehicleScene::tunnelHudQa(const QString& output) {
    const QDir directory(output);
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(1200, 850);
    host.show();
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            VehicleScene scene(&host);
            scene.setProperty("tunnelQa", true);
            scene.setProperty("uiQaDiagnostics", true);
            scene.windTunnel = true;
            scene.airflowDensity = 3;
            scene.showThermal = false;
            scene.setInspectionView(1);
            scene.show();
            QJsonArray frames;
            const auto capture = [&](const QString& name) {
                scene.clearFocus();
                scene.repaint();
                const auto image = scene.grab().toImage();
                require(!image.isNull() && scene.glReady_, "HUD native capture unavailable");
                const auto png = name + QStringLiteral(".png");
                require(image.save(directory.filePath(png)), "HUD PNG write failed");
                const auto telemetry = QJsonObject::fromVariantMap(scene.property("tunnelTelemetry").toMap());
                if (scene.showHud) {
                    const QRect panel(telemetry["x"].toInt(), telemetry["y"].toInt(), telemetry["width"].toInt(), telemetry["height"].toInt());
                    require(!panel.isEmpty() && scene.rect().contains(panel) && panel.bottom() < scene.height() - 100,
                            "HUD overlaps provenance/axes or leaves viewport");
                    require(!telemetry["redlineAvailable"].toBool() && telemetry["backgroundAlpha"].toInt() < 255,
                            "HUD invented a redline or lost native transparency");
                } else
                    require(telemetry.empty(), "hidden HUD retained telemetry");
                frames.append(QJsonObject{{"name", name}, {"png", png}, {"width", scene.width()}, {"height", scene.height()}, {"telemetry", telemetry}});
                return image;
            };
            // Explicit synthetic display fixtures: not calibrated vehicle data.
            for (const QSize size : {QSize(580, 420), QSize(1200, 850), QSize(1920, 1080)}) {
                host.resize(size);
                scene.resize(size);
                for (bool electric : {false, true}) {
                    scene.electric = electric;
                    scene.state = vehicle::Experiment(vehicle::Config{}).snapshot();
                    scene.state.timeS = 2;
                    scene.state.speedMps = 12.5;
                    scene.state.shaftSpeedRadS = 1800 * (2 * pi / 60.);
                    scene.windMps = -20;
                    scene.crossWindMps = 4;
                    scene.extendedState.reset();
                    if (electric) {
                        vehicle::ExtendedSnapshot ext;
                        ext.motion = scene.state;
                        ext.motion.speedMps = 25;
                        ext.motion.shaftSpeedRadS = 4200 * (2 * pi / 60.);
                        ext.relativeAirSpeedMps = -16;
                        ext.lateralVelocityMps = 3;
                        scene.extendedState = ext;
                    }
                    QApplication::processEvents();
                    const auto before = lifecycleSnapshot(scene.state);
                    const auto accepted = lifecycleSnapshot(scene.extendedState ? scene.extendedState->motion : scene.state);
                    capture(QStringLiteral("hud-%1-%2x%3").arg(electric ? "ev" : "ice").arg(size.width()).arg(size.height()));
                    const auto values = frames.last().toObject()["telemetry"].toObject();
                    require(values["shaft"] == (electric ? "motor" : "engine") &&
                                std::abs(values["rpm"].toDouble() - (electric ? 4200. : 1800.)) < 1e-9 &&
                                values["vehicleKmh"].toDouble() == (electric ? 90. : 45.) &&
                                std::abs(values["relativeAirMps"].toDouble() - (electric ? std::hypot(16., 1.) : std::hypot(32.5, 4.))) < 1e-9,
                            "HUD units, shaft identity or authoritative snapshot mismatch");
                    require(before == lifecycleSnapshot(scene.state) && accepted == lifecycleSnapshot(scene.extendedState ? scene.extendedState->motion : scene.state),
                            "HUD changed published snapshots");
                    require(scene.smoke_->enhanced && !scene.smoke_->fallback && scene.smoke_->glError == 0,
                            "HUD degraded smoke rendering");
                    const auto& smoke = scene.smoke_->cache.current();
                    const std::size_t expectedQuads = 2 * (smoke.samples.size() - smoke.ribbons.size() + smoke.puffs.size());
                    require(scene.smoke_->vertices.size() == expectedQuads * 6, "detached emitter returned");
                }
            }
            scene.extendedState.reset();
            scene.electric = false;
            host.resize(1200, 850);
            scene.resize(1200, 850);
            scene.state.shaftSpeedRadS = std::numeric_limits<double>::quiet_NaN();
            capture(QStringLiteral("hud-missing-rpm"));
            require(frames.last().toObject()["telemetry"].toObject()["rpm"].isNull(), "missing RPM became a number");
            scene.state.shaftSpeedRadS = 1800 * (2 * pi / 60.);
            scene.windMps = std::numeric_limits<double>::quiet_NaN();
            capture(QStringLiteral("hud-missing-air"));
            require(frames.last().toObject()["telemetry"].toObject()["relativeAirMps"].isNull(), "missing air became a number");
            scene.windMps = -20;
            scene.state.speedMps = std::numeric_limits<double>::quiet_NaN();
            capture(QStringLiteral("hud-invalid-motion"));
            const auto invalid = frames.last().toObject()["telemetry"].toObject();
            require(invalid["rpm"].isNull() && invalid["vehicleKmh"].isNull() && invalid["relativeAirMps"].isNull(), "invalid motion masqueraded as valid");
            scene.state.speedMps = 12.5;
            scene.windMps = 32.5;
            scene.crossWindMps = 0;
            capture(QStringLiteral("hud-reverse-air"));
            require(scene.smoke_->enhanced && frames.last().toObject()["telemetry"].toObject()["relativeAirMps"].toDouble() == 20,
                    "reverse air failed");
            scene.electric = true;
            scene.state.speedMps = scene.state.shaftSpeedRadS = scene.windMps = 0;
            capture(QStringLiteral("hud-zero-ev"));
            const auto zero = frames.last().toObject()["telemetry"].toObject();
            require(zero["rpm"].toDouble(-1) == 0 && zero["vehicleKmh"].toDouble(-1) == 0 && zero["relativeAirMps"].toDouble(-1) == 0 && scene.smoke_->vertices.empty(),
                    "valid zero values became unavailable or emitted smoke");
            scene.windMps = -20;
            scene.state.timeS = 2;
            QApplication::processEvents();
            scene.clearFocus();
            scene.repaint();
            const auto visible = scene.grab().toImage();
            QString error;
            const auto visibleExportPath = directory.filePath("hud-visible-export.png");
            require(scene.saveViewportImage(visibleExportPath, &error) && lifecyclePixels(QImage(visibleExportPath)) == lifecyclePixels(visible),
                    "visible HUD export did not preserve pixels");
            const auto before = lifecycleSnapshot(scene.state);
            scene.showHud = false;
            const auto hidden = capture(QStringLiteral("hud-hidden"));
            const QRect topLeft(12, 12, 292, 180);
            require(visible.copy(topLeft) != hidden.copy(topLeft), "HUD toggle did not change native pixels");
            const auto exportPath = directory.filePath("hud-hidden-export.png");
            require(scene.saveViewportImage(exportPath, &error), "HUD export failed");
            require(lifecyclePixels(QImage(exportPath)) == lifecyclePixels(hidden) && QFileInfo::exists(exportPath + ".json"), "export omitted HUD state or metadata");
            scene.state.timeS = 2.08;
            scene.repaint();
            const auto advanced = scene.grab().toImage();
            require(advanced != hidden && advanced.save(directory.filePath("hud-motion-next.png")), "smoke animation frozen");
            require(scene.grab().toImage() == advanced, "paused HUD/smoke pixels changed");
            scene.state.timeS = 2.16;
            scene.repaint();
            const auto next = scene.grab().toImage();
            require(next != advanced && next.save(directory.filePath("hud-motion-end.png")), "smoke animation stopped at midpoint");
            const QJsonArray motionDifferences{lifecycleDifference(hidden, advanced), lifecycleDifference(advanced, next)};
            scene.state.timeS = 2;
            require(lifecycleSnapshot(scene.state) == before, "HUD hide/export changed accepted state");
            QSaveFile file(directory.filePath("hud.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"passed", true}, {"snapshotsUnchanged", true}, {"hudToggle", true}, {"exportMatches", true}, {"animationChanged", true}, {"pauseEqual", true}, {"noDetachedSources", true}, {"motionDifferences", motionDifferences}, {"frames", frames}, {"scope", "synthetic native display QA; not CFD/scientific validation"}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "HUD report write failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            QFile diagnostic(directory.filePath("error.txt"));
            if (diagnostic.open(QIODevice::WriteOnly))
                diagnostic.write(error.what());
            qCritical("Tunnel HUD QA failed: %s", error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(40000, &host, [] { QApplication::exit(5); });
    return QApplication::exec();
}

int VehicleScene::tunnelPresentationQa(const QString& output) {
    const QDir directory(output);
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(1200, 850);
    host.show();
    QJsonArray frames;
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            VehicleScene scene(&host);
            scene.setProperty("tunnelQa", true);
            scene.resize(1200, 850);
            scene.state = vehicle::Experiment(vehicle::Config{}).snapshot();
            scene.windTunnel = true;
            scene.sculptedBody = true;
            scene.windMps = -20;
            scene.airflowDensity = 3;
            scene.showThermal = false;
            scene.setInspectionView(0);
            scene.show();
            scene.raise();
            QApplication::processEvents();
            require(!scene.grab().isNull() && scene.glReady_ && scene.smoke_, "presentation widget did not initialize");

            struct Shot {
                int view;
                double timeS;
                const char* name;
                bool nearBody;
            };
            const Shot shots[] = {
                {0, 2, "front-oblique", false},
                {1, 2, "rear-oblique", false},
                {2, 2, "top", false},
                {3, 2, "side", false},
                {3, 4, "side-t4", false},
                {3, 2, "near-body", true},
                {3, 2, "side-repeat", false},
                {3, 2, "reverse-wind", false},
                {3, 2, "side-wind-left", false},
                {3, 2, "side-wind-right", false},
            };
            QImage sideAtTwo;
            for (int i = 0; i < 10; ++i) {
                const auto& shot = shots[i];
                scene.state.timeS = shot.timeS;
                if (shot.nearBody)
                    scene.setCameraState({-58, 12, 4.4});
                else
                    scene.setInspectionView(shot.view);
                if (i == 7)
                    scene.windMps = 20;
                if (i >= 8) {
                    scene.windMps = -20;
                    scene.crossWindMps = i == 8 ? 8. : -8.;
                }
                QApplication::processEvents();
                // Hold the input state fixed as well as time/camera. Native
                // activation may otherwise remove the legitimate focus ring
                // between shots. Keyboard focus is covered by camera QA.
                scene.clearFocus();
                // Pixel-exact repeat checks must never grab a stale queued paint under CI load.
                scene.repaint();
                const auto image = scene.grab().toImage();
                require(!image.isNull(), "presentation grab failed");
                const auto png = QStringLiteral("presentation-%1-%2.png").arg(i).arg(shot.name);
                require(image.save(directory.filePath(png)), "presentation PNG write failed");
                scene.makeCurrent();
                auto* f = QOpenGLVersionFunctionsFactory::get<QOpenGLFunctions_2_1>(scene.context());
                require(f, "presentation GL2.1 functions unavailable");
                const auto glText = [](GLenum name) {
                    return QString::fromLatin1(reinterpret_cast<const char*>(glGetString(name)));
                };
                const QString glVersion = glText(GL_VERSION), glVendor = glText(GL_VENDOR), glRenderer = glText(GL_RENDERER);
                const auto error = glGetError();
                scene.doneCurrent();
                auto& r = *scene.smoke_;
                require(r.enhanced && !r.fallback && r.depthValid && r.enhancedDraws == 1 && !r.legacyDraws && r.reason.isEmpty(),
                        "presentation enhanced state mismatch");
                require(r.stateRestored && error == GL_NO_ERROR && r.glError == GL_NO_ERROR, "presentation GL state/error");
                if (i == 3)
                    sideAtTwo = image;
                const bool repeatEqual = i != 6 || image == sideAtTwo;
                QJsonObject frame{{"case", "presentation"}, {"index", i}, {"name", shot.name}, {"view", shot.view}, {"timeS", shot.timeS}, {"nearBody", shot.nearBody}, {"windMps", scene.windMps}, {"crossWindMps", scene.crossWindMps}, {"png", png}, {"glVersion", glVersion}, {"glProfile", QString::number(scene.context()->format().profile())}, {"glVendor", glVendor}, {"glRenderer", glRenderer}, {"enhanced", r.enhanced}, {"fallback", r.fallback}, {"reason", r.reason}, {"depthSofteningActive", r.enhanced && r.depthValid}, {"enhancedDraws", static_cast<int>(r.enhancedDraws)}, {"legacyDraws", static_cast<int>(r.legacyDraws)}, {"stateRestored", r.stateRestored}, {"glError", static_cast<int>(error ? error : r.glError)}};
                if (i == 6)
                    frame["pauseRepeatEqual"] = repeatEqual;
                require(repeatEqual, "pause/repeat changed native pixels");
                frames.append(frame);
            }
            const auto texture = scene.smoke_->depthTexture, framebuffer = scene.smoke_->depthFbo;
            const auto program = scene.smoke_->program, buffer = scene.smoke_->vbo;
            scene.hide();
            scene.releaseGL();
            scene.makeCurrent();
            auto* f = QOpenGLVersionFunctionsFactory::get<QOpenGLFunctions_2_1>(scene.context());
            require(f, "presentation GL2.1 unavailable after release");
            const bool released = !scene.smoke_->depthTexture && !scene.smoke_->depthFbo && !scene.smoke_->program && !scene.smoke_->vbo &&
                                  (!texture || !glIsTexture(texture)) && (!framebuffer || !scene.context()->functions()->glIsFramebuffer(framebuffer)) &&
                                  (!program || !f->glIsProgram(program)) && (!buffer || !f->glIsBuffer(buffer));
            scene.doneCurrent();
            const auto creates = scene.smoke_->creates, deletes = scene.smoke_->deletes;
            require(released && creates == deletes, "presentation resources leaked");
            QSaveFile file(directory.filePath("presentation.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"case", "presentation"}, {"completed", frames.size()}, {"resourceCreates", static_cast<int>(creates)}, {"resourceDeletes", static_cast<int>(deletes)}, {"frames", frames}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "presentation JSON write failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            QFile diagnostic(directory.filePath("error.txt"));
            if (diagnostic.open(QIODevice::WriteOnly))
                diagnostic.write(error.what());
            qCritical("Tunnel presentation QA failed: %s", error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(60000, &host, [] { QApplication::exit(5); });
    return QApplication::exec();
}

int VehicleScene::tunnelMatrixQa(const QString& output) {
    const QDir directory(output);
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(800, 600);
    host.show();
    QJsonArray frames;
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            VehicleScene scene(&host);
            scene.resize(640, 480);
            scene.setProperty("tunnelQa", true);
            scene.neutralBody = true;
            scene.electric = true;
            scene.windTunnel = true;
            scene.showThermal = false;
            scene.showAirflow = true;
            scene.state = vehicle::Experiment(vehicle::Config{}).snapshot();
            scene.state.timeS = 2;
            vehicle::ExtendedSnapshot ext;
            ext.motion = scene.state;
            ext.motion.timeS = 2;
            ext.relativeAirSpeedMps = 20;
            ext.lateralVelocityMps = 0;
            scene.extendedState = ext;
            scene.show();
            scene.raise();
            QApplication::processEvents();
            require(!scene.grab().isNull() && scene.glReady_ && scene.smoke_, "matrix widget did not initialize");
            const double winds[5][2] = {{-20, 0}, {20, 0}, {0, -10}, {0, 10}, {-20, -10}};
            const char* windNames[5] = {"-X", "+X", "-Y", "+Y", "diag"};
            std::vector<QImage> tiles;
            int index = 0;
            for (int profile = 0; profile < 3; ++profile)
                for (int w = 0; w < 5; ++w)
                    for (int density : {1, 3})
                        for (int view = 0; view < 4; ++view) {
                            scene.bodyProfile = static_cast<vehicle::display::BodyProfile>(profile);
                            scene.extendedState->relativeAirSpeedMps = -winds[w][0];
                            scene.extendedState->lateralVelocityMps = 0;
                            scene.crossWindMps = winds[w][1];
                            scene.airflowDensity = density;
                            scene.extendedState->motion.timeS = 2;
                            scene.setInspectionView(view);
                            QApplication::processEvents();
                            const auto image = scene.grab().toImage();
                            require(!image.isNull(), "matrix grab failed");
                            const auto png = QStringLiteral("matrix-%1-%2-d%3-v%4.png").arg(profile).arg(windNames[w]).arg(density).arg(view);
                            require(image.save(directory.filePath(png)), "matrix PNG write failed");
                            auto& r = *scene.smoke_;
                            if (!(r.enhanced && !r.fallback && r.depthValid && r.enhancedDraws == 1 && !r.legacyDraws &&
                                  r.glError == 0)) {
                                QFile detail(directory.filePath("error-detail.txt"));
                                if (detail.open(QIODevice::WriteOnly))
                                    detail.write(QStringLiteral("profile=%1 wind=%2 density=%3 view=%4 status=%5 reason=%6 fallback=%7")
                                                     .arg(profile)
                                                     .arg(windNames[w])
                                                     .arg(density)
                                                     .arg(view)
                                                     .arg(static_cast<int>(r.cache.current().status))
                                                     .arg(r.reason)
                                                     .arg(r.fallback)
                                                     .toUtf8());
                                throw std::runtime_error("matrix enhanced state mismatch");
                            }
                            require(r.queue.size() <= r.queueLimit && r.queueSorted, "matrix queue unbounded/unsorted");
                            QJsonObject frame{{"case", "matrix"}, {"index", index}, {"profile", profile}, {"wind", windNames[w]}, {"density", density}, {"view", view}, {"timeS", 2}, {"png", png}, {"enhanced", r.enhanced}, {"fallback", r.fallback}, {"glError", static_cast<int>(r.glError)}, {"queueSize", static_cast<int>(r.queue.size())}, {"queueLimit", static_cast<int>(r.queueLimit)}, {"depthSofteningActive", r.enhanced && r.depthValid}};
                            frames.append(frame);
                            tiles.push_back(image.scaled(160, 120, Qt::IgnoreAspectRatio, Qt::SmoothTransformation));
                            ++index;
                        }
            require(index == 120, "matrix did not run 120 combinations");
            const int cols = 10, rows = 12, tw = 160, th = 120, label = 14;
            QImage sheet(cols * tw, rows * (th + label), QImage::Format_RGB32);
            sheet.fill(QColor("#0d151d"));
            QPainter painter(&sheet);
            painter.setPen(QColor("#cfe6f5"));
            for (int i = 0; i < static_cast<int>(tiles.size()); ++i) {
                const int x = (i % cols) * tw, y = (i / cols) * (th + label);
                painter.drawImage(QRect(x, y, tw, th), tiles[static_cast<std::size_t>(i)]);
                painter.drawText(QRect(x + 2, y + th, tw - 4, label), Qt::AlignLeft | Qt::AlignVCenter,
                                 QString::number(i));
            }
            painter.end();
            require(sheet.save(directory.filePath("matrix-contact.png")), "matrix contact sheet write failed");
            QSaveFile file(directory.filePath("matrix.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"case", "matrix"}, {"completed", frames.size()}, {"columns", cols}, {"rows", rows}, {"frames", frames}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(),
                    "matrix JSON write failed");
            scene.hide();
            scene.releaseGL();
            QApplication::exit(0);
        } catch (const std::exception& error) {
            QFile diagnostic(directory.filePath("error.txt"));
            if (diagnostic.open(QIODevice::WriteOnly))
                diagnostic.write(error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(600000, &host, [] { QApplication::exit(5); });
    return QApplication::exec();
}

int VehicleScene::tunnelLifecycleQa(const QString& output) {
    const QDir directory(output);
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(800, 600);
    host.show();
    QJsonArray cyclesJson;
    QJsonArray phases;
    QJsonObject diagnostics{{"case", "lifecycle"}, {"schema", "lifecycle-presentation-diagnostics-1"}};
    const auto persist = [&] {
        diagnostics["phases"] = phases;
        diagnostics["cycles"] = cyclesJson;
        QSaveFile file(directory.filePath("lifecycle-diagnostics.json"));
        const auto bytes = QJsonDocument(diagnostics).toJson();
        if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
            throw std::runtime_error("lifecycle.diagnostic_write_failed");
    };
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            bool cameraStable = false, pauseEqual = false, stepChanged = false, resetEqual = false;
            for (int cycle = 0; cycle < 20; ++cycle) {
                auto scene = std::make_unique<VehicleScene>(&host);
                scene->setProperty("tunnelQa", true);
                scene->setProperty("lifecycleDiagnostics", true);
                scene->resize(640, 480);
                scene->neutralBody = true;
                scene->electric = true;
                scene->windTunnel = true;
                scene->windMps = -20;
                scene->airflowDensity = 3;
                scene->showThermal = false;
                scene->state = vehicle::Experiment(vehicle::Config{}).snapshot();
                scene->state.timeS = 2;
                scene->setInspectionView(0);
                scene->show();
                scene->raise();
                QApplication::processEvents();
                require(!scene->grab().isNull() && scene->glReady_ && scene->smoke_, "lifecycle widget did not initialize");
                auto& r = *scene->smoke_;
                const auto capture = [&](const QString& name, const QImage* reference = nullptr, bool controlledUi = true) {
                    // Whole-widget equality requires identical UI inputs as well as geometry.
                    // The separate focus probe retains and checks the visible focus border.
                    if (controlledUi) {
                        scene->setFocusPolicy(Qt::NoFocus);
                        scene->clearFocus();
                        scene->update();
                        scene->hud_->update();
                        QApplication::processEvents(QEventLoop::ExcludeUserInputEvents);
                    }
                    const auto frameBefore = scene->frameCount;
                    const auto image = scene->grab().toImage();
                    require(!image.isNull(), "lifecycle.capture_null");
                    const auto png = QStringLiteral("phase-%1-%2.png").arg(cycle).arg(name);
                    require(image.save(directory.filePath(png)), "lifecycle.phase_png_write_failed");
                    QJsonObject phase{{"name", name}, {"cycle", cycle}, {"png", png}, {"target", lifecycleSnapshot(scene->state)}, {"glSnapshot", QJsonObject::fromVariantMap(scene->property("lifecycleGlSnapshot").toMap())}, {"hudSnapshot", QJsonObject::fromVariantMap(scene->property("lifecycleHudSnapshot").toMap())}, {"source", scene->property("lifecycleSource").toString()}, {"glFrame", static_cast<double>(scene->property("lifecycleGlFrame").toULongLong())}, {"hudFrame", static_cast<double>(scene->property("lifecycleHudFrame").toULongLong())}, {"frameBefore", static_cast<double>(frameBefore)}, {"frameAfter", static_cast<double>(scene->frameCount)}, {"widget", QString::number(reinterpret_cast<quintptr>(scene.get()), 16)}, {"context", QString::number(reinterpret_cast<quintptr>(scene->context()), 16)}, {"width", image.width()}, {"height", image.height()}, {"format", static_cast<int>(image.format())}, {"dpr", image.devicePixelRatio()}, {"decodedSha256", lifecyclePixels(image)}, {"focus", scene->hasFocus()}, {"hudFocus", scene->property("lifecycleHudFocus").toBool()}, {"activeWindow", scene->isActiveWindow()}, {"visible", scene->isVisible()}, {"focusWidget", QString::number(reinterpret_cast<quintptr>(QApplication::focusWidget()), 16)}, {"camera", QJsonArray{scene->azimuthDeg_, scene->elevationDeg_, scene->distanceM_}}, {"showHud", scene->showHud}, {"generations", static_cast<double>(r.cache.generations())}, {"inputCurrent", r.inputCurrent}, {"enhanced", r.enhanced}, {"fallback", r.fallback}, {"reason", r.reason}, {"creates", static_cast<int>(r.creates)}, {"deletes", static_cast<int>(r.deletes)}, {"queueCapacity", static_cast<double>(r.queue.capacity())}, {"stateRestored", r.stateRestored}};
                    if (const auto& identity = r.cache.current().identity) {
                        const auto& flow = identity->input;
                        phase["flow"] = QJsonObject{{"timeS", flow.timeS}, {"relativeTravelM", flow.relativeTravelM}, {"flowX", flow.flowX}, {"flowY", flow.flowY}, {"density", flow.density}, {"algorithm", static_cast<int>(identity->algorithmVersion)}, {"seed", static_cast<int>(identity->seed)}};
                    }
                    scene->makeCurrent();
                    GLint viewport[4]{};
                    glGetIntegerv(GL_VIEWPORT, viewport);
                    const auto text = [](GLenum field) { const auto* value = glGetString(field);return value ? QString::fromLatin1(reinterpret_cast<const char*>(value)) : QString{}; };
                    phase["glVendor"] = text(GL_VENDOR);
                    phase["glRenderer"] = text(GL_RENDERER);
                    phase["glVersion"] = text(GL_VERSION);
                    phase["glError"] = static_cast<int>(glGetError());
                    phase["defaultFbo"] = static_cast<int>(scene->defaultFramebufferObject());
                    phase["viewport"] = QJsonArray{viewport[0], viewport[1], viewport[2], viewport[3]};
                    scene->doneCurrent();
                    if (reference)
                        phase["difference"] = lifecycleDifference(*reference, image);
                    const auto target = lifecycleSnapshot(scene->state);
                    const bool versionMatches = QJsonObject::fromVariantMap(scene->property("lifecycleGlSnapshot").toMap()) == target &&
                                                QJsonObject::fromVariantMap(scene->property("lifecycleHudSnapshot").toMap()) == target &&
                                                scene->property("lifecycleGlFrame") == scene->property("lifecycleHudFrame");
                    phase["versionMatches"] = versionMatches;
                    phase["controlledUi"] = controlledUi;
                    phases.append(phase);
                    persist();
                    require(versionMatches, "lifecycle.presentation_version_mismatch");
                    require(!controlledUi || (!scene->hasFocus() && !scene->property("lifecycleHudFocus").toBool()), "lifecycle.controlled_ui_changed");
                    return image;
                };
                if (cycle == 0) {
                    capture("initial");
                    const bool focusProbe = qgetenv("VEHICLE_LIFECYCLE_PROBE") == "focus";
                    if (focusProbe) {
                        scene->setFocusPolicy(Qt::StrongFocus);
                        host.raise();
                        host.activateWindow();
                        scene->setFocus(Qt::OtherFocusReason);
                        QElapsedTimer focusDeadline;
                        focusDeadline.start();
                        while (!scene->hasFocus() && focusDeadline.elapsed() < 2000)
                            QApplication::processEvents();
                        require(scene->hasFocus(), "lifecycle.focus_probe_activation_failed");
                        scene->update();
                        QApplication::processEvents();
                        const auto geometry = r.cache.current();
                        const auto focused = capture("focus-on", nullptr, false);
                        scene->clearFocus();
                        scene->update();
                        QApplication::processEvents();
                        const auto unfocused = capture("focus-off", &focused, false);
                        const auto difference = lifecycleDifference(focused, unfocused);
                        diagnostics["focusContract"] = QJsonObject{{"sameGeometry", geometry == r.cache.current()}, {"difference", difference}, {"focusAfterClear", scene->hasFocus()}};
                        persist();
                        require(!scene->hasFocus() && geometry == r.cache.current() && difference["changedPixels"].toInt() > 0 && difference["interiorChangedPixels"].toInt() == 0, "lifecycle.focus_border_contract_failed");
                    }
                    const auto before = r.cache.current();
                    scene->setInspectionView(2);
                    QApplication::processEvents();
                    capture("camera2");
                    scene->setInspectionView(0);
                    QApplication::processEvents();
                    if (focusProbe) {
                        scene->setFocus(Qt::OtherFocusReason);
                        scene->update();
                        QApplication::processEvents();
                    }
                    const auto paused = capture("camera0");
                    const auto pausedGeometry = r.cache.current();
                    cameraStable = r.cache.current() == before;
                    scene->grab();
                    if (focusProbe) {
                        scene->clearFocus();
                        scene->update();
                        QApplication::processEvents();
                    }
                    pauseEqual = capture("pause", &paused) == paused;
                    scene->state.timeS = 2.25;
                    QApplication::processEvents();
                    stepChanged = capture("step", &paused) != paused;
                    const bool stepConsumed = r.cache.current().identity && r.cache.current().identity->input.timeS == 2.25 && r.cache.current() != pausedGeometry;
                    scene->state.timeS = 2;
                    QApplication::processEvents();
                    resetEqual = capture("reset", &paused) == paused;
                    const bool resetGeometry = r.cache.current() == pausedGeometry;
                    diagnostics["cameraCenterStable"] = cameraStable;
                    diagnostics["pauseEqual"] = pauseEqual;
                    diagnostics["stepChanged"] = stepChanged;
                    diagnostics["resetEqual"] = resetEqual;
                    diagnostics["stepConsumed"] = stepConsumed;
                    diagnostics["resetGeometry"] = resetGeometry;
                    persist();
                    require(cameraStable, "lifecycle.camera_geometry_changed");
                    require(pauseEqual, "lifecycle.pause_pixels_changed");
                    require(stepChanged, "lifecycle.step_pixels_unchanged");
                    require(resetEqual, "lifecycle.reset_pixels_changed");
                    require(stepConsumed, "lifecycle.step_flow_not_consumed");
                    require(resetGeometry, "lifecycle.reset_geometry_changed");
                    require(cameraStable && pauseEqual && stepChanged && resetEqual,
                            "lifecycle snapshot controls failed");
                    require(paused.save(directory.filePath("lifecycle-cycle0.png")),
                            "lifecycle PNG write failed");
                }
                if (cycle == 19)
                    require(scene->grab().toImage().save(directory.filePath("lifecycle-cycle19.png")),
                            "lifecycle PNG write failed");
                const auto creates = r.creates;
                const auto capacity = r.queue.capacity();
                scene->hide();
                scene->releaseGL();
                require(r.creates == r.deletes, "lifecycle resources leaked");
                cyclesJson.append(QJsonObject{{"cycle", cycle}, {"creates", static_cast<int>(creates)}, {"deletes", static_cast<int>(r.deletes)}, {"queueCapacity", static_cast<int>(capacity)}});
                persist();
                scene.reset();
            }
            QSaveFile file(directory.filePath("lifecycle.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"case", "lifecycle"}, {"completed", cyclesJson.size()}, {"cycles", cyclesJson}, {"cameraCenterStable", cameraStable}, {"pauseEqual", pauseEqual}, {"stepChanged", stepChanged}, {"resetEqual", resetEqual}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(),
                    "lifecycle JSON write failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            diagnostics["failure"] = error.what();
            try {
                persist();
            } catch (const std::exception& io) {
                qCritical("lifecycle diagnostic persistence failed: %s", io.what());
            }
            QFile diagnostic(directory.filePath("error.txt"));
            if (diagnostic.open(QIODevice::WriteOnly))
                diagnostic.write(error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(120000, &host, [&] {
        diagnostics["failure"] = "lifecycle.watchdog_timeout";
        try {
            persist();
        } catch (const std::exception& error) {
            qCritical("lifecycle timeout diagnostic failed: %s", error.what());
        }
        QApplication::exit(5);
    });
    return QApplication::exec();
}

int VehicleScene::tunnelPairedQa(const QString& output) {
    const QDir directory(output);
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(920, 560);
    host.show();
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            std::array<std::unique_ptr<VehicleScene>, 2> scenes;
            for (int i = 0; i < 2; ++i) {
                scenes[i] = std::make_unique<VehicleScene>(&host);
                scenes[i]->setProperty("tunnelQa", true);
                scenes[i]->setGeometry(20 + i * 450, 20, 430, 500);
                scenes[i]->neutralBody = true;
                scenes[i]->electric = true;
                scenes[i]->windTunnel = true;
                scenes[i]->windMps = -20;
                scenes[i]->airflowDensity = 3;
                scenes[i]->showThermal = false;
                scenes[i]->state = vehicle::Experiment(vehicle::Config{}).snapshot();
                scenes[i]->state.timeS = 2;
                scenes[i]->bodyProfile = static_cast<vehicle::display::BodyProfile>(i == 0 ? 0 : 2);
                scenes[i]->setInspectionView(i);
                scenes[i]->show();
            }
            QApplication::processEvents();
            for (auto& scene : scenes)
                require(!scene->grab().isNull() && scene->glReady_ && scene->smoke_, "paired widget did not initialize");
            require(scenes[0]->context()->shareGroup() == scenes[1]->context()->shareGroup(),
                    "paired widgets did not exercise a shared namespace");
            auto& a = *scenes[0]->smoke_;
            auto& b = *scenes[1]->smoke_;
            const bool distinct = a.program && b.program && a.program != b.program && a.vbo && b.vbo &&
                                  a.vbo != b.vbo && a.depthTexture && b.depthTexture && a.depthTexture != b.depthTexture &&
                                  a.depthFbo && b.depthFbo && a.depthFbo != b.depthFbo;
            require(distinct, "paired widgets reused smoke resources");
            for (int i = 0; i < 2; ++i) {
                scenes[i]->raise();
                const auto image = scenes[i]->grab().toImage();
                require(!image.isNull() && image.save(directory.filePath(QStringLiteral("paired-%1.png").arg(i))),
                        "paired PNG write failed");
            }
            const auto peerProgram = b.program, peerVbo = b.vbo, peerTexture = b.depthTexture, peerFbo = b.depthFbo;
            scenes[0]->hide();
            scenes[0]->releaseGL();
            scenes[0].reset();
            scenes[1]->makeCurrent();
            auto* f = QOpenGLVersionFunctionsFactory::get<QOpenGLFunctions_2_1>(scenes[1]->context());
            require(f, "paired GL2.1 functions unavailable");
            const bool peerSurvived = f->glIsProgram(peerProgram) && f->glIsBuffer(peerVbo) && glIsTexture(peerTexture) &&
                                      scenes[1]->context()->functions()->glIsFramebuffer(peerFbo);
            scenes[1]->doneCurrent();
            require(peerSurvived, "closing one paired widget destroyed the peer");
            require(scenes[1]->grab().toImage().save(directory.filePath("paired-peer.png")),
                    "paired peer PNG write failed");
            scenes[1]->hide();
            scenes[1]->releaseGL();
            QSaveFile file(directory.filePath("paired.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"case", "paired"}, {"completed", 2}, {"resourceDistinct", distinct}, {"peerSurvived", peerSurvived}, {"windTunnel", true}, {"density", 3}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(),
                    "paired JSON write failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            QFile diagnostic(directory.filePath("error.txt"));
            if (diagnostic.open(QIODevice::WriteOnly))
                diagnostic.write(error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(60000, &host, [] { QApplication::exit(5); });
    return QApplication::exec();
}

int VehicleScene::tunnelFallbackQa(const QString& output) {
    const QDir directory(output);
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(800, 600);
    host.show();
    QJsonArray frames;
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            // Regress compact pressure + shader/depth fallback together.
            QSaveFile pressureFile(directory.filePath("pressure-fixture.json"));
            const QByteArray pressureBytes = R"({"schema":"vehicle.pressure-surface.v1","bodyId":"original-fastback","geometryVersion":"modular-body-2","coverage":"partial_surface","frame":"body_display_datum_x_forward_y_left_z_up","lengthUnit":"m","pressureUnit":"Pa","pressureDefinition":"gauge","gaugeReferencePa":101325,"normalConvention":"solid_outward_winding","provenance":"assumed","sourceReference":"synthetic QA patch, not vehicle data","case":{"flowXMps":-20,"flowYMps":0,"recordedTimeS":0,"roadGrade":0},"applicability":"fixed_imported_case_only","momentReferencePointM":[0,1,0],"triangles":[{"a":[0,0,1],"b":[1,0,1],"c":[0,1,1],"pressurePa":100}]})";
            require(pressureFile.open(QIODevice::WriteOnly) && pressureFile.write(pressureBytes) == pressureBytes.size() && pressureFile.commit(), "pressure QA fixture write failed");
            for (int i = 0; i < 2; ++i) {
                auto scene = std::make_unique<VehicleScene>(&host);
                scene->setProperty("tunnelQa", true);
                scene->setProperty("uiQaDiagnostics", true);
                scene->resize(580, 420);
                scene->neutralBody = true;
                scene->electric = true;
                scene->windTunnel = true;
                scene->windMps = -20;
                scene->airflowDensity = 3;
                scene->showThermal = false;
                scene->qaBadShader_ = i == 0;
                scene->qaDepthFailure_ = i == 0 ? 0 : 1;
                scene->state = vehicle::Experiment(vehicle::Config{}).snapshot();
                scene->state.timeS = 2;
                scene->importPressure(directory.filePath("pressure-fixture.json"));
                require(scene->pressureScale().has_value(), "compact fallback pressure fixture missing");
                scene->setInspectionView(0);
                scene->show();
                scene->raise();
                QApplication::processEvents();
                const auto image = scene->grab().toImage();
                require(!image.isNull(), "fallback grab failed");
                const auto png = QStringLiteral("fallback-%1.png").arg(i);
                require(image.save(directory.filePath(png)), "fallback PNG write failed");
                auto& r = *scene->smoke_;
                require(!r.enhanced && r.fallback && r.legacyDraws == 3 && !r.reason.isEmpty() && r.glError == 0,
                        "fallback state mismatch");
                require(scene->property("smokeNotice").toString().startsWith(QStringLiteral("Smoke fallback / basic lines:")),
                        "render failure was mislabelled as missing air input");
                frames.append(QJsonObject{{"case", "fallback"}, {"index", i}, {"png", png}, {"enhanced", r.enhanced}, {"fallback", r.fallback}, {"legacyDraws", static_cast<int>(r.legacyDraws)}, {"reason", r.reason}, {"pressureLoaded", scene->pressureScale().has_value()}, {"width", scene->width()}, {"height", scene->height()}, {"glError", static_cast<int>(r.glError)}});
                scene->hide();
                scene->releaseGL();
            }
            QSaveFile file(directory.filePath("fallback.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"case", "fallback"}, {"completed", frames.size()}, {"frames", frames}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(),
                    "fallback JSON write failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            QFile diagnostic(directory.filePath("error.txt"));
            if (diagnostic.open(QIODevice::WriteOnly))
                diagnostic.write(error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(60000, &host, [] { QApplication::exit(5); });
    return QApplication::exec();
}
int VehicleScene::tunnelTimingQa(const QString& output) {
    const QDir directory(output);
    QApplication::setQuitOnLastWindowClosed(false);
    QWidget host;
    host.resize(1000, 700);
    VehicleScene scene(&host);
    scene.setGeometry(host.rect());
    scene.state = vehicle::Experiment(vehicle::Config{}).snapshot();
    scene.windTunnel = true;
    scene.windMps = -20;
    scene.airflowDensity = 3;
    scene.showThermal = false;
    host.show();
    QTimer::singleShot(200, &host, [&] {
        try {
            const auto require = [](bool ok, const char* message) {
                if (!ok)
                    throw std::runtime_error(message);
            };
            const auto drain = [](VehicleScene& view) {
                QElapsedTimer deadline;
                deadline.start();
                do {
                    view.pollGpuTiming();
                    if (!view.frameTimingInfo()["pending"].toInt())
                        return;
                    QEventLoop loop;
                    QTimer::singleShot(5, &loop, &QEventLoop::quit);
                    loop.exec();
                } while (deadline.elapsed() < 2000);
            };
            const auto aligned = [](const VehicleScene& view, std::size_t count) {
                return view.renderTimesMs.size() == count && view.renderStartMs.size() == count && view.gpuTimesMs.size() == count && view.frameContents.size() == count &&
                       std::all_of(view.renderTimesMs.begin(), view.renderTimesMs.end(), [](double ms) { return std::isfinite(ms) && ms >= 0; }) &&
                       std::all_of(view.gpuTimesMs.begin(), view.gpuTimesMs.end(), [](auto ms) { return !ms || (std::isfinite(*ms) && *ms >= 0); });
            };
            const auto before = scene.grab().toImage();
            require(!before.isNull() && scene.glReady_, "timing QA GL initialization failed");
            // The desktop first paints the road, then applies --tunnel. A GL
            // error in that first pass must not poison smoke allocation later.
            scene.makeCurrent();
            require(glGetError() == GL_NO_ERROR, "GL error before road transition QA");
            scene.windTunnel = false;
            scene.paintGL();
            require(glGetError() == GL_NO_ERROR, "road pass generated a GL error before tunnel transition");
            scene.windTunnel = true;
            scene.paintGL();
            require(glGetError() == GL_NO_ERROR && scene.smoke_->enhanced && !scene.smoke_->fallback && scene.smoke_->reason.isEmpty(),
                    "road-to-tunnel transition degraded smoke without a resize");
            scene.doneCurrent();
            const auto accepted = scene.state;
            const auto camera = scene.cameraState();
            scene.beginFrameTiming(16);
            for (int i = 0; i < 20; ++i)
                scene.grab(); // QA readback only; never used as a performance sample.
            scene.stopFrameTiming();
            drain(scene);
            const auto timing = scene.frameTimingInfo();
            require(aligned(scene, 16), "CPU/GPU frame alignment failed");
            require(std::all_of(scene.frameContents.begin(), scene.frameContents.end(), [](const auto& frame) {
                        return frame.glValid && frame.windTunnel && frame.enhancedSmoke && !frame.fallback && frame.inputCurrent &&
                               frame.density == 3 && frame.ribbons == 27 && frame.samples == 1539 && frame.puffs == 648;
                    }),
                    "timing accepted missing or fallback smoke workload");
            if (timing["supported"].toBool())
                require(timing["resolved"].toInt() == 16, "supported GPU query did not produce real samples");
            else
                require(timing["resolved"].toInt() == 0 && !timing["reason"].toString().isEmpty(), "unsupported GPU masqueraded as data");
            const bool pixelsUnchanged = scene.grab().toImage() == before && scene.state.timeS == accepted.timeS &&
                                         scene.state.positionM == accepted.positionM && scene.cameraState() == camera;
            require(pixelsUnchanged, "measurement changed pixels or accepted inputs");
            scene.beginFrameTiming(2);
            scene.grab();
            scene.beginFrameTiming(7); // Outstanding previous-generation queries must not overwrite this run.
            require(scene.gpuTimesMs.empty() && scene.renderTimesMs.empty() && scene.frameContents.empty(), "restart retained prior samples");
            for (int i = 0; i < 10; ++i)
                scene.grab();
            scene.stopFrameTiming();
            drain(scene);
            require(aligned(scene, 7) && (!timing["supported"].toBool() || scene.frameTimingInfo()["resolved"].toInt() == 7), "restart mixed sample generations");

            VehicleScene unsupported(&host);
            unsupported.qaNoGpuTiming_ = true;
            unsupported.setGeometry(host.rect());
            unsupported.state = accepted;
            unsupported.show();
            unsupported.raise();
            unsupported.grab();
            unsupported.beginFrameTiming(3);
            for (int i = 0; i < 4; ++i)
                unsupported.grab();
            unsupported.stopFrameTiming();
            const auto missing = unsupported.frameTimingInfo();
            require(aligned(unsupported, 3) && !missing["supported"].toBool() && missing["resolved"].toInt() == 0 &&
                        missing["missing"].toInt() == 3 && missing["reason"].toString().contains(QStringLiteral("缺失")),
                    "unsupported timing did not preserve CPU and null GPU samples");

            scene.makeCurrent();
            auto* f = QOpenGLVersionFunctionsFactory::get<QOpenGLFunctions_2_1>(scene.context());
            require(f, "timing QA GL functions unavailable");
            std::vector<GLuint> ids;
            for (const auto& slot : scene.gpuTiming_->ring)
                if (slot.query)
                    ids.push_back(slot.query->objectId());
            require(glGetError() == GL_NO_ERROR, "timer queries generated a GL error");
            scene.releaseGL();
            scene.makeCurrent();
            for (const auto id : ids)
                require(f->glIsQuery(id) == GL_FALSE, "timer query leaked in its owning context");
            require(!scene.gpuTiming_, "timer context ownership was retained");
            scene.initializeGL();
            scene.doneCurrent();
            scene.raise();
            scene.beginFrameTiming(4);
            for (int i = 0; i < 5; ++i)
                scene.grab();
            scene.stopFrameTiming();
            drain(scene);
            require(aligned(scene, 4) && scene.frameTimingInfo()["supported"] == timing["supported"], "timer resource recreation failed");
            QSaveFile file(directory.filePath("timing.json"));
            const auto bytes = QJsonDocument(QJsonObject{{"passed", true}, {"roadTunnelTransition", true}, {"workloadVerified", true}, {"samplesAligned", true}, {"restartIsolated", true}, {"unsupportedMissing", true}, {"resourcesReleased", true}, {"pixelsUnchanged", pixelsUnchanged}, {"native", timing}, {"injectedUnsupported", missing}, {"scope", "native correctness QA; grab/readback timings are not performance evidence"}}).toJson();
            require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "timing report write failed");
            QApplication::exit(0);
        } catch (const std::exception& error) {
            QFile diagnostic(directory.filePath("error.txt"));
            if (diagnostic.open(QIODevice::WriteOnly))
                diagnostic.write(error.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(40000, &host, [] { QApplication::exit(5); });
    return QApplication::exec();
}

VehicleScene::~VehicleScene() {
    pendingMeanFlowPaths_.clear();
    if (meanFlowCancel_)
        meanFlowCancel_->store(true);
    if (meanFlowWorker_) {
        disconnect(meanFlowWorker_, nullptr, this, nullptr);
        meanFlowWorker_->requestInterruption();
        meanFlowWorker_->wait(); // At most the current bounded file/trace operation.
        delete meanFlowWorker_;
        meanFlowWorker_ = nullptr;
    }
    if (context())
        disconnect(context(), nullptr, this, nullptr);
    releaseGL();
}
void VehicleScene::releaseGL() {
    if (context() && context()->isValid()) {
        makeCurrent();
        if (QOpenGLContext::currentContext() == context()) {
            gpuTiming_.reset(); // Timer query objects belong to this exact context.
            if (smoke_)
                smoke_->release();
            if (renderCache_ && renderCache_->base)
                glDeleteLists(renderCache_->base, RenderCache::Count);
        }
        doneCurrent();
    }
    if (smoke_ && (smoke_->vbo || smoke_->program || smoke_->depthTexture || smoke_->depthFbo))
        smoke_->release();
    if (renderCache_)
        renderCache_->base = 0;
    glReady_ = false;
}
void VehicleScene::setInspectionView(int view) {
    // Preserve the six established native inspection positions exactly.
    static constexpr std::array<CameraState, 6> presets{{{-38, 22, 8.4}, {-142, 23, 8.4}, {-78, 52, 8.8}, {90, 7, 8.2}, {0, 6, 7.6}, {-180, 9, 8.0}}};
    if (view < 0 || static_cast<std::size_t>(view) >= presets.size())
        return;
    if (enteringCamera_)
        clearDisplayFocus(true);
    setCameraState(presets[static_cast<std::size_t>(view)], true);
}
VehicleScene::CameraState VehicleScene::cameraState() const {
    return {azimuthDeg_, elevationDeg_, distanceM_};
}
void VehicleScene::setCameraState(CameraState camera, bool notify) {
    if (!std::isfinite(camera.azimuthDeg) || !std::isfinite(camera.elevationDeg) || !std::isfinite(camera.distanceM))
        throw std::invalid_argument("Camera requires finite values");
    if (notify && turntable_)
        setTurntable(false);
    // Includes every existing inspection preset (rear -180, side elevation 6).
    azimuthDeg_ = enteringCamera_ ? std::remainder(camera.azimuthDeg, 360.) : std::clamp(camera.azimuthDeg, -180., 180.);
    elevationDeg_ = enteringCamera_ ? std::clamp(camera.elevationDeg, -85., 85.) : std::clamp(camera.elevationDeg, 6., 68.);
    distanceM_ = enteringCamera_ ? std::clamp(camera.distanceM, 1.2, focusDistanceM_) : std::clamp(camera.distanceM, 5.9, 24.);
    lastProjectionValid_ = false;
    if (enteringCamera_ && notify) {
        focusElapsedS_ = .4;
        focusFrom_.distanceM = focusDistanceM_;
        focusFrom_.azimuthDeg = focusYawDeg_ = azimuthDeg_;
    }
    update();
    if (notify && cameraChanged && !enteringCamera_)
        cameraChanged(cameraState());
}
void VehicleScene::setTurntable(bool enabled) {
    if (enabled && enteringCamera_)
        clearDisplayFocus(false);
    if (turntable_ == enabled) {
        if (enabled && turntableTimer_ && !turntableTimer_->isActive()) {
            turntableLast_ = std::chrono::steady_clock::now();
            turntableTimer_->start();
        }
        return;
    }
    turntable_ = enabled;
    if (enabled) {
        turntableLast_ = std::chrono::steady_clock::now();
        if (!turntableTimer_) {
            turntableTimer_ = new QTimer(this);
            turntableTimer_->setInterval(33);
            turntableTimer_->setTimerType(Qt::PreciseTimer);
            connect(turntableTimer_, &QTimer::timeout, this, [this] {
                if (!turntable_)
                    return;
                const auto now = std::chrono::steady_clock::now();
                const double seconds = std::clamp(std::chrono::duration<double>(now - turntableLast_).count(), 0., .2);
                turntableLast_ = now;
                azimuthDeg_ = std::remainder(azimuthDeg_ + seconds * 9., 360.);
                update();
            });
        }
        turntableTimer_->start();
        setFocus(Qt::OtherFocusReason);
    } else if (turntableTimer_) {
        turntableTimer_->stop();
    }
    update();
    if (turntableChanged)
        turntableChanged(enabled);
    if (inspectionStateChanged)
        inspectionStateChanged();
}

void VehicleScene::refreshMeasurementState() {
    if (measureA_ && measureB_) {
        const auto& a = *measureA_;
        const auto& b = *measureB_;
        measureDistanceM_ = std::sqrt((a[0] - b[0]) * (a[0] - b[0]) +
                                      (a[1] - b[1]) * (a[1] - b[1]) +
                                      (a[2] - b[2]) * (a[2] - b[2]));
        measureStatus_ = QStringLiteral("原始几何距离：%1 m").arg(measureDistanceM_, 0, 'f', 3);
    } else if (measureA_) {
        measureDistanceM_ = -1;
        measureStatus_ = QStringLiteral("测量：已取第一点，点击第二点");
    } else {
        measureDistanceM_ = -1;
        measureStatus_ = measureMode ? QStringLiteral("测量：点击车体表面或部件热点") : QStringLiteral("测量：关闭");
    }
}

void VehicleScene::clearMeasurements() {
    measureA_.reset();
    measureB_.reset();
    measurePartA_.clear();
    measurePartB_.clear();
    measureInstanceA_.clear();
    measureInstanceB_.clear();
    measureDistanceM_ = -1;
    measureStatus_ = measureMode ? QStringLiteral("测量：点击车体表面或部件热点") : QStringLiteral("测量：关闭");
    update();
}

bool VehicleScene::pickBodyPoint(const QPointF& position, std::array<double, 3>& point) {
    if (!vehicle::display::bodyInspectionAllowed(windTunnel, tunnelMode_)) {
        pickDiagnostic_ = QStringLiteral("实测切片不使用当前车身拾取");
        return false;
    }
    if (!lastProjectionValid_) {
        pickDiagnostic_ = QStringLiteral("projection unavailable");
        return false;
    }
    const int w = std::max(1, width()), h = std::max(1, height());
    const double nx = 2. * position.x() / w - 1.;
    const double ny = 1. - 2. * position.y() / h;
    QMatrix4x4 model, projection;
    for (int row = 0; row < 4; ++row)
        for (int column = 0; column < 4; ++column) {
            model(row, column) = static_cast<float>(lastModel_[column * 4 + row]);
            projection(row, column) = static_cast<float>(lastProjection_[column * 4 + row]);
        }
    bool invertible = false;
    const QMatrix4x4 inverse = (projection * model).inverted(&invertible);
    if (!invertible) {
        pickDiagnostic_ = QStringLiteral("camera matrix singular");
        return false;
    }
    const QVector4D nearClip = inverse * QVector4D(nx, ny, -1, 1);
    const QVector4D farClip = inverse * QVector4D(nx, ny, 1, 1);
    if (std::abs(nearClip.w()) < 1e-12 || std::abs(farClip.w()) < 1e-12)
        return false;
    const QVector4D nearPoint = nearClip / nearClip.w();
    const QVector4D farPoint = farClip / farClip.w();
    const Vec origin{nearPoint.x(), nearPoint.y(), nearPoint.z()};
    const Vec direction = unit({farPoint.x() - origin.x, farPoint.y() - origin.y, farPoint.z() - origin.z});
    const auto hitTriangle = [&](Vec a, Vec b, Vec c, double& distance) {
        const Vec edge1 = b - a, edge2 = c - a;
        const Vec pvec = cross(direction, edge2);
        const double determinant = dot(edge1, pvec);
        if (std::abs(determinant) < 1e-10)
            return false;
        const double inverseDeterminant = 1. / determinant;
        const Vec tvec = origin - a;
        const double u = dot(tvec, pvec) * inverseDeterminant;
        if (u < 0. || u > 1.)
            return false;
        const Vec qvec = cross(tvec, edge1);
        const double v = dot(direction, qvec) * inverseDeterminant;
        if (v < 0. || u + v > 1.)
            return false;
        distance = dot(edge2, qvec) * inverseDeterminant;
        return distance > 1e-5;
    };
    const auto visibleAt = [&](Vec p) {
        if (!sectionEnabled)
            return true;
        const double coordinate = sectionAxis == 0 ? p.x : sectionAxis == 1 ? p.y
                                                                            : p.z;
        return sectionRetainPositive ? coordinate + 1e-9 >= sectionOffsetM : coordinate <= sectionOffsetM + 1e-9;
    };
#if VEHICLE_INTERNAL_ORIGINAL_BODY
    const Shell& shell = neutralBody ? neutralShellGeometry(bodyProfile) : shellGeometry();
#else
    const Shell& shell = neutralShellGeometry(bodyProfile);
#endif
    double nearest = std::numeric_limits<double>::infinity();
    Vec hit{};
    const auto test = [&](const std::array<Vec, 3>& triangle, const QString& id, const QString& instance, Vec offset = {}) {
        const auto transform = partTransform(id, instance);
        const auto moved = [&](Vec p) {
            p = p + offset;
            const auto q = displayPoint({p.x, p.y, p.z}, id, instance);
            return Vec{q[0], q[1], q[2]};
        };
        double distance = 0;
        if (hitTriangle(moved(triangle[0]), moved(triangle[1]), moved(triangle[2]), distance) && distance < nearest) {
            const Vec candidate = origin + direction * distance;
            if (visibleAt(candidate)) {
                nearest = distance;
                auto source = transform.inversePoint({candidate.x, candidate.y, candidate.z});
                if (partsActive_ && id == "wheels" && instance.startsWith('F') && extendedState && std::isfinite(extendedState->steerAngleRad)) {
                    const auto* p = displayParts_.part("wheels", instance.toStdString());
                    source = vehicle::display::PartTransform::make(p->pivot, {}, 2, extendedState->steerAngleRad)->inversePoint(source);
                }
                if (partsActive_ && id == "wheels" && !instance.isEmpty()) {
                    const auto* p = displayParts_.part("wheels", instance.toStdString());
                    if (!p->spinEnabled)
                        source = vehicle::display::PartTransform::make(p->pivot, {}, 1, sourceWheelAngle(instance))->inversePoint(source);
                }
                hit = {source[0], source[1], source[2]};
                pickedPart_ = id;
                pickedInstance_ = instance;
            }
        }
    };
    if (partsActive_) {
        for (std::size_t i = 0; i < 8; ++i) {
            if ((i == 3 || i == 4) && !(showStructure || displayDisplaced()))
                continue;
            const auto id = partText(vehicle::display::DisplayParts::canonicalIds[i]);
            if (i == 2) {
                for (auto instance : vehicle::display::DisplayParts::wheelIds) {
                    const auto* p = displayParts_.part("wheels", instance);
                    for (const auto& triangle : renderCache_->partBoundaries[i].triangles)
                        test(triangle, id, partText(instance), {p->pivot[0], p->pivot[1], p->pivot[2]});
                }
            } else {
                const auto& triangles = renderCache_->partBoundaries[i].triangles;
                const std::size_t start = i == 5 && !(showStructure || displayDisplaced()) ? renderCache_->suspensionArmTriangles : 0;
                for (std::size_t j = start; j < triangles.size(); ++j)
                    test(triangles[j], id, {});
            }
        }
    } else
        for (const auto& face : shell) {
            std::array<Vec, 4> p;
            for (int i = 0; i < 4; ++i)
                p[i] = {face.vertices[i].position[0], face.vertices[i].position[1], face.vertices[i].position[2]};
            test({p[0], p[1], p[2]}, "body", {});
            test({p[0], p[2], p[3]}, "body", {});
        }
    if (!std::isfinite(nearest)) {
        pickDiagnostic_ = QStringLiteral("ray miss screen=(%1,%2) camera=(%3,%4,%5)").arg(position.x()).arg(position.y()).arg(azimuthDeg_).arg(elevationDeg_).arg(distanceM_);
        return false;
    }
    point = {hit.x, hit.y, hit.z};
    pickDiagnostic_ = QStringLiteral("ray hit (%1,%2,%3) distance=%4").arg(hit.x, 0, 'f', 3).arg(hit.y, 0, 'f', 3).arg(hit.z, 0, 'f', 3).arg(nearest, 0, 'f', 3);
    return true;
}

bool VehicleScene::addMeasurementPointAt(const QPointF& position) {
    if (!vehicle::display::bodyInspectionAllowed(windTunnel, tunnelMode_)) {
        pickDiagnostic_ = QStringLiteral("实测切片不使用当前车身测量");
        return false;
    }
    if (lastProjectionValid_)
        rebuildHotspots(lastModel_.data(), lastProjection_.data());
    std::array<double, 3> picked{};
    bool snapped = false;
    pickedPart_.clear();
    pickedInstance_.clear();
    double best = 18.;
    for (const auto& hotspot : hotspots_) {
        if (!hotspot.visible)
            continue;
        const double distance = std::hypot(hotspot.screen.x() - position.x(), hotspot.screen.y() - position.y());
        if (distance < best) {
            best = distance;
            picked = hotspot.anchor;
            const auto affiliation = hotspotPart(hotspot.id);
            pickedPart_ = affiliation.first;
            pickedInstance_ = affiliation.second;
            snapped = true;
        }
    }
    if (!snapped && explodedView && !partsActive_) {
        measureStatus_ = QStringLiteral("测量：分解视图下仅支持部件热点");
        update();
        return false;
    }
    if (!snapped && !pickBodyPoint(position, picked)) {
        measureStatus_ = QStringLiteral("测量：此处未命中车体表面（%1）").arg(pickDiagnostic_);
        update();
        return false;
    }
    if (!measureA_ || measureB_) {
        measureA_ = picked;
        measurePartA_ = pickedPart_;
        measureInstanceA_ = pickedInstance_;
        measureB_.reset();
        measurePartB_.clear();
        measureInstanceB_.clear();
    } else {
        measureB_ = picked;
        measurePartB_ = pickedPart_;
        measureInstanceB_ = pickedInstance_;
    }
    refreshMeasurementState();
    update();
    return true;
}

void VehicleScene::rebuildHotspots(const double* model, const double* projection) {
    if (!vehicle::display::bodyInspectionAllowed(windTunnel, tunnelMode_)) {
        for (auto& hotspot : hotspots_)
            hotspot.visible = false;
        return;
    }
    constexpr double e = 0, bodyLift = 0, cabinShift = 0, wheelOut = 0, axleOut = 0;
    auto& h = hotspots_;
    h[0] = {QStringLiteral("body"), QStringLiteral("车身外壳"), QStringLiteral("原创参数化显示几何；非厂家 CAD，不推导 CdA 或结构强度。"), {}, {0, 0, 1.02 + bodyLift}, false};
    h[1] = {QStringLiteral("cabin"), QStringLiteral("座舱"), QStringLiteral("右舵座舱与座椅为显示示意；不参与动力学或乘员约束计算。"), {}, {-.28 - .30 * e, 0, 1.10 + cabinShift}, false};
    h[2] = {QStringLiteral("front-axle"), QStringLiteral("前轴 / 轮胎"), QStringLiteral("显示轮半径 0.35 m；轮胎力在模型中按轴聚合，接触点未解析。"), {}, {wheelX + axleOut, .98 + wheelOut, .40}, false};
    h[3] = {QStringLiteral("rear-axle"), QStringLiteral("后轴 / 轮胎"), QStringLiteral("轮速、热状态来自接受快照；轮毂和悬架几何为示意。"), {}, {-wheelX - axleOut, .98 + wheelOut, .40}, false};
    h[4] = {electric ? QStringLiteral("ev-drive") : QStringLiteral("engine"),
            electric ? QStringLiteral("后电驱") : QStringLiteral("发动机 / 传动"),
            electric ? QStringLiteral("假设后驱电驱结构；功率流显示不等于电池功率或 SOC。")
                     : QStringLiteral("假设直六与固定扭矩分配；不是厂家控制器或热力学标定。"),
            {},
            {electric ? -1.00 : 1.10, 0, .57},
            false};
    h[5] = {QStringLiteral("aero"), QStringLiteral("尾部扩散器"), QStringLiteral("原创显示饰件；不自动生成气动力、下压力或 CFD 结果。"), {}, {-2.30, .74, .36 + bodyLift}, false};
    for (auto& hotspot : h) {
        const auto affiliation = hotspotPart(hotspot.id);
        const auto p = displayPoint(hotspot.anchor, affiliation.first, affiliation.second);
        hotspot.screen = project({p[0], p[1], p[2]}, model, projection, width(), height());
        hotspot.visible = hotspot.screen.x() >= 12 && hotspot.screen.x() <= width() - 12 &&
                          hotspot.screen.y() >= 90 && hotspot.screen.y() <= height() - 12;
    }
    if (selectedHotspot_ >= static_cast<int>(h.size()))
        selectedHotspot_ = -1;
}

QJsonArray VehicleScene::partHotspots() const {
    if (!vehicle::display::bodyInspectionAllowed(windTunnel, tunnelMode_))
        return {};
    QJsonArray result;
    if (!lastProjectionValid_)
        return result;
    for (const auto& hotspot : hotspots_)
        if (hotspot.visible) {
            const auto affiliation = hotspotPart(hotspot.id);
            result.append(QJsonObject{{"id", hotspot.id}, {"label", hotspot.label}, {"x", hotspot.screen.x()}, {"y", hotspot.screen.y()}, {"canonicalPart", affiliation.first}, {"instance", affiliation.second}, {"sourceAnchor", partVector(hotspot.anchor)}, {"displayAnchor", partVector(displayPoint(hotspot.anchor, affiliation.first, affiliation.second))}});
        }
    return result;
}

QJsonObject VehicleScene::inspectionState() const {
    QJsonArray points;
    QJsonArray anchors;
    for (const auto* point : {measureA_ ? &*measureA_ : nullptr, measureB_ ? &*measureB_ : nullptr})
        if (point)
            points.append(QJsonArray{(*point)[0], (*point)[1], (*point)[2]});
    const auto anchor = [&](const auto& p, const QString& part, const QString& instance) {
        if (p)
            anchors.append(QJsonObject{{"source", partVector(*p)}, {"canonicalPart", part}, {"instance", instance}, {"display", partVector(displayPoint(*p, part, instance))}});
    };
    anchor(measureA_, measurePartA_, measureInstanceA_);
    anchor(measureB_, measurePartB_, measureInstanceB_);
    const auto selected = selectedHotspot_ >= 0 ? hotspots_[static_cast<std::size_t>(selectedHotspot_)].id : QString{};
    return QJsonObject{{"exploded", explodedView},
                       {"explodeFraction", explodeFraction},
                       {"section", sectionEnabled},
                       {"sectionAxis", sectionAxis},
                       {"sectionOffsetM", sectionOffsetM},
                       {"sectionRetainPositive", sectionRetainPositive},
                       {"partHotspots", showPartHotspots},
                       {"selectedPart", selected},
                       {"measureMode", measureMode},
                       {"measurePoints", points},
                       {"measureAnchors", anchors},
                       {"measurementLabel", QStringLiteral("原始几何距离")},
                       {"measureStatus", measureStatus_},
                       {"measureDistanceM", measureDistanceM_},
                       {"pickDiagnostic", pickDiagnostic_},
                       {"camera", QJsonArray{azimuthDeg_, elevationDeg_, distanceM_}},
                       {"partFocus", enteringCamera_.has_value()},
                       {"hotspots", partHotspots()},
                       {"powerFlow", showPowerFlow},
                       {"powerFlowW", powerFlowW_},
                       {"turntable", turntable_},
                       {"hud", showHud},
                       {"orientation", showOrientation}};
}

bool VehicleScene::saveViewportImage(const QString& path, QString* error) {
    if (path.isEmpty() || !QDir().mkpath(QFileInfo(path).absolutePath())) {
        if (error)
            *error = QStringLiteral("无效的输出路径");
        return false;
    }
    const QImage image = grab().toImage();
    QByteArray png;
    QBuffer buffer(&png);
    if (image.isNull() || !buffer.open(QIODevice::WriteOnly) || !image.save(&buffer, "PNG")) {
        if (error)
            *error = QStringLiteral("视口 PNG 编码失败");
        return false;
    }
    buffer.close();
    QSaveFile pngFile(path);
    if (!pngFile.open(QIODevice::WriteOnly) || pngFile.write(png) != png.size() || !pngFile.commit()) {
        if (error)
            *error = QStringLiteral("视口 PNG 保存失败");
        return false;
    }
    const auto s = extendedState ? extendedState->motion : state;
    QJsonObject metadata{{"schema", "vehicle.viewport-capture.v1"},
                         {"scientificStatus", "unvalidated"},
                         {"displayOnly", true},
                         {"note", "Viewport capture only; not CFD, validation, or a parameter source."},
                         {"capturedAtUtc", QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs)},
                         {"geometry", bodyProfile == vehicle::display::BodyProfile::Coupe ? QStringLiteral("coupe") : bodyProfile == vehicle::display::BodyProfile::Track ? QStringLiteral("track")
                                                                                                                                                                          : QStringLiteral("fastback")},
                         {"stateTimeS", s.timeS},
                         {"speedMps", s.speedMps},
                         {"camera", QJsonObject{{"azimuthDeg", azimuthDeg_}, {"elevationDeg", elevationDeg_}, {"distanceM", distanceM_}}},
                         {"inspection", inspectionState()}};
    const bool measured = windTunnel && tunnelMode_ == vehicle::display::TunnelMode::MeasuredSlice;
    metadata["tunnelMode"] = !windTunnel ? "RoadView" : measured ? "MeasuredSlice"
                                                                 : "RoadSimulation";
    if (measured) {
        metadata["geometry"] = "reference geometry not loaded; not current vehicle flow";
        metadata["stateTimeS"] = "notApplicable";
        metadata["speedMps"] = "notApplicable";
        metadata["inspection"] = "notApplicable";
        metadata["sliceClockTimeS"] = sliceClock_.timeS;
        metadata["playbackRate"] = .05;
        metadata["referenceModelScale"] = "1:4";
        metadata["sourceCoordinateUnits"] = "m";
        metadata["sourceVelocityUnits"] = "m/s; u,w only; v missing";
        metadata["displayTransform"] = "Rz(pi) then uniform scale and translation; source unchanged";
        metadata["dataStatus"] = selectedMeanFlow_ < 0 ? "missing" : "loaded, unvalidated";
        if (selectedMeanFlow_ >= 0) {
            const auto& slice = measuredSlices_[selectedMeanFlow_];
            const auto& f = *slice.field;
            metadata["sourceMember"] = QString::fromStdString(f.sourceMember);
            metadata["sourceHash"] = QString::fromStdString(f.sourceHash);
            metadata["packageHash"] = QString::fromStdString(f.packageHash);
            metadata["bodyIdentity"] = QString::fromStdString(f.bodyIdentity);
            metadata["sourceId"] = QString::fromStdString(f.sourceId);
            metadata["yM"] = f.yM;
            metadata["sourceBytesVerified"] = f.sourceBytesVerified;
            metadata["displayScale"] = slice.displayScale;
            metadata["sourceOriginM"] = QJsonArray{(f.x.front() + f.x.back()) * .5, 0, f.z.front()};
            metadata["displayOriginM"] = QJsonArray{0, 0, .20};
        }
    }
    QSaveFile sidecar(path + QStringLiteral(".json"));
    const auto bytes = QJsonDocument(metadata).toJson(QJsonDocument::Indented);
    if (!sidecar.open(QIODevice::WriteOnly) || sidecar.write(bytes) != bytes.size() || !sidecar.commit()) {
        QFile::remove(path);
        if (error)
            *error = QStringLiteral("元数据 sidecar 保存失败，PNG 已移除");
        return false;
    }
    return true;
}

void VehicleScene::initializeGL() {
    glReady_ = false;
    if (!context() || !context()->isValid() || context()->isOpenGLES() ||
        context()->format().profile() == QSurfaceFormat::CoreProfile)
        return;
    if (!glGetString(GL_VERSION))
        return;
    // Reject a context without the fixed-function pipeline instead of drawing
    // an empty success-shaped viewport. No SDK/extensions or GLU required.
    for (int i = 0; i < 8 && glGetError() != GL_NO_ERROR; ++i) {
    }
    GLint stack = 0;
    glGetIntegerv(GL_MAX_MODELVIEW_STACK_DEPTH, &stack);
    if (glGetError() != GL_NO_ERROR || stack < 4)
        return;
    glClearColor(.35f, .47f, .60f, 1);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glEnable(GL_NORMALIZE);
    glEnable(GL_COLOR_MATERIAL);
    glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE);
    glLightModeli(GL_LIGHT_MODEL_TWO_SIDE, GL_TRUE);
    // Context recreation (e.g. reparenting) cannot reuse another context's
    // lists. aboutToBeDestroyed also cleans up while that context is alive.
    renderCache_ = std::make_unique<RenderCache>();
    configuredProfile_ = -1;
    if (!renderCache_->initialize()) {
        if (renderCache_->base)
            glDeleteLists(renderCache_->base, RenderCache::Count);
        renderCache_->base = 0;
        return;
    }
    glReady_ = true;
    smoke_ = std::make_unique<SmokeRenderResources>();
    smoke_->diagnostic = property("tunnelQa").toBool();
    auto* f = QOpenGLVersionFunctionsFactory::get<QOpenGLFunctions_2_1>(context());
    const auto before = smoke_->diagnostic && f ? smokeGLState(f) : std::vector<GLint>{};
    smoke_->queueLimit = renderCache_->order.size() + 8192;
    smoke_->queue.reserve(smoke_->queueLimit);
    smoke_->initialize(context(), qaBadShader_, qaBadLink_);
    if (smoke_->diagnostic && f)
        smoke_->stateRestored = before == smokeGLState(f);
    connect(context(), &QOpenGLContext::aboutToBeDestroyed, this, [this] { releaseGL(); }, Qt::DirectConnection);
}
void VehicleScene::updateTrail() {
    if (!extendedState) {
        trail_.clear();
        trailLastTimeS_ = -1;
        return;
    }
    const auto& e = *extendedState;
    const double t = e.motion.timeS;
    if (!std::isfinite(t) || !std::isfinite(e.worldXPositionM) || !std::isfinite(e.lateralPositionM))
        return;
    if (t < trailLastTimeS_) {
        trail_.clear();
        trailLastTimeS_ = -1;
    }
    if (t == trailLastTimeS_)
        return; // Paused/repeated snapshot: no change, frame stays identical.
    trailLastTimeS_ = t;
    const std::array<double, 2> p{e.worldXPositionM, e.lateralPositionM};
    if (!trail_.empty()) {
        const auto& last = trail_.back();
        if (std::hypot(p[0] - last[0], p[1] - last[1]) < .25)
            return; // Display decimation only.
    }
    trail_.push_back(p);
    while (trail_.size() > trailCapacity_)
        trail_.pop_front();
}

void VehicleScene::drawTrail() const {
    // Accepted world path re-expressed in the car-fixed render frame (car at
    // origin, body X forward). Shows curvature/lateral offset; road geometry
    // itself is still the straight display strip. Display-only mismatch: the
    // road scrolls by longitudinal arc length (positionM) while the trail uses
    // world X/Y (endpoint-Euler, worldX != arc length in a turn).
    if (!extendedState || trail_.size() < 2)
        return;
    const auto& e = *extendedState;
    const double c = std::cos(e.headingRad), sn = std::sin(e.headingRad);
    const double x0 = e.worldXPositionM, y0 = e.lateralPositionM;
    glDisable(GL_LIGHTING);
    glLineWidth(3);
    color({.98f, .72f, .18f});
    glBegin(GL_LINE_STRIP);
    for (const auto& p : trail_) {
        const double dx = (p[0] - x0) / std::cos(e.motion.roadAngleRad), dy = p[1] - y0;
        vertex({c * dx + sn * dy, -sn * dx + c * dy, .015});
    }
    vertex({0, 0, .015});
    glEnd();
    glLineWidth(1);
    glEnable(GL_LIGHTING);
}

void VehicleScene::drawSculptedCar(const std::optional<vehicle::ExtendedSnapshot>& ext, const vehicle::Snapshot& s,
                                   bool validMotion) {
    using Cache = RenderCache;
    const bool parts = partsActive_;
    const bool exploded = displayDisplaced();
    const double explode = explodedView ? std::clamp(explodeFraction, 0., 1.) : 0.;
    const double bodyLift = .55 * explode;
    const double cabinLift = 1.05 * explode;
    const double wheelOut = .42 * explode;
    const double axleOut = .10 * explode;
    const auto part = [&](const QString& id, auto draw, const QString& instance = QString{}) {
        glPushMatrix();
        if (parts)
            glMultMatrixd(partTransform(id, instance).matrix().data());
        draw();
        glPopMatrix();
    };
    if (showStructure || exploded) {
        const auto structure = [&](const QString& id, Cache::List list) {
            part(id, [&] {
                if (neutralBody)
                    glScaled(1, vehicle::display::neutralWheelY / wheelY, 1);
                renderCache_->call(list);
            });
        };
        structure("engine", electric ? Cache::EvEngine : Cache::IceEngine);
        structure("drivetrain", electric ? Cache::EvDrivetrain : ext && ext->gearIndexApplicable ? Cache::AwdDrivetrain
                                                                                                 : Cache::RwdDrivetrain);
        structure("suspension", Cache::Suspension);
        if (!electric && showThermal && ext && ext->engineThermalAndBoostSupported && validTemperature(ext->engineTemperatureK))
            part("engine", [&] { material(temperatureColor(ext->engineTemperatureK, true), 52); renderCache_->call(Cache::Heat); });
    }
    if (parts) {
        part("interior", [&] { renderCache_->call(Cache::SculptCabin); });
    } else {
        glPushMatrix();
        if (exploded)
            glTranslated(-.30 * explode, 0, cabinLift);
        renderCache_->call(Cache::SculptCabin);
        glPopMatrix();
    }
    const double track = vehicle::studio::wheelY;
    for (std::size_t axle = 0; axle < 2; ++axle)
        for (double y : {-track, track}) {
            const double x = axle ? -wheelX : wheelX;
            const QString instance = axle ? (y > 0 ? "RL" : "RR") : (y > 0 ? "FL" : "FR");
            const int side = y > 0 ? 1 : -1;
            const auto wheelDraw = [&] {
                glTranslated(x + (parts ? 0. : (axle == 0 ? axleOut : -axleOut)),
                             y + (parts ? 0. : std::copysign(wheelOut, y)), wheelZ);
                if (!axle && ext && std::isfinite(ext->steerAngleRad))
                    glRotated(ext->steerAngleRad * 180 / pi, 0, 0, 1);
                if (parts) {
                    if (!displayParts_.part("wheels", instance.toStdString())->spinEnabled)
                        glRotated(std::remainder(sourceWheelAngle(instance), 2 * pi) * 180 / pi, 0, 1, 0);
                } else if (validMotion) {
                    const double angle = ext ? ext->axles[axle].wheelAngleRad : s.wheelAngleRad;
                    if (std::isfinite(angle))
                        glRotated(std::remainder(angle, 2 * pi) * 180 / pi, 0, 1, 0);
                }
                // Authored wheel center is (0, +/-track, .35) in body SI metres.
                // Remove the entire local center BEFORE spin/steer; otherwise its
                // height rotates around the axle and is added to wheelZ twice.
                glTranslated(0, -side * track, -vehicle::studio::wheelRadius);
                renderCache_->call(side > 0 ? Cache::SculptWheelLeft : Cache::SculptWheelRight);
            };
            if (parts)
                part("wheels", wheelDraw, instance);
            else {
                glPushMatrix();
                wheelDraw();
                glPopMatrix();
            }
        }
    if (parts) {
        part("body", [&] { renderCache_->call(electric ? Cache::SculptEv : Cache::SculptIce); });
    } else {
        glPushMatrix();
        if (exploded)
            glTranslated(0, 0, bodyLift);
        renderCache_->call(electric ? Cache::SculptEv : Cache::SculptIce);
        glPopMatrix();
    }
}

void VehicleScene::paintGL() {
    // Existing Widgets publish these legacy public fields directly. An explicit
    // old control edit takes ownership back from the part controller, restoring
    // its entering camera. Controller-published updates are tracked separately.
    syncLegacyDisplayEdits();
    // Opt-in frame-budget instrumentation: records the CPU wall time of every
    // paintGL call (including early-return failure frames) on scope exit.
    // Measurement only; never feeds the solver or any animation clock.
    struct FrameTimer {
        VehicleScene* self;
        std::chrono::steady_clock::time_point start;
        bool recording;
        ~FrameTimer() {
            if (recording) {
                self->endGpuFrame();
                const auto end = std::chrono::steady_clock::now();
                self->renderStartMs.push_back(std::chrono::duration<double, std::milli>(
                                                  start.time_since_epoch())
                                                  .count());
                self->renderTimesMs.push_back(std::chrono::duration<double, std::milli>(
                                                  end - start)
                                                  .count());
                const auto* smoke = self->smoke_.get();
                const auto& s = self->extendedState ? self->extendedState->motion : self->state;
                self->frameContents.push_back({self->glReady_, self->windTunnel, smoke && smoke->enhanced, smoke && smoke->fallback,
                                               smoke && smoke->inputCurrent, self->airflowDensity,
                                               smoke ? smoke->cache.current().ribbons.size() : 0,
                                               smoke ? smoke->cache.current().samples.size() : 0,
                                               smoke ? smoke->cache.current().puffs.size() : 0,
                                               smoke ? smoke->cache.generations() : 0, s.timeS});
            }
        }
    } frameTimer{this, std::chrono::steady_clock::now(), recordFrameTiming_ && (!timingLimit_ || renderTimesMs.size() < timingLimit_)};
    if (frameTimer.recording)
        gpuTimesMs.emplace_back(std::nullopt);
    // Qt allocates the widget FBO after initializeGL(). Check its depth only
    // here, not against initializeGL's possibly depth-less offscreen surface.
    if (glReady_) {
        GLint depth = 0;
        glGetIntegerv(GL_DEPTH_BITS, &depth);
        if (depth < 16)
            glReady_ = false;
    }
    if (!glReady_) {
        hud_->hide(); // Do not retain a stale success-shaped child overlay.
        QPainter p(this);
        p.fillRect(rect(), QColor("#101c2a"));
        p.setPen(QColor("#ffb29c"));
        p.drawText(rect().adjusted(24, 24, -24, -24), Qt::AlignCenter | Qt::TextWordWrap,
                   QStringLiteral("OpenGL 2.1 兼容上下文、深度缓冲或几何缓存不可用。\n3D 初始化失败，未用空白画面冒充成功。\n请检查桌面 OpenGL 驱动与上下文配置。"));
        return;
    }
    if (frameTimer.recording)
        beginGpuFrame(renderTimesMs.size());
    configureDisplayParts();
    // Snapshot copies are consumed only on the GUI thread. No writes back to
    // state, extendedState, energy, temperatures, or any simulation object.
    const auto ext = extendedState;
    const vehicle::Snapshot s = ext ? ext->motion : state;
    if (property("lifecycleDiagnostics").toBool()) {
        setProperty("lifecycleGlSnapshot", lifecycleSnapshot(s).toVariantMap());
        setProperty("lifecycleGlFrame", static_cast<qulonglong>(frameCount + 1));
        setProperty("lifecycleSource", ext ? "extended" : "legacy");
    }
    const bool validMotion = std::isfinite(s.timeS) && s.timeS >= 0 &&
                             std::isfinite(s.positionM) && std::isfinite(s.speedMps) &&
                             std::isfinite(s.roadAngleRad) && std::isfinite(s.roadGrade) &&
                             std::isfinite(s.wheelAngleRad) &&
                             (!ext || (std::isfinite(ext->axles[0].wheelAngleRad) &&
                                       std::isfinite(ext->axles[1].wheelAngleRad)));
    const double relativeSpeed = mappedFlow && ext ? ext->mappedAero.relativeX : ext ? ext->relativeAirSpeedMps
                                                                                     : s.speedMps - windMps;
    // Flat non-map layer treats longitudinal/lateral air as separate inputs.
    // Crossflow is current-snapshot direction, not a reconstructed particle path.
    const double flowY = mappedFlow && ext ? -ext->mappedAero.relativeY : ext ? crossWindMps - ext->lateralVelocityMps
                                                                              : crossWindMps;
    const double relativeTravel = s.positionM - windMps * s.timeS;
    const vehicle::display::FlowInput flow{-relativeSpeed, flowY, s.timeS, relativeTravel, airflowDensity, !neutralBody, bodyProfile};
    const bool measured = windTunnel && tunnelMode_ == vehicle::display::TunnelMode::MeasuredSlice;
    const bool isolateSmoke = windTunnel && (smokeOnly || measured);
    if (!measured && validMotion && std::isfinite(flow.flowX) && std::isfinite(flow.flowY))
        fanPhaseRad_ = roadFan_.update(s.timeS, flow.flowX, flow.flowY);
    if (property("turbineQaDiagnostics").toBool()) {
        const bool moving = validMotion && vehicle::display::validFlowInput(flow);
        setProperty("turbineState", QJsonObject{{"visible", windTunnel && !isolateSmoke},
                                                {"moving", windTunnel && !isolateSmoke && moving},
                                                {"phaseRad", fanPhaseRad_},
                                                {"upstreamX", 6.15},
                                                {"upstreamY", 0.},
                                                {"mounting", "fixed assumed; crosswind does not reposition hardware"},
                                                {"illustrativeOnly", true}}
                                        .toVariantMap());
    }
    if (smoke_) {
        smoke_->enhanced = false;
        smoke_->inputCurrent = false;
        smoke_->enhancedDraws = smoke_->legacyDraws = 0;
        smoke_->vertices.clear();
        smoke_->quadIds.clear();
        if (!validMotion)
            smoke_->cache.generate(flow, smoke_->obstacles);
    }
    checkPressureCompatibility();

    // QOpenGLWidget already binds its own FBO and sets a physical-pixel viewport
    // for the device pixel ratio. Never bind framebuffer zero or set a logical
    // pixel glViewport here. Painter coordinates remain logical pixels.
    context()->functions()->glUseProgram(0);
    // Mesh pointers below are retained CPU arrays, never VBO offsets. Qt or
    // another painter may have left a buffer bound in the shared context.
    context()->functions()->glBindBuffer(GL_ARRAY_BUFFER, 0);
    context()->functions()->glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, 0);
    glDisableClientState(GL_COLOR_ARRAY);
    glDisableClientState(GL_VERTEX_ARRAY);
    glDisableClientState(GL_NORMAL_ARRAY);
    glDisableClientState(GL_TEXTURE_COORD_ARRAY);
    glDisable(GL_TEXTURE_2D);
    glDisable(GL_ALPHA_TEST);
    glDisable(GL_DITHER);
    glDisable(GL_STENCIL_TEST);
    glShadeModel(GL_SMOOTH);
    glLightModeli(GL_LIGHT_MODEL_TWO_SIDE, GL_TRUE);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_TRUE);
    glEnable(GL_DEPTH_TEST);
    glDisable(GL_BLEND);
    glDisable(GL_CULL_FACE);
    glDisable(GL_FOG);
    glDisable(GL_SCISSOR_TEST);
    glEnable(GL_NORMALIZE);
    glEnable(GL_COLOR_MATERIAL);
    glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE);
    glColor4f(1, 1, 1, 1);
    glNormal3f(0, 0, 1);
    glLineWidth(1);
    glPointSize(1);
    const GLfloat noEmission[]{0, 0, 0, 1};
    glMaterialfv(GL_FRONT_AND_BACK, GL_EMISSION, noEmission);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    drawSky(windTunnel);
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    const double aspect = static_cast<double>(std::max(1, width())) / std::max(1, height());
    constexpr double nearPlane = sceneNearPlane;
    const double halfHeight = nearPlane * std::tan((enteringCamera_ ? 55. : 36.) * pi / 360);
    // Small static lens shift reserves the upper/lower HUD bands without
    // changing physical coordinates or introducing a position-cycling camera.
    // At 1000x450 the default body/tires fit above the force legend, with the
    // thermal panel to their right. Zoom/orbit remain explicit user actions.
    const double halfWidth = halfHeight * aspect;
    const double shiftX = .06 * halfWidth;
    const double shiftY = (height() < 460 ? .10 : -.25) * halfHeight;
    glFrustum(-halfWidth + shiftX, halfWidth + shiftX,
              -halfHeight + shiftY, halfHeight + shiftY, nearPlane, sceneFarPlane);
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    const double headingDeg = (ext && std::isfinite(ext->headingRad)) ? std::remainder(ext->headingRad, 2 * pi) * 180 / pi : 0;
    // Chase-style yaw display: the camera rotates with the heading so the world
    // sweeps around the car; glass sorting stays view-correct (model unmoved).
    const double azimuth = (azimuthDeg_ - headingDeg) * pi / 180, elevation = elevationDeg_ * pi / 180;
    const double roadAngle = validMotion ? s.roadAngleRad : 0;
    const Vec target = enteringCamera_ ? Vec{std::cos(roadAngle) * cameraTarget_[0] - std::sin(roadAngle) * cameraTarget_[2], cameraTarget_[1],
                                             std::sin(roadAngle) * cameraTarget_[0] + std::cos(roadAngle) * cameraTarget_[2]}
                                       : Vec{0, 0, .72};
    const Vec eye = target + Vec{distanceM_ * std::cos(elevation) * std::cos(azimuth),
                                 distanceM_ * std::cos(elevation) * std::sin(azimuth),
                                 distanceM_ * std::sin(elevation)};
    lookAt(eye, target);
    const Vec forward = unit(target - eye);
    GLdouble model[16]{}, projection[16]{};
    glGetDoublev(GL_MODELVIEW_MATRIX, model);
    glGetDoublev(GL_PROJECTION_MATRIX, projection);
    const GLfloat ambient[]{.20f, .22f, .25f, 1};
    const GLfloat sun[]{.45f, -.65f, 1.f, 0};
    const GLfloat sunColor[]{.84f, .82f, .79f, 1};
    const GLfloat fill[]{.35f, .85f, .50f, 0};
    const GLfloat fillColor[]{.28f, .33f, .40f, 1};
    const GLfloat rim[]{-.8f, -.15f, .70f, 0};
    const GLfloat rimColor[]{.30f, .37f, .46f, 1};
    glLightModelfv(GL_LIGHT_MODEL_AMBIENT, ambient);
    glLightModeli(GL_LIGHT_MODEL_LOCAL_VIEWER, GL_TRUE);
    glLightfv(GL_LIGHT0, GL_POSITION, sun);
    glLightfv(GL_LIGHT0, GL_DIFFUSE, sunColor);
    glLightfv(GL_LIGHT0, GL_SPECULAR, sunColor);
    glLightfv(GL_LIGHT1, GL_POSITION, fill);
    glLightfv(GL_LIGHT1, GL_DIFFUSE, fillColor);
    glLightfv(GL_LIGHT1, GL_SPECULAR, fillColor);
    glLightfv(GL_LIGHT2, GL_POSITION, rim);
    glLightfv(GL_LIGHT2, GL_DIFFUSE, rimColor);
    glLightfv(GL_LIGHT2, GL_SPECULAR, rimColor);
    glEnable(GL_LIGHT0);
    glEnable(GL_LIGHT1);
    glEnable(GL_LIGHT2);
    glEnable(GL_LIGHTING);
    const GLfloat fog[]{.66f, .74f, .80f, 1};
    glFogi(GL_FOG_MODE, GL_LINEAR);
    glFogfv(GL_FOG_COLOR, fog);
    glFogf(GL_FOG_START, 85);
    glFogf(GL_FOG_END, 300);
    if (!windTunnel)
        glEnable(GL_FOG);
    // Camera/sky stay world level. Shared road/body frame rotates about +Y
    // by -atan(grade), so uphill raises the nose and normal tilts backwards.
    const double angle = !measured && validMotion ? s.roadAngleRad : 0;
    const double ca = std::cos(angle), sa = std::sin(angle);
    const auto toLocal = [&](Vec p) { return Vec{ca * p.x + sa * p.z, p.y, -sa * p.x + ca * p.z}; };
    glPushMatrix();
    glRotated(-angle * 180 / pi, 0, 1, 0);
    glGetDoublev(GL_MODELVIEW_MATRIX, model);
    const double explode = explodedView ? std::clamp(explodeFraction, 0., 1.) : 0.;
    const bool exploded = displayDisplaced();
    const bool sectionActive = sectionEnabled && !exploded;
    const double bodyLift = .55 * explode;
    const double cabinLift = 1.05 * explode;
    const double wheelOut = .42 * explode;
    const double axleOut = .10 * explode;
    if (windTunnel) {
        if (!isolateSmoke || measured)
            drawTunnel(flow, !measured && validMotion ? s.positionM : 0, renderCache_->base + RenderCache::TunnelChamber);
        if (!isolateSmoke || measured)
            drawTunnelTurbine(validMotion ? flow : vehicle::display::FlowInput{}, measured ? measuredFanPhaseRad_ : fanPhaseRad_, renderCache_->base + RenderCache::TunnelFixed, renderCache_->base + RenderCache::TunnelRotor);
    } else
        drawRoad(validMotion ? s.positionM : 0);
    glDisable(GL_FOG);
    if (measured)
        drawMeasuredPlane();
    updateTrail();
    if (validMotion && !windTunnel)
        drawTrail();
    const double halfTrack = neutralBody ? vehicle::display::neutralWheelY : wheelY;
    using Cache = RenderCache;
    if (!isolateSmoke) {
        drawContactShadows(halfTrack);
        applySectionClip(sectionActive, sectionAxis, sectionOffsetM, sectionRetainPositive);
        if (sculptedBody) {
            drawSculptedCar(ext, s, validMotion);
        } else if (partsActive_) {
            const auto drawPart = [&](const QString& id, auto draw, const QString& instance = QString{}) {
                glPushMatrix();
                const auto matrix = partTransform(id, instance).matrix();
                glMultMatrixd(matrix.data());
                draw();
                glPopMatrix();
            };
            if (showStructure || exploded) {
                const auto structurePart = [&](const QString& id, Cache::List list) {
                    drawPart(id, [&] {
                        if (neutralBody)
                            glScaled(1, halfTrack / wheelY, 1);
                        renderCache_->call(list);
                    });
                };
                structurePart("engine", electric ? Cache::EvEngine : Cache::IceEngine);
                structurePart("drivetrain", electric ? Cache::EvDrivetrain : ext && ext->gearIndexApplicable ? Cache::AwdDrivetrain
                                                                                                             : Cache::RwdDrivetrain);
                structurePart("suspension", Cache::Suspension);
                if (!electric && showThermal && ext && ext->engineThermalAndBoostSupported && validTemperature(ext->engineTemperatureK))
                    drawPart("engine", [&] { material(temperatureColor(ext->engineTemperatureK, true), 52); renderCache_->call(Cache::Heat); });
            }
            drawPart("interior", [&] { renderCache_->call(Cache::Cabin); });
            for (std::size_t axle = 0; axle < 2; ++axle)
                for (double y : {-halfTrack, halfTrack}) {
                    const double x = axle ? -wheelX : wheelX;
                    const QString instance = axle ? (y > 0 ? "RL" : "RR") : (y > 0 ? "FL" : "FR");
                    const auto atWheel = [&](Cache::List list) {
                        glTranslated(x, y, wheelZ);
                        if (!axle && ext && std::isfinite(ext->steerAngleRad))
                            glRotated(ext->steerAngleRad * 180 / pi, 0, 0, 1);
                        if (list == Cache::Wheel && !displayParts_.part("wheels", instance.toStdString())->spinEnabled)
                            glRotated(std::remainder(sourceWheelAngle(instance), 2 * pi) * 180 / pi, 0, 1, 0);
                        renderCache_->call(list);
                    };
                    drawPart("suspension", [&] { atWheel(Cache::Caliper); });
                    drawPart("wheels", [&] { atWheel(Cache::Wheel); }, instance);
                }
            drawPart("body", [&] { renderCache_->opaqueShell(showStructure, neutralBody, bodyProfile); });
            drawPart("aeroTrim", [&] {
#if VEHICLE_INTERNAL_ORIGINAL_BODY
                renderCache_->call(neutralBody ? Cache::profileTrim(bodyProfile, electric) : showStructure ? Cache::GhostTrim
                                                                                                           : Cache::Trim);
#else
                renderCache_->call(Cache::profileTrim(bodyProfile, electric));
#endif
            });
        } else {
            if (showStructure || exploded) {
                glPushMatrix();
                if (neutralBody)
                    glScaled(1, halfTrack / wheelY, 1);
                renderCache_->call(electric ? Cache::EvStructure : ext && ext->gearIndexApplicable ? Cache::AwdStructure
                                                                                                   : Cache::RwdStructure);
                if (!electric && showThermal && ext && ext->engineThermalAndBoostSupported && validTemperature(ext->engineTemperatureK)) {
                    material(temperatureColor(ext->engineTemperatureK, true), 52);
                    renderCache_->call(Cache::Heat);
                }
                glPopMatrix();
            }
            glPushMatrix();
            if (exploded)
                glTranslated(-.30 * explode, 0, cabinLift);
            renderCache_->call(Cache::Cabin);
            glPopMatrix();
            for (std::size_t axle = 0; axle < 2; ++axle) {
                const double x = axle == 0 ? wheelX : -wheelX;
                const double angle = validMotion ? (ext ? ext->axles[axle].wheelAngleRad : s.wheelAngleRad) : 0;
                for (double y : {-halfTrack, halfTrack}) {
                    glPushMatrix();
                    glTranslated(x + (axle == 0 ? axleOut : -axleOut), y + std::copysign(wheelOut, y), wheelZ);
                    // Front road-wheel steering visualization (B2); caliper rotates
                    // with the knuckle but not with wheel spin.
                    if (axle == 0 && ext && std::isfinite(ext->steerAngleRad))
                        glRotated(ext->steerAngleRad * 180 / pi, 0, 0, 1);
                    renderCache_->call(Cache::Caliper);
                    if (std::isfinite(angle))
                        glRotated(std::remainder(angle, 2 * pi) * 180 / pi, 0, 1, 0);
                    renderCache_->call(Cache::Wheel);
                    glPopMatrix();
                }
            }
            glPushMatrix();
            if (exploded)
                glTranslated(0, 0, bodyLift);
            renderCache_->opaqueShell(showStructure, neutralBody, bodyProfile);
#if VEHICLE_INTERNAL_ORIGINAL_BODY
            renderCache_->call(neutralBody ? Cache::profileTrim(bodyProfile, electric) : showStructure ? Cache::GhostTrim
                                                                                                       : Cache::Trim);
#else
            renderCache_->call(Cache::profileTrim(bodyProfile, electric));
#endif
            glPopMatrix();
            if (!exploded && showThermal && ext) {
                for (std::size_t axle = 0; axle < 2; ++axle)
                    for (double y : {-halfTrack, halfTrack})
                        drawTireThermal(axle == 0 ? wheelX : -wheelX, y, ext->axles[axle].tireTemperatureK);
                if (!electric && validMotion && ext->engineThermalAndBoostSupported)
                    drawEngineThermal(s.timeS, ext->engineTemperatureK);
            }
        }
    }
    glDisable(GL_CLIP_PLANE0);
    if (!validMotion) {
        renderCache_->flowSegments.clear();
        renderCache_->flowParticles.clear();
        renderCache_->lastFlow.reset();
    }
    const bool handled = windTunnel && !measured && showAirflow && validMotion && !exploded && drawSmoke(flow);
    if (!handled && !isolateSmoke && !sculptedBody) {
        applySectionClip(sectionActive, sectionAxis, sectionOffsetM, sectionRetainPositive);
        if (partsActive_)
            renderCache_->partShell(showStructure, neutralBody, toLocal(eye), toLocal(forward), bodyProfile,
                                    partTransform("body"), partTransform("cabin"), property("displayPartDiagnostics").toBool());
        else {
            glPushMatrix();
            if (exploded)
                glTranslated(0, 0, bodyLift);
            renderCache_->shell(showStructure, neutralBody, toLocal(eye), toLocal(forward), bodyProfile, false);
            glPopMatrix();
        }
        glDisable(GL_CLIP_PLANE0);
    }
    if (!measured && showAirflow && validMotion && !exploded) {
        auto legacyFlow = flow;
        legacyFlow.density = std::clamp(airflowDensity, 1, 3);
        if (!handled) {
            if (!vehicle::display::validFlowInput(legacyFlow)) {
                renderCache_->flowSegments.clear();
                renderCache_->flowParticles.clear();
                renderCache_->lastFlow.reset();
            } else if (!renderCache_->lastFlow || *renderCache_->lastFlow != legacyFlow) {
                renderCache_->flowSegments = vehicle::display::airflowSegments(legacyFlow);
                renderCache_->flowParticles = vehicle::display::windTunnelParticles(legacyFlow);
                renderCache_->lastFlow = legacyFlow;
            }
            drawAirflow(renderCache_->flowSegments);
            if (windTunnel) {
                drawTunnelParticles(renderCache_->flowParticles);
                smoke_->legacyDraws = 1 + (!renderCache_->flowParticles.empty() ? 2 : 0);
            }
        }
    }
    applySectionClip(sectionActive && !isolateSmoke, sectionAxis, sectionOffsetM, sectionRetainPositive);
    if (!isolateSmoke && !exploded)
        drawPressure();
    powerFlowW_ = ext ? ext->sourcePowerW : s.mechanicalPowerW;
    if (showPowerFlow && !isolateSmoke && !exploded)
        drawPowerFlow(s, ext, electric);
    glDisable(GL_CLIP_PLANE0);
    glDisable(GL_LIGHTING);
    glDisable(GL_DEPTH_TEST);
    if (validMotion && showForces && !isolateSmoke && !exploded && width() >= 650 && height() >= 460)
        for (const auto& f : forces(s, ext))
            drawForce(f);
    if (sectionActive && !isolateSmoke)
        drawSectionOutline(sectionAxis, sectionOffsetM);
    if (!measured && measureA_) {
        glPointSize(7);
        glColor4f(1.f, .76f, .36f, 1.f);
        glBegin(GL_POINTS);
        const auto a = displayPoint(*measureA_, measurePartA_, measureInstanceA_);
        vertex({a[0], a[1], a[2]});
        if (measureB_) {
            const auto b = displayPoint(*measureB_, measurePartB_, measureInstanceB_);
            vertex({b[0], b[1], b[2]});
        }
        glEnd();
        if (measureB_) {
            glEnable(GL_LINE_STIPPLE);
            glLineStipple(2, 0x00FF);
            glLineWidth(2);
            glColor4f(1.f, .76f, .36f, .95f);
            glBegin(GL_LINES);
            vertex({a[0], a[1], a[2]});
            const auto b = displayPoint(*measureB_, measurePartB_, measureInstanceB_);
            vertex({b[0], b[1], b[2]});
            glEnd();
            glDisable(GL_LINE_STIPPLE);
            glLineWidth(1);
        }
        glPointSize(1);
    }
    glPopMatrix();
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_LIGHTING);
    glDisable(GL_FOG);
    glDisable(GL_COLOR_MATERIAL);
    glDisable(GL_NORMALIZE);
    if (!isolateSmoke)
        drawPowerInspector();
    std::array<GLdouble, 16> modelCopy{}, projectionCopy{};
    std::copy_n(model, 16, modelCopy.begin());
    std::copy_n(projection, 16, projectionCopy.begin());
    std::copy_n(modelCopy.begin(), 16, lastModel_.begin());
    std::copy_n(projectionCopy.begin(), 16, lastProjection_.begin());
    glGetIntegerv(GL_VIEWPORT, lastViewport_);
    lastProjectionValid_ = lastViewport_[2] > 0 && lastViewport_[3] > 0;
    if (!measured && (showPartHotspots || measureMode))
        rebuildHotspots(lastModel_.data(), lastProjection_.data());
    auto* overlay = static_cast<HudOverlay*>(hud_);
    overlay->setGeometry(rect());
    const auto presentationFrame = frameCount + 1;
    overlay->draw = [this, s, ext, relativeSpeed, flowY, validMotion, modelCopy, projectionCopy, exploded, presentationFrame](QPainter& painter) {
        if (property("lifecycleDiagnostics").toBool()) {
            setProperty("lifecycleHudSnapshot", lifecycleSnapshot(s).toVariantMap());
            setProperty("lifecycleHudFrame", static_cast<qulonglong>(presentationFrame));
            setProperty("lifecycleHudFocus", hasFocus());
        }
        if (hasFocus()) {
            painter.save();
            painter.setPen(QPen(vehicle::desktop::tokens::focus.color(), 2));
            painter.setBrush(Qt::NoBrush);
            painter.drawRect(rect().adjusted(1, 1, -2, -2));
            painter.restore();
        }
        const bool measured = windTunnel && tunnelMode_ == vehicle::display::TunnelMode::MeasuredSlice;
        if (measured) {
            drawMeasuredSlice(painter);
            return;
        }
        const bool isolated = windTunnel && smokeOnly;
        QFont hudFont = painter.font();
        hudFont.setPointSizeF(11);
        painter.setFont(hudFont);
        QJsonArray hudEvidence;
        int hudBottom = 88;
        QJsonObject telemetry;
        if (showHud && windTunnel) {
            hudBottom = drawTunnelTelemetry(painter, width(), s, electric, relativeSpeed, flowY, validMotion, telemetry);
            const QString wheels = ext ? QStringLiteral("轮速 前 %1 / 后 %2 rad/s（快照）").arg(number(ext->axles[0].wheelSpeedRadS), number(ext->axles[1].wheelSpeedRadS))
                                       : QStringLiteral("轮速：缺失；快照轮角 %1 rad").arg(number(s.wheelAngleRad));
            const QString line = QStringLiteral("道路 %1 m/s · 相对来流 %2 m/s\n%3\n风机固定安装 · 有界 assumed 动画比例，非设备 RPM")
                                     .arg(number(s.speedMps), number(std::hypot(relativeSpeed, flowY)), wheels);
            painter.fillRect(QRect(12, hudBottom + 6, std::min(width() - 24, 560), 80), vehicle::desktop::tokens::hudBackground.color());
            painter.setPen(vehicle::desktop::tokens::hudText.color());
            painter.drawText(QRect(20, hudBottom + 10, std::min(width() - 40, 544), 76), Qt::TextWordWrap, line);
            hudBottom += 92;
            if (property("uiQaDiagnostics").toBool()) {
                const int panelWidth = std::min(292, width() - 24);
                hudEvidence.append(QJsonObject{{"id", "tunnelTelemetry"},
                                               {"fits", panelWidth >= 200 && height() >= 220},
                                               {"width", panelWidth},
                                               {"height", 180}});
            }
            if (showForces && !isolated && !exploded && width() >= 650 && height() >= 460)
                drawHud(painter, width(), height(), s, ext, false, relativeSpeed, validMotion, true, flowY, true,
                        pressure_ && showPressure, nullptr, false);
        } else if (showHud)
            hudBottom = drawHud(painter, width(), height(), s, ext, showAirflow && !exploded,
                                relativeSpeed, validMotion, windTunnel, flowY, showForces && !isolated && !exploded,
                                pressure_ && showPressure && !isolated && !exploded,
                                property("uiQaDiagnostics").toBool() ? &hudEvidence : nullptr);
        if (property("uiQaDiagnostics").toBool())
            setProperty("tunnelTelemetry", telemetry.toVariantMap());
        if (property("uiQaDiagnostics").toBool())
            setProperty("hudLayout", hudEvidence.toVariantList());
        if (property("uiQaDiagnostics").toBool())
            setProperty("smokeNotice", QString{});
        if (windTunnel && showAirflow && smoke_ && !smoke_->reason.isEmpty()) {
            // A shader failure can happen before the geometry cache is filled;
            // its default status must not misreport valid air as missing input.
            const bool noFlow = !smoke_->fallback && smoke_->cache.current().status == vehicle::display::SmokeStatus::EmptyNoFlow;
            const QString text = noFlow ? QStringLiteral("无相对气流 · 烟雾已停止")
                                 : !smoke_->fallback && smoke_->cache.current().status == vehicle::display::SmokeStatus::InvalidInput
                                     ? QStringLiteral("气流输入不可用 · 已清除烟雾")
                                     : (smoke_->fallback ? QStringLiteral("Smoke fallback / basic lines: ")
                                                         : QStringLiteral("Smoke unavailable / cleared: ")) +
                                           smoke_->reason;
            const int noticeWidth = std::min(width() - 24, noFlow ? 292 : 600);
            const auto bounds = painter.fontMetrics().boundingRect(QRect(0, 0, noticeWidth - 24, 1000), Qt::TextWordWrap, text);
            const QRect notice(12, hudBottom + 8, noticeWidth, bounds.height() + 16);
            painter.fillRect(notice, vehicle::desktop::tokens::hudBackground.color());
            painter.setPen(noFlow ? vehicle::desktop::tokens::secondaryText.color() : vehicle::desktop::tokens::hudWarning.color());
            painter.drawText(notice.adjusted(12, 8, -12, -8), Qt::TextWordWrap, text);
            if (property("uiQaDiagnostics").toBool())
                setProperty("smokeNotice", text);
            hudBottom = notice.bottom() + 1;
        }
        drawInspectionOverlay(painter, width(), height(), hudBottom + 8);
        if (const QRect r = powerInspectorRect(); !r.isEmpty()) {
            painter.save();
            painter.setBrush(Qt::NoBrush);
            painter.setPen(QColor("#62dbe8"));
            painter.drawRect(r);
            painter.fillRect(r.adjusted(1, 1, -1, -r.height() + 24), QColor("#102029"));
            painter.drawText(r.adjusted(8, 0, -4, -r.height() + 24), Qt::AlignVCenter, electric ? QStringLiteral("共享电驱组件 / assumed") : QStringLiteral("共享动力总成 / assumed"));
            painter.restore();
        }
        drawSmokeLegend(painter);
        if (!(windTunnel && smokeOnly) && !explodedView) {
            drawPressureLegend(painter);
        }
        if (showCameraHelp) {
            const QString text = QStringLiteral("视口操作 / 先点击三维画面\n拖动：旋转 · 滚轮 / + / −：缩放\n1–6：预设 · 方向键：旋转 · R / Home：相机复位\nE 分解 · C 剖切 · H 热点 · M 测量 · P 功率流\nT 自动环绕 · F2 精简 HUD · F1 / 帮助：收起此说明\n相机与检查操作不改变实验；输入框内快捷键保持原用途。");
            const auto bounds = painter.fontMetrics().boundingRect(QRect(0, 0, width() - 56, 1000), Qt::TextWordWrap, text);
            const QRect help(16, hudBottom + 8, width() - 32, bounds.height() + 24);
            painter.fillRect(help, vehicle::desktop::tokens::hudBackground.color());
            painter.setPen(vehicle::desktop::tokens::hudText.color());
            painter.drawText(help.adjusted(12, 8, -12, -8), Qt::TextWordWrap, text);
        }
    };
    overlay->raise();
    overlay->show();
    overlay->update();
    ++frameCount; // Instrumentation only; NEVER an animation clock.
}
void VehicleScene::keyPressEvent(QKeyEvent* event) {
    // Local widget focus only; never install application/window shortcuts.
    if (!hasFocus() || (event->modifiers() & (Qt::ControlModifier | Qt::AltModifier | Qt::MetaModifier))) {
        QOpenGLWidget::keyPressEvent(event);
        return;
    }
    const int key = event->key();
    if (partsActive_ && key == Qt::Key_Escape && vectorDragging_) {
        displayPartCommand("cancelVector", partText(displayParts_.selectedPart()), {{"instance", partText(displayParts_.selectedInstance())}});
        vectorDragging_ = false;
        event->accept();
        return;
    }
    if (partsActive_ && (key == Qt::Key_X || key == Qt::Key_Y || key == Qt::Key_Z)) {
        dragAxis_ = key == Qt::Key_X ? 0 : key == Qt::Key_Y ? 1
                                                            : 2;
        event->accept();
        return;
    }
    if (key == Qt::Key_F1) {
        showCameraHelp = !showCameraHelp;
        update();
        event->accept();
        return;
    }
    if (!event->isAutoRepeat()) {
        switch (key) {
        case Qt::Key_E:
            explodedView = !explodedView;
            if (partsActive_) {
                if (explodedView && explodeFraction <= 0)
                    explodeFraction = .65;
                displayParts_.setProgress(explodedView ? explodeFraction : 0);
            }
            if (explodedView) {
                sectionEnabled = false;
                clearMeasurements();
                showPowerFlow = false;
            }
            if (inspectionStateChanged)
                inspectionStateChanged();
            update();
            event->accept();
            return;
        case Qt::Key_C:
            sectionEnabled = !sectionEnabled;
            if (sectionEnabled) {
                if (partsActive_) {
                    displayParts_.reset();
                    clearDisplayFocus(false);
                }
                explodedView = false;
                showStructure = true;
            }
            if (inspectionStateChanged)
                inspectionStateChanged();
            update();
            event->accept();
            return;
        case Qt::Key_H:
            showPartHotspots = !showPartHotspots;
            if (inspectionStateChanged)
                inspectionStateChanged();
            update();
            event->accept();
            return;
        case Qt::Key_M:
            measureMode = !measureMode;
            if (measureMode) {
                if (partsActive_) {
                    displayParts_.reset();
                    clearDisplayFocus(false);
                }
                explodedView = false;
                showPartHotspots = true;
                clearMeasurements();
                setCursor(Qt::CrossCursor);
            } else
                setCursor(Qt::ArrowCursor);
            if (inspectionStateChanged)
                inspectionStateChanged();
            update();
            event->accept();
            return;
        case Qt::Key_P:
            showPowerFlow = !showPowerFlow;
            if (inspectionStateChanged)
                inspectionStateChanged();
            update();
            event->accept();
            return;
        case Qt::Key_T:
            setTurntable(!turntable_);
            event->accept();
            return;
        case Qt::Key_F2:
            showHud = !showHud;
            if (inspectionStateChanged)
                inspectionStateChanged();
            update();
            event->accept();
            return;
        default:
            break;
        }
    }
    if (key == Qt::Key_R || key == Qt::Key_Home || (key >= Qt::Key_1 && key <= Qt::Key_6)) {
        setInspectionView(key == Qt::Key_R || key == Qt::Key_Home ? 0 : key - Qt::Key_1);
        event->accept();
        return;
    }
    auto camera = cameraState();
    switch (key) {
    case Qt::Key_Left:
    case Qt::Key_Right:
        camera.azimuthDeg = enteringCamera_ ? camera.azimuthDeg + (key == Qt::Key_Left ? -5. : 5.) : std::clamp(camera.azimuthDeg + (key == Qt::Key_Left ? -5. : 5.), -175., 175.);
        break;
    case Qt::Key_Up:
    case Qt::Key_Down:
        camera.elevationDeg = enteringCamera_ ? camera.elevationDeg + (key == Qt::Key_Up ? 5. : -5.) : std::clamp(camera.elevationDeg + (key == Qt::Key_Up ? 5. : -5.), 9., 68.);
        break;
    case Qt::Key_Plus:
    case Qt::Key_Equal:
    case Qt::Key_PageUp:
        camera.distanceM *= std::exp(-.10);
        break;
    case Qt::Key_Minus:
    case Qt::Key_PageDown:
        camera.distanceM *= std::exp(.10);
        break;
    default:
        QOpenGLWidget::keyPressEvent(event);
        return;
    }
    setCameraState(camera, true);
    event->accept();
}
void VehicleScene::mousePressEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        setFocus(Qt::MouseFocusReason);
        if (!vehicle::display::bodyInspectionAllowed(windTunnel, tunnelMode_)) {
            lastMouse_ = event->position();
            event->accept();
            return;
        }
        if (partsActive_ && !displayParts_.selectedPart().empty() && (event->modifiers() & Qt::ShiftModifier)) {
            const auto* p = displayParts_.part(displayParts_.selectedPart(), displayParts_.selectedInstance());
            if (!lastProjectionValid_) {
                partDiagnostic_ = QStringLiteral("Vector drag requires a current projection");
                event->accept();
                return;
            }
            const auto pivot = displayPoint(p->pivot, partText(p->canonicalPart), partText(p->instance));
            std::array<double, 3> eye{};
            for (int i = 0; i < 3; ++i)
                eye[i] = lastModel_[i] * pivot[0] + lastModel_[4 + i] * pivot[1] + lastModel_[8 + i] * pivot[2] + lastModel_[12 + i];
            const double depthM = -eye[2];
            if (depthM <= sceneNearPlane) {
                partDiagnostic_ = QStringLiteral("Vector drag pivot is behind the camera near plane");
                event->accept();
                return;
            }
            vectorDragBefore_ = p->offsetM;
            // A collapsed part can still edit its stored vector. Once expanded,
            // compensate for progress so its visible pivot follows the cursor.
            vectorDragProgress_ = p->progress > 1e-9 ? p->progress : 1.;
            // The rigid body-to-eye matrix already includes road attitude.
            // Its transposed rotation maps eye-plane metres back to body SI.
            // Events and projection use logical pixels; DPR cancels with the
            // physical viewport, so it must not be applied a second time.
            for (int i = 0; i < 3; ++i) {
                vectorDragRightMPerPixel_[i] = lastModel_[4 * i] * 2 * depthM / (lastProjection_[0] * width());
                vectorDragUpMPerPixel_[i] = lastModel_[4 * i + 1] * 2 * depthM / (lastProjection_[5] * height());
                const double depthDerivative = -lastModel_[4 * i + 2];
                vectorDragAxisScreen_[i] = {width() * .5 * lastProjection_[0] * (lastModel_[4 * i] - eye[0] * depthDerivative / depthM) / depthM,
                                            -height() * .5 * lastProjection_[5] * (lastModel_[4 * i + 1] - eye[1] * depthDerivative / depthM) / depthM};
                vectorDragAxisDepthRatio_[i] = depthDerivative / depthM;
            }
            if (displayPartCommand("beginVector", partText(p->canonicalPart), {{"instance", partText(p->instance)}})) {
                vectorDragging_ = true;
                vectorDragStart_ = event->position();
            }
            event->accept();
            return;
        }
        if (measureMode) {
            addMeasurementPointAt(event->position());
            event->accept();
            return;
        }
        if (showPartHotspots) {
            for (std::size_t i = 0; i < hotspots_.size(); ++i) {
                if (!hotspots_[i].visible)
                    continue;
                if (std::hypot(hotspots_[i].screen.x() - event->position().x(),
                               hotspots_[i].screen.y() - event->position().y()) <= 14.) {
                    selectedHotspot_ = static_cast<int>(i);
                    const auto affiliation = hotspotPart(hotspots_[i].id);
                    displayPartCommand("select", affiliation.first, {{"instance", affiliation.second}});
                    update();
                    event->accept();
                    return;
                }
            }
        }
        if (partsActive_) {
            std::array<double, 3> point;
            if (pickBodyPoint(event->position(), point))
                displayPartCommand("select", pickedPart_, {{"instance", pickedInstance_}});
            else {
                displayPartCommand("clear", {}, {});
                selectedHotspot_ = -1;
            }
        }
        lastMouse_ = event->position();
        event->accept();
    } else
        QOpenGLWidget::mousePressEvent(event);
}
void VehicleScene::mouseMoveEvent(QMouseEvent* event) {
    const bool inspectBody = vehicle::display::bodyInspectionAllowed(windTunnel, tunnelMode_);
    if (inspectBody && vectorDragging_ && (event->buttons() & Qt::LeftButton)) {
        const auto delta = event->position() - vectorDragStart_;
        auto value = vectorDragBefore_;
        if (dragAxis_ < 0) {
            for (int i = 0; i < 3; ++i)
                value[i] += (vectorDragRightMPerPixel_[i] * delta.x() - vectorDragUpMPerPixel_[i] * delta.y()) / vectorDragProgress_;
        } else {
            const auto axis = vectorDragAxisScreen_[dragAxis_];
            const double length2 = QPointF::dotProduct(axis, axis);
            const double alongM = length2 > 1e-8 ? QPointF::dotProduct(delta, axis) / length2 : 0.;
            const double denominator = 1 - alongM * vectorDragAxisDepthRatio_[dragAxis_];
            if (length2 <= 1e-8 || denominator <= 1e-6) {
                partDiagnostic_ = QStringLiteral("Vector axis has no usable screen projection at this camera angle");
                event->accept();
                return;
            }
            value[dragAxis_] = std::round((value[dragAxis_] + alongM / (denominator * vectorDragProgress_)) / .1) * .1;
        }
        displayPartCommand("vector", partText(displayParts_.selectedPart()), {{"instance", partText(displayParts_.selectedInstance())}, {"x", value[0]}, {"y", value[1]}, {"z", value[2]}});
        event->accept();
        return;
    }
    if ((event->buttons() & Qt::LeftButton) && (!measureMode || !inspectBody)) {
        const QPointF delta = event->position() - lastMouse_;
        const CameraState camera{enteringCamera_ ? azimuthDeg_ + delta.x() * .35 : std::clamp(azimuthDeg_ + delta.x() * .35, -175., 175.),
                                 enteringCamera_ ? elevationDeg_ + delta.y() * .25 : std::clamp(elevationDeg_ + delta.y() * .25, 9., 68.), distanceM_};
        lastMouse_ = event->position();
        setCameraState(camera, true);
        event->accept();
    } else
        QOpenGLWidget::mouseMoveEvent(event);
}
void VehicleScene::mouseReleaseEvent(QMouseEvent* event) {
    if (vectorDragging_ && event->button() == Qt::LeftButton) {
        vectorDragging_ = false;
        dragAxis_ = -1;
        event->accept();
    } else
        QOpenGLWidget::mouseReleaseEvent(event);
}
void VehicleScene::wheelEvent(QWheelEvent* event) {
    double steps = event->angleDelta().y() / 120.;
    if (steps == 0)
        steps = event->pixelDelta().y() / 40.;
    setCameraState({azimuthDeg_, elevationDeg_, enteringCamera_ ? distanceM_ * std::exp(-steps * .10) : std::clamp(distanceM_ * std::exp(-steps * .10), 5.9, 24.)}, true);
    event->accept();
}
