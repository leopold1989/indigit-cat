#include "model_studio.hpp"
#include "desktop_theme.hpp"
#include "vehicle/studio_model.hpp"
#include "vehicle/studio_assembly.hpp"
#include "vehicle/studio_geometry.hpp"
#include "vehicle/common/sha256.hpp"
#include <map>
#include <sstream>
#include <iomanip>

#include <QApplication>
#include <QCheckBox>
#include <QComboBox>
#include <QDialog>
#include <QDir>
#include <QElapsedTimer>
#include <QEventLoop>
#include <QFileDialog>
#include <QFormLayout>
#include <QFontInfo>
#include <QFontMetrics>
#include <QScreen>
#include <QGroupBox>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QMouseEvent>
#include <QOpenGLWidget>
#include <QPainter>
#include <QPointer>
#include <QPushButton>
#include <QSaveFile>
#include <QSignalBlocker>
#include <QScrollArea>
#include <QScrollBar>
#include <QSlider>
#include <QSurfaceFormat>
#include <QTimer>
#include <QWheelEvent>
#include <QMatrix4x4>
#ifdef Q_OS_WIN
#include <QtCore/qt_windows.h>
#endif
#include <GL/gl.h>
#include <functional>
#include <vector>

namespace {
using namespace vehicle::studio;
struct Color {
    float r, g, b, a = 1;
};
constexpr Color paint{.58f, .64f, .69f}, graphite{.055f, .068f, .080f}, aluminium{.52f, .57f, .60f},
    steel{.68f, .72f, .76f}, rubber{.026f, .031f, .035f}, bronze{.48f, .32f, .19f}, blue{.08f, .40f, .56f};

// Point sizes follow Qt logical DPI; devicePixelRatio is applied by Qt once.
struct StudioType {
    static constexpr int body = 11, caption = 11, heading = 16, projection = 16;
};
void material(Color c, float shine = 40) {
    glColor4f(c.r, c.g, c.b, c.a);
    const GLfloat spec[]{.55f, .57f, .60f, 1};
    glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, spec);
    glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, shine);
}
void vertex(Vec p) {
    glVertex3d(p.x, p.y, p.z);
}
void applyAssemblyTransform(const AssemblyTransform& transform) {
    const Vec o = transform.apply({}), x = transform.apply({1, 0, 0}) - o,
              y = transform.apply({0, 1, 0}) - o, z = transform.apply({0, 0, 1}) - o;
    const GLdouble matrix[]{x.x, x.y, x.z, 0, y.x, y.y, y.z, 0, z.x, z.y, z.z, 0, o.x, o.y, o.z, 1};
    glMultMatrixd(matrix);
}
void normal(Vec p) {
    glNormal3d(p.x, p.y, p.z);
}
void quad(Vec a, Vec b, Vec c, Vec d) {
    normal(unit(cross(b - a, c - a)));
    vertex(a);
    vertex(b);
    vertex(c);
    vertex(d);
}
void box(Vec p, Vec h, Color c, float shine = 32) {
    material(c, shine);
    const Vec v[]{p + Vec{-h.x, -h.y, -h.z}, p + Vec{h.x, -h.y, -h.z}, p + Vec{h.x, h.y, -h.z}, p + Vec{-h.x, h.y, -h.z},
                  p + Vec{-h.x, -h.y, h.z}, p + Vec{h.x, -h.y, h.z}, p + Vec{h.x, h.y, h.z}, p + Vec{-h.x, h.y, h.z}};
    constexpr int faces[][4]{{0, 3, 2, 1}, {0, 1, 5, 4}, {1, 2, 6, 5}, {2, 3, 7, 6}, {3, 0, 4, 7}, {4, 5, 6, 7}};
    glBegin(GL_QUADS);
    for (const auto& f : faces)
        quad(v[f[0]], v[f[1]], v[f[2]], v[f[3]]);
    glEnd();
}
void cylinder(Vec a, Vec b, double radius, Color c, int n = 24) {
    const Vec w = unit(b - a), u = unit(cross(w, std::abs(w.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0})), v = cross(w, u);
    material(c);
    glBegin(GL_QUAD_STRIP);
    for (int i = 0; i <= n; ++i) {
        const Vec r = u * std::cos(2 * pi * i / n) + v * std::sin(2 * pi * i / n);
        normal(r);
        vertex(a + r * radius);
        vertex(b + r * radius);
    }
    glEnd();
    for (int e = 0; e < 2; ++e) {
        const Vec p = e ? b : a;
        normal(w * (e ? 1 : -1));
        glBegin(GL_TRIANGLE_FAN);
        vertex(p);
        for (int i = 0; i <= n; ++i) {
            const double t = (e ? 1 : -1) * 2 * pi * i / n;
            vertex(p + (u * std::cos(t) + v * std::sin(t)) * radius);
        }
        glEnd();
    }
}
void torus(Vec p, Vec axis, double radius, double tube, Color c, int n = 40) {
    const Vec w = unit(axis), u = unit(cross(w, std::abs(w.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0})), v = cross(w, u);
    material(c);
    for (int i = 0; i < n; ++i) {
        glBegin(GL_QUAD_STRIP);
        for (int j = 0; j <= 10; ++j)
            for (int k : {i, i + 1}) {
                const Vec r = u * std::cos(2 * pi * k / n) + v * std::sin(2 * pi * k / n);
                const Vec no = r * std::cos(2 * pi * j / 10) + w * std::sin(2 * pi * j / 10);
                normal(no);
                vertex(p + r * radius + no * tube);
            }
        glEnd();
    }
}
void pipe(std::initializer_list<Vec> points, double r, Color c) {
    auto a = points.begin();
    for (auto b = a + 1; b != points.end(); a = b++) {
        cylinder(*a, *b, r, c, 16);
        torus(*b, unit(*b - *a), r, .0035, steel, 16);
    }
}
void turboScroll(Vec center, Color c) {
    material(c);
    for (int i = 0; i < 64; ++i) {
        glBegin(GL_QUAD_STRIP);
        for (int j = 0; j <= 12; ++j)
            for (int k : {i, i + 1}) {
                const double t = k / 64., a = 2 * pi * t, b = 2 * pi * j / 12;
                const Vec radial{std::cos(a), 0, std::sin(a)}, axis{0, 1, 0};
                const Vec n = radial * std::cos(b) + axis * std::sin(b);
                normal(n);
                vertex(center + radial * (.052 + .022 * t) + n * (.022 + .009 * t));
            }
        glEnd();
    }
    cylinder(center + Vec{.074, 0, 0}, center + Vec{.074, 0, .075}, .031, c, 24);
}
// Bevelled cast/extruded housing: flat machining faces with deliberate edge radii.
void housing(Vec p, Vec h, Color c) {
    constexpr int n = 32;
    const auto ring = [&](double t, double z, double scale) {
        const double co = std::cos(t), si = std::sin(t);
        return p + Vec{h.x * scale * std::copysign(std::pow(std::abs(co), .25), co),
                       h.y * scale * std::copysign(std::pow(std::abs(si), .25), si), z * h.z};
    };
    material(c);
    constexpr double zs[]{-1, -.82, .82, 1}, sc[]{.90, 1, 1, .90};
    for (int j = 0; j < 3; ++j) {
        glBegin(GL_QUADS);
        for (int i = 0; i < n; ++i)
            quad(ring(2 * pi * i / n, zs[j], sc[j]), ring(2 * pi * (i + 1) / n, zs[j], sc[j]),
                 ring(2 * pi * (i + 1) / n, zs[j + 1], sc[j + 1]), ring(2 * pi * i / n, zs[j + 1], sc[j + 1]));
        glEnd();
    }
    for (double z : {-1., 1.}) {
        glBegin(GL_TRIANGLE_FAN);
        normal({0, 0, z});
        vertex(p + Vec{0, 0, z * h.z});
        for (int i = 0; i <= n; ++i)
            vertex(ring(z * 2 * pi * i / n, z, .90));
        glEnd();
    }
}
template <class F>
void patch(F surface, int rows, int columns, bool reverse = false) {
    const auto emitVertex = [&](double u, double v) {
        constexpr double d = 1e-4;
        const Vec du = surface(std::min(1., u + d), v) - surface(std::max(0., u - d), v);
        const Vec dv = surface(u, std::min(1., v + d)) - surface(u, std::max(0., v - d));
        normal(unit(cross(du, dv)) * (reverse ? -1 : 1));
        vertex(surface(u, v));
    };
    glBegin(GL_QUADS);
    for (int i = 0; i < rows; ++i)
        for (int j = 0; j < columns; ++j) {
            const double a = double(i) / rows, b = double(i + 1) / rows, c = double(j) / columns, d = double(j + 1) / columns;
            emitVertex(a, c);
            emitVertex(b, c);
            emitVertex(b, d);
            emitVertex(a, d);
        }
    glEnd();
}
void line(const std::vector<Vec>& points, Color c, float width = 1) {
    glPushAttrib(GL_ENABLE_BIT | GL_CURRENT_BIT | GL_LINE_BIT);
    glDisable(GL_LIGHTING);
    glColor4f(c.r, c.g, c.b, c.a);
    glLineWidth(width);
    glBegin(GL_LINE_STRIP);
    for (auto p : points)
        vertex(p);
    glEnd();
    glPopAttrib();
}

