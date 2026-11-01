#include "vehicle/studio_display.hpp"
#include "vehicle/studio_geometry.hpp"
#include "vehicle/display_parts.hpp"
#include "vehicle/neutral_body.hpp"
#include "vehicle/common/sha256.hpp"
#include <bit>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>
#include <iterator>

namespace vehicle::studio {
DisplayMatrix displayIdentity() {
    return {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1};
}
DisplayMatrix displayMultiply(const DisplayMatrix& a, const DisplayMatrix& b) {
    DisplayMatrix out{};
    for (int c = 0; c < 4; ++c)
        for (int r = 0; r < 4; ++r)
            for (int k = 0; k < 4; ++k)
                out[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
    return out;
}
Vec displayPoint(const DisplayMatrix& m, Vec p) {
    return {m[0] * p.x + m[4] * p.y + m[8] * p.z + m[12], m[1] * p.x + m[5] * p.y + m[9] * p.z + m[13], m[2] * p.x + m[6] * p.y + m[10] * p.z + m[14]};
}
namespace {
using Color = DisplayColor;
constexpr Color graphite{.055f, .068f, .080f}, aluminium{.52f, .57f, .60f}, steel{.68f, .72f, .76f}, rubber{.026f, .031f, .035f}, bronze{.48f, .32f, .19f}, blue{.08f, .40f, .56f};
class Recorder {
  public:
    DisplayPacket packet;
    DisplayStyle style;
    DisplayMatrix matrix = displayIdentity();
    std::string component, canonicalPart, owner, instance, source;
    bool visible = true;
    Vec currentNormal{0, 0, 1};
    std::vector<DisplayMatrix> matrices;
    std::vector<DisplayStyle> styles;
    void glBegin(DisplayPrimitive primitive) { packet.push_back({component, canonicalPart, owner, instance, source, primitive, matrix, style, visible, {}}); }
    void glEnd() {}
    void vertex(Vec p) { packet.back().vertices.push_back({p, currentNormal}); }
    void normal(Vec p) { currentNormal = p; }
    void glPushMatrix() { matrices.push_back(matrix); }
    void glPopMatrix() {
        matrix = matrices.back();
        matrices.pop_back();
    }
    void glMultMatrixd(const double* m) {
        DisplayMatrix b;
        std::copy_n(m, 16, b.begin());
        matrix = displayMultiply(matrix, b);
    }
    void glTranslated(double x, double y, double z) {
        auto t = displayIdentity();
        t[12] = x;
        t[13] = y;
        t[14] = z;
        matrix = displayMultiply(matrix, t);
    }
    void glRotated(double degrees, double x, double y, double z) {
        const auto a = unit({x, y, z});
        const double c = std::cos(degrees * pi / 180), s = std::sin(degrees * pi / 180), t = 1 - c;
        const DisplayMatrix r{t * a.x * a.x + c, t * a.x * a.y + s * a.z, t * a.x * a.z - s * a.y, 0, t * a.x * a.y - s * a.z, t * a.y * a.y + c, t * a.y * a.z + s * a.x, 0, t * a.x * a.z + s * a.y, t * a.y * a.z - s * a.x, t * a.z * a.z + c, 0, 0, 0, 0, 1};
        matrix = displayMultiply(matrix, r);
    }
    void pushStyle() { styles.push_back(style); }
    void popStyle() {
        style = styles.back();
        styles.pop_back();
    }
    void glColor4f(float r, float g, float b, float a) {
        style.rgba = {r, g, b, a};
        style.bodyPaint = false;
    }
    void glLineWidth(float width) { style.lineWidth = width; }
    void glPointSize(float size) { style.pointSize = size; }
};
class StudioDraw final : public Recorder {
  public:
    Color paint{.58f, .64f, .69f};
    void material(Color c, float shine = 40) {
        style.rgba = c;
        style.bodyPaint = c.r == paint.r && c.g == paint.g && c.b == paint.b && c.a == paint.a;
        style.specular = {.55f, .57f, .60f, 1};
        style.shininess = shine;
    }
    void applyAssemblyTransform(const AssemblyTransform& transform) {
        const Vec o = transform.apply({}), x = transform.apply({1, 0, 0}) - o,
                  y = transform.apply({0, 1, 0}) - o, z = transform.apply({0, 0, 1}) - o;
        const double matrix[]{x.x, x.y, x.z, 0, y.x, y.y, y.z, 0, z.x, z.y, z.z, 0, o.x, o.y, o.z, 1};
        glMultMatrixd(matrix);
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
        glBegin(DisplayPrimitive::Quads);
        for (const auto& f : faces)
            quad(v[f[0]], v[f[1]], v[f[2]], v[f[3]]);
        glEnd();
    }
    void cylinder(Vec a, Vec b, double radius, Color c, int n = 24) {
        const Vec w = unit(b - a), u = unit(cross(w, std::abs(w.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0})), v = cross(w, u);
        material(c);
        glBegin(DisplayPrimitive::QuadStrip);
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
            glBegin(DisplayPrimitive::TriangleFan);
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
            glBegin(DisplayPrimitive::QuadStrip);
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
            glBegin(DisplayPrimitive::QuadStrip);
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
            glBegin(DisplayPrimitive::Quads);
            for (int i = 0; i < n; ++i)
                quad(ring(2 * pi * i / n, zs[j], sc[j]), ring(2 * pi * (i + 1) / n, zs[j], sc[j]),
                     ring(2 * pi * (i + 1) / n, zs[j + 1], sc[j + 1]), ring(2 * pi * i / n, zs[j + 1], sc[j + 1]));
            glEnd();
        }
        for (double z : {-1., 1.}) {
            glBegin(DisplayPrimitive::TriangleFan);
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
        glBegin(DisplayPrimitive::Quads);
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
        pushStyle();
        style.lighting = false;
        glColor4f(c.r, c.g, c.b, c.a);
        glLineWidth(width);
        glBegin(DisplayPrimitive::LineStrip);
        for (auto p : points)
            vertex(p);
        glEnd();
        popStyle();
    }

    const std::vector<Vec>& sharedNormals() {
        static const auto normals = [] {const auto& g=studioGeometry(); std::vector<Vec> out(g.vertices.size());for(const auto& f:g.faces){const auto n=cross(g.vertices[f.vertex[1]]-g.vertices[f.vertex[0]],g.vertices[f.vertex[2]]-g.vertices[f.vertex[0]]);for(auto id:f.vertex)out[id]=out[id]+n;}for(auto& n:out)n=unit(n);return out; }();
        return normals;
    }
    void drawSharedGeometry(int part, Vec translation = {}) {
        const auto& g = studioGeometry();
        const auto& normals = sharedNormals();
        glPushMatrix();
        glTranslated(translation.x, translation.y, translation.z);
        glBegin(DisplayPrimitive::Triangles);
        for (const auto& f : g.faces) {
            const int category = f.patch == BodyPatch::Hood ? 2 : f.patch == BodyPatch::Glass ? 1
                                                                                              : 0;
            if (part == 3 ? f.component != 1 : (f.component != 0 || category != part))
                continue;
            for (auto id : f.vertex) {
                normal(normals[id]);
                vertex(g.vertices[id]);
            }
        }
        glEnd();
        glPopMatrix();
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
        if (!assembly.cylinders)
            return;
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
};
class SceneDraw final : public Recorder {
  public:
    static constexpr double wheelX = vehicle::display::neutralWheelX, wheelZ = vehicle::display::neutralWheelZ;
    static constexpr Color dark{.035f, .046f, .060f}, metal{.58f, .65f, .71f};
    void color(Color c) {
        style.rgba = c;
        style.bodyPaint = false;
    }
    void material(Color c, float shine = 48) {
        color(c);
        style.specular = {.55f, .60f, .66f, c.a};
        style.shininess = shine;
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
        glBegin(DisplayPrimitive::Quads);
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
        glBegin(DisplayPrimitive::QuadStrip);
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
            glBegin(DisplayPrimitive::TriangleFan);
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
            glBegin(DisplayPrimitive::QuadStrip);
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
            glBegin(DisplayPrimitive::QuadStrip);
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
            glBegin(DisplayPrimitive::QuadStrip);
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
        style.lighting = false;
        glLineWidth(width);
        color(c);
        glBegin(DisplayPrimitive::LineStrip);
        for (std::size_t i = 0; i < count; ++i)
            vertex(points[i]);
        glEnd();
        glLineWidth(1);
        style.lighting = true;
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
};

void validateRequest(const StudioDisplayRequest& r) {
    switch (r.surface) {
    case DisplaySurface::SculptedScene:
    case DisplaySurface::ModelStudio:
        break;
    default:
        throw std::invalid_argument("unknown display surface");
    }
    switch (r.object) {
    case DisplayObject::Body:
    case DisplayObject::Engine:
        break;
    default:
        throw std::invalid_argument("unknown display object");
    }
    (void)engineLayout(r.mode);
    if (!std::isfinite(r.crankRadians))
        throw std::invalid_argument("nonfinite display crank phase");
    (void)hoodTransform(r.hoodDegrees);
    if (r.surface == DisplaySurface::SculptedScene && (r.object != DisplayObject::Body || r.mode != EngineMode::Assembled || r.hoodDegrees != 0))
        throw std::invalid_argument("sculpted-scene is a closed body with static driving powertrain; I4 modes/hood require model-studio");
    if (r.surface == DisplaySurface::ModelStudio && ((r.object == DisplayObject::Body && r.mode != EngineMode::Assembled) || (r.object == DisplayObject::Engine && r.hoodDegrees != 0)))
        throw std::invalid_argument("mode belongs to standalone I4; hood belongs to body view");
}
void configure(Recorder& b, DisplayComponent c, const StudioDisplayRequest& r) {
    b.component = studioDisplayComponentName(c);
    b.source = (c >= DisplayComponent::SceneEngine ? "src/vehicle_scene.cpp#" : "src/model_studio.cpp#") + b.component;
    switch (c) {
    case DisplayComponent::BodyShell:
    case DisplayComponent::Hood:
    case DisplayComponent::HoodInner:
    case DisplayComponent::HoodSupports:
        b.canonicalPart = "body";
        break;
    case DisplayComponent::Glass:
        b.canonicalPart = "cabin";
        b.style.blend = true;
        break;
    case DisplayComponent::Trim:
        b.canonicalPart = "aeroTrim";
        break;
    case DisplayComponent::Interior:
        b.canonicalPart = "interior";
        break;
    case DisplayComponent::Wheel:
        b.canonicalPart = "wheels";
        break;
    case DisplayComponent::SceneDrivetrain:
        b.canonicalPart = "drivetrain";
        break;
    case DisplayComponent::SceneSuspension:
        b.canonicalPart = "suspension";
        break;
    case DisplayComponent::EngineStatic:
    case DisplayComponent::EngineMoving:
    case DisplayComponent::EngineBay:
    case DisplayComponent::ElectricBay:
    case DisplayComponent::SceneEngine:
        b.canonicalPart = "engine";
        break;
    default:
        throw std::invalid_argument("unknown display component");
    }
    b.owner = b.canonicalPart;
    if (r.surface == DisplaySurface::SculptedScene && (b.canonicalPart == "cabin" || b.canonicalPart == "aeroTrim"))
        b.owner = "body";
}
void append(DisplayPacket& out, DisplayPacket next, bool visible = true, const DisplayMatrix& transform = displayIdentity()) {
    for (auto& b : next) {
        b.visible = b.visible && visible;
        b.matrix = displayMultiply(transform, b.matrix);
        out.push_back(std::move(b));
    }
}
} // namespace
const char* studioDisplaySourceFingerprint() {
    return VEHICLE_STUDIO_DISPLAY_SHA256;
}
const char* studioDisplayComponentName(DisplayComponent c) {
    switch (c) {
    case DisplayComponent::BodyShell:
        return "body-shell";
    case DisplayComponent::Glass:
        return "glass";
    case DisplayComponent::Hood:
        return "hood";
    case DisplayComponent::Trim:
        return "trim";
    case DisplayComponent::Interior:
        return "interior";
    case DisplayComponent::Wheel:
        return "wheel";
    case DisplayComponent::EngineStatic:
        return "engine-static";
    case DisplayComponent::EngineMoving:
        return "engine-moving";
    case DisplayComponent::EngineBay:
        return "engine-bay";
    case DisplayComponent::ElectricBay:
        return "electric-bay";
    case DisplayComponent::HoodInner:
        return "hood-inner";
    case DisplayComponent::HoodSupports:
        return "hood-supports";
    case DisplayComponent::SceneEngine:
        return "scene-engine";
    case DisplayComponent::SceneDrivetrain:
        return "scene-drivetrain";
    case DisplayComponent::SceneSuspension:
        return "scene-suspension";
    }
    throw std::invalid_argument("unknown display component");
}
DisplayPacket makeStudioDisplayComponent(DisplayComponent c, const StudioDisplayRequest& r, Vec center) {
    validateRequest(r);
    (void)studioDisplayComponentName(c);
    switch (c) {
    case DisplayComponent::SceneEngine:
    case DisplayComponent::SceneDrivetrain:
    case DisplayComponent::SceneSuspension:
        if (r.surface != DisplaySurface::SculptedScene)
            throw std::invalid_argument("driving structure is not Model Studio I4 geometry");
        break;
    case DisplayComponent::EngineStatic:
        if (r.surface != DisplaySurface::ModelStudio || r.object != DisplayObject::Engine)
            throw std::invalid_argument("standalone I4 component requires model-studio engine view");
        break;
    case DisplayComponent::EngineMoving:
        if (r.surface != DisplaySurface::ModelStudio)
            throw std::invalid_argument("I4 motion is unavailable in driving scene");
        break;
    case DisplayComponent::EngineBay:
    case DisplayComponent::ElectricBay:
    case DisplayComponent::HoodInner:
    case DisplayComponent::HoodSupports:
        if (r.surface != DisplaySurface::ModelStudio || r.object != DisplayObject::Body)
            throw std::invalid_argument("bay/hood component requires Model Studio body view");
        break;
    case DisplayComponent::BodyShell:
    case DisplayComponent::Glass:
    case DisplayComponent::Hood:
    case DisplayComponent::Trim:
    case DisplayComponent::Interior:
    case DisplayComponent::Wheel:
        if (r.surface == DisplaySurface::ModelStudio && r.object != DisplayObject::Body)
            throw std::invalid_argument("body component unavailable in standalone I4 view");
        break;
    }
    if (c == DisplayComponent::Wheel && center.z != 0)
        throw std::invalid_argument("wheel centre takes planar x/y only; native wheel height is fixed");
    if (!std::isfinite(center.x) || !std::isfinite(center.y) || !std::isfinite(center.z))
        throw std::invalid_argument("nonfinite wheel center");
    if (c >= DisplayComponent::SceneEngine) {
        SceneDraw b;
        configure(b, c, r);
        switch (c) {
        case DisplayComponent::SceneEngine:
            b.drawStructure(r.electric, r.awd, SceneDraw::StructurePart::Engine);
            break;
        case DisplayComponent::SceneDrivetrain:
            b.drawStructure(r.electric, r.awd, SceneDraw::StructurePart::Drivetrain);
            break;
        case DisplayComponent::SceneSuspension:
            b.drawSuspension();
            break;
        default:
            throw std::invalid_argument("unknown scene display component");
        }
        return std::move(b.packet);
    }
    StudioDraw b;
    configure(b, c, r);
    if (r.alternatePaint)
        b.paint = {.22f, .38f, .58f};
    const int mode = static_cast<int>(r.mode);
    switch (c) {
    case DisplayComponent::BodyShell:
        b.bodyShell();
        break;
    case DisplayComponent::Glass:
        b.upperBody(1);
        break;
    case DisplayComponent::Hood:
        b.upperBody(2);
        break;
    case DisplayComponent::Trim:
        b.trim(r.electric);
        break;
    case DisplayComponent::Interior:
        b.cabin();
        break;
    case DisplayComponent::Wheel:
        if (center.y == 0)
            throw std::invalid_argument("wheel side must be explicit");
        b.instance = std::string(center.x >= 0 ? "F" : "R") + (center.y > 0 ? "L" : "R");
        b.wheel(center.x, center.y);
        break;
    case DisplayComponent::EngineStatic:
        b.engineStatic(mode, false);
        break;
    case DisplayComponent::EngineBay:
        b.engineStatic(0, true);
        break;
    case DisplayComponent::EngineMoving:
        b.engineMoving(mode, r.crankRadians, r.effects);
        break;
    case DisplayComponent::ElectricBay:
        b.housing({1.15, 0, .52}, {.46, .34, .12}, aluminium);
        b.housing({1.15, 0, .70}, {.34, .28, .055}, graphite);
        b.pipe({{.9, .30, .60}, {.8, .48, .5}, {.6, .48, .36}}, .020, {.85f, .30f, .06f});
        break;
    case DisplayComponent::HoodInner:
        b.material(graphite);
        b.patch([](double u, double v) {auto p=top(1.05+1.18*u,-.71+1.42*v);p.z-=.012;return p; }, 32, 24, true);
        break;
    case DisplayComponent::HoodSupports:
        for (double s : {-1., 1.}) {
            b.box({1.48, s * .71, .64}, {.67, .045, .10}, graphite);
            b.cylinder({1.18, s * .58, .80}, openedHood(top(1.65, s * .68), r.hoodDegrees), .009, steel);
        }
        break;
    case DisplayComponent::SceneEngine:
    case DisplayComponent::SceneDrivetrain:
    case DisplayComponent::SceneSuspension:
        throw std::invalid_argument("invalid studio component");
    }
    return std::move(b.packet);
}
std::array<DisplayBoundary, 8> studioDisplayBoundaries(const StudioDisplayRequest& r) {
    validateRequest(r);
    std::array<DisplayBoundary, 8> out{};
    for (std::size_t i = 0; i < out.size(); ++i) {
        const auto id = vehicle::display::DisplayParts::canonicalIds[i];
        out[i] = {id, id, "separable", "actual Qt draw boundary"};
    }
    if (r.surface == DisplaySurface::SculptedScene) {
        out[1] = {"cabin", "body", "merged", "glass is inside SculptIce/SculptEv body draw list"};
        out[6] = {"aeroTrim", "body", "merged", "trim is inside SculptIce/SculptEv body draw list"};
    } else if (r.object == DisplayObject::Engine) {
        for (auto& b : out)
            if (b.id != "engine")
                b = {b.id, "", "unavailable", "standalone I4 view submits only engine geometry"};
    } else {
        out[4] = {"drivetrain", "engine", "merged", "transmission is inside engineStatic(bay=true)"};
        out[5] = {"suspension", "", "unavailable", "Model Studio has no suspension draw schedule; wheel calipers remain in wheels"};
    }
    return out;
}
DisplayPacket makeStudioDisplay(const StudioDisplayRequest& r) {
    validateRequest(r);
    DisplayPacket out;
    const auto add = [&](DisplayComponent c, bool visible = true, const DisplayMatrix& m = displayIdentity()) { append(out, makeStudioDisplayComponent(c, r), visible, m); };
    if (r.surface == DisplaySurface::ModelStudio && r.object == DisplayObject::Engine) {
        add(DisplayComponent::EngineStatic);
        add(DisplayComponent::EngineMoving);
        return out;
    }
    if (r.surface == DisplaySurface::SculptedScene) {
        auto scale = displayIdentity();
        if (r.neutralTrack)
            scale[5] = vehicle::display::neutralWheelY / 1.00;
        for (const auto c : {DisplayComponent::SceneEngine, DisplayComponent::SceneDrivetrain, DisplayComponent::SceneSuspension})
            add(c, r.showStructure, scale);
    }
    if (r.surface == DisplaySurface::ModelStudio) {
        add(DisplayComponent::BodyShell);
        add(DisplayComponent::Trim);
    }
    if (r.surface == DisplaySurface::SculptedScene)
        add(DisplayComponent::Interior);
    // Native instance IDs/order, fixed nominal centres. A/B paint never changes assembly.
    const auto order = r.surface == DisplaySurface::ModelStudio ? std::array{3, 2, 1, 0} : std::array{1, 0, 3, 2};
    for (const int i : order) {
        const Vec p{i < 2 ? wheelX : -wheelX, i % 2 == 0 ? wheelY : -wheelY, 0};
        append(out, makeStudioDisplayComponent(DisplayComponent::Wheel, r, p));
    }
    if (r.surface == DisplaySurface::SculptedScene) {
        add(DisplayComponent::BodyShell);
        add(DisplayComponent::Trim);
        add(DisplayComponent::Hood);
    } else {
        add(DisplayComponent::Interior);
        const bool open = r.hoodDegrees > .1;
        add(r.electric ? DisplayComponent::ElectricBay : DisplayComponent::EngineBay, open);
        if (!r.electric) {
            auto assembled = r;
            assembled.mode = EngineMode::Assembled;
            assembled.effects = false;
            append(out, makeStudioDisplayComponent(DisplayComponent::EngineMoving, assembled), open);
        }
        add(DisplayComponent::HoodSupports, open);
        StudioDraw hood;
        hood.applyAssemblyTransform(hoodTransform(r.hoodDegrees));
        add(DisplayComponent::Hood, true, hood.matrix);
        add(DisplayComponent::HoodInner, open, hood.matrix);
    }
    add(DisplayComponent::Glass);
    return out;
}

namespace {
bool finite(Vec p) {
    return std::isfinite(p.x) && std::isfinite(p.y) && std::isfinite(p.z);
}
const char* primitiveName(DisplayPrimitive p) {
    switch (p) {
    case DisplayPrimitive::Points:
        return "points";
    case DisplayPrimitive::Lines:
        return "lines";
    case DisplayPrimitive::LineStrip:
        return "line-strip";
    case DisplayPrimitive::Triangles:
        return "triangles";
    case DisplayPrimitive::TriangleFan:
        return "triangle-fan";
    case DisplayPrimitive::Quads:
        return "quads";
    case DisplayPrimitive::QuadStrip:
        return "quad-strip";
    }
    throw std::invalid_argument("unknown display primitive");
}
void number(std::ostringstream& s, double v) {
    if (!std::isfinite(v))
        throw std::invalid_argument("nonfinite display number");
    s << (v == 0 ? 0 : v);
}
template <class Range>
void numbers(std::ostringstream& s, const Range& values) {
    s << '[';
    bool comma = false;
    for (auto v : values) {
        if (comma)
            s << ',';
        comma = true;
        number(s, v);
    }
    s << ']';
}
void matrixJson(std::ostringstream& s, const DisplayMatrix& m) {
    numbers(s, m);
}
void put64(std::string& out, double v) {
    const auto bits = std::bit_cast<std::uint64_t>(v == 0 ? 0. : v);
    for (int k = 0; k < 8; ++k)
        out.push_back(char((bits >> (8 * k)) & 255));
}
void put32(std::string& out, std::uint32_t v) {
    for (int k = 0; k < 4; ++k)
        out.push_back(char((v >> (8 * k)) & 255));
}
} // namespace
std::vector<std::uint32_t> studioDisplayIndices(const DisplayBatch& b) {
    if (b.vertices.size() > std::numeric_limits<std::uint32_t>::max())
        throw std::invalid_argument("display batch too large");
    const auto n = static_cast<std::uint32_t>(b.vertices.size());
    std::vector<std::uint32_t> out;
    const auto triangle = [&](auto a, auto c, auto d) { out.insert(out.end(), {a, c, d}); };
    switch (b.primitive) {
    case DisplayPrimitive::Triangles:
        if (n % 3)
            throw std::invalid_argument("incomplete triangle");
        for (std::uint32_t i = 0; i < n; ++i)
            out.push_back(i);
        break;
    case DisplayPrimitive::Quads:
        if (n % 4)
            throw std::invalid_argument("incomplete quad");
        for (std::uint32_t i = 0; i < n; i += 4) {
            triangle(i, i + 1, i + 2);
            triangle(i, i + 2, i + 3);
        }
        break;
    case DisplayPrimitive::QuadStrip:
        if (n < 4 || n % 2)
            throw std::invalid_argument("incomplete quad strip");
        for (std::uint32_t i = 0; i + 3 < n; i += 2) {
            triangle(i, i + 1, i + 3);
            triangle(i, i + 3, i + 2);
        }
        break;
    case DisplayPrimitive::TriangleFan:
        if (n < 3)
            throw std::invalid_argument("incomplete triangle fan");
        for (std::uint32_t i = 1; i + 1 < n; ++i)
            triangle(0u, i, i + 1);
        break;
    case DisplayPrimitive::LineStrip:
        if (n < 2)
            throw std::invalid_argument("incomplete line strip");
        for (std::uint32_t i = 0; i + 1 < n; ++i)
            out.insert(out.end(), {i, i + 1});
        break;
    case DisplayPrimitive::Lines:
        if (n % 2)
            throw std::invalid_argument("incomplete line pairs");
        for (std::uint32_t i = 0; i < n; ++i)
            out.push_back(i);
        break;
    case DisplayPrimitive::Points:
        for (std::uint32_t i = 0; i < n; ++i)
            out.push_back(i);
        break;
    default:
        throw std::invalid_argument("unknown display primitive");
    }
    return out;
}
void validateStudioDisplay(const DisplayPacket& packet) {
    if (packet.empty())
        throw std::invalid_argument("empty display packet");
    for (const auto& b : packet) {
        bool component = false;
        for (int i = 0; i <= static_cast<int>(DisplayComponent::SceneSuspension); ++i)
            component = component || b.component == studioDisplayComponentName(static_cast<DisplayComponent>(i));
        if (!component)
            throw std::invalid_argument("unknown packet component");
        const auto& ids = vehicle::display::DisplayParts::canonicalIds;
        if (std::find(ids.begin(), ids.end(), b.canonicalPart) == ids.end() || std::find(ids.begin(), ids.end(), b.owner) == ids.end())
            throw std::invalid_argument("unknown packet group/owner");
        if (!b.instance.empty() && (b.canonicalPart != "wheels" || std::find(vehicle::display::DisplayParts::wheelIds.begin(), vehicle::display::DisplayParts::wheelIds.end(), b.instance) == vehicle::display::DisplayParts::wheelIds.end()))
            throw std::invalid_argument("unknown wheel instance");
        if (b.source != "src/model_studio.cpp#" + b.component && b.source != "src/vehicle_scene.cpp#" + b.component)
            throw std::invalid_argument("unknown primitive source binding");
        if (b.vertices.empty())
            throw std::invalid_argument("empty primitive");
        for (const auto& v : b.vertices)
            if (!finite(v.position) || !finite(v.normal) || dot(v.normal, v.normal) < 1e-24)
                throw std::invalid_argument("nonfinite vertex/normal");
        for (auto v : b.matrix)
            if (!std::isfinite(v))
                throw std::invalid_argument("nonfinite display transform");
        if (b.matrix[3] != 0 || b.matrix[7] != 0 || b.matrix[11] != 0 || b.matrix[15] != 1)
            throw std::invalid_argument("nonaffine display transform");
        for (float v : {b.style.rgba.r, b.style.rgba.g, b.style.rgba.b, b.style.rgba.a})
            if (!std::isfinite(v) || v < 0 || v > 1)
                throw std::invalid_argument("invalid display color");
        for (float v : b.style.specular)
            if (!std::isfinite(v) || v < 0 || v > 1)
                throw std::invalid_argument("invalid display specular");
        if (!std::isfinite(b.style.shininess) || b.style.shininess < 0 || b.style.shininess > 128 || !std::isfinite(b.style.lineWidth) || b.style.lineWidth <= 0 || !std::isfinite(b.style.pointSize) || b.style.pointSize <= 0)
            throw std::invalid_argument("invalid display material/width");
        (void)studioDisplayIndices(b);
    }
}
StudioDisplayPayload studioDisplayPayload(const DisplayPacket& packet, const StudioDisplayRequest& r) {
    validateRequest(r);
    validateStudioDisplay(packet);
    std::size_t vertexCount = 0, indexCount = 0;
    for (const auto& b : packet) {
        vertexCount += b.vertices.size();
        indexCount += studioDisplayIndices(b).size();
    }
    std::string binary;
    binary.reserve(vertexCount * 48 + indexCount * 4);
    for (const auto& b : packet)
        for (const auto& v : b.vertices)
            for (double n : {v.position.x, v.position.y, v.position.z, v.normal.x, v.normal.y, v.normal.z})
                put64(binary, n);
    for (const auto& b : packet)
        for (auto i : studioDisplayIndices(b))
            put32(binary, i);
    std::ostringstream s, assembly, appearance;
    for (auto* p : {&s, &assembly, &appearance}) {
        p->imbue(std::locale::classic());
        *p << std::setprecision(17);
    }
    s << "{\"schema\":\"native-studio-display-1\",\"surface\":" << std::quoted(r.surface == DisplaySurface::SculptedScene ? "sculpted-scene" : "model-studio")
      << ",\"object\":" << std::quoted(r.object == DisplayObject::Body ? "body" : "engine") << ",\"mode\":" << static_cast<int>(r.mode) << ",\"crankRadians\":" << r.crankRadians << ",\"hoodDegrees\":" << r.hoodDegrees
      << ",\"electric\":" << (r.electric ? "true" : "false") << ",\"awd\":" << (r.awd ? "true" : "false") << ",\"neutralTrack\":" << (r.neutralTrack ? "true" : "false") << ",\"showStructure\":" << (r.showStructure ? "true" : "false") << ",\"effects\":" << (r.effects ? "true" : "false")
      << ",\"appearance\":" << std::quoted(r.alternatePaint ? "B" : "A") << ",\"sourceInputSha256\":" << std::quoted(studioDisplaySourceFingerprint())
      << ",\"engineeringBodyId\":" << std::quoted(engineeringBodyId) << ",\"scientificStatus\":\"UNKNOWN\",\"completeCollision\":\"UNKNOWN\",\"sweepStatus\":\"UNKNOWN\",\"solverReady\":false,\"mapEligible\":false,\"classification\":\"assumed display-only geometry, not a CFD boundary\",\"units\":\"metre\",\"frame\":\"right-handed X forward Y left Z up\",\"normalTransform\":\"inverse transpose of batch matrix, normalize\",\"groups\":[";
    bool comma = false;
    for (const auto& b : studioDisplayBoundaries(r)) {
        if (comma)
            s << ',';
        comma = true;
        s << "{\"id\":" << std::quoted(std::string(b.id)) << ",\"owner\":" << std::quoted(std::string(b.owner)) << ",\"status\":" << std::quoted(std::string(b.status)) << ",\"reason\":" << std::quoted(std::string(b.reason)) << '}';
    }
    s << "],\"wheelInstances\":[\"FL\",\"FR\",\"RL\",\"RR\"],\"buffer\":{\"file\":\"display.bin\",\"byteOrder\":\"little-endian\",\"vertexType\":\"Float64\",\"vertexStride\":48,\"vertexByteOffset\":0,\"vertexCount\":" << vertexCount << ",\"indexType\":\"Uint32\",\"indexByteOffset\":" << vertexCount * 48 << ",\"indexCount\":" << indexCount << ",\"byteLength\":" << binary.size() << ",\"sha256\":" << std::quoted(vehicle::common::sha256(binary)) << "},\"batches\":[";
    std::size_t vertexStart = 0, indexStart = 0;
    comma = false;
    for (const auto& b : packet) {
        const auto indices = studioDisplayIndices(b);
        if (comma)
            s << ',';
        comma = true;
        s << "{\"component\":" << std::quoted(b.component) << ",\"canonicalPart\":" << std::quoted(b.canonicalPart) << ",\"owner\":" << std::quoted(b.owner) << ",\"instance\":" << std::quoted(b.instance) << ",\"source\":" << std::quoted(b.source) << ",\"primitive\":" << std::quoted(primitiveName(b.primitive)) << ",\"glPrimitive\":" << static_cast<unsigned>(b.primitive) << ",\"visible\":" << (b.visible ? "true" : "false") << ",\"vertexStart\":" << vertexStart << ",\"vertexCount\":" << b.vertices.size() << ",\"indexStart\":" << indexStart << ",\"indexCount\":" << indices.size() << ",\"matrix\":";
        matrixJson(s, b.matrix);
        s << ",\"rgba\":";
        numbers(s, std::array{b.style.rgba.r, b.style.rgba.g, b.style.rgba.b, b.style.rgba.a});
        s << ",\"specular\":";
        numbers(s, b.style.specular);
        s << ",\"materialClass\":" << std::quoted(b.style.bodyPaint ? "body-paint" : "native-fixed") << ",\"shininess\":" << b.style.shininess << ",\"lighting\":" << (b.style.lighting ? "true" : "false") << ",\"blend\":" << (b.style.blend ? "true" : "false") << ",\"lineWidth\":" << b.style.lineWidth << ",\"pointSize\":" << b.style.pointSize << '}';
        assembly << b.component << b.canonicalPart << b.owner << b.instance << b.visible;
        matrixJson(assembly, b.matrix);
        numbers(appearance, std::array{b.style.rgba.r, b.style.rgba.g, b.style.rgba.b, b.style.rgba.a});
        numbers(appearance, b.style.specular);
        appearance << b.style.bodyPaint << b.style.shininess << b.style.lighting << b.style.blend << b.style.lineWidth << b.style.pointSize;
        vertexStart += b.vertices.size();
        indexStart += indices.size();
    }
    s << "],\"displayGeometryHash\":" << std::quoted(vehicle::common::sha256(binary)) << ",\"displayAssemblyHash\":" << std::quoted(vehicle::common::sha256(assembly.str() + binary)) << ",\"displayAppearanceHash\":" << std::quoted(vehicle::common::sha256(appearance.str()));
    const auto hash = vehicle::common::sha256(std::string("studio-display-1\0", 17) + s.str() + binary);
    s << ",\"displayAssetHash\":" << std::quoted(hash) << '}';
    return {s.str(), std::move(binary)};
}
} // namespace vehicle::studio