// The renderer submits coordinates from the engineering master directly. Display
// hood transforms remain outside that immutable closed boundary.
std::map<std::string, std::vector<Vec>> geometrySubmitted;
std::size_t submissionRevision = 0;
const std::string& submissionCoordinates() {
    static std::size_t cachedRevision = std::numeric_limits<std::size_t>::max();
    static std::string cached;
    if (cachedRevision == submissionRevision) return cached;
    std::ostringstream s;
    s.imbue(std::locale::classic());
    s << std::setprecision(17) << '{';
    bool comma = false;
    for (const auto& [name, points] : geometrySubmitted) {
        if (comma) s << ',';
        comma = true;
        s << std::quoted(name) << ":[";
        bool next = false;
        for (auto p : points) {
            if (next) s << ',';
            next = true;
            s << '[' << p.x << ',' << p.y << ',' << p.z << ']';
        }
        s << ']';
    }
    s << '}';
    cached = s.str();
    cachedRevision = submissionRevision;
    return cached;
}
const QJsonObject& geometryMetadata() {
    static const auto manifest = QJsonDocument::fromJson(QByteArray::fromStdString(studioGeometryManifest(studioGeometry()))).object();
    return manifest;
}
QString submittedHash() {
    static std::size_t revision = std::numeric_limits<std::size_t>::max();
    static QString hash;
    if (revision != submissionRevision) {
        hash = QString::fromStdString(vehicle::common::sha256(submissionCoordinates()));
        revision = submissionRevision;
    }
    return hash;
}
const std::vector<Vec>& sharedNormals() {
    static const auto normals = [] {
        const auto& g = studioGeometry();
        std::vector<Vec> out(g.vertices.size());
        for (const auto& f : g.faces) {
            const auto a = g.vertices[f.vertex[0]], b = g.vertices[f.vertex[1]], c = g.vertices[f.vertex[2]];
            const auto n = cross(b - a, c - a);
            for (auto id : f.vertex) out[id] = out[id] + n;
        }
        for (auto& n : out) n = unit(n);
        return out;
    }();
    return normals;
}
void drawSharedGeometry(int part, Vec translation = {}) {
    const auto& g = studioGeometry();
    const auto& normals = sharedNormals();
    std::string key = "body-part-" + std::to_string(part);
    if (part == 3) key = std::string("tyre_") + (translation.x > 0 ? "F" : "R") + (translation.y > 0 ? "L" : "R");
    auto& submitted = geometrySubmitted[key];
    // Each key has one immutable local master and fixed nominal translation.
    // Capture once; camera/teaching transforms remain in the OpenGL matrix stack.
    const bool capture = submitted.empty();
    glPushMatrix();
    glTranslated(translation.x, translation.y, translation.z);
    glBegin(GL_TRIANGLES);
    for (const auto& f : g.faces) {
        const int category = f.patch == BodyPatch::Hood ? 2 : f.patch == BodyPatch::Glass ? 1 : 0;
        if (part == 3 ? f.component != 1 : (f.component != 0 || category != part)) continue;
        for (auto id : f.vertex) {
            const auto p = g.vertices[id];
            normal(normals[id]);
            vertex(p);
            if (capture) submitted.push_back(p + translation);
        }
    }
    glEnd();
    glPopMatrix();
    if (capture) ++submissionRevision;
}
void upperBody(int part) {
    material(part == 1 ? Color{.09f, .16f, .21f, .90f} : paint, 100);
    drawSharedGeometry(part);
}
void bodyShell() {
    upperBody(0);
}
void trim(bool electric) {
    for (double s : {-1., 1.}) {
        // Fender lips follow the actual wheel opening with a recessed dark liner.
        for (double axle : {-wheelX, wheelX}) {
            std::vector<Vec> lip;
            for (int i = 0; i <= 72; ++i) {
                const double a = pi * i / 72, x = axle + .425 * std::cos(a), z = .35 + .425 * std::sin(a);
                lip.push_back({x, s * (width(x) + .003), z});
            }
            line(lip, graphite, 2);
            material(rubber);
            patch([=](double u, double v) {const double a=pi*u;const double x=axle+.425*std::cos(a);return Vec{x,s*(width(x)-.12*v),.35+.425*std::sin(a)}; }, 64, 5, s < 0);
        }
        // Panel gaps are surface-following rather than floating straight rods.
        for (double x : {-.25, .88, -1.12}) {
            std::vector<Vec> gap;
            for (int k = 0; k <= 24; ++k) {
                auto p = side(x, double(k) / 24, s);
                p.y += s * .002;
                gap.push_back(p);
            }
            line(gap, graphite, 1.4f);
        }
        for (double x : {.15, -.75})
            housing({x, s * (width(x) + .007), .80}, {.065, .012, .012}, graphite);
        pipe({{.65, s * .80, .99}, {.56, s * 1.02, 1.03}}, .016, graphite);
        housing({.49, s * 1.04, 1.04}, {.105, .065, .036}, paint);
        // Recessed headlight housing, dark gasket, optical element and outer lens.
        material(graphite);
        patch([=](double u, double v) {auto p=endFace(2.35,.67+.17*u,s*(.34+.58*v));p.x+=.006;return p; }, 6, 28, s > 0);
        for (int i = 0; i < 3; ++i) {
            auto p = endFace(2.35, .735, s * (.44 + i * .16));
            p.x += .009;
            cylinder(p, p + Vec{.012, 0, 0}, .024, steel, 32);
        }
        std::vector<Vec> drl, tail;
        for (int i = 0; i <= 32; ++i) {
            auto p = endFace(2.35, .81, s * (.36 + .54 * i / 32.));
            p.x += .013;
            drl.push_back(p);
            p = endFace(-2.35, .78, s * (.25 + .64 * i / 32.));
            p.x -= .009;
            tail.push_back(p);
        }
        line(drl, {.70f, .88f, 1.f}, 3);
        material(graphite);
        patch([=](double u, double v) {auto p=endFace(-2.35,.72+.13*u,s*(.23+.68*v));p.x-=.005;return p; }, 5, 28, s < 0);
        line(tail, {.82f, .11f, .08f}, 4);
        box({0, s * .88, .27}, {.91, .025, .025}, graphite);
    }
    // Window perimeter seals use the same surface as the glazing.
    for (const auto bounds : {std::array<double, 4>{.36, .94, -.78, .78}, std::array<double, 4>{-1.65, -.82, -.73, .73}}) {
        std::vector<Vec> edge;
        for (int e = 0; e < 4; ++e)
            for (int i = 0; i <= 32; ++i) {
                const double t = i / 32.;
                double x = 0, y = 0;
                if (e == 0) {
                    x = bounds[0] + t * (bounds[1] - bounds[0]);
                    y = bounds[2];
                }
                if (e == 1) {
                    x = bounds[1];
                    y = bounds[2] + t * (bounds[3] - bounds[2]);
                }
                if (e == 2) {
                    x = bounds[1] - t * (bounds[1] - bounds[0]);
                    y = bounds[3];
                }
                if (e == 3) {
                    x = bounds[0];
                    y = bounds[3] - t * (bounds[3] - bounds[2]);
                }
                auto p = top(x, y);
                p.z += .003;
                edge.push_back(p);
            }
        line(edge, graphite, 2);
    }
    material(graphite);
    patch([=](double u, double v) {auto p=endFace(2.35,.13+(electric?.19:.32)*u,-.73+1.46*v);p.x+=.005;return p; }, 12, 48, true);
    if (!electric)
        for (int i = -12; i <= 12; ++i) {
            auto a = endFace(2.35, .16, i * .053), b = endFace(2.35, .42, i * .053);
            a.x += .009;
            b.x += .009;
            cylinder(a, b, .0035, aluminium, 8);
        }
    material(graphite);
    patch([](double u, double v) {auto p=endFace(-2.35,.03+.20*u,-.84+1.68*v);p.x-=.006;return p; }, 8, 40);
    for (int i = -3; i <= 3; ++i)
        box({-2.30, i * .18, .27}, {.13, .009, .05}, graphite);
    if (!electric)
        for (double s : {-1., 1.})
            cylinder({-2.27, s * .65, .31}, {-2.44, s * .65, .31}, .047, steel);
    // Low integrated rear lip follows the original body's deck.
    material(paint, 80);
    patch([](double u, double v) {const double x=-2.34+.14*u;auto p=top(x,-.94+1.88*v);p.z+=.025*std::sin(pi*u);return p; }, 10, 48);
}
void cabin() {
    box(cabinFloorCenter, cabinFloorHalf, graphite);
    for (double x : {.10, -.68})
        for (double s : {-1., 1.}) {
            housing({x, s * .38, .60}, {.24, .23, .085}, graphite);
            glPushMatrix();
            glTranslated(x - .18, s * .38, .85);
            glRotated(-12, 0, 1, 0);
            housing({0, 0, 0}, {.075, .23, .23}, graphite);
            housing({0, 0, .27}, {.065, .13, .075}, graphite);
            glPopMatrix();
            for (double y : {s * .23, s * .52})
                pipe({{x - .19, y, .66}, {x - .27, y, .97}}, .008, aluminium);
        }
    housing(dashboardCenter, dashboardHalf, graphite);
    housing({.16, 0, .67}, {.46, .10, .08}, graphite);
    torus({.20, .38, .92}, {1, 0, .2}, .13, .014, graphite);
    cylinder({.20, .38, .92}, {.40, .38, .85}, .025, graphite);
    box({.37, 0, .94}, {.012, .16, .07}, graphite);
    // The central opening clears the illustrative longitudinal transmission.
    for (double side : {-1., 1.})
        box({firewallX, side * .43, .68}, {.015, .25, .25}, graphite);
    box({firewallX, 0, .805}, {.015, .18, .125}, graphite);
}
void wheel(double x, double y) {
    const double s = y > 0 ? 1 : -1;
    material(rubber);
    drawSharedGeometry(3, {x, y, .35});
    for (double w : {-.065, .065})
        torus({x, y + w, .35}, {0, 1, 0}, .247, .010, graphite, 64);
    cylinder({x, y + s * .065, .35}, {x, y + s * .070, .35}, .195, steel, 64);
    for (int i = 0; i < 16; ++i) {
        const double a = 2 * pi * i / 16;
        cylinder({x + .16 * std::cos(a), y + s * .073, .35 + .16 * std::sin(a)}, {x + .16 * std::cos(a), y + s * .075, .35 + .16 * std::sin(a)}, .006, graphite, 8);
    }
    torus({x, y + s * .104, .35}, {0, 1, 0}, .235, .017, aluminium, 64);
    for (int i = 0; i < 10; ++i) {
        const double a = 2 * pi * i / 10;
        cylinder({x + .055 * std::cos(a), y + s * .105, .35 + .055 * std::sin(a)}, {x + .23 * std::cos(a + .10), y + s * .11, .35 + .23 * std::sin(a + .10)}, .014, aluminium, 12);
    }
    cylinder({x, y + s * .11, .35}, {x, y + s * .125, .35}, .057, graphite);
    for (int i = 0; i < 5; ++i) {
        const double a = 2 * pi * i / 5;
        cylinder({x + .038 * std::cos(a), y + s * .126, .35 + .038 * std::sin(a)}, {x + .038 * std::cos(a), y + s * .132, .35 + .038 * std::sin(a)}, .007, steel, 6);
    }
    housing({x - .13, y + s * .08, .44}, {.035, .02, .065}, blue);
}

// Shared engine surfaces support four explicit modes: assembled, inspection,
// cutaway and exploded. The -Y side is open in the latter two for legible internals.
void engineStatic(int mode, bool bay) {
    const auto layout = engineLayout(static_cast<EngineMode>(mode));
    const bool cut = layout.cutaway, explode = mode == 3;
    const double headLift = layout.headLiftM, coverLift = layout.coverLiftM;
    if (!cut)
        housing(engineBlockCenter, engineBlockHalf, aluminium);
    else {
        box({1.155, .155, .59}, {.445, .018, .125}, aluminium);
        for (double x : {.70, 1.61})
            box({x, 0, .59}, {.018, .15, .125}, aluminium);
        for (double x : cylinderX) {
            material(aluminium);
            patch([=](double u, double v) {const double a=pi*u;return Vec{x+.077*std::cos(a),.077*std::sin(a),.54+.16*v}; }, 24, 6, true);
        }
    }
    for (double x : cylinderX)
        for (double s : {-1., 1.}) {
            if (!cut || s > 0)
                box({x, s * .17, .60}, {.009, .014, .10}, aluminium);
            cylinder({x, s * .13, .706}, {x, s * .13, .719}, .011, steel, 6);
            if (!cut)
                housing({x, s * .16, .57}, {.055, .024, .037}, aluminium);
        }
    glPushMatrix();
    glTranslated(0, 0, layout.sumpLiftM);
    if (layout.sumpVisible) {
        housing({1.155, 0, .404}, {.44, .16, .055}, graphite);
        box({1.155, 0, .46}, {.455, .177, .008}, aluminium);
    }
    glPopMatrix();
    glPushMatrix();
    glTranslated(0, 0, headLift);
    if (mode == 0)
        housing({1.155, 0, .755}, {.45, .175, .04}, aluminium);
    else {
        box({1.155, .16, .755}, {.45, .014, .04}, aluminium);
        for (double x : cylinderX)
            for (double s : {-1., 1.})
                cylinder({x, s * .10, .72}, {x, s * .10, .795}, .009, steel, 8);
    }
    for (double y : {-.065, .065})
        cylinder({.69, y, .80}, {1.63, y, .80}, .014, steel);
    for (double x : cylinderX) {
        cylinder({x, 0, .774}, {x, 0, .83}, .009, steel, 12);
        housing({x, 0, .842}, {.034, .033, .018}, graphite);
    }
    glPopMatrix();
    if (layout.coverVisible) {
        glPushMatrix();
        glTranslated(0, 0, coverLift);
        housing({1.155, 0, .835}, {.445, .18, .035}, graphite);
        for (double y : {-.115, .115})
            box({1.155, y, .872}, {.36, .008, .004}, aluminium);
        for (double x : cylinderX)
            housing({x, 0, .872}, {.036, .035, .009}, blue);
        cylinder({1.5, -.115, .865}, {1.5, -.115, .89}, .027, graphite);
        glPopMatrix();
    }
    // Intake runners and exhaust collectors connect to one turbo assembly.
    for (double x : cylinderX) {
        pipe({{x, .16, .75 + headLift}, {x, .24, .78 + headLift}, {x, .30, .68 + headLift}}, .024, aluminium);
        pipe({{x, -.16, .74 + headLift}, {x, -.25, .74 + headLift}, {1.274, -.33, .695 + headLift}}, .020, bronze);
    }
    housing({1.155, .31, .68 + headLift}, {.42, .07, .055}, graphite);
    turboScroll({1.20, -.33, .62 + headLift}, bronze);
    turboScroll({1.20, -.44, .62 + headLift}, aluminium);
    cylinder({1.20, -.33, .62 + headLift}, {1.20, -.44, .62 + headLift}, .022, steel);
    cylinder({1.20, -.46, .62 + headLift}, {1.20, -.51, .62 + headLift}, .036, graphite);
    torus({1.20, -.515, .62 + headLift}, {0, 1, 0}, .035, .006, aluminium, 32);
    cylinder({1.20, -.33, .62 + headLift}, {1.20, -.27, .62 + headLift}, .031, bronze);
    pipe({{1.20, -.27, .62 + headLift}, {1.08, -.36, .46 + headLift}, {.65, -.36, .39 + headLift}, {.47, -.27, .34 + headLift}}, .031, bronze);
    // Machined accessory pulleys, belt and a compact oil-filter canister.
    for (const Vec p : {Vec{1.65, 0, .45}, Vec{1.65, .20, .52}, Vec{1.65, -.15, .56}})
        cylinder(p, p + Vec{.025, 0, 0}, .044, graphite, 32);
    pipe({{1.68, 0, .408}, {1.68, .235, .52}, {1.68, -.15, .605}, {1.68, 0, .408}}, .006, rubber);
    cylinder({1.52, .21, .48}, {1.52, .21, .58}, .043, graphite);
    for (double x : {.83, 1.50})
        for (double s : {-1., 1.}) {
            pipe({{x, s * .15, .49}, {x, s * .25, .44}, {x, s * .30, .43}}, .026, aluminium);
            cylinder({x, s * .30, .40}, {x, s * .30, .45}, .037, rubber);
            cylinder({x, s * .30, .45}, {x, s * .30, .46}, .010, steel, 6);
        }
    if (explode)
        for (double x : {.73, 1.58})
            for (double y : {-.14, .14})
                line({{x, y, .38}, {x, y, 1.42}}, {.25f, .50f, .59f}, 1);
    if (!bay)
        return;
    housing({1.96, 0, .58}, {.045, .55, .19}, graphite);
    for (int i = 0; i < 34; ++i)
        box({2.008, -.50 + i * .0303, .58}, {.003, .003, .16}, aluminium);
    for (double y : {-.25, .25}) {
        torus({1.90, y, .58}, {1, 0, 0}, .15, .012, graphite);
        for (int i = 0; i < 7; ++i) {
            const double a = 2 * pi * i / 7;
            cylinder({1.89, y, .58}, {1.89, y + .13 * std::cos(a), .58 + .13 * std::sin(a)}, .015, graphite, 8);
        }
    }
    housing({2.02, 0, .34}, {.045, .50, .065}, aluminium);
    for (int i = 0; i < 18; ++i)
        box({2.069, -.46 + i * .054, .34}, {.002, .004, .053}, graphite);
    housing({1.55, -.53, .70}, {.17, .13, .09}, graphite);
    pipe({{1.55, -.48, .70}, {1.48, -.47, .61}, {1.20, -.51, .62}}, .036, graphite);
    pipe({{1.274, -.44, .695}, {1.65, -.42, .57}, {1.88, -.49, .34}, {2.02, -.49, .34}}, .030, aluminium);
    pipe({{2.02, .49, .34}, {1.85, .50, .45}, {1.57, .43, .68}, {1.53, .31, .68}}, .032, graphite);
    pipe({{1.91, .45, .67}, {1.74, .43, .70}, {1.49, .18, .73}}, .023, rubber);
    pipe({{1.91, -.45, .43}, {1.73, -.36, .40}, {1.61, -.10, .49}}, .023, rubber);
    housing({.84, .51, .72}, {.10, .085, .065}, {.66f, .69f, .67f});
    cylinder({.84, .51, .78}, {.84, .51, .81}, .025, graphite);
    pipe({{.84, .51, .67}, {.92, .44, .60}, {1.58, .22, .50}}, .012, rubber);
    pipe({{.65, .24, .70}, {.73, .22, .86}, {1.60, .22, .86}}, .009, graphite);
    for (double x : cylinderX)
        pipe({{x, .22, .86}, {x, .10, .88}, {x, 0, .865}}, .006, graphite);
    for (double s : {-1., 1.})
        housing({1.42, s * .68, .76}, {.10, .10, .055}, paint);
    housing(transmissionCenter, transmissionHalf, aluminium);
}
// Fixed-count original details: all rotations read the one teaching crank phase.
void teachingWheel(Vec center, double radius, double angle) {
    torus(center, {1, 0, 0}, radius, .008, graphite, 32);
    for (int i = 0; i < 5; ++i) {
        const double a = angle + 2 * pi * i / 5;
        const Vec rim = center + Vec{0, radius * std::sin(a), radius * std::cos(a)};
        cylinder(center, rim, .006, aluminium, 8);
    }
    const Vec mark = center + Vec{0, radius * std::sin(angle), radius * std::cos(angle)};
    cylinder(mark + Vec{-.01, 0, 0}, mark + Vec{.01, 0, 0}, .012, bronze, 12);
}
void engineMoving(int mode, double angle, bool effects) {
    AssemblyRequest request;
    request.mode = static_cast<EngineMode>(mode);
    request.crankRadians = angle;
    const auto assembly = makeStudioAssembly(request);
    const double headLift = assembly.layout.headLiftM;
    if (!assembly.cylinders) return;
    for (const auto& accessory : assembly.accessories)
        teachingWheel(accessory.center, accessory.radiusM, accessory.angleRadians);
    if (mode == 0)
        return;
    if (mode >= 2)
        for (const auto& journal : assembly.journals)
            cylinder(journal.a, journal.b, journal.radiusM, steel);
    constexpr Color cycleColors[]{{.71f, .30f, .11f}, {.56f, .48f, .36f}, {.13f, .48f, .67f}, {.38f, .55f, .48f}};
    for (int i = 0; i < 4; ++i) {
        const auto p = assembly.cylinders->at(i);
        const double x = cylinderX[i];
        if (effects && mode >= 2) {
            const auto cue = teachingCue(p);
            // Discrete path markers are illustrations, never velocities or mass.
            for (int j = 0; j < 3; ++j) {
                const double t = std::fmod(cue.travel + j / 3., 1.);
                if (cue.intake) {
                    const Vec marker{x, .30 * (1 - t), .86 + headLift - .12 * t};
                    line({marker + Vec{0, .022, .015}, marker, marker + Vec{0, .018, -.012}}, {.18f, .75f, .95f}, 3);
                }
                if (cue.exhaust) {
                    const Vec marker{x, -.04 - .30 * t, .76 + headLift};
                    line({marker + Vec{0, .02, .014}, marker, marker + Vec{0, .02, -.014}}, {.95f, .53f, .24f}, 3);
                }
            }
            if (cue.ignition) {
                const Vec spark{x, -.025, .721 + headLift};
                line({spark + Vec{-.025, 0, .018}, spark + Vec{.008, 0, .007}, spark + Vec{-.008, 0, -.007}, spark + Vec{.025, 0, -.018}}, {1.f, .89f, .35f}, 4);
            }
        }
        if (mode >= 2) {
            for (double d : {-.037, .037})
                cylinder({x + d, 0, crankZ}, {x + d, p.crankPin.y, p.crankPin.z}, .025, steel, 16);
            cylinder(p.crankPin + Vec{-.035, 0, 0}, p.crankPin + Vec{.035, 0, 0}, .018, bronze);
            cylinder(p.crankPin, p.wristPin, rodRadiusM, aluminium, 16);
            cylinder(p.wristPin + Vec{0, -.045, 0}, p.wristPin + Vec{0, .045, 0}, .010, steel, 16);
            cylinder(p.wristPin + Vec{0, 0, -.020}, p.wristPin + Vec{0, 0, .035}, pistonRadiusM, aluminium, 40);
            for (double z : {.020, .027})
                torus(p.wristPin + Vec{0, 0, z}, {0, 0, 1}, pistonRadiusM, pistonRingTubeM, graphite, 40);
            cylinder(p.wristPin + Vec{0, 0, .035}, p.wristPin + Vec{0, 0, .036}, .056, cycleColors[static_cast<int>(p.stroke)], 40);
        }
        for (const auto& v : assembly.valves) {
            if (v.cylinder == i) {
                const Vec valve = v.seat;
                cylinder(valve, v.stemEnd, .004, steel, 10);
                cylinder(valve, valve + Vec{0, 0, .003}, .017, steel, 20);
                for (int k = 0; k < 5; ++k)
                    torus(valve + Vec{0, 0, .031 + k * .0045}, {0, 0, 1}, .009, .0015, steel, 14);
            }
        }
        for (double s : {-1., 1.}) {
            // The cam lobe axis follows the same prescribed valve event.
            const double event = s > 0 ? 2.5 * pi : 1.5 * pi;
            const double cam = (p.cyclePhase - event) / 2;
            cylinder({x - .038, s * .065, .80 + headLift}, {x + .038, s * .065, .80 + headLift}, .021, steel, 24);
            cylinder({x - .025, s * .065 + .009 * std::sin(cam), .80 + headLift - .009 * std::cos(cam)},
                     {x + .025, s * .065 + .009 * std::sin(cam), .80 + headLift - .009 * std::cos(cam)}, .020, bronze, 24);
        }
    }
}

class StudioView final : public QOpenGLWidget {
  public:
    int object = 0, engineMode = 0, materialMode = 0;
    double hoodDegrees = 0, cycleDegrees = 30, yaw = -35, pitch = 19, distance = 7.6;
    bool orthographic = false, light = false, effects = true;
    int teachingRpm = 15;
    unsigned frames = 0;
    double lastCpuMs = 0;
    QString error;
    bool overlayTextFits = true;
    explicit StudioView(QWidget* p = nullptr) : QOpenGLWidget(p) {
        setMinimumSize(340, 320);
        setFocusPolicy(Qt::StrongFocus);
        setObjectName("studioViewport");
    }
    ~StudioView() override {
        if (context()) {
            makeCurrent();
            if (lists_)
                glDeleteLists(lists_, 11);
            doneCurrent();
        }
    }
    bool engine() const { return object == 2; }
    StudioAssembly assembly() const {
        AssemblyRequest request;
        request.mode = engine() ? static_cast<EngineMode>(engineMode) : EngineMode::Assembled;
        request.crankRadians = cycleDegrees * pi / 180;
        request.hoodDegrees = engine() ? 0 : hoodDegrees;
        return makeStudioAssembly(request);
    }
    QJsonObject metadata() const {
        const auto shared = assembly();
        const auto manifest = QJsonDocument::fromJson(QByteArray::fromStdString(studioAssemblyManifest(shared))).object();
        QJsonArray joints;
        if (shared.cylinders)
            for (const auto& p : *shared.cylinders)
                joints.append(QJsonObject{{"crankPin", QJsonArray{p.crankPin.x,p.crankPin.y,p.crankPin.z}},
                                          {"wristPin", QJsonArray{p.wristPin.x,p.wristPin.y,p.wristPin.z}},
                                          {"intakeLiftM",p.intakeLift},{"exhaustLiftM",p.exhaustLift},{"stroke",strokeName(p.stroke)}});
        return {{"mechanismAssembly",manifest},{"mechanismJoints",joints},
                {"teachingRpm", teachingRpm}, {"teachingEffectsEnabled", effects}, {"processVisuals", "assumed teaching cues; not combustion, CFD, flow rate, temperature or power"}, {"bodyId", engineeringBodyId}, {"parentDisplayIdentity", bodyId}, {"geometryManifest", geometryMetadata()}, {"qtSubmittedCoordinatesSha256", submittedHash()}, {"displayTransformState", hoodDegrees > .1 ? "teaching-open-hood" : "closed"}, {"engineId", engineId}, {"parameterSource", "assumed"}, {"validation", "unvalidated"}, {"scope", "original display asset; no solver or CFD connection"}, {"object", object}, {"engineMode", engineMode}, {"hoodDegrees", hoodDegrees}, {"cycleDegrees", cycleDegrees}, {"crankCycleDegrees", 720}, {"firingOrder", "1-3-4-2"}, {"orthographic", orthographic}, {"frameCount", int(frames)}, {"lastPaintCpuMs", lastCpuMs}, {"fontFamily", QFontInfo(font()).family()}, {"fontPointSize", font().pointSizeF()}, {"logicalDpi", logicalDpiY()}, {"devicePixelRatio", devicePixelRatioF()}, {"yaw", yaw}, {"pitch", pitch}, {"distance", distance}, {"glError", error}};
    }
    bool save(const QString& path) {
        const QImage img = grabFramebuffer();
        if (img.isNull() || !img.save(path))
            return false;
        QSaveFile f(path + ".json");
        const auto b = QJsonDocument(metadata()).toJson();
        return f.open(QIODevice::WriteOnly) && f.write(b) == b.size() && f.commit();
    }

  protected:
    void initializeGL() override {
        glEnable(GL_DEPTH_TEST);
        glEnable(GL_NORMALIZE);
        glEnable(GL_COLOR_MATERIAL);
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE);
        glShadeModel(GL_SMOOTH);
        glDisable(GL_CULL_FACE);
        lists_ = glGenLists(11);
        if (!lists_) {
            error = "OpenGL display-list allocation failed";
            return;
        }
        const auto compile = [&](int id, auto draw) {glNewList(lists_+id,GL_COMPILE);draw();glEndList(); };
        compile(0, [] { bodyShell(); });
        compile(1, [] { upperBody(1); });
        compile(2, [] { upperBody(2); });
        compile(3, [] { trim(false); });
        compile(4, [] { trim(true); });
        compile(5, [] {for(double x:{-wheelX,wheelX})for(double y:{-wheelY,wheelY})wheel(x,y); });
        for (int m = 0; m < 4; ++m)
            compile(6 + m, [m] { engineStatic(m, false); });
        compile(10, [] { cabin(); });
    }
    void paintGL() override {
        QElapsedTimer cpu;
        cpu.start();
        ++frames;
        const auto background = light ? vehicle::desktop::tokens::studioLightBackground.color() : vehicle::desktop::tokens::background.color();
        glClearColor(background.redF(), background.greenF(), background.blueF(), 1);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        if (!lists_) {
            QPainter diagnostic(this);
            diagnostic.fillRect(rect().adjusted(24, 24, -24, -24), vehicle::desktop::tokens::warningBackground.color());
            diagnostic.setPen(vehicle::desktop::tokens::warningText.color());
            diagnostic.drawText(rect().adjusted(24, 24, -24, -24), Qt::AlignCenter | Qt::TextWordWrap, error);
            lastCpuMs = cpu.nsecsElapsed() / 1e6;
            return;
        }
        const double aspect = double(width()) / std::max(1, height());
        QMatrix4x4 projection;
        if (orthographic) {
            const double h = engine() ? std::max(1.05, 1.3 / aspect) : std::max(1.9, 3.05 / aspect);
            projection.ortho(float(-h * aspect), float(h * aspect), float(-h), float(h), .05f, 100.f);
        } else
            projection.perspective(36, float(aspect), .05f, 100.f);
        const Vec target = engine() ? Vec{1.15, 0, engineMode == 3 ? .85 : .65} : Vec{0, 0, .76};
        const Vec eye = target + Vec{distance * std::cos(pitch * pi / 180) * std::cos(yaw * pi / 180), distance * std::cos(pitch * pi / 180) * std::sin(yaw * pi / 180), distance * std::sin(pitch * pi / 180)};
        QMatrix4x4 camera;
        camera.lookAt(QVector3D(eye.x, eye.y, eye.z), QVector3D(target.x, target.y, target.z), {0, 0, 1});
        glMatrixMode(GL_PROJECTION);
        glLoadMatrixf(projection.constData());
        glMatrixMode(GL_MODELVIEW);
        glLoadMatrixf(camera.constData());
        glEnable(GL_DEPTH_TEST);
        glEnable(GL_LIGHTING);
        glEnable(GL_COLOR_MATERIAL);
        glEnable(GL_LIGHT0);
        glEnable(GL_LIGHT1);
        glEnable(GL_LIGHT2);
        const GLfloat amb[]{.23f, .25f, .28f, 1}, key[]{.3f, -.7f, 1, 0}, fill[]{-.3f, 1, .7f, 0}, rim[]{-1, -.2f, .5f, 0};
        const GLfloat keyC[]{.82f, .82f, .78f, 1}, fillC[]{.32f, .40f, .48f, 1}, rimC[]{.43f, .46f, .50f, 1};
        glLightModelfv(GL_LIGHT_MODEL_AMBIENT, amb);
        glLightModeli(GL_LIGHT_MODEL_LOCAL_VIEWER, GL_TRUE);
        glLightfv(GL_LIGHT0, GL_POSITION, key);
        glLightfv(GL_LIGHT0, GL_DIFFUSE, keyC);
        glLightfv(GL_LIGHT0, GL_SPECULAR, keyC);
        glLightfv(GL_LIGHT1, GL_POSITION, fill);
        glLightfv(GL_LIGHT1, GL_DIFFUSE, fillC);
        glLightfv(GL_LIGHT1, GL_SPECULAR, fillC);
        glLightfv(GL_LIGHT2, GL_POSITION, rim);
        glLightfv(GL_LIGHT2, GL_DIFFUSE, rimC);
        glLightfv(GL_LIGHT2, GL_SPECULAR, rimC);
        if (!engine()) {
            box({0, 0, .025}, {3.05, 1.65, .025}, light ? Color{.68f, .72f, .75f} : Color{.075f, .093f, .11f});
            for (int i = -6; i <= 6; ++i)
                line({{i * .5, -1.65, .052}, {i * .5, 1.65, .052}}, light ? Color{.56f, .60f, .64f} : Color{.12f, .15f, .18f});
        }
        if (materialMode == 1) {
            glDisable(GL_COLOR_MATERIAL);
            const GLfloat gray[]{.52f, .54f, .56f, 1};
            glMaterialfv(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE, gray);
        }
        if (materialMode == 2)
            glPolygonMode(GL_FRONT_AND_BACK, GL_LINE);
        if (engine()) {
            glCallList(lists_ + 6 + engineMode);
            engineMoving(engineMode, cycleDegrees * pi / 180, effects);
        } else {
            glCallList(lists_);
            glCallList(lists_ + 3 + (object == 1));
            glCallList(lists_ + 5);
            glCallList(lists_ + 10);
            if (hoodDegrees > .1) {
                if (object == 0)
                {
                    engineStatic(0, true);
                    engineMoving(0, cycleDegrees * pi / 180, false);
                }
                else {
                    housing({1.15, 0, .52}, {.46, .34, .12}, aluminium);
                    housing({1.15, 0, .70}, {.34, .28, .055}, graphite);
                    pipe({{.9, .30, .60}, {.8, .48, .5}, {.6, .48, .36}}, .020, {.85f, .30f, .06f});
                }
                for (double s : {-1., 1.}) {
                    box({1.48, s * .71, .64}, {.67, .045, .10}, graphite);
                    cylinder({1.18, s * .58, .80}, openedHood(top(1.65, s * .68), hoodDegrees), .009, steel);
                }
            }
            glPushMatrix();
            applyAssemblyTransform(hoodTransform(hoodDegrees));
            glCallList(lists_ + 2);
            // The inner skin and folded edge provide visible thickness when opened.
            if (hoodDegrees > .1) {
                material(graphite);
                patch([](double u, double v) {auto p=top(1.05+1.18*u,-.71+1.42*v);p.z-=.012;return p; }, 32, 24, true);
            }
            glPopMatrix();
            glEnable(GL_BLEND);
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
            glCallList(lists_ + 1);
            glDisable(GL_BLEND);
        }
        glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
        glEnable(GL_COLOR_MATERIAL);
        const auto glError = glGetError();
        if (glError)
            error = QStringLiteral("OpenGL error %1").arg(glError);
        QPainter p(this);
        overlayTextFits = true;
        const auto drawOverlayText = [&](const QRect& area, int flags, const QString& text) {
            QRect bounds;
            p.drawText(area, flags, text, &bounds);
            overlayTextFits = overlayTextFits && area.contains(bounds);
        };
        p.setRenderHint(QPainter::Antialiasing);
        p.setPen(light ? vehicle::desktop::tokens::studioLightText.color() : vehicle::desktop::tokens::text.color());
        QFont title = p.font();
        title.setPointSize(font().pointSize() >= StudioType::projection ? 22 : StudioType::heading);
        title.setBold(true);
        p.setFont(title);
        const QString heading = engine() ? QStringLiteral("I4 / 机械教学总成") : QStringLiteral("S01 / 原创流线车身");
        const int headingHeight = p.fontMetrics().boundingRect(QRect(0, 0, width() - 48, height()), Qt::TextWordWrap, heading).height();
        drawOverlayText(QRect(24, 18, width() - 48, headingHeight), Qt::TextWordWrap, heading);
        title.setPointSize(font().pointSize() >= StudioType::projection ? StudioType::projection : StudioType::caption);
        title.setBold(false);
        p.setFont(title);
        const auto metrics = p.fontMetrics();
        const QString subtitle = engine() ? QStringLiteral("直列四缸 · 单涡轮 · 四冲程 · 独立教学时钟") : QStringLiteral("固定轮心 · 连续主曲面 · 原创展示几何");
        const int subtitleHeight = metrics.boundingRect(QRect(0, 0, width() - 48, height()), Qt::TextWordWrap, subtitle).height();
        const QRect subtitleArea(24, 18 + headingHeight + 4, width() - 48, subtitleHeight);
        drawOverlayText(subtitleArea, Qt::TextWordWrap, subtitle);
        const QString scienceNotice = engine() ? QStringLiteral("假设尺寸 / 未验证 · 流程示意，非燃烧/CFD\n不表示流量、温度或功率") : QStringLiteral("假设尺寸 / 未验证 · 显示专用，非 CFD 或实机数字孪生");
        const int noticeHeight = metrics.boundingRect(QRect(0, 0, width() - 48, height()), Qt::TextWordWrap, scienceNotice).height();
        const QRect noticeArea(24, height() - 18 - noticeHeight, width() - 48, noticeHeight);
        if (engine() && engineMode >= 2) {
            const QStringList strokes{QStringLiteral("做功"), QStringLiteral("排气"), QStringLiteral("进气"), QStringLiteral("压缩")};
            const int w = std::min(145, (width() - 48) / 4);
            QStringList labels;
            int rowHeight = 0;
            for (int i = 0; i < 4; ++i) {
                const auto pose = cylinderPose(i, cycleDegrees * pi / 180);
                QString label = QStringLiteral("%1 缸 · %2").arg(i + 1).arg(strokes[int(pose.stroke)]);
                if (metrics.horizontalAdvance(label) > w - 19)
                    label = QStringLiteral("%1 缸\n%2").arg(i + 1).arg(strokes[int(pose.stroke)]);
                labels.append(label);
                rowHeight = std::max(rowHeight, metrics.boundingRect(QRect(0, 0, w - 19, height()), Qt::TextWordWrap, labels.last()).height() + 12);
            }
            for (int i = 0; i < 4; ++i) {
                const QRect r(24 + i * w, noticeArea.top() - 12 - rowHeight, w - 8, rowHeight);
                p.fillRect(r, light ? vehicle::desktop::tokens::studioLightSurface.color() : vehicle::desktop::tokens::panelBackground.color());
                drawOverlayText(r.adjusted(8, 6, -3, -6), Qt::AlignVCenter | Qt::TextWordWrap, labels[i]);
            }
        }
        drawOverlayText(noticeArea, Qt::TextWordWrap, scienceNotice);
        if (!error.isEmpty()) {
            const QRect diagnosticArea(24, subtitleArea.bottom() + 12, width() - 48, noticeArea.top() - subtitleArea.bottom() - 24);
            p.fillRect(diagnosticArea, vehicle::desktop::tokens::warningBackground.color());
            p.setPen(vehicle::desktop::tokens::warningText.color());
            p.drawText(diagnosticArea, Qt::AlignCenter | Qt::TextWordWrap, error);
        }
        lastCpuMs = cpu.nsecsElapsed() / 1e6;
    }
    void mousePressEvent(QMouseEvent* e) override {
        last_ = e->position();
        setFocus();
    }
    void mouseMoveEvent(QMouseEvent* e) override {
        if (e->buttons() & Qt::LeftButton) {
            const auto d = e->position() - last_;
            yaw -= d.x() * .35;
            pitch = std::clamp(pitch + d.y() * .25, -15., 89.);
            orthographic = false;
            update();
        }
        last_ = e->position();
    }
    void wheelEvent(QWheelEvent* e) override {
        distance = std::clamp(distance * std::exp(-e->angleDelta().y() * .001), engine() ? 1.4 : 4., 18.);
        orthographic = false;
        update();
        e->accept();
    }

  private:
    GLuint lists_ = 0;
    QPointF last_;
};

class StudioWindow final : public QDialog {
  public:
    StudioView* canvas;
    QComboBox *object, *mode, *view, *materialChoice, *speed;
    QSlider *hood, *cycle;
    QCheckBox *playing, *light, *projection, *effects;
    QPushButton *resetCamera, *step;
    QLabel *hoodValue, *cycleValue;
    QFormLayout* form;
    QTimer timer;
    QElapsedTimer clock;
    QLabel* detail;
    explicit StudioWindow(QWidget* parent) : QDialog(parent), timer(this) {
        setWindowTitle(QStringLiteral("数字汽车 · 造型与发动机工作台"));
        resize(1440, 900);
        setMinimumSize(920, 650);
        setObjectName("modelStudio");
        QFont readingFont = font();
        readingFont.setPointSize(StudioType::body);
        setFont(readingFont);
        setAttribute(Qt::WA_DeleteOnClose);
        auto* row = new QHBoxLayout(this);
        row->setContentsMargins(0, 0, 0, 0);
        row->setSpacing(0);
        auto* panel = new QWidget;
        panel->setObjectName("studioPanel");
        panel->setMinimumWidth(246);
        auto* layout = new QVBoxLayout(panel);
        layout->setContentsMargins(22, 22, 22, 18);
        layout->setSpacing(12);
        auto* title = new QLabel(QStringLiteral("MODEL STUDIO\n造型与机械检视"));
        title->setObjectName("studioTitle");
        layout->addWidget(title);
        auto* notice = new QLabel(QStringLiteral("原创展示资产\n物理基线与 CFD 结果保持独立"));
        notice->setWordWrap(true);
        layout->addWidget(notice);
        form = new QFormLayout;
        form->setRowWrapPolicy(QFormLayout::WrapAllRows);
        form->setVerticalSpacing(12);
        layout->addLayout(form);
        object = new QComboBox;
        object->setObjectName("studioObject");
        object->addItems({QStringLiteral("燃油版 · 完整车身"), QStringLiteral("电动版 · 完整车身"), QStringLiteral("I4 发动机 · 独立总成")});
        form->addRow(QStringLiteral("查看对象"), object);
        mode = new QComboBox;
        mode->setObjectName("studioEngineMode");
        mode->addItems({QStringLiteral("装配态"), QStringLiteral("检视态 · 拆下罩盖"), QStringLiteral("剖切态 · 机械循环"), QStringLiteral("爆炸态 · 沿装配轴展开")});
        form->addRow(QStringLiteral("发动机结构"), mode);
        view = new QComboBox;
        view->setObjectName("studioCamera");
        view->addItems({QStringLiteral("前侧透视"), QStringLiteral("后侧透视"), QStringLiteral("正前 · 正交"), QStringLiteral("正后 · 正交"), QStringLiteral("侧面 · 正交"), QStringLiteral("俯视 · 正交")});
        form->addRow(QStringLiteral("观察方向"), view);
        materialChoice = new QComboBox;
        materialChoice->setObjectName("studioMaterial");
        materialChoice->addItems({QStringLiteral("最终材质"), QStringLiteral("中性灰 · 曲面检查"), QStringLiteral("线框 · 网格检查")});
        for (auto* combo : {object, mode, view, materialChoice}) {
            combo->setSizeAdjustPolicy(QComboBox::AdjustToMinimumContentsLengthWithIcon);
            combo->setMinimumContentsLength(10);
        }
        form->addRow(QStringLiteral("显示材质"), materialChoice);
        hood = new QSlider(Qt::Horizontal);
        hood->setObjectName("studioHood");
        hood->setRange(0, 65);
        form->addRow(QStringLiteral("机盖开启 · 0–65°"), hood);
        hoodValue = new QLabel(QStringLiteral("0 °"));
        hoodValue->setAlignment(Qt::AlignRight);
        form->addRow(hoodValue);
        cycle = new QSlider(Qt::Horizontal);
        cycle->setObjectName("studioCycle");
        cycle->setRange(0, 720);
        cycle->setValue(30);
        form->addRow(QStringLiteral("四冲程位置 · 0–720°"), cycle);
        cycleValue = new QLabel(QStringLiteral("30 °"));
        cycleValue->setAlignment(Qt::AlignRight);
        form->addRow(cycleValue);
        speed = new QComboBox;
        speed->setObjectName("studioTeachingRpm");
        speed->addItems({QStringLiteral("5 RPM"), QStringLiteral("15 RPM"), QStringLiteral("30 RPM")});
        speed->setCurrentIndex(1);
        form->addRow(QStringLiteral("教学曲轴转速"), speed);
        playing = new QCheckBox(QStringLiteral("播放机械教学"));
        playing->setObjectName("studioPlay");
        layout->addWidget(playing);
        step = new QPushButton(QStringLiteral("单步 90° · 暂停"));
        step->setObjectName("studioStep");
        layout->addWidget(step);
        effects = new QCheckBox(QStringLiteral("进排气与点火示意"));
        effects->setObjectName("studioEffects");
        effects->setChecked(true);
        layout->addWidget(effects);
        light = new QCheckBox(QStringLiteral("浅色工作灯背景"));
        light->setObjectName("studioLight");
        layout->addWidget(light);
        projection = new QCheckBox(QStringLiteral("教学大字"));
        projection->setObjectName("studioProjection");
        layout->addWidget(projection);
        resetCamera = new QPushButton(QStringLiteral("重置观察视角"));
        resetCamera->setObjectName("studioResetCamera");
        layout->addWidget(resetCamera);
        detail = new QLabel;
        detail->setObjectName("studioDetail");
        detail->setWordWrap(true);
        detail->setMinimumHeight(105);
        layout->addWidget(detail);
        layout->addStretch();
        auto* save = new QPushButton(QStringLiteral("保存视图与身份 JSON…"));
        save->setObjectName("studioSave");
        layout->addWidget(save);
        auto* returnButton = new QPushButton(parent ? QStringLiteral("返回仿真工作区") : QStringLiteral("关闭工作台"));
        layout->addWidget(returnButton);
        auto* scroll = new QScrollArea;
        scroll->setWidget(panel);
        scroll->setWidgetResizable(true);
        scroll->setFixedWidth(330);
        scroll->setFrameShape(QFrame::NoFrame);
        row->addWidget(scroll);
        canvas = new StudioView;
        row->addWidget(canvas, 1);
        const auto studioStyle = [](bool teaching) {
            using namespace vehicle::desktop;
            const int bodySize = teaching ? StudioType::projection : StudioType::body;
            return theme(bodySize, bodySize) +
                   QStringLiteral("QWidget#studioPanel { background: %1; }"
                                  "QLabel#studioTitle { font-size: %2pt; font-weight: 700; color: %3; }"
                                  "QLabel#studioDetail { color: %4; }")
                       .arg(tokens::panelBackground.color().name())
                       .arg(teaching ? 22 : StudioType::heading)
                       .arg(tokens::text.color().name(), tokens::mutedText.color().name());
        };
        setStyleSheet(studioStyle(false));
        connect(projection, &QCheckBox::toggled, this, [this, scroll, studioStyle](bool enabled) {
            QFont f = font();
            f.setPointSize(enabled ? StudioType::projection : StudioType::body);
            setFont(f);
            setStyleSheet(studioStyle(enabled));
            scroll->setFixedWidth(enabled ? 430 : 330);
            form->setRowVisible(view, !enabled);
            form->setRowVisible(materialChoice, !enabled);
            canvas->update();
        });
        connect(resetCamera, &QPushButton::clicked, this, [this] {
            canvas->distance = canvas->engine() ? 3.1 : 7.6;
            view->setCurrentIndex(0);
            canvas->yaw = -35;
            canvas->pitch = canvas->engine() ? 24 : 19;
            canvas->orthographic = false;
            canvas->update();
        });
        connect(hood, &QSlider::valueChanged, this, [this](int value) {
            hoodValue->setText(QString::number(value) + QStringLiteral(" °"));
        });
        connect(cycle, &QSlider::valueChanged, this, [this](int value) {
            cycleValue->setText(QString::number(value) + QStringLiteral(" °"));
        });
        connect(object, &QComboBox::currentIndexChanged, this, [this](int value) {canvas->object=value;canvas->distance=value==2?3.1:7.6;canvas->yaw=-35;canvas->pitch=value==2?24:19;canvas->orthographic=false;view->setCurrentIndex(0);playing->setChecked(false);refreshControls();canvas->update(); });
        connect(mode, &QComboBox::currentIndexChanged, this, [this](int value) {canvas->engineMode=value;playing->setChecked(false);refreshControls();canvas->update(); });
        connect(view, &QComboBox::currentIndexChanged, this, [this](int value) {static constexpr double ys[]{-35,145,0,180,-90,-90},ps[]{19,21,0,0,0,89.9};canvas->yaw=ys[value];canvas->pitch=ps[value];canvas->orthographic=value>=2;canvas->update(); });
        connect(materialChoice, &QComboBox::currentIndexChanged, this, [this](int v) {canvas->materialMode=v;canvas->update(); });
        connect(hood, &QSlider::valueChanged, this, [this](int v) {canvas->hoodDegrees=v;canvas->update(); });
        connect(cycle, &QSlider::valueChanged, this, [this](int v) {playing->setChecked(false);canvas->cycleDegrees=v;canvas->update(); });
        connect(speed, &QComboBox::currentIndexChanged, this, [this](int index) {
            constexpr int rpms[]{5, 15, 30};
            canvas->teachingRpm = rpms[index];
            if (playing->isChecked())
                clock.restart();
        });
        connect(step, &QPushButton::clicked, this, [this] {
            playing->setChecked(false);
            canvas->cycleDegrees = advanceTeaching(canvas->cycleDegrees, 0, canvas->teachingRpm, true);
            const QSignalBlocker block(cycle);
            cycle->setValue(qRound(canvas->cycleDegrees));
            cycleValue->setText(QString::number(cycle->value()) + QStringLiteral(" °"));
            canvas->update();
        });
        connect(effects, &QCheckBox::toggled, this, [this](bool on) {canvas->effects=on;canvas->update(); });
        connect(light, &QCheckBox::toggled, this, [this](bool v) {canvas->light=v;canvas->update(); });
        timer.setInterval(16);
        connect(playing, &QCheckBox::toggled, this, [this](bool on) {if(on && canvas->engine()){clock.restart();timer.start();}else timer.stop(); });
        connect(&timer, &QTimer::timeout, this, [this] {const double dt=std::min(.1,clock.restart()/1000.);canvas->cycleDegrees=advanceTeaching(canvas->cycleDegrees,dt,canvas->teachingRpm);const QSignalBlocker block(cycle);cycle->setValue(qRound(canvas->cycleDegrees));cycleValue->setText(QString::number(cycle->value())+QStringLiteral(" °"));canvas->update(); });
        connect(returnButton, &QPushButton::clicked, this, &QDialog::close);
        connect(save, &QPushButton::clicked, this, [this] {const auto path=QFileDialog::getSaveFileName(this,QStringLiteral("保存原创展示视图"),"model-studio.png","PNG (*.png)");if(!path.isEmpty()&&!canvas->save(path)){detail->setText(QStringLiteral("保存失败：请检查目标目录和磁盘空间。"));} });
        refreshControls();
    }
    void refreshControls() {
        const bool engine = canvas->engine();
        form->setRowVisible(mode, engine);
        form->setRowVisible(hood, !engine);
        form->setRowVisible(cycle, engine);
        form->setRowVisible(speed, engine);
        playing->setVisible(engine);
        step->setVisible(engine);
        effects->setVisible(engine);
        effects->setEnabled(engine && canvas->engineMode >= 2);
        hoodValue->setVisible(!engine);
        cycleValue->setVisible(engine);
        mode->setEnabled(engine);
        hood->setEnabled(!engine);
        cycle->setEnabled(engine);
        playing->setEnabled(engine);
        detail->setText(engine ? QStringLiteral("1—3—4—2 点火顺序\n曲轴两圈，凸轮轴一圈\n蓝：进气 · 橙：排气 · 黄：点火\n流程示意，非燃烧/CFD\n不表示流量、温度或功率。\n全部展示参数 assumed / 未验证") : QStringLiteral("轴距 2.80 m · 轮距 1.72 m\n展示尺寸为 assumed\n拖动旋转，滚轮缩放\n新车身具有独立几何身份，不承接旧压力场。"));
    }
};
} // namespace

namespace vehicle::studio {
void renderDisplayBody(bool electric) {
    bodyShell();
    trim(electric);
    upperBody(2); // closed hood surface
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    upperBody(1); // windows/glass
    glDisable(GL_BLEND);
}

void renderDisplayCabin() {
    cabin();
}

void renderDisplayWheel(int side) {
    wheel(0, (side >= 0 ? 1. : -1.) * wheelY);
}
} // namespace vehicle::studio

QWidget* createModelStudio(QWidget* parent) {
    return new StudioWindow(parent);
}

int runModelStudioQa(const QString& directory) {
    if (!QDir().mkpath(directory))
        return 3;
    bool completed = false;
    QElapsedTimer qaElapsed;
    qaElapsed.start();
    const auto writeQaStatus = [&](const QString& stage, const QString& detail = {}) {
        QSaveFile f(QDir(directory).filePath("qa-progress.json"));
        const auto bytes = QJsonDocument(QJsonObject{{"stage", stage}, {"detail", detail}, {"elapsedMs", double(qaElapsed.elapsed())}}).toJson();
        if (!f.open(QIODevice::WriteOnly) || f.write(bytes) != bytes.size() || !f.commit())
            throw std::runtime_error("studio QA progress write failed");
    };
    const QPointer<StudioWindow> window = new StudioWindow(nullptr);
    window->show();
    QTimer::singleShot(350, window, [window, directory, &completed, &writeQaStatus] {
        QJsonArray shots;
        const auto geometryArtifact = [&](const QString& name, const std::string& bytes) {
            QSaveFile f(QDir(directory).filePath(name));
            if (!f.open(QIODevice::WriteOnly) || f.write(bytes.data(), qint64(bytes.size())) != qint64(bytes.size()) || !f.commit())
                throw std::runtime_error("studio geometry artifact write failed");
        };
        const auto capture = [&](const QString& name) {writeQaStatus(name);QApplication::processEvents();
            if(!window || !window->isVisible())throw std::runtime_error("studio QA window closed before completion");
            window->canvas->repaint();
            const auto file=QDir(directory).filePath(name+".png");
            if(!window->canvas->save(file)||!window->grab().save(QDir(directory).filePath(name+"-ui.png"))||!window->canvas->error.isEmpty())throw std::runtime_error("studio screenshot or GL failure");
            if(!window->canvas->overlayTextFits)throw std::runtime_error(("studio overlay text clipped: "+name).toStdString());
            window->canvas->update();
            QEventLoop composition;
            QTimer::singleShot(60, &composition, &QEventLoop::quit);
            composition.exec();
            if(!window || !window->isVisible() || !window->screen())throw std::runtime_error("studio QA window unavailable for native capture");
            const auto nativePath=QDir(directory).filePath(name+"-native.png");
            if(!window->screen()->grabWindow(window->winId()).save(nativePath))throw std::runtime_error("studio native capture failed");
            shots.append(QJsonObject{{"name",name},{"state",window->canvas->metadata()},{"overlayTextFits",window->canvas->overlayTextFits},{"nativeCapture",nativePath}}); };
        try {
            geometryArtifact("engineering-manifest.json", studioGeometryManifest(studioGeometry()));
            geometryArtifact("engineering-coordinates.float64.json", studioGeometryCoordinates(studioGeometry()));
            for (const auto& [name, bytes] : studioGeometryPayloads(studioGeometry()))
                geometryArtifact(QString::fromStdString(name), bytes);
            capture("body-front");
            geometryArtifact("qt-submitted-coordinates.float64.json", submissionCoordinates());
            const auto originalCameraPixels = window->canvas->grabFramebuffer();
            // Exercise Qt input handlers without depending on desktop capture/activation.
            const QPointF start(300, 200), end(380, 240);
            QMouseEvent press(QEvent::MouseButtonPress, start, start, Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
            QApplication::sendEvent(window->canvas, &press);
            QMouseEvent move(QEvent::MouseMove, end, end, Qt::NoButton, Qt::LeftButton, Qt::NoModifier);
            QApplication::sendEvent(window->canvas, &move);
            if (window->canvas->yaw == -35 || window->canvas->pitch == 19)
                throw std::runtime_error("drag did not rotate camera");
            capture("camera-drag");
            QWheelEvent zoom(end, end, {}, QPoint(0, 120), Qt::NoButton, Qt::NoModifier, Qt::NoScrollPhase, false);
            QApplication::sendEvent(window->canvas, &zoom);
            if (window->canvas->distance >= 7.6)
                throw std::runtime_error("wheel did not zoom camera");
            capture("camera-zoom");
            const auto wheelInput = [&](int delta) {
                QWheelEvent event(end, end, {}, QPoint(0, delta), Qt::NoButton, Qt::NoModifier, Qt::NoScrollPhase, false);
                QApplication::sendEvent(window->canvas, &event);
            };
            wheelInput(120000);
            if (window->canvas->distance != 4.)
                throw std::runtime_error("body minimum zoom bound failed");
            wheelInput(-120000);
            if (window->canvas->distance != 18.)
                throw std::runtime_error("maximum zoom bound failed");
            window->resetCamera->click();
            if (window->canvas->distance != 7.6 || window->canvas->yaw != -35 || window->canvas->pitch != 19)
                throw std::runtime_error("camera reset incomplete");
            capture("camera-reset");
            if (window->canvas->grabFramebuffer() != originalCameraPixels)
                throw std::runtime_error("camera reset did not restore pixels");
            window->view->setCurrentIndex(1);
            capture("body-rear");
            for (int i = 2; i < 6; ++i) {
                window->view->setCurrentIndex(i);
                capture(QStringLiteral("body-ortho-%1").arg(i));
            }
            window->view->setCurrentIndex(0);
            window->hood->setValue(65);
            capture("hood-open");
            window->canvas->pitch = 65;
            capture("hood-open-overhead");
            window->canvas->pitch = 19;
            window->hood->setValue(0);
            window->materialChoice->setCurrentIndex(1);
            capture("body-clay");
            window->materialChoice->setCurrentIndex(2);
            capture("body-wire");
            window->materialChoice->setCurrentIndex(0);
            window->object->setCurrentIndex(1);
            capture("ev-body");
            window->hood->setValue(65);
            capture("ev-bay");
            window->object->setCurrentIndex(2);
            wheelInput(120000);
            if (window->canvas->distance != 1.4)
                throw std::runtime_error("engine minimum zoom bound failed");
            wheelInput(-120000);
            if (window->canvas->distance != 18.)
                throw std::runtime_error("engine maximum zoom bound failed");
            window->resetCamera->click();
            if (window->canvas->distance != 3.1 || window->canvas->pitch != 24)
                throw std::runtime_error("engine reset failed");
            for (int i = 0; i < 4; ++i) {
                window->mode->setCurrentIndex(i);
                capture(QStringLiteral("engine-%1").arg(i));
            }
            for (int structure = 0; structure < 4; ++structure) {
                window->mode->setCurrentIndex(structure);
                for (int degrees : {0,180,360,540,720}) {
                    window->cycle->setValue(degrees);
                    capture(QStringLiteral("assembly-%1-phase-%2").arg(structure).arg(degrees));
                    const auto shared = window->canvas->assembly();
                    if (!shared.cylinders || shared.request.kind != AssemblyKind::Teaching)
                        throw std::runtime_error("Qt did not consume the shared teaching assembly");
                    for (const auto& p : *shared.cylinders)
                        if (std::abs(std::sqrt(dot(p.wristPin-p.crankPin,p.wristPin-p.crankPin))-.16)>1e-12)
                            throw std::runtime_error("Qt assembly keyframe failed linkage closure");
                }
            }
            window->mode->setCurrentIndex(0);
            window->cycle->setValue(30);
            capture("engine-assembled-30");
            const auto assembled = window->canvas->grabFramebuffer();
            window->cycle->setValue(120);
            capture("engine-assembled-120");
            if (assembled == window->canvas->grabFramebuffer())
                throw std::runtime_error("assembled external mechanisms did not rotate visibly");
            for (int structure : {2, 3}) {
                window->mode->setCurrentIndex(structure);
                for (int degrees : {10, 270, 450}) {
                    window->cycle->setValue(degrees);
                    window->effects->setChecked(true);
                    const auto name = QStringLiteral("engine-cues-%1-%2").arg(structure).arg(degrees);
                    capture(name + "-on");
                    const auto on = window->canvas->grabFramebuffer();
                    window->effects->click();
                    capture(name + "-off");
                    if (on == window->canvas->grabFramebuffer())
                        throw std::runtime_error("teaching effects toggle produced no pixel change");
                    window->cycle->setValue(degrees + 90);
                    window->cycle->setValue(degrees);
                    window->effects->click();
                    window->canvas->repaint();
                    if (on != window->canvas->grabFramebuffer())
                        throw std::runtime_error("same-phase teaching effects are not deterministic");
                }
            }
            window->mode->setCurrentIndex(2);
            window->cycle->setValue(180);
            capture("engine-phase-180");
            const auto paused = window->canvas->grabFramebuffer();
            window->canvas->repaint();
            if (paused != window->canvas->grabFramebuffer())
                throw std::runtime_error("paused teaching view changed");
            window->cycle->setValue(270);
            capture("engine-phase-270");
            if (paused == window->canvas->grabFramebuffer())
                throw std::runtime_error("crank phase did not affect rendering");
            const auto settle = [](int ms) {QEventLoop loop;QTimer::singleShot(ms,&loop,&QEventLoop::quit);loop.exec(); };
            const auto beforePlay = window->canvas->cycleDegrees;
            window->playing->click();
            settle(220);
            if (!window || !window->isVisible())
                throw std::runtime_error("studio QA window closed during play");
            window->playing->click();
            if (window->canvas->cycleDegrees <= beforePlay)
                throw std::runtime_error("play control did not advance teaching clock");
            const auto stopped = window->canvas->cycleDegrees;
            settle(120);
            if (!window || !window->isVisible())
                throw std::runtime_error("studio QA window closed during pause");
            if (window->canvas->cycleDegrees != stopped)
                throw std::runtime_error("pause control failed to stop teaching clock");
            window->canvas->repaint();
            const auto stoppedPixels = window->canvas->grabFramebuffer();
            settle(120);
            window->canvas->repaint();
            if (stoppedPixels != window->canvas->grabFramebuffer())
                throw std::runtime_error("paused effects changed pixels");
            if (window->canvas->teachingRpm != 15)
                throw std::runtime_error("default teaching RPM is not 15");
            for (int index = 0; index < 3; ++index) {
                window->cycle->setValue(30);
                window->playing->setChecked(true);
                const double beforeSpeed = window->canvas->cycleDegrees;
                window->speed->setCurrentIndex(index);
                if (window->canvas->cycleDegrees != beforeSpeed)
                    throw std::runtime_error("speed selection jumped teaching phase");
                settle(220);
                window->playing->setChecked(false);
                const double advance = window->canvas->cycleDegrees - beforeSpeed;
                if (advance <= 0 || advance > window->canvas->teachingRpm * 6 * .6)
                    throw std::runtime_error("teaching RPM playback advance outside bounds");
                capture(QStringLiteral("engine-speed-%1").arg(window->canvas->teachingRpm));
            }
            window->cycle->setValue(630);
            window->playing->setChecked(true);
            window->step->click();
            if (window->playing->isChecked() || window->timer.isActive() || window->canvas->cycleDegrees != 0)
                throw std::runtime_error("single step failed to pause and wrap 90 degrees");
            capture("engine-single-step");
            window->playing->setChecked(true);
            window->mode->setCurrentIndex(0);
            if (window->timer.isActive() || window->playing->isChecked() || !window->playing->isEnabled())
                throw std::runtime_error("structure change failed pause or assembled playback disabled");
            window->playing->setChecked(true);
            window->object->setCurrentIndex(0);
            const double bodyPhase = window->canvas->cycleDegrees;
            settle(120);
            if (window->timer.isActive() || window->playing->isChecked() || window->canvas->cycleDegrees != bodyPhase)
                throw std::runtime_error("body view advanced teaching engine clock");
            window->object->setCurrentIndex(2);
            window->mode->setCurrentIndex(2);
            window->speed->setCurrentIndex(1);
            window->cycle->setValue(270);
            window->light->setChecked(true);
            capture("engine-light");
            // Exercise the actual error overlay on the optional light surface.
            // This is an injected diagnostic, not a hardware failure claim.
            const QString injected = QStringLiteral("QA diagnostic: renderer unavailable");
            window->canvas->error = injected;
            window->canvas->repaint();
            const auto diagnosticImage = window->canvas->grabFramebuffer();
            if (diagnosticImage.isNull() || window->canvas->error != injected ||
                !diagnosticImage.save(QDir(directory).filePath("engine-light-diagnostic.png")))
                throw std::runtime_error("injected studio diagnostic capture failed");
            const auto luminance = [](const QColor& color) {
                const auto linear = [](double value) { return value <= .04045 ? value / 12.92 : std::pow((value + .055) / 1.055, 2.4); };
                return .2126 * linear(color.redF()) + .7152 * linear(color.greenF()) + .0722 * linear(color.blueF());
            };
            const auto ratio = [&](const QColor& foreground, const QColor& background) {
                const double a = luminance(foreground), b = luminance(background);
                return (std::max(a, b) + .05) / (std::min(a, b) + .05);
            };
            const double pixelScale = double(diagnosticImage.width()) / window->canvas->width();
            const auto backing = diagnosticImage.pixelColor(qRound(25 * pixelScale), diagnosticImage.height() / 2);
            const double diagnosticContrast = ratio(vehicle::desktop::tokens::warningText.color(), backing);
            QSaveFile diagnosticReport(QDir(directory).filePath("diagnostic-contrast.json"));
            const auto diagnosticBytes = QJsonDocument(QJsonObject{{"syntheticDiagnostic", true}, {"contrast", diagnosticContrast}, {"backingColor", backing.name()}, {"passed", diagnosticContrast >= 4.5}}).toJson();
            if (!diagnosticReport.open(QIODevice::WriteOnly) || diagnosticReport.write(diagnosticBytes) != diagnosticBytes.size() || !diagnosticReport.commit())
                throw std::runtime_error("studio diagnostic evidence write failed");
            window->canvas->error.clear();
            if (diagnosticContrast < 4.5)
                throw std::runtime_error("studio light diagnostic text contrast below 4.5");
            window->projection->setChecked(true);
            capture("engine-projection");
            if (window->canvas->font().pointSize() != StudioType::projection ||
                window->view->isVisible() || window->materialChoice->isVisible() ||
                window->canvas->cycleDegrees != 270 || !window->cycleValue->text().contains("270"))
                throw std::runtime_error("projection mode changed state or failed type/control policy");
            window->projection->setChecked(false);
            QApplication::processEvents();
            if (window->canvas->font().pointSize() != StudioType::body ||
                !window->view->isVisible() || !window->materialChoice->isVisible() ||
                window->canvas->cycleDegrees != 270)
                throw std::runtime_error("personal mode restore failed");
            window->resize(1000, 700);
            capture("engine-compact");
            window->findChild<QScrollArea*>()->verticalScrollBar()->setValue(window->findChild<QScrollArea*>()->verticalScrollBar()->maximum());
            capture("engine-compact-bottom");
            window->resize(window->minimumSize());
            window->findChild<QScrollArea*>()->verticalScrollBar()->setValue(0);
            capture("engine-minimum");
            window->projection->setChecked(true);
            capture("engine-minimum-projection");
            window->findChild<QScrollArea*>()->ensureWidgetVisible(window->effects);
            capture("engine-minimum-projection-controls");
            for (auto* control : {static_cast<QWidget*>(window->speed), static_cast<QWidget*>(window->step), static_cast<QWidget*>(window->effects), static_cast<QWidget*>(window->playing)})
                if (control->width() < control->minimumSizeHint().width() || control->height() < control->minimumSizeHint().height())
                    throw std::runtime_error("minimum-window teaching control text clipped");
            window->findChild<QScrollArea*>()->verticalScrollBar()->setValue(window->findChild<QScrollArea*>()->verticalScrollBar()->maximum());
            capture("engine-minimum-projection-bottom");
            if (window->size() != QSize(920, 650) || window->canvas->font().pointSize() != StudioType::projection)
                throw std::runtime_error("minimum studio window or teaching font contract failed");
            QSaveFile f(QDir(directory).filePath("studio-qa.json"));
            const auto data = QJsonDocument(QJsonObject{{"passed", true}, {"captures", shots}, {"pauseStable", true}, {"phaseChangesPixels", true}, {"playPauseControls", true}, {"effectsTogglePixels", true}, {"phaseDeterministic", true}, {"assembledRotationPixels", true}, {"teachingRpmControls", true}, {"singleStepPauses", true}, {"scientificValidation", false}}).toJson();
            if (!f.open(QIODevice::WriteOnly) || f.write(data) != data.size() || !f.commit())
                throw std::runtime_error("QA report write failed");
            completed = true;
            writeQaStatus("completed");
            QApplication::exit(0);
        } catch (const std::exception& e) {
            writeQaStatus("failed", QString::fromUtf8(e.what()));
            qCritical("Studio QA: %s", e.what());
            QApplication::exit(4);
        }
    });
    QTimer::singleShot(60000, window, [&writeQaStatus] { writeQaStatus("watchdog", "60000 ms application limit"); QApplication::exit(5); });
    const int result = QApplication::exec();
    return result == 0 && !completed ? 4 : result;
}
