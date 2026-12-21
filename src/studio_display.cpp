#include "vehicle/studio_display.hpp"
#include "vehicle/studio_geometry.hpp"
#include "vehicle/display_parts.hpp"
#include "vehicle/neutral_body.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <bit>
#include <cmath>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>
#include <iterator>
#include <numeric>
#include <set>
#include <vector>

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
Vec hoodSupportAttachment(double side) {
    const auto target = top(1.65, side * .68);
    const auto& g = studioGeometry();
    Vec closest{};
    double best = 64;
    for (const auto& face : g.faces)
        if (face.component == 0 && face.patch == BodyPatch::Hood)
            for (const auto index : face.vertex) {
                const auto p = g.vertices[index], d = p - target;
                if (dot(d, d) < best) {
                    best = dot(d, d);
                    closest = p;
                }
            }
    return hoodInnerPoint(closest);
}
namespace {
using Color = DisplayColor;
constexpr Color graphite{.055f, .068f, .080f}, aluminium{.52f, .57f, .60f}, steel{.68f, .72f, .76f}, rubber{.026f, .031f, .035f}, bronze{.48f, .32f, .19f}, blue{.08f, .40f, .56f};
class Recorder {
  public:
    DisplayPacket packet;
    DisplayStyle style;
    DisplayMatrix matrix = displayIdentity();
    std::string component, canonicalPart, owner, instance, source, assemblyRole, materialPart;
    std::string constructionInstance, constructionCell;
    std::size_t materialSolid = 0, materialSolidCount = 0;
    bool visible = true;
    Vec currentNormal{0, 0, 1};
    std::vector<DisplayMatrix> matrices;
    std::vector<DisplayStyle> styles;
    void glBegin(DisplayPrimitive primitive) { packet.push_back({component, canonicalPart, owner, instance, source, primitive, matrix, style, visible, {}, assemblyRole, materialPart, materialSolid, constructionInstance, constructionCell}); }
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
    DisplayPresentation presentation = DisplayPresentation::Native;
    DesignCurve designCurve = DesignCurve::A;
    std::vector<StudioMaterialContact> contacts;
    void part(const std::string& name) {
        materialPart = name;
        constructionInstance.clear();
        constructionCell.clear();
    }
    void contact(const std::string& first, const std::string& second, Vec p, Vec half) {
        contacts.push_back({first, second, displayPoint(matrix, p), half});
    }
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
        materialSolid = ++materialSolidCount;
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
        materialSolid = ++materialSolidCount;
        const Vec w = unit(b - a), u = unit(cross(w, std::abs(w.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0})), v = cross(w, u);
        const auto radial = [&](int i) { const double t = 2 * pi * (i % n) / n; return u * std::cos(t) + v * std::sin(t); };
        material(c);
        // (u, v, w) is right-handed, so cross(w, dr) points inward. Emit the far
        // ring first; the stored radial normal then faces the same way as the strip.
        glBegin(DisplayPrimitive::QuadStrip);
        for (int i = 0; i <= n; ++i) {
            const Vec r = radial(i);
            normal(r);
            vertex(b + r * radius);
            vertex(a + r * radius);
        }
        glEnd();
        for (int e = 0; e < 2; ++e) {
            const Vec p = e ? b : a;
            normal(w * (e ? 1 : -1));
            glBegin(DisplayPrimitive::TriangleFan);
            vertex(p);
            for (int i = 0; i <= n; ++i) {
                vertex(p + radial(e ? i : (n - i) % n) * radius);
            }
            glEnd();
        }
    }
    void tube(Vec a, Vec b, double outer, double inner, Color color, bool half = false) {
        materialSolid = ++materialSolidCount;
        const Vec w = unit(b - a), u = unit(cross(w, std::abs(w.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0})), v = cross(w, u);
        material(color);
        const int n = 40;
        const double span = half ? -pi : 2 * pi;
        for (int i = 0; i < n; ++i) {
            const int next = !half && i + 1 == n ? 0 : i + 1;
            const Vec p = u * std::cos(span * i / n) + v * std::sin(span * i / n), q = u * std::cos(span * next / n) + v * std::sin(span * next / n);
            glBegin(DisplayPrimitive::Quads);
            quad(a + p * outer, a + q * outer, b + q * outer, b + p * outer);
            quad(a + q * inner, a + p * inner, b + p * inner, b + q * inner);
            quad(a + q * outer, a + p * outer, a + p * inner, a + q * inner);
            quad(b + p * outer, b + q * outer, b + q * inner, b + p * inner);
            if (half && (i == 0 || i == n - 1)) {
                const auto d = i == 0 ? p : q;
                quad(a + d * inner, a + d * outer, b + d * outer, b + d * inner);
            }
            glEnd();
        }
    }
    void torus(Vec p, Vec axis, double radius, double tube, Color c, int n = 40) {
        materialSolid = ++materialSolidCount;
        const Vec w = unit(axis), u = unit(cross(w, std::abs(w.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0})), v = cross(w, u);
        material(c);
        for (int i = 0; i < n; ++i) {
            glBegin(DisplayPrimitive::QuadStrip);
            for (int j = 0; j <= 10; ++j)
                for (int k : {i, i + 1}) {
                    const Vec r = u * std::cos(2 * pi * (k % n) / n) + v * std::sin(2 * pi * (k % n) / n);
                    const Vec no = r * std::cos(2 * pi * (j % 10) / 10) + w * std::sin(2 * pi * (j % 10) / 10);
                    normal(no);
                    vertex(p + r * radius + no * tube);
                }
            glEnd();
        }
    }
    void pipe(std::initializer_list<Vec> points, double r, Color c) {
        pipe(std::vector<Vec>(points), r, c);
    }
    void pipe(const std::vector<Vec>& points, double r, Color c) {
        const auto name = materialPart;
        auto a = points.begin();
        int segment = 0;
        for (auto b = a + 1; b != points.end(); a = b++) {
            const auto id = name + "/segment-" + std::to_string(segment);
            part(id);
            cylinder(*a, *b, r, c, 16);
            part(name + "/clamp-" + std::to_string(segment));
            torus(*b, unit(*b - *a), r, .0035, steel, 16);
            const Vec half{r + .007, r + .007, r + .007};
            contact(id, materialPart, *b, half);
            if (segment > 0) {
                contact(id, name + "/segment-" + std::to_string(segment - 1), *a, half);
                contact(id, name + "/clamp-" + std::to_string(segment - 1), *a, half);
            }
            ++segment;
        }
        part(name);
    }
    std::pair<Vec, Vec> sourceSocket(const EngineBaySocket& port) {
        const double bore = port.radius - caseWallM / 2;
        const double outer = port.host.starts_with("case/") ? std::max(port.radius + 2 * caseWallM, std::sqrt(2.) * bore + caseWallM) : port.radius + 2 * caseWallM;
        const double embed = port.host.starts_with("case/") ? .003 : port.engagement;
        const Vec a = port.face - port.outward * embed, b = port.face + port.outward * port.projection;
        part(port.id + "/neck");
        tube(a, b, outer, bore, aluminium);
        const Vec low{std::min(a.x, b.x) - outer - caseWallM, std::min(a.y, b.y) - outer - caseWallM, std::min(a.z, b.z) - outer - caseWallM};
        const Vec high{std::max(a.x, b.x) + outer + caseWallM, std::max(a.y, b.y) + outer + caseWallM, std::max(a.z, b.z) + outer + caseWallM};
        if (port.attached)
            contact(materialPart, port.host, (low + high) * .5, (high - low) * .5);
        return {(low + high) * .5, (high - low) * .5};
    }
    void sourceBayConnections(const EngineBayConstruction& construction, bool bay, bool routes) {
        if (!routes) {
            for (const auto& body : construction.bodies) {
                if (body.bayOnly && !bay)
                    continue;
                if (body.id == "intake-plenum" || body.id == "exhaust-collector")
                    continue; // Actual hollow, port-machined source casing cells above.
                part(body.id);
                housing(body.center, body.half, body.id == "exhaust-collector" ? bronze : body.id == "intercooler" ? aluminium
                                                                                      : body.id == "reservoir"     ? Color{.66f, .69f, .67f}
                                                                                                                   : graphite);
            }
            return;
        }
        std::map<std::string, std::pair<Vec, Vec>> joints;
        for (const auto& port : construction.sockets)
            if (!port.bayOnly || bay)
                joints.emplace(port.id, sourceSocket(port));
        for (const auto& route : construction.routes) {
            if (route.bayOnly && !bay)
                continue;
            part(route.id);
            pipe(route.points, route.radius, route.id.starts_with("exhaust") || route.id == "collector-neck" || route.id == "downpipe" ? bronze : route.id.starts_with("intake/") || route.id == "charge-hot" ? aluminium
                                                                                                                                                                                                              : rubber);
            const auto attach = [&](const std::string& key, int segment, bool terminal) {
                if (key.empty())
                    return;
                const auto& region = joints.at(key);
                contact(route.id + "/segment-" + std::to_string(segment), key + "/neck", region.first, region.second);
                if (terminal)
                    contact(route.id + "/clamp-" + std::to_string(segment), key + "/neck", region.first, region.second);
            };
            attach(route.firstSocket, 0, false);
            attach(route.lastSocket, static_cast<int>(route.points.size()) - 2, true);
            if (route.id == "downpipe") {
                const auto end = route.points.back();
                const auto axis = unit(end - route.points[route.points.size() - 2]);
                part("downpipe-terminal-flange");
                tube(end - axis * .008, end + axis * .008, route.radius + .006, route.radius - .002, bronze);
                const double half = route.radius + .014;
                const int last = static_cast<int>(route.points.size()) - 2;
                contact(materialPart, route.id + "/segment-" + std::to_string(last), end, {half, half, half});
                contact(materialPart, route.id + "/clamp-" + std::to_string(last), end, {half, half, half});
            }
        }
        if (bay) {
            const auto& region = joints.at("raw-axial-inlet");
            contact("raw-axial-inlet/neck", "turbo-inlet-clamp", region.first, region.second);
        }
    }
    void supportJoint(const std::string& member, const std::string& host, Vec inside, Vec outside, double radius) {
        const Vec end = inside + unit(outside - inside) * .030;
        const double skin = radius + caseWallM;
        const Vec low{std::min(inside.x, end.x) - skin, std::min(inside.y, end.y) - skin, std::min(inside.z, end.z) - skin};
        const Vec high{std::max(inside.x, end.x) + skin, std::max(inside.y, end.y) + skin, std::max(inside.z, end.z) + skin};
        contact(member, host, (low + high) * .5, (high - low) * .5);
    }
    void accessoryBelt() {
        // Outward offset of the actual three-pulley triangle. The former three
        // chords cut across a pulley and the front teaching spokes. Keep the
        // belt in the real hub plane and outside all three .044m pulley bodies.
        const std::array<Vec, 3> centers{{{1.6625, 0, .45}, {1.6625, .20, .52}, {1.6625, -.15, .56}}};
        std::vector<Vec> points;
        std::vector<int> arcs;
        for (int i = 0; i < 3; ++i) {
            const auto p = centers[i], before = p - centers[(i + 2) % 3], after = centers[(i + 1) % 3] - p;
            double a = std::atan2(-before.y, before.z), b = std::atan2(-after.y, after.z);
            while (b < a)
                b += 2 * pi;
            const int count = std::max(1, int(std::ceil((b - a) / (pi / 24))));
            for (int k = 0; k <= count; ++k) {
                const double t = a + (b - a) * k / count;
                points.push_back(p + Vec{0, .051 * std::cos(t), .051 * std::sin(t)});
                arcs.push_back(i);
            }
        }
        const auto name = materialPart;
        for (std::size_t i = 0; i < points.size(); ++i) {
            part(name + "/segment-" + std::to_string(i));
            cylinder(points[i], points[(i + 1) % points.size()], .006, rubber, 12);
            contact(materialPart, name + "/segment-" + std::to_string((i + points.size() - 1) % points.size()), points[i], {.012, .012, .012});
            // The 6mm tubes around short rounded arc chords also meet the next
            // two neighbours locally. This is the authored rounded belt joint.
            for (std::size_t step : {2u, 3u}) {
                const auto other = (i + points.size() - step) % points.size();
                if (arcs[i] == arcs[(i + 1) % points.size()] && arcs[other] == arcs[i] && arcs[(other + 1) % points.size()] == arcs[i])
                    contact(materialPart, name + "/segment-" + std::to_string(other),
                            points[(i + points.size() - 1) % points.size()], {.018, .018, .018});
            }
        }
        part(name);
    }
    void turboScroll(Vec center, Color c) {
        const auto name = materialPart;
        material(c);
        const auto ring = [&](int i, int j) {
            const double t = i / 64., a = 2 * pi * t, b = 2 * pi * (j % 12) / 12;
            const Vec radial{std::cos(a), 0, std::sin(a)}, axis{0, 1, 0};
            return center + radial * (.052 + .022 * t) + (radial * std::cos(b) + axis * std::sin(b)) * (.022 + .009 * t);
        };
        for (int i = 0; i < 64; ++i) {
            part(name + "/scroll-" + std::to_string(i));
            materialSolid = ++materialSolidCount;
            glBegin(DisplayPrimitive::QuadStrip);
            for (int j = 0; j <= 12; ++j)
                for (int k : {i, i + 1}) {
                    const double t = k / 64., a = 2 * pi * t, b = 2 * pi * (j % 12) / 12;
                    const Vec radial{std::cos(a), 0, std::sin(a)}, axis{0, 1, 0};
                    const Vec n = radial * std::cos(b) + axis * std::sin(b);
                    normal(n);
                    vertex(ring(k, j));
                }
            glEnd();
            for (int end : {i, i + 1}) {
                const double t = end / 64., angle = 2 * pi * t;
                normal(Vec{-std::sin(angle), 0, std::cos(angle)} * (end == i ? -1 : 1));
                glBegin(DisplayPrimitive::TriangleFan);
                vertex(center + Vec{std::cos(angle), 0, std::sin(angle)} * (.052 + .022 * t));
                for (int j = 0; j <= 12; ++j)
                    vertex(ring(end, end == i ? 12 - j : j));
                glEnd();
            }
            if (i > 0) {
                const double t = i / 64., angle = 2 * pi * t;
                contact(materialPart, name + "/scroll-" + std::to_string(i - 1),
                        center + Vec{std::cos(angle), 0, std::sin(angle)} * (.052 + .022 * t), {.034, .034, .034});
            }
        }
        part(name + "/port");
        // Seat the radial neck in the outer end of the casting. Its shoulder
        // lies between rings 62 and 63: earlier sectors cannot reach this X
        // plane, while sectors 62 and 63 have a positive occupied engagement.
        const double shoulder = ((ring(62, 0) + ring(63, 0)) * .5 - center).x;
        cylinder(center + Vec{shoulder, 0, 0}, center + Vec{.130, 0, 0}, .031, c, 24);
        const double endRadius = .074 + .031;
        for (int sector : {62, 63})
            contact(materialPart, name + "/scroll-" + std::to_string(sector),
                    center + Vec{(shoulder + endRadius) / 2, 0, 0},
                    {(endRadius - shoulder) / 2 + caseWallM, .031 + caseWallM, .031 + caseWallM});
        const bool compressor = name == "turbo-compressor";
        const Vec axis{0, compressor ? -1. : 1., 0};
        part(name + "/axial-throat");
        tube(center - axis * .008, center + axis * .050, .044, .025, c);
        // Every inner scroll section intersects this annular throat: the
        // largest inner radius is .074-.031=.043, below its .044 outer wall.
        // Membership follows the complete constructed ring, never vertices
        // found in a permission box. Remote scroll material stays checked.
        for (int sector = 0; sector < 64; ++sector)
            contact(materialPart, name + "/scroll-" + std::to_string(sector),
                    center, {.044 + caseWallM, .031 + caseWallM, .044 + caseWallM});
        part(name + "/bearing");
        tube(center - axis * .008, center + axis * .008, .029, .021, steel);
        contact(materialPart, name + "/axial-throat", center, {.033, .012, .033});
        contact(materialPart, "turbo-shaft", center, {.033, .012, .033});
        contact(name + "/scroll-0", name + "/scroll-63", center + Vec{.063, 0, 0}, {.043, .034, .034});
        part(name);
    }
    // Bevelled cast/extruded housing: flat machining faces with deliberate edge radii.
    void housing(Vec p, Vec h, Color c) {
        materialSolid = ++materialSolidCount;
        constexpr int n = 32;
        const auto ring = [&](int i, double z, double scale) {
            const double t = 2 * pi * ((i % n + n) % n) / n;
            const double co = std::cos(t), si = std::sin(t);
            return p + Vec{h.x * scale * std::copysign(std::pow(std::abs(co), .25), co),
                           h.y * scale * std::copysign(std::pow(std::abs(si), .25), si), z * h.z};
        };
        material(c);
        constexpr double zs[]{-1, -.82, .82, 1}, sc[]{.90, 1, 1, .90};
        for (int j = 0; j < 3; ++j) {
            glBegin(DisplayPrimitive::Quads);
            for (int i = 0; i < n; ++i)
                quad(ring(i, zs[j], sc[j]), ring(i + 1, zs[j], sc[j]),
                     ring(i + 1, zs[j + 1], sc[j + 1]), ring(i, zs[j + 1], sc[j + 1]));
            glEnd();
        }
        for (double z : {-1., 1.}) {
            glBegin(DisplayPrimitive::TriangleFan);
            normal({0, 0, z});
            vertex(p + Vec{0, 0, z * h.z});
            for (int i = 0; i <= n; ++i)
                vertex(ring(z > 0 ? i : -i, z, .90));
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
    // Visual-v1 parts are display furniture. They do not replace the engineering shell.
    void markVisual(const char* name, const char* role = "visual-surface") {
        part(std::string(visualSurfaceId) + "/" + name);
        assemblyRole = role;
    }
    void clearVisual() {
        part("");
        assemblyRole.clear();
    }
    // Narrow surface channel. inset is along the outward normal; 3–4 mm is a visual sample, not a measured gap.
    void channel(const std::vector<Vec>& spine, double halfWidth, double inset, Color color, const char* name) {
        if (spine.size() < 2)
            return;
        markVisual(name);
        material(color, 16);
        glBegin(DisplayPrimitive::Quads);
        for (std::size_t i = 0; i + 1 < spine.size(); ++i) {
            const Vec dir = spine[i + 1] - spine[i];
            if (dot(dir, dir) < 1e-10)
                continue;
            const Vec t = unit(dir);
            Vec n = unit(cross(t, Vec{0, 0, 1}));
            if (std::abs(n.y) + std::abs(n.z) < .25)
                n = unit(cross(t, Vec{0, 1, 0}));
            const double side = spine[i].y;
            if (std::abs(side) > .05 && n.y * side < 0)
                n = n * -1;
            else if (std::abs(side) <= .05 && n.z < 0)
                n = n * -1;
            const Vec w = unit(cross(n, t)) * halfWidth;
            const Vec a = spine[i] - w, b = spine[i] + w, c = spine[i + 1] + w, d = spine[i + 1] - w;
            const Vec shift = n * -inset;
            const Vec ai = a + shift, bi = b + shift, ci = c + shift, di = d + shift;
            quad(a, ai, bi, b);
            quad(b, bi, ci, c);
            quad(c, ci, di, d);
            quad(d, di, ai, a);
            quad(ai, di, ci, bi);
        }
        glEnd();
        clearVisual();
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
    void emitDesignQuad(Vec a, Vec b, Vec c, Vec d, Vec na, Vec nb, Vec nc, Vec nd) {
        // Quads split as (a,b,c) and (a,c,d). One corner cross(b-a, d-a) can agree with na
        // while the arch kink makes the other triangle face the opposite way.
        const auto score = [](Vec p, Vec q, Vec r, Vec np, Vec nq, Vec nr) {
            return dot(cross(q - p, r - p), np + nq + nr);
        };
        const double keep = score(a, b, c, na, nb, nc) + score(a, c, d, na, nc, nd);
        const double flip = score(a, d, c, na, nd, nc) + score(a, c, b, na, nc, nb);
        if (flip > keep) {
            std::swap(b, d);
            std::swap(nb, nd);
        }
        auto put = [&](Vec p, Vec n) {
            if (dot(n, n) < 1e-16)
                n = {0, 0, 1};
            normal(unit(n));
            vertex(p);
        };
        put(a, na);
        put(b, nb);
        put(c, nc);
        put(d, nd);
    }
    void emitDesignTriangle(Vec a, Vec b, Vec c, Vec na, Vec nb, Vec nc) {
        const auto score = [](Vec p, Vec q, Vec r, Vec np, Vec nq, Vec nr) {
            return dot(cross(q - p, r - p), np + nq + nr);
        };
        if (score(a, c, b, na, nc, nb) > score(a, b, c, na, nb, nc)) {
            std::swap(b, c);
            std::swap(nb, nc);
        }
        auto put = [&](Vec p, Vec n) {
            if (dot(n, n) < 1e-16)
                n = {0, 0, 1};
            normal(unit(n));
            vertex(p);
        };
        put(a, na);
        put(b, nb);
        put(c, nc);
    }
    Vec designTopNormal(double x, double t) const {
        const double hx = std::min(0.02, std::min(x + 2.35, 2.35 - x) * 0.5 + 1e-4);
        const double ht = std::min(0.02, std::min(t + 1, 1 - t) * 0.5 + 1e-4);
        const Vec du = designTop(designCurve, x + hx, t) - designTop(designCurve, x - hx, t);
        const Vec dv = designTop(designCurve, x, t + ht) - designTop(designCurve, x, t - ht);
        auto n = unit(cross(du, dv));
        if (n.z < 0)
            n = n * -1;
        return n;
    }
    // xSide/uSide select the tangent that stays inside the quad. A central difference at the
    // wheel-arch lip (x = axle ± 0.425) straddles the kink and flips the stored normal.
    Vec designSideNormal(double x, double u, double sign, double xSide = 0, double uSide = 0) const {
        const double hx = 1e-3, hu = 1e-3;
        const double x0 = xSide > 0 ? x : std::max(-2.35, x - hx);
        const double x1 = xSide < 0 ? x : std::min(2.35, x + hx);
        const double u0 = uSide > 0 ? u : std::max(0., u - hu);
        const double u1 = uSide < 0 ? u : std::min(1., u + hu);
        const Vec du = designSide(designCurve, x1, u, sign) - designSide(designCurve, x0, u, sign);
        const Vec dv = designSide(designCurve, x, u1, sign) - designSide(designCurve, x, u0, sign);
        auto n = unit(cross(du, dv));
        if (n.y * sign < 0)
            n = n * -1;
        return n;
    }
    void designSamples(std::vector<double>& xs, std::vector<double>& ts) const {
        const auto span = [&](double a, double b, double step) {
            if (b < a)
                std::swap(a, b);
            for (double x = a; x < b - 1e-9; x += step)
                xs.push_back(x);
        };
        span(-2.35, -1.55, 0.04);
        span(-1.55, -0.20, 0.06);
        span(-0.20, 1.02, 0.035);
        span(1.02, 2.26, 0.045);
        span(2.26, 2.35, 0.03);
        xs.insert(xs.end(), {-2.35, -1.825, -1.4, -0.975, 1.02, 1.4, 1.825, 2.26, 2.35});
        std::sort(xs.begin(), xs.end());
        xs.erase(std::unique(xs.begin(), xs.end(), [](double a, double b) { return std::abs(a - b) < 1e-9; }), xs.end());
        ts = {-1, -.96, -.78, -.76, -.73, -.55, -.36, -.18, 0, .18, .36, .55, .73, .76, .78, .96, 1};
    }
    // The inner panel is the same grid as the design hood, inset by the existing hood rule.
    void designHoodInner() {
        std::vector<double> xs, ts;
        designSamples(xs, ts);
        const auto hoodCell = [&](int i, int j) {
            if (i < 0 || j < 0 || i + 1 >= static_cast<int>(xs.size()) || j + 1 >= static_cast<int>(ts.size()))
                return false;
            return hoodAt((xs[i] + xs[i + 1]) / 2, (ts[j] + ts[j + 1]) / 2);
        };
        const auto at = [&](int i, int j) { return designTop(designCurve, xs[i], ts[j]); };
        material(graphite);
        glBegin(DisplayPrimitive::Triangles);
        for (int i = 0; i + 1 < static_cast<int>(xs.size()); ++i)
            for (int j = 0; j + 1 < static_cast<int>(ts.size()); ++j) {
                if (!hoodCell(i, j))
                    continue;
                const Vec p00 = hoodInnerPoint(at(i, j)), p10 = hoodInnerPoint(at(i + 1, j)), p11 = hoodInnerPoint(at(i + 1, j + 1)), p01 = hoodInnerPoint(at(i, j + 1));
                // The inset keeps the outer hood's orientation. Reverse it so the face
                // looks into the bay with the written normal {0,0,-1}.
                normal({0, 0, -1});
                vertex(p00);
                vertex(p01);
                vertex(p11);
                normal({0, 0, -1});
                vertex(p00);
                vertex(p11);
                vertex(p10);
            }
        glEnd();
        glBegin(DisplayPrimitive::Quads);
        for (int i = 0; i + 1 < static_cast<int>(xs.size()); ++i)
            for (int j = 0; j + 1 < static_cast<int>(ts.size()); ++j) {
                if (!hoodCell(i, j))
                    continue;
                const auto wall = [&](int ai, int aj, int bi, int bj) {
                    const Vec p = at(ai, aj), q = at(bi, bj);
                    quad(q, p, hoodInnerPoint(p), hoodInnerPoint(q));
                };
                if (!hoodCell(i, j - 1))
                    wall(i, j, i + 1, j);
                if (!hoodCell(i + 1, j))
                    wall(i + 1, j, i + 1, j + 1);
                if (!hoodCell(i, j + 1))
                    wall(i + 1, j + 1, i, j + 1);
                if (!hoodCell(i - 1, j))
                    wall(i, j + 1, i, j);
            }
        glEnd();
        if (!packet.empty() && packet.back().vertices.empty())
            packet.pop_back();
    }
    Vec designEndNormal(double x, double u, double t) const {
        const double hu = 1e-3, ht = 1e-3;
        const double u0 = std::max(0., u - hu);
        const double u1 = u >= 1. - 1e-12 ? u : std::min(1., u + hu);
        const bool tEdge = std::abs(std::abs(t) - 1.) < 1e-9;
        const double t0 = tEdge ? t - std::copysign(ht, t) : std::max(-1., t - ht);
        const double t1 = tEdge ? t : std::min(1., t + ht);
        const Vec du = designEnd(designCurve, x, u1, t) - designEnd(designCurve, x, u0, t);
        const Vec dv = designEnd(designCurve, x, u, t1) - designEnd(designCurve, x, u, t0);
        auto n = unit(cross(du, dv));
        if (dot(n, n) < 1e-16)
            n = {x >= 0 ? 1. : -1., 0, 0};
        if (n.x * x < 0)
            n = n * -1;
        return n;
    }
    // A circular section between two outward surface normals. The arc is the
    // exposed edge; it is not a later average of triangle normals.
    struct SurfaceJoin {
        Vec center, onFirst, onSecond, normalFirst, normalSecond;
        double radius = designExposedEdgeRadius;
    };
    struct CornerBlend {
        Vec center, onTop, onSide, onEnd, normalTop, normalSide, normalEnd;
        double radius = designExposedEdgeRadius;
    };
    SurfaceJoin joinBoundary(Vec sharp, Vec nFirst, Vec nSecond) const {
        nFirst = unit(nFirst);
        nSecond = unit(nSecond);
        const double c = std::clamp(dot(nFirst, nSecond), -1., 1.);
        const double radius = designExposedEdgeRadius;
        const double denom = std::max(1e-4, 1. + c);
        const Vec center = sharp + (nFirst + nSecond) * (-radius / denom);
        return {center, center + nFirst * radius, center + nSecond * radius, nFirst, nSecond, radius};
    }
    CornerBlend blendCorner(Vec sharp, Vec nTop, Vec nSide, Vec nEnd) const {
        nTop = unit(nTop);
        nSide = unit(nSide);
        nEnd = unit(nEnd);
        const double radius = designExposedEdgeRadius;
        const double det = dot(nTop, cross(nSide, nEnd));
        const double scale = std::abs(det) < 1e-8 ? 0. : 1. / det;
        const Vec d = (cross(nSide, nEnd) + cross(nEnd, nTop) + cross(nTop, nSide)) * (-radius * scale);
        const Vec center = std::abs(det) < 1e-8 ? sharp + (nTop + nSide + nEnd) * (-radius / 3.) : sharp + d;
        return {center, center + nTop * radius, center + nSide * radius, center + nEnd * radius, nTop, nSide, nEnd, radius};
    }
    static Vec arcOn(Vec center, Vec from, Vec to, double s, double radius) {
        const Vec u = unit(from - center), v = unit(to - center);
        const double angle = std::acos(std::clamp(dot(u, v), -1., 1.));
        if (angle < 1e-7)
            return center + u * radius;
        const double sa = std::sin(angle);
        const Vec dir = u * (std::sin((1. - s) * angle) / sa) + v * (std::sin(s * angle) / sa);
        return center + unit(dir) * radius;
    }
    void emitJoinStrip(const SurfaceJoin& a, const SurfaceJoin& b) {
        constexpr int n = 4;
        for (int i = 0; i < n; ++i) {
            const double s0 = double(i) / n, s1 = double(i + 1) / n;
            const Vec a0 = arcOn(a.center, a.onFirst, a.onSecond, s0, a.radius);
            const Vec b0 = arcOn(b.center, b.onFirst, b.onSecond, s0, b.radius);
            const Vec b1 = arcOn(b.center, b.onFirst, b.onSecond, s1, b.radius);
            const Vec a1 = arcOn(a.center, a.onFirst, a.onSecond, s1, a.radius);
            emitDesignQuad(a0, b0, b1, a1, unit(a0 - a.center), unit(b0 - b.center), unit(b1 - b.center), unit(a1 - a.center));
        }
    }
    // poleRow is the cell row that meets onEnd. arcOn(..., onEnd, 1) is the same point for
    // every column, so that row is one outward triangle in the current triangle batch.
    void emitCornerPatch(const CornerBlend& c, bool poleRow) {
        constexpr int n = 4;
        Vec grid[5][5];
        for (int i = 0; i <= n; ++i) {
            const Vec edge = arcOn(c.center, c.onTop, c.onSide, double(i) / n, c.radius);
            for (int j = 0; j <= n; ++j)
                grid[i][j] = arcOn(c.center, edge, c.onEnd, double(j) / n, c.radius);
        }
        const auto outward = [&](Vec p) { return unit(p - c.center); };
        if (!poleRow) {
            for (int i = 0; i < n; ++i)
                for (int j = 0; j < n - 1; ++j) {
                    const Vec a = grid[i][j], b = grid[i + 1][j], d = grid[i + 1][j + 1], e = grid[i][j + 1];
                    emitDesignQuad(a, b, d, e, outward(a), outward(b), outward(d), outward(e));
                }
            return;
        }
        const Vec pole = c.onEnd;
        const Vec poleNormal = outward(pole);
        for (int i = 0; i < n; ++i) {
            const Vec a = grid[i][n - 1], b = grid[i + 1][n - 1];
            emitDesignTriangle(a, b, pole, outward(a), outward(b), poleNormal);
        }
    }
    // Design lamp openings sit on the end faces. Native presentation keeps the closed shell.
    struct LampWindow {
        double u0 = 0, u1 = 0, t0 = 0, t1 = 0;
    };
    LampWindow lampWindow(bool front, double sign) const {
        if (front)
            return {0.635, 0.868, sign > 0 ? 0.352 : -0.908, sign > 0 ? 0.908 : -0.352};
        return {0.652, 0.868, sign > 0 ? 0.248 : -0.892, sign > 0 ? 0.892 : -0.248};
    }
    bool insideBumperWindow(double x, double u, double t) const {
        return x > 0 && u > 0.145 && u < 0.295 && t > -0.52 && t < 0.52;
    }
    bool insideLampWindow(double x, double u, double t) const {
        const bool front = x > 0;
        for (const double sign : {-1., 1.}) {
            const auto w = lampWindow(front, sign);
            if (u > w.u0 && u < w.u1 && t > w.t0 && t < w.t1)
                return true;
        }
        return false;
    }
    bool insideLampWrapSide(double x, double u, double sign) const {
        const bool front = x > 0;
        if (front ? x < 2.24 : x > -2.24)
            return false;
        const auto w = lampWindow(front, sign);
        const double uMid = 0.5 * (w.u0 + w.u1);
        const double half0 = 0.5 * (w.u1 - w.u0);
        const double along = front ? (2.35 - x) / 0.11 : (x + 2.35) / 0.11;
        const double s = 0.58 + 0.42 * std::clamp(along, 0., 1.);
        const double taper = 1. - 0.52 * std::max(0., (s - 0.55) / 0.45);
        return std::abs(u - uMid) < half0 * taper;
    }
    static constexpr double rearEndX = -2.35;
    static constexpr double rearDiffuserHalfT = .96;
    static constexpr double rearDiffuserTopRow = .42;
    static constexpr double exhaustInnerT = .55, exhaustOuterT = .86;
    static constexpr double exhaustOpeningRadius = .054;
    static constexpr int rearPanelRows = 8;

    // One partition of the rear end face serves the paint, diffuser and seat.
    // The seam rolls down the corners and ends on the lower edge of the body.
    static double rearDiffuserTop(double t) {
        const auto smooth = [](double v) {
            v = std::clamp(v, 0., 1.);
            return v * v * (3. - 2. * v);
        };
        const double side = std::abs(t);
        return (.29 + .046 * smooth((side - .48) / .18)) * smooth((rearDiffuserHalfT - side) / .12);
    }
    static std::vector<double> rearPanelStations(const std::vector<double>& ts) {
        std::vector<double> stations;
        for (std::size_t j = 0; j + 1 < ts.size(); ++j) {
            const double a = ts[j], b = ts[j + 1];
            if (a < -rearDiffuserHalfT || b > rearDiffuserHalfT)
                continue;
            const int n = static_cast<int>(std::ceil((b - a) / .024));
            for (int i = 0; i < n; ++i)
                stations.push_back(a + (b - a) * i / n);
        }
        stations.insert(stations.end(), {-exhaustOuterT, exhaustOuterT, rearDiffuserHalfT});
        std::sort(stations.begin(), stations.end());
        stations.erase(std::unique(stations.begin(), stations.end(), [](double a, double b) { return std::abs(a - b) < 1e-9; }), stations.end());
        return stations;
    }
    Vec rearPanelPoint(double t, double row) const {
        return designEnd(designCurve, rearEndX, row * rearDiffuserTop(t), t);
    }
    Vec exhaustCenter(double side) const {
        return designEnd(designCurve, rearEndX, .18, side * .70);
    }
    std::pair<double, double> rearEndParameters(double y, double z) const {
        const double width = designTop(designCurve, rearEndX, 1).y;
        double t = y / width;
        double u = 0;
        // Invert the small height-dependent lateral taper of designEnd.
        for (int i = 0; i < 5; ++i) {
            u = (z - .245) / (designTop(designCurve, rearEndX, t).z - .245);
            t = y / (width * (.86 + .14 * std::sin(pi * u / 2)));
        }
        return {u, t};
    }
    Vec rearEndAtYZ(Vec point) const {
        const auto [u, t] = rearEndParameters(point.y, point.z);
        return {designEnd(designCurve, rearEndX, u, t).x, point.y, point.z};
    }
    Vec rearEndNormalAt(Vec point) const {
        const auto [u, t] = rearEndParameters(point.y, point.z);
        return designEndNormal(rearEndX, u, t);
    }
    bool lampWrapSideTouches(double x0, double x1, double u0, double u1, double sign) const {
        const double xc = 0.5 * (x0 + x1), uc = 0.5 * (u0 + u1);
        if (insideLampWrapSide(xc, uc, sign))
            return true;
        for (const double x : {x0, x1, xc})
            for (const double u : {u0, u1, uc})
                if (insideLampWrapSide(x, u, sign))
                    return true;
        return false;
    }
    bool lampCellTouches(double x, double u0, double u1, double t0, double t1) const {
        const double uc = 0.5 * (u0 + u1), tc = 0.5 * (t0 + t1);
        if (insideLampWindow(x, uc, tc) || insideBumperWindow(x, uc, tc))
            return true;
        for (const double u : {u0, u1, uc})
            for (const double t : {t0, t1, tc})
                if (insideLampWindow(x, u, t) || insideBumperWindow(x, u, t))
                    return true;
        return false;
    }
    // Replaces the engineering shell, glass and hood. It does not also draw them.
    // The shell's exposed nose, tail and shoulder are a radius of designExposedEdgeRadius,
    // generated with the boundary rather than chamfered from every triangle afterwards.
    using DoorTriangle = std::array<DisplayVertex, 3>;
    using DoorFaces = std::array<std::vector<DoorTriangle>, 2>;
    inline static thread_local DoorFaces doorGapCache;
    inline static thread_local std::vector<std::array<Vec, 3>> designShellCache;
    inline static thread_local std::vector<std::array<Vec, 3>> designCowlSkinCache;
    inline static thread_local DesignCurve designShellCacheCurve = DesignCurve::A;
    void rememberDesignShell(DoorFaces& doorGaps, std::size_t innerBatch) {
        std::vector<std::array<Vec, 3>> shell, cowl;
        for (std::size_t i = 0; i < innerBatch; ++i) {
            const auto& batch = packet[i];
            if (batch.component != "body-shell" || batch.vertices.empty())
                continue;
            const auto ids = studioDisplayIndices(batch);
            for (std::size_t j = 0; j + 2 < ids.size(); j += 3) {
                shell.push_back({displayPoint(batch.matrix, batch.vertices[ids[j]].position),
                                 displayPoint(batch.matrix, batch.vertices[ids[j + 1]].position),
                                 displayPoint(batch.matrix, batch.vertices[ids[j + 2]].position)});
            }
        }
        const auto keep = [&](const std::array<Vec, 3>& tri) {
            if (std::min({tri[0].x, tri[1].x, tri[2].x}) <= firewallX &&
                std::max({tri[0].x, tri[1].x, tri[2].x}) >= firewallX - .05 &&
                std::max({tri[0].y, tri[1].y, tri[2].y}) > .80)
                cowl.push_back(tri);
        };
        for (const auto& tri : shell)
            keep(tri);
        const auto& inner = packet[innerBatch];
        for (std::size_t i = 0; i + 2 < inner.vertices.size(); i += 3)
            keep({inner.vertices[i].position, inner.vertices[i + 1].position, inner.vertices[i + 2].position});
        for (const auto& tri : doorGaps[1])
            keep({tri[0].position, tri[1].position, tri[2].position});

        // Publish matching geometry for all three consumers once collection succeeds.
        designShellCache.swap(shell);
        doorGapCache.swap(doorGaps);
        designCowlSkinCache.swap(cowl);
        designShellCacheCurve = designCurve;
    }
    double aPillarSmooth(double u) const {
        u = std::clamp(u, 0., 1.);
        return u * u * (3. - 2. * u);
    }
    double aPillarWeight(double x) const {
        if (x <= 0.22 || x >= 0.94)
            return 0;
        if (x < 0.50)
            return aPillarSmooth((x - 0.22) / 0.28);
        if (x > 0.86)
            return aPillarSmooth((0.94 - x) / 0.08);
        return 1;
    }
    double aPillarWindshieldT(double x) const {
        return 0.73 - 0.05 * aPillarWeight(x);
    }
    double aPillarSideT(double) const {
        return 0.78;
    }
    // Move the existing |t|=0.73/0.76/0.78 stations onto the continuous A-pillar
    // edges. Shared glassAt stays unchanged; only the display stations move.
    double stationT(double x, double t) const {
        const double w = aPillarWeight(x);
        if (w <= 0)
            return t;
        const double sign = t < 0 ? -1. : 1.;
        const double a = std::abs(t);
        const double tw = aPillarWindshieldT(x);
        if (std::abs(a - 0.73) < 1e-9)
            return sign * tw;
        if (std::abs(a - 0.76) < 1e-9)
            return sign * (0.76 + w * (tw + 0.03 - 0.76));
        if (std::abs(a - 0.78) < 1e-9)
            return t;
        return t;
    }
    Vec stationTop(double x, double t) const {
        return designTop(designCurve, x, stationT(x, t));
    }
    bool aPillarCell(double x0, double x1, double t0, double t1) const {
        const double mx = 0.5 * (x0 + x1);
        return aPillarBand(mx, cellMappedT(mx, t0, t1));
    }
    Vec bandPoint(const std::vector<double>& xs, const std::vector<double>& ts, int i, int j) const {
        const Vec p = stationTop(xs[i], ts[j]);
        const auto cell = [&](int ci, int cj) {
            if (ci < 0 || cj < 0 || ci + 1 >= static_cast<int>(xs.size()) || cj + 1 >= static_cast<int>(ts.size()))
                return false;
            return aPillarCell(xs[ci], xs[ci + 1], ts[cj], ts[cj + 1]);
        };
        const bool band = cell(i, j) || cell(i - 1, j) || cell(i, j - 1) || cell(i - 1, j - 1);
        const bool open = !cell(i, j) || !cell(i - 1, j) || !cell(i, j - 1) || !cell(i - 1, j - 1);
        if (!band || !open)
            return p;
        Vec toward{};
        int count = 0;
        const int di[4] = {0, -1, 0, -1};
        const int dj[4] = {0, 0, -1, -1};
        for (int k = 0; k < 4; ++k) {
            if (!cell(i + di[k], j + dj[k]))
                continue;
            const int ci = i + di[k], cj = j + dj[k];
            toward = toward + (stationTop(xs[ci], ts[cj]) + stationTop(xs[ci + 1], ts[cj]) + stationTop(xs[ci + 1], ts[cj + 1]) + stationTop(xs[ci], ts[cj + 1])) * 0.25;
            ++count;
        }
        if (count == 0)
            return p;
        toward = toward * (1. / count);
        const Vec n = stationNormal(xs[i], ts[j]);
        Vec inward = toward - p;
        inward = inward - n * dot(inward, n);
        if (dot(inward, inward) < 1e-16)
            return p - n * 0.0006;
        inward = unit(inward);
        return p + inward * 0.0006 - n * 0.0006;
    }
    Vec stationNormal(double x, double t) const {
        return designTopNormal(x, stationT(x, t));
    }
    double cellMappedT(double x, double t0, double t1) const {
        return 0.5 * (stationT(x, t0) + stationT(x, t1));
    }
    bool aPillarBand(double x, double t) const {
        const double a = std::abs(stationT(x, t));
        if (aPillarWeight(x) <= 0 || a < 0.55 || a > 0.96)
            return false;
        if (a < 0.78)
            return a >= aPillarWindshieldT(x) - 1e-9;
        return x < 0.50 && a <= aPillarSideT(x) + 1e-9;
    }
    // Display-only split. Shared glassAt still joins the windshield and front
    // side glass at |t|=0.78; the visible A-pillar needs an opaque band there.
    bool designGlassAt(double x, double t) const {
        if (aPillarWeight(x) <= 0)
            return glassAt(x, t);
        const double mapped = stationT(x, t);
        const double a = std::abs(mapped);
        if (a < aPillarWindshieldT(x) - 1e-9)
            return x > 0.36 && x < 0.94;
        if (x < 0.50 && a > aPillarSideT(x) + 1e-9)
            return glassAt(x, t);
        return false;
    }
    int designTopRegion(const std::vector<double>& xs, const std::vector<double>& ts, int i, int j) const {
        if (i < 0 || j < 0 || i + 1 >= static_cast<int>(xs.size()) || j + 1 >= static_cast<int>(ts.size()))
            return -1;
        const double x = (xs[i] + xs[i + 1]) * .5;
        const double t = cellMappedT(x, ts[j], ts[j + 1]);
        return hoodAt(x, t) ? 2 : designGlassAt(x, t) ? 1
                                                      : 0;
    }
    void designSkin(int skin) {
        if (skin == 1) {
            designGlassPane();
            return;
        }
        part(std::string(designSurfaceIdentity(designCurve)) + (skin == 2 ? "/hood" : "/shell"));
        materialSolid = 1;
        material(skin == 1 ? Color{.09f, .16f, .21f, .90f} : paint, skin == 1 ? 80 : 100);
        std::vector<double> xs, ts;
        designSamples(xs, ts);
        const bool shell = skin == 0;
        if (shell)
            windows = glassOpenings();
        const std::vector<double> us{0, .08, .15, .25, .42, .58, .76, .9, 1};
        const auto slot = [](double sign) { return sign > 0 ? 1 : 0; };
        const auto isEnd = [](double x) { return std::abs(std::abs(x) - 2.35) < 1e-9; };
        const auto isShoulder = [](double t) { return std::abs(std::abs(t) - 1.) < 1e-9; };
        std::array<std::vector<SurfaceJoin>, 2> shoulder;
        std::array<std::vector<SurfaceJoin>, 2> endTop;
        std::array<std::array<std::vector<SurfaceJoin>, 2>, 2> endSide;
        std::array<std::array<CornerBlend, 2>, 2> corners{};
        std::array<std::size_t, 2> endAt{0, 0};
        if (shell) {
            const auto locate = [&](double x) {
                for (std::size_t i = 0; i < xs.size(); ++i)
                    if (std::abs(xs[i] - x) < 1e-8)
                        return i;
                throw std::invalid_argument("design boundary station missing");
            };
            endAt = {locate(-2.35), locate(2.35)};
            for (auto& row : shoulder)
                row.resize(xs.size());
            for (int e = 0; e < 2; ++e) {
                endTop[e].resize(ts.size());
                for (int s = 0; s < 2; ++s)
                    endSide[e][s].resize(us.size());
            }
            for (int s = 0; s < 2; ++s) {
                const double sign = s ? 1. : -1.;
                for (std::size_t i = 0; i < xs.size(); ++i) {
                    if (isEnd(xs[i]))
                        continue;
                    const Vec sharp = designTop(designCurve, xs[i], sign);
                    shoulder[s][i] = joinBoundary(sharp, designTopNormal(xs[i], sign), designSideNormal(xs[i], 1, sign, 0, -1));
                }
            }
            for (int e = 0; e < 2; ++e) {
                const double x = e ? 2.35 : -2.35;
                const double xSide = e ? -1. : 1.;
                for (int s = 0; s < 2; ++s) {
                    const double sign = s ? 1. : -1.;
                    const Vec sharp = designTop(designCurve, x, sign);
                    corners[e][s] = blendCorner(sharp, designTopNormal(x, sign), designSideNormal(x, 1, sign, xSide, -1), designEndNormal(x, 1, sign));
                    const auto& c = corners[e][s];
                    shoulder[s][endAt[e]] = SurfaceJoin{c.center, c.onTop, c.onSide, c.normalTop, c.normalSide, c.radius};
                }
                for (std::size_t j = 0; j < ts.size(); ++j) {
                    const double t = ts[j];
                    if (isShoulder(t)) {
                        const auto& c = corners[e][slot(t)];
                        endTop[e][j] = SurfaceJoin{c.center, c.onTop, c.onEnd, c.normalTop, c.normalEnd, c.radius};
                    } else {
                        const Vec sharp = designTop(designCurve, x, t);
                        endTop[e][j] = joinBoundary(sharp, designTopNormal(x, t), designEndNormal(x, 1, t));
                    }
                }
                for (int s = 0; s < 2; ++s) {
                    const double sign = s ? 1. : -1.;
                    for (std::size_t k = 0; k < us.size(); ++k) {
                        const double u = us[k];
                        if (std::abs(u - 1.) < 1e-9) {
                            const auto& c = corners[e][s];
                            endSide[e][s][k] = SurfaceJoin{c.center, c.onSide, c.onEnd, c.normalSide, c.normalEnd, c.radius};
                        } else {
                            const double uSide = u <= 1e-9 ? 1. : 0.;
                            const Vec sharp = designSide(designCurve, x, u, sign);
                            endSide[e][s][k] = joinBoundary(sharp, designSideNormal(x, u, sign, xSide, uSide), designEndNormal(x, u, sign));
                        }
                    }
                }
            }
        }
        const auto topP = [&](std::size_t i, std::size_t j) {
            const double x = xs[i], t = ts[j];
            if (!shell)
                return designTop(designCurve, x, t);
            if (isShoulder(t) && isEnd(x))
                return corners[x > 0 ? 1 : 0][slot(t)].onTop;
            if (isShoulder(t))
                return shoulder[slot(t)][i].onFirst;
            if (isEnd(x))
                return endTop[x > 0 ? 1 : 0][j].onFirst;
            return windowGridStation(xs, ts, {static_cast<int>(i), static_cast<int>(j)}, false).p;
        };
        const auto topNv = [&](std::size_t i, std::size_t j) {
            const double x = xs[i], t = ts[j];
            if (!shell)
                return stationNormal(x, t);
            if (isShoulder(t) && isEnd(x))
                return corners[x > 0 ? 1 : 0][slot(t)].normalTop;
            if (isShoulder(t))
                return shoulder[slot(t)][i].normalFirst;
            if (isEnd(x))
                return endTop[x > 0 ? 1 : 0][j].normalFirst;
            return stationNormal(x, t);
        };
        std::vector<std::vector<WindowPoint>> splitTop;
        std::vector<DoorTriangle> doorPaint;
        DoorFaces doorGaps;
        const auto cutDoor = [&](double sign, std::size_t i, double r0, double r1,
                                 Vec a, Vec b, Vec c, Vec d, Vec na, Vec nb, Vec nc, Vec nd, bool reverseRows = false, bool atPillar = false) {
            const double x0 = xs[i], x1 = xs[i + 1];
            return cutDoorCell({{{x0, r0, a, na}, {x1, r0, b, nb}, {x1, r1, c, nc}, {x0, r1, d, nd}}},
                               doorPaint, doorGaps[slot(sign)], reverseRows, atPillar);
        };
        glBegin(DisplayPrimitive::Quads);
        for (std::size_t i = 0; i + 1 < xs.size(); ++i)
            for (std::size_t j = 0; j + 1 < ts.size(); ++j) {
                if (designTopRegion(xs, ts, static_cast<int>(i), static_cast<int>(j)) != skin)
                    continue;
                if (shell) {
                    const auto cell = windowCell(static_cast<int>(i), static_cast<int>(j));
                    if (splitWindowCell(cell)) {
                        splitTop.push_back(windowPanel(xs, ts, cell, false));
                        continue;
                    }
                }
                if (shell && (std::abs(ts[j]) >= .78 && std::abs(ts[j + 1]) >= .78)) {
                    const bool left = ts[j] > 0;
                    const std::size_t a = left ? j + 1 : j, b = left ? j : j + 1;
                    const auto r = [&](std::size_t k) { return 2. + (1. - std::abs(ts[k])) / .04; };
                    if (cutDoor(left ? 1. : -1., i, r(a), r(b),
                                topP(i, a), topP(i + 1, a), topP(i + 1, b), topP(i, b),
                                topNv(i, a), topNv(i + 1, a), topNv(i + 1, b), topNv(i, b),
                                left,
                                i > 0 && designTopRegion(xs, ts, static_cast<int>(i - 1), static_cast<int>(j)) == 1))
                        continue;
                }
                emitDesignQuad(topP(i, j), topP(i + 1, j), topP(i + 1, j + 1), topP(i, j + 1), topNv(i, j), topNv(i + 1, j), topNv(i + 1, j + 1), topNv(i, j + 1));
            }
        if (shell) {
            const auto sideP = [&](std::size_t i, std::size_t k, double sign) {
                const double x = xs[i], u = us[k];
                const bool topEdge = std::abs(u - 1.) < 1e-9;
                if (topEdge && isEnd(x))
                    return corners[x > 0 ? 1 : 0][slot(sign)].onSide;
                if (topEdge)
                    return shoulder[slot(sign)][i].onSecond;
                if (isEnd(x))
                    return endSide[x > 0 ? 1 : 0][slot(sign)][k].onFirst;
                return designSide(designCurve, x, u, sign);
            };
            const auto sideNv = [&](std::size_t i, std::size_t k, double sign, double xSide, double uSide) {
                const double x = xs[i], u = us[k];
                const bool topEdge = std::abs(u - 1.) < 1e-9;
                if (topEdge && isEnd(x))
                    return corners[x > 0 ? 1 : 0][slot(sign)].normalSide;
                if (topEdge)
                    return shoulder[slot(sign)][i].normalSecond;
                if (isEnd(x))
                    return endSide[x > 0 ? 1 : 0][slot(sign)][k].normalFirst;
                return designSideNormal(x, u, sign, xSide, uSide);
            };
            for (double sign : {-1., 1.})
                for (std::size_t i = 0; i + 1 < xs.size(); ++i)
                    for (std::size_t k = 0; k + 1 < us.size(); ++k) {
                        const double x0 = xs[i], x1 = xs[i + 1], u0 = us[k], u1 = us[k + 1];
                        if (u1 < .999 && !isEnd(x0) && !isEnd(x1) && (x1 < -1.17 || x0 > .78)) {
                            // Keep the original side-skin sampling and lamp
                            // clipping outside the three rebuilt door cuts.
                            std::vector<double> sx{x0}, su{u0};
                            for (double x : {.88 - gapHalfX, .88 + gapHalfX})
                                if (x > x0 + 1e-7 && x < x1 - 1e-7)
                                    sx.push_back(x);
                            for (double u : {.04, .757, .763})
                                if (u > u0 + 1e-7 && u < u1 - 1e-7)
                                    su.push_back(u);
                            sx.push_back(x1);
                            su.push_back(u1);
                            if (sx.size() > 2 || su.size() > 2) {
                                for (std::size_t a = 0; a + 1 < sx.size(); ++a)
                                    for (std::size_t b = 0; b + 1 < su.size(); ++b) {
                                        const double x = sx[a], nextX = sx[a + 1], u = su[b], nextU = su[b + 1];
                                        if (lampWrapSideTouches(x, nextX, u, nextU, sign))
                                            continue;
                                        emitDesignQuad(designSide(designCurve, x, u, sign), designSide(designCurve, nextX, u, sign),
                                                       designSide(designCurve, nextX, nextU, sign), designSide(designCurve, x, nextU, sign),
                                                       designSideNormal(x, u, sign, 1, 1), designSideNormal(nextX, u, sign, -1, 1),
                                                       designSideNormal(nextX, nextU, sign, -1, -1), designSideNormal(x, nextU, sign, 1, -1));
                                    }
                                continue;
                            }
                        }
                        if (lampWrapSideTouches(x0, x1, u0, u1, sign))
                            continue;
                        const Vec a = sideP(i, k, sign), b = sideP(i + 1, k, sign), c = sideP(i + 1, k + 1, sign), d = sideP(i, k + 1, sign);
                        const auto normalAt = [&](std::size_t xi, std::size_t ui) {
                            return us[ui] == 1. ? sideNv(xi, ui, sign, 0, -1) : designSideNormal(xs[xi], us[ui], sign);
                        };
                        if (x1 >= -1.15 && x0 <= .76 &&
                            cutDoor(sign, i, u0, u1, a, b, c, d, normalAt(i, k), normalAt(i + 1, k), normalAt(i + 1, k + 1), normalAt(i, k + 1)))
                            continue;
                        emitDesignQuad(a, b, c, d, sideNv(i, k, sign, 1, 1), sideNv(i + 1, k, sign, -1, 1),
                                       sideNv(i + 1, k + 1, sign, -1, -1), sideNv(i, k + 1, sign, 1, -1));
                    }
            // Recess the side pocket on the same tapering stations as the lamp wrap.
            for (const bool front : {true, false})
                for (const double sign : {-1., 1.}) {
                    const auto w = lampWindow(front, sign);
                    const double xEnd = front ? 2.35 : -2.35;
                    const double xInner = front ? 2.24 : -2.24;
                    const double uMid = 0.5 * (w.u0 + w.u1);
                    const double half0 = 0.5 * (w.u1 - w.u0);
                    const auto sOfX = [&](double x) {
                        const double along = front ? (2.35 - x) / 0.11 : (x + 2.35) / 0.11;
                        return 0.58 + 0.42 * std::clamp(along, 0., 1.);
                    };
                    const auto halfAt = [&](double x) {
                        const double s = sOfX(x);
                        return half0 * (1. - 0.52 * std::max(0., (s - 0.55) / 0.45));
                    };
                    const auto wrapU = [&](double s, int j, int nU) {
                        const double half = half0 * (1. - 0.52 * std::max(0., (s - 0.55) / 0.45));
                        return (uMid - half) + 2. * half * j / nU;
                    };
                    constexpr int nS = 10, nU = 10;
                    const auto endJoin = [&](double u) {
                        const int e = front ? 1 : 0;
                        const auto& join = endSide[e][slot(sign)];
                        std::size_t k = 0;
                        while (k + 1 < us.size() && us[k + 1] < u)
                            ++k;
                        const double span = std::max(1e-9, us[std::min(k + 1, us.size() - 1)] - us[k]);
                        const double f = std::clamp((u - us[k]) / span, 0., 1.);
                        const auto& a = join[k];
                        const auto& b = join[std::min(k + 1, join.size() - 1)];
                        return std::pair{a.onFirst * (1. - f) + b.onFirst * f, unit(a.normalFirst * (1. - f) + b.normalFirst * f)};
                    };
                    const auto sampleSide = [&](double x, double u, bool recess) {
                        Vec p = designSide(designCurve, x, u, sign);
                        Vec n = designSideNormal(x, u, sign);
                        if (isEnd(x)) {
                            const auto join = endJoin(u);
                            p = join.first;
                            n = join.second;
                        }
                        if (recess)
                            p = p - n * 0.008;
                        return std::pair{p, n};
                    };
                    const auto inPocketX = [&](double x) {
                        return front ? (x >= xInner - 1e-12 && x <= xEnd + 1e-12) : (x <= xInner + 1e-12 && x >= xEnd - 1e-12);
                    };
                    std::vector<double> xRun{xEnd, xInner};
                    const auto addX = [&](double x) {
                        if (inPocketX(x))
                            xRun.push_back(x);
                    };
                    for (int i = 0; i <= nS; ++i) {
                        const double s = 0.58 + 0.42 * double(i) / nS;
                        addX(xEnd + (front ? -1. : 1.) * 0.11 * ((s - 0.58) / 0.42));
                    }
                    for (const double x : xs)
                        addX(x);
                    for (const double ug : us) {
                        const double needHalf = std::abs(ug - uMid);
                        if (needHalf > half0 + 1e-12)
                            continue;
                        const double taper = needHalf / std::max(half0, 1e-12);
                        const double s = 0.55 + 0.45 * (1. - taper) / 0.52;
                        if (s < 0.58 - 1e-9 || s > 1. + 1e-9)
                            continue;
                        addX(xEnd + (front ? -1. : 1.) * 0.11 * ((s - 0.58) / 0.42));
                    }
                    std::sort(xRun.begin(), xRun.end());
                    xRun.erase(std::unique(xRun.begin(), xRun.end(), [](double a, double b) { return std::abs(a - b) < 1e-9; }), xRun.end());
                    if (front)
                        std::reverse(xRun.begin(), xRun.end());
                    const auto spanLen = [](Vec a, Vec b) {
                        const Vec d = a - b;
                        return std::sqrt(dot(d, d));
                    };
                    for (std::size_t i = 0; i + 1 < xRun.size(); ++i)
                        for (int j = 0; j < nU; ++j) {
                            const double xa = xRun[i], xb = xRun[i + 1];
                            const double sa = sOfX(xa), sb = sOfX(xb);
                            const auto p00 = sampleSide(xa, wrapU(sa, j, nU), true), p10 = sampleSide(xb, wrapU(sb, j, nU), true);
                            const auto p11 = sampleSide(xb, wrapU(sb, j + 1, nU), true), p01 = sampleSide(xa, wrapU(sa, j + 1, nU), true);
                            if (spanLen(p00.first, p10.first) < 1e-9 || spanLen(p10.first, p11.first) < 1e-9 ||
                                spanLen(p11.first, p01.first) < 1e-9 || spanLen(p01.first, p00.first) < 1e-9)
                                continue;
                            emitDesignQuad(p00.first, p10.first, p11.first, p01.first, p00.second, p10.second, p11.second, p01.second);
                        }
                    const auto wall = [&](double xa, double ua, double xb, double ub) {
                        const auto o0 = sampleSide(xa, ua, false), o1 = sampleSide(xb, ub, false);
                        const auto r0 = sampleSide(xa, ua, true), r1 = sampleSide(xb, ub, true);
                        Vec wn = unit(cross(o1.first - o0.first, r0.first - o0.first));
                        if (dot(wn, wn) < 1e-16)
                            wn = o0.second;
                        if (spanLen(o0.first, o1.first) < 1e-9 || spanLen(r0.first, r1.first) < 1e-9)
                            return;
                        emitDesignQuad(o0.first, o1.first, r1.first, r0.first, wn, wn, wn, wn);
                    };
                    for (std::size_t i = 0; i + 1 < xRun.size(); ++i) {
                        const double xa = xRun[i], xb = xRun[i + 1];
                        wall(xa, uMid - halfAt(xa), xb, uMid - halfAt(xb));
                        wall(xb, uMid + halfAt(xb), xa, uMid + halfAt(xa));
                    }
                    const double xPocketInner = xRun.back();
                    for (int j = 0; j < nU; ++j)
                        wall(xPocketInner, wrapU(1., j, nU), xPocketInner, wrapU(1., j + 1, nU));
                    // Clip skipped shell cells to the wrap contour and keep the outside trapezoids.
                    for (std::size_t i = 0; i + 1 < xs.size(); ++i)
                        for (std::size_t k = 0; k + 1 < us.size(); ++k) {
                            const double x0 = xs[i], x1 = xs[i + 1], u0 = us[k], u1 = us[k + 1];
                            if ((x0 > 0) != front && (x1 > 0) != front)
                                continue;
                            if (!lampWrapSideTouches(x0, x1, u0, u1, sign))
                                continue;
                            const auto mixPN = [](std::pair<Vec, Vec> a, std::pair<Vec, Vec> b, double t) {
                                return std::pair{a.first * (1. - t) + b.first * t, unit(a.second * (1. - t) + b.second * t)};
                            };
                            const auto skinOnCell = [&](double x, double u) {
                                const bool onL = std::abs(x - x0) < 1e-12, onR = std::abs(x - x1) < 1e-12;
                                const bool onB = std::abs(u - u0) < 1e-12, onT = std::abs(u - u1) < 1e-12;
                                if ((onL || onR) && (onB || onT))
                                    return sampleSide(x, u, false);
                                if (onL && i > 0 && !lampWrapSideTouches(xs[i - 1], x0, u0, u1, sign))
                                    return mixPN(sampleSide(x0, u0, false), sampleSide(x0, u1, false), (u - u0) / std::max(1e-12, u1 - u0));
                                if (onR && i + 2 < xs.size() && !lampWrapSideTouches(x1, xs[i + 2], u0, u1, sign))
                                    return mixPN(sampleSide(x1, u0, false), sampleSide(x1, u1, false), (u - u0) / std::max(1e-12, u1 - u0));
                                if (onB && k > 0 && !lampWrapSideTouches(x0, x1, us[k - 1], u0, sign))
                                    return mixPN(sampleSide(x0, u0, false), sampleSide(x1, u0, false), (x - x0) / std::max(1e-12, x1 - x0));
                                if (onT && k + 2 < us.size() && !lampWrapSideTouches(x0, x1, u1, us[k + 2], sign))
                                    return mixPN(sampleSide(x0, u1, false), sampleSide(x1, u1, false), (x - x0) / std::max(1e-12, x1 - x0));
                                return sampleSide(x, u, false);
                            };
                            const auto emitClip = [&](double xa, double ua, double xb, double ub, double xc, double uc, double xd, double ud) {
                                const auto p00 = skinOnCell(xa, ua), p10 = skinOnCell(xb, ub), p11 = skinOnCell(xc, uc), p01 = skinOnCell(xd, ud);
                                if (spanLen(p00.first, p10.first) < 1e-9 && spanLen(p01.first, p11.first) < 1e-9)
                                    return;
                                if (spanLen(p00.first, p01.first) < 1e-9 && spanLen(p10.first, p11.first) < 1e-9)
                                    return;
                                emitDesignQuad(p00.first, p10.first, p11.first, p01.first, p00.second, p10.second, p11.second, p01.second);
                            };
                            std::vector<double> cuts{x0, x1};
                            const auto addCut = [&](double x) {
                                if (x > std::min(x0, x1) + 1e-12 && x < std::max(x0, x1) - 1e-12)
                                    cuts.push_back(x);
                            };
                            addCut(xInner);
                            addCut(xEnd);
                            for (const double x : xRun)
                                addCut(x);
                            std::sort(cuts.begin(), cuts.end());
                            cuts.erase(std::unique(cuts.begin(), cuts.end(), [](double a, double b) { return std::abs(a - b) < 1e-9; }), cuts.end());
                            for (std::size_t c = 0; c + 1 < cuts.size(); ++c) {
                                const double xa = cuts[c], xb = cuts[c + 1];
                                const double xm = 0.5 * (xa + xb);
                                if (!inPocketX(xm)) {
                                    emitClip(xa, u0, xb, u0, xb, u1, xa, u1);
                                    continue;
                                }
                                const double loA = uMid - halfAt(xa), loB = uMid - halfAt(xb);
                                const double hiA = uMid + halfAt(xa), hiB = uMid + halfAt(xb);
                                const double lowA = std::clamp(loA, u0, u1), lowB = std::clamp(loB, u0, u1);
                                const double upA = std::clamp(hiA, u0, u1), upB = std::clamp(hiB, u0, u1);
                                if (lowA > u0 + 1e-12 || lowB > u0 + 1e-12)
                                    emitClip(xa, u0, xb, u0, xb, lowB, xa, lowA);
                                if (upA < u1 - 1e-12 || upB < u1 - 1e-12)
                                    emitClip(xa, upA, xb, upB, xb, u1, xa, u1);
                            }
                        }
                }
            const auto endP = [&](int e, std::size_t k, std::size_t j) {
                const double x = e ? 2.35 : -2.35, u = us[k], t = ts[j];
                const bool uEdge = std::abs(u - 1.) < 1e-9;
                if (uEdge && isShoulder(t))
                    return corners[e][slot(t)].onEnd;
                if (isShoulder(t))
                    return endSide[e][slot(t)][k].onSecond;
                if (uEdge)
                    return endTop[e][j].onSecond;
                return designEnd(designCurve, x, u, t);
            };
            const auto endNv = [&](int e, std::size_t k, std::size_t j) {
                const double x = e ? 2.35 : -2.35, u = us[k], t = ts[j];
                const bool uEdge = std::abs(u - 1.) < 1e-9;
                if (uEdge && isShoulder(t))
                    return corners[e][slot(t)].normalEnd;
                if (isShoulder(t))
                    return endSide[e][slot(t)][k].normalSecond;
                if (uEdge)
                    return endTop[e][j].normalSecond;
                return designEndNormal(x, u, t);
            };
            for (int e = 0; e < 2; ++e)
                for (std::size_t k = 0; k + 1 < us.size(); ++k)
                    for (std::size_t j = 0; j + 1 < ts.size(); ++j) {
                        const double x = e ? 2.35 : -2.35;
                        const double u0 = us[k], u1 = us[k + 1], t0 = ts[j], t1 = ts[j + 1];
                        if (e == 0 && u0 < rearDiffuserTopRow && t0 >= -rearDiffuserHalfT && t1 <= rearDiffuserHalfT)
                            continue;
                        if (!lampCellTouches(x, u0, u1, t0, t1)) {
                            emitDesignQuad(endP(e, k, j), endP(e, k + 1, j), endP(e, k + 1, j + 1), endP(e, k, j + 1),
                                           endNv(e, k, j), endNv(e, k + 1, j), endNv(e, k + 1, j + 1), endNv(e, k, j + 1));
                            continue;
                        }
                        // Split only the cells that meet a lamp opening. The hole follows the
                        // opening centre test, and the lamp gasket later covers the stair.
                        const Vec p00 = endP(e, k, j), p10 = endP(e, k + 1, j), p11 = endP(e, k + 1, j + 1), p01 = endP(e, k, j + 1);
                        const Vec n00 = endNv(e, k, j), n10 = endNv(e, k + 1, j), n11 = endNv(e, k + 1, j + 1), n01 = endNv(e, k, j + 1);
                        const auto mix = [](Vec a, Vec b, Vec c, Vec d, double fu, double ft) {
                            return a * ((1 - fu) * (1 - ft)) + b * (fu * (1 - ft)) + c * (fu * ft) + d * ((1 - fu) * ft);
                        };
                        constexpr int split = 8;
                        for (int a = 0; a < split; ++a)
                            for (int b = 0; b < split; ++b) {
                                const double fa0 = double(a) / split, fa1 = double(a + 1) / split;
                                const double fb0 = double(b) / split, fb1 = double(b + 1) / split;
                                const double uc = u0 + (u1 - u0) * 0.5 * (fa0 + fa1);
                                const double tc = t0 + (t1 - t0) * 0.5 * (fb0 + fb1);
                                if (insideLampWindow(x, uc, tc) || insideBumperWindow(x, uc, tc))
                                    continue;
                                emitDesignQuad(mix(p00, p10, p11, p01, fa0, fb0), mix(p00, p10, p11, p01, fa1, fb0),
                                               mix(p00, p10, p11, p01, fa1, fb1), mix(p00, p10, p11, p01, fa0, fb1),
                                               mix(n00, n10, n11, n01, fa0, fb0), mix(n00, n10, n11, n01, fa1, fb0),
                                               mix(n00, n10, n11, n01, fa1, fb1), mix(n00, n10, n11, n01, fa0, fb1));
                            }
                    }
            // Continue the painted end down to the shared diffuser seam. Its top
            // edge stays on the original end-face chords at the next skin row.
            const auto rearStations = rearPanelStations(ts);
            const auto rearPaintPoint = [&](double t, double row) {
                if (row < rearDiffuserTopRow) {
                    const double seam = rearDiffuserTop(t);
                    return designEnd(designCurve, rearEndX, seam + (rearDiffuserTopRow - seam) * row / rearDiffuserTopRow, t);
                }
                const auto j = static_cast<std::size_t>(std::lower_bound(ts.begin(), ts.end(), t) - ts.begin());
                const Vec q = designEnd(designCurve, rearEndX, rearDiffuserTopRow, ts[j]);
                if (ts[j] == t)
                    return q;
                const Vec p = designEnd(designCurve, rearEndX, rearDiffuserTopRow, ts[j - 1]);
                return p + (q - p) * ((t - ts[j - 1]) / (ts[j] - ts[j - 1]));
            };
            for (std::size_t j = 0; j + 1 < rearStations.size(); ++j) {
                const double t0 = rearStations[j], t1 = rearStations[j + 1];
                for (std::size_t k = 0; us[k] < rearDiffuserTopRow; ++k) {
                    const auto n = [&](double t, double row) {
                        const double seam = rearDiffuserTop(t);
                        return designEndNormal(rearEndX, seam + (rearDiffuserTopRow - seam) * row / rearDiffuserTopRow, t);
                    };
                    const double r0 = us[k], r1 = us[k + 1];
                    emitDesignQuad(rearPaintPoint(t0, r0), rearPaintPoint(t0, r1), rearPaintPoint(t1, r1), rearPaintPoint(t1, r0),
                                   n(t0, r0), n(t0, r1), n(t1, r1), n(t1, r0));
                }
            }
            for (int s = 0; s < 2; ++s)
                for (std::size_t i = 0; i + 1 < xs.size(); ++i) {
                    const auto& a = shoulder[s][i];
                    const auto& b = shoulder[s][i + 1];
                    if (xs[i + 1] < -1.13 || xs[i] > .58) {
                        emitJoinStrip(a, b);
                        continue;
                    }
                    constexpr int arcSteps = 4;
                    for (int j = 0; j < arcSteps; ++j) {
                        const double lo = double(j) / arcSteps, hi = double(j + 1) / arcSteps;
                        const Vec a0 = arcOn(a.center, a.onSecond, a.onFirst, lo, a.radius), a1 = arcOn(a.center, a.onSecond, a.onFirst, hi, a.radius);
                        const Vec b0 = arcOn(b.center, b.onSecond, b.onFirst, lo, b.radius), b1 = arcOn(b.center, b.onSecond, b.onFirst, hi, b.radius);
                        const Vec na0 = unit(a0 - a.center), na1 = unit(a1 - a.center), nb0 = unit(b0 - b.center), nb1 = unit(b1 - b.center);
                        if (!cutDoor(s ? 1. : -1., i, 1. + lo, 1. + hi, a0, b0, b1, a1, na0, nb0, nb1, na1, true))
                            emitDesignQuad(a1, b1, b0, a0, na1, nb1, nb0, na0);
                    }
                }
            for (int e = 0; e < 2; ++e) {
                for (std::size_t j = 0; j + 1 < ts.size(); ++j)
                    emitJoinStrip(endTop[e][j], endTop[e][j + 1]);
                for (int s = 0; s < 2; ++s)
                    for (std::size_t k = 0; k + 1 < us.size(); ++k)
                        emitJoinStrip(endSide[e][s][k], endSide[e][s][k + 1]);
                for (int s = 0; s < 2; ++s)
                    emitCornerPatch(corners[e][s], false);
            }
            // The pole rows and the window cuts share the shell's triangle batch.
            glBegin(DisplayPrimitive::Triangles);
            for (int e = 0; e < 2; ++e)
                for (int s = 0; s < 2; ++s)
                    emitCornerPatch(corners[e][s], true);
            for (const auto& tri : doorPaint)
                for (const auto& v : tri) {
                    normal(v.normal);
                    vertex(v.position);
                }
            emitOuterWindowProfile(xs, ts, splitTop);
            glBegin(DisplayPrimitive::Quads);
        }
        glEnd();
        if (packet.back().vertices.empty())
            packet.pop_back();
        if (skin == 0) {
            emitLampRims();
            const std::size_t innerBatch = packet.size();
            emitInnerWindowProfile(xs, ts);
            material(graphite, 12);
            glBegin(DisplayPrimitive::Quads);
            const std::vector<double> floorX{-2.2, -1.6, -1.0, -0.4, 0.2, 0.8, 1.4, 2.1};
            const std::vector<double> floorY{-0.70, -0.35, 0, 0.35, 0.70};
            for (std::size_t i = 0; i + 1 < floorX.size(); ++i)
                for (std::size_t j = 0; j + 1 < floorY.size(); ++j) {
                    const Vec n{0, 0, -1};
                    emitDesignQuad({floorX[i], floorY[j], .22}, {floorX[i], floorY[j + 1], .22}, {floorX[i + 1], floorY[j + 1], .22}, {floorX[i + 1], floorY[j], .22}, n, n, n, n);
                }
            glEnd();
            rememberDesignShell(doorGaps, innerBatch);
        }
    }
    void upperBody(int part) {
        if (presentation == DisplayPresentation::Design) {
            designSkin(part);
            return;
        }
        material(part == 1 ? Color{.09f, .16f, .21f, .90f} : paint, 100);
        drawSharedGeometry(part);
    }
    void bodyShell() {
        upperBody(0);
    }
    void triFacing(Vec a, Vec b, Vec c, Vec hint) {
        if (dot(cross(b - a, c - a), hint) < 0)
            std::swap(b, c);
        const Vec n = cross(b - a, c - a);
        if (dot(n, n) < 1e-18)
            return;
        normal(unit(n));
        vertex(a);
        vertex(b);
        vertex(c);
    }
    void quadFacing(Vec a, Vec b, Vec c, Vec d, Vec hint) {
        triFacing(a, b, c, hint);
        triFacing(a, c, d, hint);
    }
    // Two faces on one edge must walk it in opposite directions. quadFacing can
    // flip only one of a quad's triangles; this pass restores a consistent shell.
    // Propagation keeps the seed's side, so a closed solid can come out inside-out.
    // Only a complete, closed, orientable component is turned to positive volume.
    // An open arc, one spoke, one rim, or a tread sheet is left on its seed.
    void orientTriangleBatch() {
        if (packet.empty() || packet.back().primitive != DisplayPrimitive::Triangles)
            return;
        auto& batch = packet.back();
        const int nTri = static_cast<int>(batch.vertices.size() / 3);
        if (nTri <= 0)
            return;
        struct Key {
            long long x, y, z;
            bool operator<(const Key& o) const { return x < o.x || (x == o.x && (y < o.y || (y == o.y && z < o.z))); }
        };
        const auto keyOf = [](Vec p) { return Key{std::llround(p.x * 1e9), std::llround(p.y * 1e9), std::llround(p.z * 1e9)}; };
        struct Use {
            int tri, sign;
        };
        std::map<std::pair<Key, Key>, std::vector<Use>> edges;
        for (int t = 0; t < nTri; ++t) {
            for (int e = 0; e < 3; ++e) {
                const Vec p = batch.vertices[t * 3 + e].position, q = batch.vertices[t * 3 + (e + 1) % 3].position;
                Key a = keyOf(p), b = keyOf(q);
                if (a < b)
                    edges[{a, b}].push_back({t, 1});
                else if (b < a)
                    edges[{b, a}].push_back({t, -1});
            }
        }
        std::vector<std::vector<std::pair<int, bool>>> neighbors(nTri);
        std::vector<int> boundary(nTri, 0), nonManifold(nTri, 0);
        for (const auto& item : edges) {
            const auto& uses = item.second;
            if (uses.size() == 1)
                boundary[uses[0].tri] += 1;
            else if (uses.size() > 2) {
                for (const auto& use : uses)
                    nonManifold[use.tri] += 1;
            } else if (uses.size() == 2) {
                const bool same = uses[0].sign == uses[1].sign;
                neighbors[uses[0].tri].push_back({uses[1].tri, same});
                neighbors[uses[1].tri].push_back({uses[0].tri, same});
            }
        }
        std::vector<int> flip(nTri, 0), component(nTri, -1);
        std::vector<char> orientable;
        std::vector<int> stack;
        int nComp = 0;
        for (int seed = 0; seed < nTri; ++seed) {
            if (flip[seed] != 0)
                continue;
            flip[seed] = 1;
            component[seed] = nComp;
            orientable.push_back(1);
            stack.push_back(seed);
            while (!stack.empty()) {
                const int t = stack.back();
                stack.pop_back();
                for (const auto& link : neighbors[t]) {
                    const int want = link.second ? -flip[t] : flip[t];
                    if (flip[link.first] == 0) {
                        flip[link.first] = want;
                        component[link.first] = nComp;
                        stack.push_back(link.first);
                    } else if (flip[link.first] != want)
                        orientable[nComp] = 0;
                }
            }
            ++nComp;
        }
        for (int c = 0; c < nComp; ++c) {
            if (!orientable[c])
                continue;
            int open = 0, tris = 0;
            for (int t = 0; t < nTri; ++t) {
                if (component[t] != c)
                    continue;
                ++tris;
                open += boundary[t] + nonManifold[t];
            }
            if (open != 0 || tris < 4)
                continue;
            Vec center{0, 0, 0};
            for (int t = 0; t < nTri; ++t) {
                if (component[t] != c)
                    continue;
                Vec a = batch.vertices[t * 3].position, b = batch.vertices[t * 3 + 1].position, d = batch.vertices[t * 3 + 2].position;
                if (flip[t] < 0)
                    std::swap(b, d);
                center = center + (a + b + d) * (1. / 3.);
            }
            center = center * (1. / tris);
            double signedVolume = 0;
            for (int t = 0; t < nTri; ++t) {
                if (component[t] != c)
                    continue;
                Vec a = batch.vertices[t * 3].position, b = batch.vertices[t * 3 + 1].position, d = batch.vertices[t * 3 + 2].position;
                if (flip[t] < 0)
                    std::swap(b, d);
                signedVolume += dot(a - center, cross(b - center, d - center));
            }
            signedVolume /= 6.;
            if (signedVolume < -1e-12) {
                for (int t = 0; t < nTri; ++t)
                    if (component[t] == c)
                        flip[t] = -flip[t];
            }
        }
        for (int t = 0; t < nTri; ++t) {
            if (flip[t] >= 0)
                continue;
            std::swap(batch.vertices[t * 3 + 1], batch.vertices[t * 3 + 2]);
            for (int k = 0; k < 3; ++k)
                batch.vertices[t * 3 + k].normal = batch.vertices[t * 3 + k].normal * -1;
        }
    }
    // Shared Side/WheelWell edges are the outer boundary of the engineering shell.
    // The 5 mm smoothstep in engineeringArch drops about 170 mm. Sweeping the lip
    // section through that kink folds the strip, so the sweep stops on the circular
    // opening (|x-axle| <= 0.420) and the shell keeps the blend.
    std::vector<Vec> nativeArchOpening(double axle, double sign) {
        const auto& geometry = studioGeometry();
        using Key = std::pair<std::uint32_t, std::uint32_t>;
        const auto edgeKey = [](std::uint32_t a, std::uint32_t b) { return a < b ? Key{a, b} : Key{b, a}; };
        std::map<Key, unsigned> used;
        for (const auto& face : geometry.faces) {
            if (face.component != 0)
                continue;
            unsigned bit = 0;
            if (face.patch == BodyPatch::Side)
                bit = 1;
            else if (face.patch == BodyPatch::WheelWell)
                bit = 2;
            else
                continue;
            for (int e = 0; e < 3; ++e) {
                const auto a = face.vertex[e], b = face.vertex[(e + 1) % 3];
                if (a != b)
                    used[edgeKey(a, b)] |= bit;
            }
        }
        std::map<std::uint32_t, std::vector<std::uint32_t>> adj;
        for (const auto& [key, bits] : used) {
            if (bits != 3)
                continue;
            adj[key.first].push_back(key.second);
            adj[key.second].push_back(key.first);
        }
        std::vector<char> visited(geometry.vertices.size(), 0);
        std::vector<Vec> edge;
        for (const auto& [start, neighbors] : adj) {
            if (neighbors.size() != 1 || visited[start] || geometry.vertices[start].y * sign <= 0)
                continue;
            std::vector<std::uint32_t> chain{start};
            visited[start] = 1;
            std::uint32_t prev = start, cur = neighbors[0];
            while (!visited[cur] && adj.count(cur)) {
                chain.push_back(cur);
                visited[cur] = 1;
                const auto& nexts = adj[cur];
                if (nexts.size() < 2)
                    break;
                std::uint32_t nxt = nexts[0] == prev ? nexts[1] : nexts[0];
                if (nexts.size() > 2) {
                    const double dir = geometry.vertices[cur].x - geometry.vertices[prev].x;
                    double best = -1e300;
                    for (const auto candidate : nexts) {
                        if (candidate == prev)
                            continue;
                        const double score = dir * (geometry.vertices[candidate].x - geometry.vertices[cur].x);
                        if (score > best) {
                            best = score;
                            nxt = candidate;
                        }
                    }
                }
                prev = cur;
                cur = nxt;
                if (chain.size() > adj.size())
                    break;
            }
            std::vector<Vec> run, opening;
            for (const auto id : chain) {
                const Vec p = geometry.vertices[id];
                if (p.y * sign > 0.5 && std::abs(p.x - axle) <= 0.425 + 1e-6)
                    run.push_back(p);
                else if (!run.empty()) {
                    if (run.size() > opening.size())
                        opening = run;
                    run.clear();
                }
            }
            if (run.size() > opening.size())
                opening = std::move(run);
            std::vector<Vec> faired;
            faired.reserve(opening.size());
            for (const auto& p : opening)
                if (std::abs(p.x - axle) <= 0.420 + 1e-4)
                    faired.push_back(p);
            if (faired.size() > edge.size())
                edge = std::move(faired);
        }
        return edge;
    }
    // Opening polyline of the shell that is already in this presentation.
    // Design uses the same stations as the skin. Native walks the connected
    // Side/WheelWell boundary, then drops the steep blend before the sweep.
    std::vector<Vec> archEdge(double axle, double sign) {
        std::map<long long, Vec> best;
        const auto keep = [&](Vec p) {
            if (p.y * sign < 0.80 || p.z < 0.36 || std::abs(p.x - axle) > 0.43)
                return;
            const double radius = std::hypot(p.x - axle, p.z - .35);
            if (radius < 0.39 || radius > 0.46)
                return;
            const long long key = std::llround(p.x * 1e5);
            const auto found = best.find(key);
            if (found == best.end() || p.z < found->second.z)
                best[key] = p;
        };
        if (presentation == DisplayPresentation::Design) {
            std::vector<double> xs, ts;
            designSamples(xs, ts);
            for (double sample : xs)
                keep(designSide(designCurve, sample, 0, sign));
            std::vector<Vec> edge;
            edge.reserve(best.size());
            for (const auto& item : best)
                edge.push_back(item.second);
            if (edge.size() >= 2) {
                // The circular run ends above the rocker and bumper. Continue
                // both returns to the adjacent stations of the same shell.
                const auto low = std::lower_bound(xs.begin(), xs.end(), edge.front().x);
                const auto high = std::upper_bound(xs.begin(), xs.end(), edge.back().x);
                if (low == xs.begin() || high == xs.end())
                    throw std::logic_error("design wheel opening has no lower shell station");
                edge.insert(edge.begin(), designSide(designCurve, *std::prev(low), 0, sign));
                edge.push_back(designSide(designCurve, *high, 0, sign));
                if (axle < 0) {
                    // The rear rocker has a transition station at wheel-center
                    // height before the lower sill. Follow the same shell cut.
                    const auto rearSill = std::next(high);
                    if (rearSill == xs.end())
                        throw std::logic_error("design rear wheel opening has no sill station");
                    edge.push_back(designSide(designCurve, *rearSill, 0, sign));
                }
            }
            return edge;
        }
        return nativeArchOpening(axle, sign);
    }
    // Outer skin, a 4.5 mm roll, and an inboard return with its own wall thickness.
    // The liner starts deeper in the opening so the two skins do not share a plane.
    void archFurniture(double axle, double sign) {
        const auto edge = archEdge(axle, sign);
        if (edge.size() < 2)
            return;
        const bool emptyWell = presentation == DisplayPresentation::Design;
        const bool front = axle > 0;
        struct P2 {
            double u, v;
        };
        const auto span = [](P2 a, P2 b) { return P2{b.u - a.u, b.v - a.v}; };
        const auto plen = [](P2 a) { return std::hypot(a.u, a.v); };
        std::vector<P2> outer;
        constexpr double roll = 0.0045;
        constexpr int arcN = 8;
        for (int k = 0; k <= arcN; ++k) {
            const double a = 0.5 * pi * k / arcN;
            outer.push_back({roll * std::sin(a), roll * (1 - std::cos(a))});
        }
        outer.push_back({roll, 0.011});
        outer.push_back({roll, 0.017});
        // Step across the old 17 mm to 22 mm slot so the crown cannot see the hood.
        outer.push_back({0.010, 0.017});
        outer.push_back({0.010, 0.022});
        std::vector<P2> inward(outer.size());
        for (std::size_t i = 0; i < outer.size(); ++i) {
            const P2 d = i == 0 ? span(outer[0], outer[1]) : i + 1 == outer.size() ? span(outer[i - 1], outer[i])
                                                                                   : span(outer[i - 1], outer[i + 1]);
            const double n = std::max(1e-12, plen(d));
            inward[i] = {-d.v / n, d.u / n};
        }
        constexpr double wall = 0.0025;
        std::vector<P2> inner(outer.size());
        for (std::size_t i = 0; i < outer.size(); ++i)
            inner[i] = {outer[i].u + inward[i].u * wall, outer[i].v + inward[i].v * wall};
        // Design rolls inboard across an empty well. Native keeps that roll on the
        // outer wall: +Y on the left, -Y on the right, so it does not enter the roof.
        const Vec lateral{0, presentation == DisplayPresentation::Design ? -sign : sign, 0};
        std::vector<Vec> into(edge.size());
        for (std::size_t i = 0; i < edge.size(); ++i) {
            Vec toward{axle - edge[i].x, 0, 0.35 - edge[i].z};
            into[i] = unit(toward);
        }
        const auto place = [&](std::size_t i, P2 p) { return edge[i] + into[i] * p.u + lateral * p.v; };
        const auto skin = [&](const std::vector<P2>& profile, bool outerSkin) {
            std::vector<std::vector<Vec>> ring(edge.size(), std::vector<Vec>(profile.size()));
            for (std::size_t i = 0; i < edge.size(); ++i)
                for (std::size_t k = 0; k < profile.size(); ++k)
                    ring[i][k] = place(i, profile[k]);
            for (std::size_t i = 0; i + 1 < edge.size(); ++i)
                for (std::size_t k = 0; k + 1 < profile.size(); ++k) {
                    const Vec hint = outerSkin ? ring[i][k] - place(i, inner[k]) : place(i, outer[k]) - ring[i][k];
                    quadFacing(ring[i][k], ring[i + 1][k], ring[i + 1][k + 1], ring[i][k + 1], hint);
                }
            return ring;
        };
        markVisual("arch-lip");
        material(rubber, 14);
        glBegin(DisplayPrimitive::Triangles);
        const auto outerRing = skin(outer, true);
        const auto innerRing = skin(inner, false);
        const std::size_t last = outer.size() - 1;
        for (std::size_t i = 0; i + 1 < edge.size(); ++i) {
            quadFacing(outerRing[i][0], outerRing[i + 1][0], innerRing[i + 1][0], innerRing[i][0], outerRing[i][0] - outerRing[i][1]);
            quadFacing(outerRing[i][last], innerRing[i][last], innerRing[i + 1][last], outerRing[i + 1][last], outerRing[i][last] - outerRing[i][last - 1]);
        }
        for (std::size_t end = 0; end < edge.size(); end += edge.size() - 1) {
            const Vec hint = end == 0 ? edge[0] - edge[1] : edge.back() - edge[edge.size() - 2];
            for (std::size_t k = 0; k + 1 < outer.size(); ++k) {
                if (end == 0)
                    quadFacing(outerRing[0][k], innerRing[0][k], innerRing[0][k + 1], outerRing[0][k + 1], hint);
                else
                    quadFacing(outerRing[end][k], outerRing[end][k + 1], innerRing[end][k + 1], innerRing[end][k], hint);
            }
        }
        orientTriangleBatch();
        glEnd();
        clearVisual();
        // Design has an empty well, so the liner continues inboard to a back wall.
        // Native already has a wheel-well roof and an inner wall. A second layer
        // through that shell is not drawn. The native liner is the short return
        // on the outer opening, closed on itself.
        markVisual("arch-liner");
        material(Color{.042f, .046f, .050f}, 6);
        glBegin(DisplayPrimitive::Triangles);
        const double linerWall = 0.0035;
        const std::vector<P2> linerOuter = emptyWell ? std::vector<P2>{{0.010, 0.022}, {0.014, 0.055}, {0.020, 0.110}, {0.028, 0.175}}
                                                     : std::vector<P2>{{0.010, 0.022}, {0.014, 0.040}};
        std::vector<P2> linerIn(linerOuter.size());
        for (std::size_t i = 0; i < linerOuter.size(); ++i) {
            const P2 d = i == 0 ? span(linerOuter[0], linerOuter[1]) : i + 1 == linerOuter.size() ? span(linerOuter[i - 1], linerOuter[i])
                                                                                                  : span(linerOuter[i - 1], linerOuter[i + 1]);
            const double nrm = std::max(1e-12, plen(d));
            P2 off{-d.v / nrm, d.u / nrm};
            if (off.v < 0)
                off = {off.u * -1, off.v * -1};
            linerIn[i] = {linerOuter[i].u + off.u * linerWall, linerOuter[i].v + off.v * linerWall};
        }
        const auto linerRing = [&](const std::vector<P2>& profile) {
            std::vector<std::vector<Vec>> ring(edge.size(), std::vector<Vec>(profile.size()));
            for (std::size_t i = 0; i < edge.size(); ++i) {
                const std::size_t fromRocker = front ? i : edge.size() - 1 - i;
                const std::size_t fromBumper = edge.size() - 1 - fromRocker;
                for (std::size_t k = 0; k < profile.size(); ++k) {
                    // Behind the shared lip seat, turn both liner ends away
                    // from the tyre into the rocker and bumper.
                    const std::size_t rockerStations = front ? 2 : 3;
                    const double endReturn = fromRocker < rockerStations ? -0.050 : fromBumper < 2 ? 0.050
                                                                                                   : 0.;
                    const double setback = emptyWell && k > 0 ? endReturn * (front ? 1. : -1.) : 0.;
                    ring[i][k] = place(i, profile[k]) + Vec{setback, 0, 0};
                }
            }
            return ring;
        };
        const auto outR = linerRing(linerOuter);
        const auto inR = linerRing(linerIn);
        const std::size_t lastK = linerOuter.size() - 1;
        const std::size_t lastE = edge.size() - 1;
        for (std::size_t i = 0; i + 1 < edge.size(); ++i)
            for (std::size_t k = 0; k + 1 < linerOuter.size(); ++k) {
                const Vec hint = outR[i][k] - inR[i][k];
                quadFacing(outR[i][k], outR[i + 1][k], outR[i + 1][k + 1], outR[i][k + 1], hint);
                quadFacing(inR[i][k], inR[i][k + 1], inR[i + 1][k + 1], inR[i + 1][k], hint * -1);
            }
        for (std::size_t i = 0; i + 1 < edge.size(); ++i)
            quadFacing(outR[i][0], inR[i][0], inR[i + 1][0], outR[i + 1][0], outR[i][0] - outR[i][1]);
        for (std::size_t k = 0; k + 1 < linerOuter.size(); ++k) {
            quadFacing(outR[0][k], inR[0][k], inR[0][k + 1], outR[0][k + 1], edge[0] - edge[1]);
            quadFacing(outR[lastE][k], outR[lastE][k + 1], inR[lastE][k + 1], inR[lastE][k], edge[lastE] - edge[lastE - 1]);
        }
        if (!emptyWell) {
            for (std::size_t i = 0; i + 1 < edge.size(); ++i)
                quadFacing(outR[i][lastK], outR[i + 1][lastK], inR[i + 1][lastK], inR[i][lastK], outR[i][lastK] - outR[i][lastK - 1]);
        } else {
            // The inner sheet is the outer sheet translated by the real thickness, so the
            // back-wall corner cannot cross itself. The 0.34 m lower edge
            // follows the opening and turns down at the bumper before meeting
            // the end cap. The inboard wall clears 0.25 rad of front steer.
            const double wallY = sign * 0.655;
            const double taperStart = edge[front ? lastE - 4 : 4].x;
            const double taperEnd = edge[front ? lastE - 1 : 1].x;
            std::vector<Vec> topO(edge.size()), topI(edge.size()), botO(edge.size()), botI(edge.size());
            for (std::size_t i = 0; i < edge.size(); ++i) {
                const Vec outerEnd = outR[i][lastK];
                const Vec thick = inR[i][lastK] - outerEnd;
                const double zTop = outerEnd.z;
                const double bumperTaper = std::clamp((edge[i].x - taperStart) / (taperEnd - taperStart), 0., 1.);
                const double zBot = std::min(0.34 - 0.035 * bumperTaper, zTop - 0.012);
                topO[i] = {edge[i].x, wallY, zTop};
                botO[i] = {edge[i].x, wallY, zBot};
                topI[i] = topO[i] + thick;
                botI[i] = botO[i] + thick;
            }
            const Vec wallHint{0, -sign, 0};
            for (std::size_t i = 0; i + 1 < edge.size(); ++i) {
                quadFacing(outR[i][lastK], outR[i + 1][lastK], topO[i + 1], topO[i], wallHint);
                quadFacing(inR[i][lastK], topI[i], topI[i + 1], inR[i + 1][lastK], wallHint * -1);
                quadFacing(topO[i], topO[i + 1], botO[i + 1], botO[i], wallHint);
                quadFacing(topI[i], botI[i], botI[i + 1], topI[i + 1], wallHint * -1);
                quadFacing(botO[i], botI[i], botI[i + 1], botO[i + 1], Vec{0, 0, -1});
            }
            quadFacing(outR[0][lastK], topO[0], topI[0], inR[0][lastK], edge[0] - edge[1]);
            quadFacing(topO[0], botO[0], botI[0], topI[0], edge[0] - edge[1]);
            quadFacing(outR[lastE][lastK], inR[lastE][lastK], topI[lastE], topO[lastE], edge[lastE] - edge[lastE - 1]);
            quadFacing(topO[lastE], topI[lastE], botI[lastE], botO[lastE], edge[lastE] - edge[lastE - 1]);
        }
        orientTriangleBatch();
        glEnd();
        clearVisual();
    }
    // Visual trial, not a measured production gap. The pane sits this far inside the
    // shell along the outward normal; the tangent clearance is the seal slot.
    static constexpr double glassInset = 0.007;
    static constexpr double glassThickness = 0.004;
    static constexpr double glassClearance = 0.0035;
    static constexpr double glassFrit = 0.006;
    struct OpeningVertex {
        int i = 0, j = 0;
        double x = 0, t = 0;
        Vec surface, normal, inward;
        Vec paneOuter, fritInner, paneOuterDeep, fritInnerDeep;
        Vec edgeIn{};
        Vec opening{};
        double miter = 1;
        int ci = 0, cj = 0;
        char role = 'S';
        bool grid = true;
        bool bevelEdge = false;
        bool wallEdge = false;
        bool upperArcEdge = false;
        Vec shellOuter{};
    };
    using GridIndex = std::pair<int, int>;
    using GridEdge = std::pair<GridIndex, GridIndex>;
    static GridEdge gridEdge(GridIndex a, GridIndex b) {
        return a < b ? GridEdge{a, b} : GridEdge{b, a};
    }
    struct RoundedOpening {
        GridIndex before, corner, after;
        GridIndex cell;
        Vec paintCorner, linerCorner;
        std::vector<OpeningVertex> arc;
    };
    struct WindowGeometry {
        std::vector<std::vector<OpeningVertex>> loops;
        std::vector<RoundedOpening> rounds;
        std::map<GridIndex, OpeningVertex> grid;
        std::map<GridEdge, OpeningVertex> splits;
    };
    WindowGeometry windows;
    static constexpr double pillarThickness = .004;
    static constexpr double windowBevel = .0006;
    static constexpr double windowReturnDraft = .001;
    struct WindowPoint {
        Vec p, n;
    };
    static std::array<GridIndex, 4> windowCell(int i, int j) {
        return {{{i, j}, {i + 1, j}, {i + 1, j + 1}, {i, j + 1}}};
    }
    bool splitWindowCell(const std::array<GridIndex, 4>& cell) const {
        for (std::size_t k = 0; k < cell.size(); ++k)
            if (windows.splits.contains(gridEdge(cell[k], cell[(k + 1) % cell.size()])))
                return true;
        return false;
    }
    WindowPoint windowStation(const OpeningVertex& v, bool inner) const {
        return inner ? WindowPoint{v.opening - v.normal * pillarThickness - v.inward * (v.miter * windowReturnDraft), v.normal * -1} : WindowPoint{v.shellOuter, v.normal};
    }
    WindowPoint windowGridStation(const std::vector<double>& xs, const std::vector<double>& ts, GridIndex at, bool inner) const {
        const auto found = windows.grid.find(at);
        if (found != windows.grid.end())
            return windowStation(found->second, inner);
        const auto [i, j] = at;
        const Vec p = bandPoint(xs, ts, i, j), n = stationNormal(xs[i], ts[j]);
        for (const auto& corner : windows.rounds)
            if (corner.corner == at) {
                const Vec arcNormal = corner.arc.front().normal;
                return inner ? WindowPoint{corner.linerCorner, arcNormal * -1} : WindowPoint{corner.paintCorner, n};
            }
        return inner ? WindowPoint{p - n * pillarThickness, n * -1} : WindowPoint{p, n};
    }
    std::vector<WindowPoint> windowPanel(const std::vector<double>& xs, const std::vector<double>& ts,
                                         const std::array<GridIndex, 4>& cell, bool inner) const {
        std::vector<WindowPoint> polygon;
        for (std::size_t k = 0; k < cell.size(); ++k) {
            polygon.push_back(windowGridStation(xs, ts, cell[k], inner));
            const auto split = windows.splits.find(gridEdge(cell[k], cell[(k + 1) % cell.size()]));
            if (split != windows.splits.end())
                polygon.push_back(windowStation(split->second, inner));
        }
        return polygon;
    }
    void emitWindowFan(const std::vector<WindowPoint>& polygon) {
        WindowPoint center{};
        for (const auto& v : polygon) {
            center.p = center.p + v.p;
            center.n = center.n + v.n;
        }
        center.p = center.p * (1. / polygon.size());
        center.n = unit(center.n);
        for (std::size_t i = 0; i < polygon.size(); ++i) {
            const auto& a = polygon[i];
            const auto& b = polygon[(i + 1) % polygon.size()];
            emitDesignTriangle(center.p, a.p, b.p, center.n, a.n, b.n);
        }
    }
    void emitRoundedWindowPanel(const std::vector<double>& xs, const std::vector<double>& ts, const RoundedOpening& corner, bool inner) {
        const auto root = windowGridStation(xs, ts, corner.corner, inner);
        for (std::size_t i = 1; i < corner.arc.size(); ++i) {
            const auto a = windowStation(corner.arc[i - 1], inner);
            const auto b = windowStation(corner.arc[i], inner);
            emitDesignTriangle(root.p, a.p, b.p, root.n, a.n, b.n);
        }
    }
    void emitOuterWindowProfile(const std::vector<double>& xs, const std::vector<double>& ts, const std::vector<std::vector<WindowPoint>>& splitTop) {
        for (const auto& cell : splitTop)
            emitWindowFan(cell);
        for (const auto& corner : windows.rounds)
            emitRoundedWindowPanel(xs, ts, corner, false);
        for (const auto& loop : windows.loops)
            for (std::size_t i = 0; i < loop.size(); ++i) {
                const auto& a = loop[i];
                const auto& b = loop[(i + 1) % loop.size()];
                const Vec hint = a.normal + b.normal + a.inward + b.inward;
                quadFacing(a.shellOuter, b.shellOuter, b.opening, a.opening, hint);
            }
    }
    void emitInnerWindowProfile(const std::vector<double>& xs, const std::vector<double>& ts) {
        const auto key = [](Vec p) { return std::tuple{p.x, p.y, p.z}; };
        using Position = decltype(key(Vec{}));
        struct LinerEdge {
            WindowPoint a, b;
            int uses = 0;
        };
        std::map<std::pair<Position, Position>, LinerEdge> edges;
        const auto addEdge = [&](WindowPoint a, WindowPoint b) {
            const auto first = key(a.p), second = key(b.p);
            auto& edge = first < second ? edges[{first, second}] : edges[{second, first}];
            edge = {a, b, edge.uses + 1};
        };
        glBegin(DisplayPrimitive::Triangles);
        for (int i = 0; i + 1 < static_cast<int>(xs.size()); ++i)
            for (int j = 0; j + 1 < static_cast<int>(ts.size()); ++j) {
                if (!innerPillarCell(xs, ts, i, j))
                    continue;
                const auto panel = windowPanel(xs, ts, windowCell(i, j), true);
                emitWindowFan(panel);
                for (std::size_t k = 0; k < panel.size(); ++k)
                    addEdge(panel[k], panel[(k + 1) % panel.size()]);
            }
        for (const auto& corner : windows.rounds) {
            emitRoundedWindowPanel(xs, ts, corner, true);
            auto prev = windowGridStation(xs, ts, corner.corner, true);
            for (const auto& station : corner.arc) {
                const auto next = windowStation(station, true);
                addEdge(prev, next);
                prev = next;
            }
            addEdge(prev, windowGridStation(xs, ts, corner.corner, true));
        }
        // The liner ends beneath the surrounding skin in a folded free edge.
        const auto fold = [](WindowPoint v) { return v.p + v.n * .001; };
        for (const auto& loop : windows.loops)
            for (std::size_t i = 0; i < loop.size(); ++i) {
                const auto& a = loop[i];
                const auto& b = loop[(i + 1) % loop.size()];
                if (!a.wallEdge)
                    continue;
                const auto baseA = windowStation(a, true), baseB = windowStation(b, true);
                quadFacing(a.opening, b.opening, baseB.p, baseA.p, a.inward + b.inward);
                addEdge(baseA, baseB);
                if (!loop[(i + loop.size() - 1) % loop.size()].wallEdge)
                    triFacing(a.opening, baseA.p, fold(baseA), a.inward);
                if (!b.wallEdge)
                    triFacing(b.opening, fold(baseB), baseB.p, b.inward);
            }
        for (const auto& [keyPair, edge] : edges) {
            if (edge.uses != 1)
                continue;
            const Vec hint = cross(edge.b.p - edge.a.p, edge.a.n + edge.b.n) * -1;
            quadFacing(edge.a.p, edge.b.p, fold(edge.b), fold(edge.a), hint);
        }
        orientTriangleBatch();
        glEnd();
    }
    bool innerPillarCell(const std::vector<double>& xs, const std::vector<double>& ts, int i, int j) const {
        if (designTopRegion(xs, ts, i, j) != 0)
            return false;
        // Continue the inner skin beneath the adjoining roof rail and cowl.
        for (int ci = std::max(0, i - 1); ci <= i + 1 && ci + 1 < static_cast<int>(xs.size()); ++ci)
            for (int cj = std::max(0, j - 1); cj <= j + 1 && cj + 1 < static_cast<int>(ts.size()); ++cj)
                if (aPillarCell(xs[ci], xs[ci + 1], ts[cj], ts[cj + 1]))
                    return true;
        return false;
    }
    std::vector<OpeningVertex> roundUpperOpening(const OpeningVertex& p, const OpeningVertex& q, const OpeningVertex& r) const {
        const Vec u = unit(q.surface - p.surface), v = unit(r.surface - q.surface);
        const double theta = std::acos(std::clamp(dot(u, v), -1., 1.));
        const double setback = .45 * std::min(std::sqrt(dot(q.surface - p.surface, q.surface - p.surface)),
                                              std::sqrt(dot(r.surface - q.surface, r.surface - q.surface)));
        const double radius = setback / std::tan(theta * .5);
        const Vec axis = unit(cross(u, v));
        const Vec start = q.surface - u * setback, finish = q.surface + v * setback;
        const Vec radial = cross(u, axis) * radius;
        const Vec center = start - radial;
        const Vec tangent = cross(axis, radial);
        constexpr int segments = 24;
        std::vector<OpeningVertex> arc;
        arc.reserve(segments + 1);
        for (int i = 0; i <= segments; ++i) {
            const double a = theta * i / segments;
            OpeningVertex station = q;
            station.grid = false;
            station.surface = i == 0 ? start : i == segments ? finish
                                                             : center + radial * std::cos(a) + tangent * std::sin(a);
            station.opening = station.surface;
            // Interpolate the grid coordinates in the plane of the two real edges.
            const Vec d = station.surface - q.surface;
            const double uv = dot(u, v);
            const double alongU = (dot(d, u) - uv * dot(d, v)) / (1 - uv * uv);
            const double alongV = (dot(d, v) - uv * dot(d, u)) / (1 - uv * uv);
            const double aIn = alongU / std::sqrt(dot(q.surface - p.surface, q.surface - p.surface));
            const double aOut = alongV / std::sqrt(dot(r.surface - q.surface, r.surface - q.surface));
            station.x += aIn * (q.x - p.x) + aOut * (r.x - q.x);
            station.t += aIn * (q.t - p.t) + aOut * (r.t - q.t);
            station.normal = dot(axis, q.normal) > 0 ? axis : axis * -1;
            station.inward = unit(center - station.surface);
            station.edgeIn = station.inward;
            station.bevelEdge = i < segments || q.bevelEdge;
            station.wallEdge = i < segments || q.wallEdge;
            station.upperArcEdge = i < segments;
            station.role = i < segments ? 'A' : q.role;
            arc.push_back(station);
        }
        return arc;
    }
    void finishWindowLoop(std::vector<OpeningVertex>& loop, const std::vector<double>& xs, const std::vector<double>& ts, WindowGeometry& result) const {
        std::vector<OpeningVertex> rounded;
        std::map<std::size_t, RoundedOpening> rounds;
        for (std::size_t i = 0; i < loop.size(); ++i) {
            const auto& p = loop[(i + loop.size() - 1) % loop.size()];
            const auto& q = loop[i];
            const auto& r = loop[(i + 1) % loop.size()];
            // The aft outboard corner of the windshield, at the roof/A-pillar join.
            if (std::abs(xs[q.i] - .36) > 1e-9 || std::abs(std::abs(ts[q.j]) - .73) > 1e-9 ||
                p.bevelEdge == q.bevelEdge) {
                rounded.push_back(q);
                continue;
            }
            auto arc = roundUpperOpening(p, q, r);
            const Vec startIn = arc.front().inward, endIn = arc.back().inward;
            const Vec miter = (startIn + endIn) * (1. / (1. + dot(startIn, endIn)));
            const Vec paintCorner = q.surface + (arc.front().normal - miter) * windowBevel;
            const Vec linerCorner = q.surface - arc.front().normal * pillarThickness - miter * windowReturnDraft;
            rounds.emplace(rounded.size(), RoundedOpening{{p.i, p.j}, {q.i, q.j}, {r.i, r.j}, {q.ci, q.cj}, paintCorner, linerCorner, {}});
            rounded.insert(rounded.end(), arc.begin(), arc.end());
        }
        rebuildOpeningRails(rounded);
        for (auto& v : rounded)
            v.bevelEdge = v.bevelEdge || v.wallEdge;
        for (std::size_t i = 0; i < rounded.size(); ++i) {
            auto& v = rounded[i];
            const auto& p = rounded[(i + rounded.size() - 1) % rounded.size()];
            const auto& next = rounded[(i + 1) % rounded.size()];
            v.shellOuter = v.opening;
            if (p.bevelEdge || v.bevelEdge) {
                Vec across = v.inward;
                if (v.grid) {
                    const auto intoGlass = [&](Vec chord) {
                        const Vec direction = unit(cross(v.normal, chord));
                        return dot(direction, v.inward) >= 0 ? direction : direction * -1;
                    };
                    const Vec before = intoGlass(v.opening - p.opening), after = intoGlass(next.opening - v.opening);
                    across = (before + after) * (1. / (1. + dot(before, after)));
                }
                v.shellOuter = v.opening + (v.normal - across) * windowBevel;
            }
            if (v.grid)
                result.grid.insert_or_assign(GridIndex{v.i, v.j}, v);
        }
        for (auto& [start, corner] : rounds) {
            auto end = start + 1;
            while (end < rounded.size() && !rounded[end].grid)
                ++end;
            corner.arc.assign(rounded.begin() + start, rounded.begin() + end);
            result.splits.emplace(gridEdge(corner.before, corner.corner), corner.arc.front());
            result.splits.emplace(gridEdge(corner.corner, corner.after), corner.arc.back());
            result.rounds.push_back(std::move(corner));
        }
        loop = std::move(rounded);
    }
    Vec openingRail(const OpeningVertex& v, double pull, double depth) const {
        return v.surface + v.inward * (pull * v.miter) - v.normal * depth;
    }
    // Boundary of the design glass cells, in the shell opening's connected order.
    // The same grid is the reviewed  opening: glass and shell meet on these vertices
    // before the pane is pulled in along the normal.
    WindowGeometry glassOpenings() const {
        std::vector<double> xs, ts;
        designSamples(xs, ts);
        const int nx = static_cast<int>(xs.size()), ny = static_cast<int>(ts.size());
        const auto glassCell = [&](int i, int j) { return designTopRegion(xs, ts, i, j) == 1; };
        const auto vid = [ny](int i, int j) { return i * ny + j; };
        struct Edge {
            int to, ci, cj;
        };
        std::map<int, std::vector<Edge>> next;
        const auto add = [&](int i0, int j0, int i1, int j1, int ci, int cj) { next[vid(i0, j0)].push_back({vid(i1, j1), ci, cj}); };
        for (int i = 0; i < nx - 1; ++i)
            for (int j = 0; j < ny - 1; ++j) {
                if (!glassCell(i, j))
                    continue;
                if (!glassCell(i, j - 1))
                    add(i, j, i + 1, j, i, j);
                if (!glassCell(i, j + 1))
                    add(i + 1, j + 1, i, j + 1, i, j);
                if (!glassCell(i - 1, j))
                    add(i, j + 1, i, j, i, j);
                if (!glassCell(i + 1, j))
                    add(i + 1, j, i + 1, j + 1, i, j);
            }
        const auto ijOf = [ny](int id) { return std::pair{id / ny, id % ny}; };
        std::set<std::pair<int, int>> used;
        struct Step {
            int id, ci, cj;
        };
        std::vector<std::vector<Step>> walks;
        for (const auto& item : next)
            for (const auto& edge : item.second) {
                if (used.count({item.first, edge.to}))
                    continue;
                std::vector<Step> walk;
                int cur = item.first, incoming = -1, guard = 0;
                while (guard++ < static_cast<int>(next.size()) * 4 + 8) {
                    const auto found = next.find(cur);
                    if (found == next.end())
                        break;
                    int pick = -1;
                    double best = -1e300;
                    for (int e = 0; e < static_cast<int>(found->second.size()); ++e) {
                        const auto& candidate = found->second[e];
                        if (used.count({cur, candidate.to}))
                            continue;
                        double score = 0;
                        if (incoming >= 0) {
                            const auto prev = ijOf(incoming), here = ijOf(cur), nxt = ijOf(candidate.to);
                            const double dx0 = xs[here.first] - xs[prev.first], dt0 = ts[here.second] - ts[prev.second];
                            const double dx1 = xs[nxt.first] - xs[here.first], dt1 = ts[nxt.second] - ts[here.second];
                            score = dx0 * dt1 - dt0 * dx1;
                        }
                        if (pick < 0 || score > best) {
                            best = score;
                            pick = e;
                        }
                    }
                    if (pick < 0)
                        break;
                    const auto chosen = found->second[pick];
                    used.insert({cur, chosen.to});
                    walk.push_back({cur, chosen.ci, chosen.cj});
                    incoming = cur;
                    cur = chosen.to;
                    if (cur == item.first)
                        break;
                }
                if (cur == item.first && walk.size() >= 3)
                    walks.push_back(std::move(walk));
            }
        const auto roleFor = [](double x0, double t0, double x1, double t1) {
            const double mx = (x0 + x1) * .5, mt = std::abs((t0 + t1) * .5);
            const double dx = std::abs(x1 - x0), dt = std::abs(t1 - t0);
            if (std::abs(mx + .25) < .06 && dt >= dx)
                return 'B';
            if (mx > .30 && mx < 1.00 && mt > .60 && mt < .90 && dx >= dt)
                return 'A';
            if (mx > .35 && mx < .60 && mt > .78 && dt > dx)
                return 'A';
            if (mx < -.75 && mx > -1.75 && mt > .62 && mt < .86 && dx >= dt)
                return 'C';
            if (mx < -1.00 && mx > -1.30 && mt > .78 && dt > dx)
                return 'C';
            return 'S';
        };
        WindowGeometry result;
        for (const auto& walk : walks) {
            const int n = static_cast<int>(walk.size());
            std::vector<OpeningVertex> loop(n);
            for (int k = 0; k < n; ++k) {
                const auto here = ijOf(walk[k].id);
                const auto ahead = ijOf(walk[(k + 1) % n].id);
                OpeningVertex v;
                v.i = here.first;
                v.j = here.second;
                v.x = xs[v.i];
                v.t = stationT(xs[v.i], ts[v.j]);
                v.surface = bandPoint(xs, ts, v.i, v.j);
                v.opening = v.surface;
                v.normal = stationNormal(xs[v.i], ts[v.j]);
                // Average every glass cell that owns this vertex. A walk cell on the
                // far side of a shared edge points the rail out of the opening.
                Vec sum{};
                int owners = 0;
                for (int ci = v.i - 1; ci <= v.i; ++ci)
                    for (int cj = v.j - 1; cj <= v.j; ++cj) {
                        if (!glassCell(ci, cj))
                            continue;
                        const double cx = (xs[ci] + xs[ci + 1]) * .5, ct = cellMappedT(cx, ts[cj], ts[cj + 1]);
                        Vec d = stationTop(cx, ct) - v.surface;
                        d = d - v.normal * dot(d, v.normal);
                        if (dot(d, d) < 1e-12)
                            continue;
                        sum = sum + unit(d);
                        ++owners;
                    }
                if (owners == 0 || dot(sum, sum) < 1e-8)
                    sum = cross(v.normal, Vec{1, 0, 0});
                v.inward = unit(sum);
                // Offset each incident edge toward its own glass cell, then weld the
                // corner at the average of those points. A unit bisector at a reflex
                // corner throws the rail across the opening and folds the band.
                const auto edgeOffset = [&](int ci, int cj, double pull) {
                    const double cx = (xs[ci] + xs[ci + 1]) * .5, ct = cellMappedT(cx, ts[cj], ts[cj + 1]);
                    Vec d = stationTop(cx, ct) - v.surface;
                    d = d - v.normal * dot(d, v.normal);
                    const double span = std::sqrt(dot(d, d));
                    if (span < 1e-9)
                        return v.surface;
                    const double use = std::min(pull, .42 * span);
                    return v.surface + d * (use / span);
                };
                Vec outerSum{}, innerSum{};
                int edgeCount = 0;
                const auto consider = [&](int ci, int cj) {
                    if (!glassCell(ci, cj))
                        return;
                    outerSum = outerSum + edgeOffset(ci, cj, glassClearance);
                    innerSum = innerSum + edgeOffset(ci, cj, glassClearance + glassFrit);
                    ++edgeCount;
                };
                consider(walk[k].ci, walk[k].cj);
                consider(walk[(k + n - 1) % n].ci, walk[(k + n - 1) % n].cj);
                if (edgeCount == 0) {
                    outerSum = v.surface + v.inward * glassClearance;
                    innerSum = v.surface + v.inward * (glassClearance + glassFrit);
                    edgeCount = 1;
                }
                v.miter = 1;
                const Vec pane = outerSum * (1. / edgeCount);
                const Vec frit = innerSum * (1. / edgeCount);
                Vec shift = frit - v.surface;
                shift = shift - v.normal * dot(shift, v.normal);
                if (dot(shift, shift) > 1e-12)
                    v.inward = unit(shift);
                v.paneOuter = pane - v.normal * glassInset;
                v.fritInner = frit - v.normal * glassInset;
                v.paneOuterDeep = v.paneOuter - v.normal * glassThickness;
                v.fritInnerDeep = v.fritInner - v.normal * glassThickness;
                v.ci = walk[k].ci;
                v.cj = walk[k].cj;
                {
                    const double cx = (xs[v.ci] + xs[v.ci + 1]) * .5, ct = cellMappedT(cx, ts[v.cj], ts[v.cj + 1]);
                    Vec d = stationTop(cx, ct) - v.surface;
                    d = d - v.normal * dot(d, v.normal);
                    v.edgeIn = dot(d, d) < 1e-12 ? v.inward : unit(d);
                }
                v.role = roleFor(v.x, v.t, xs[ahead.first], stationT(xs[ahead.first], ts[ahead.second]));
                const int pi = v.i == ahead.first ? 2 * v.i - v.ci - 1 : v.ci;
                const int pj = v.j == ahead.second ? 2 * v.j - v.cj - 1 : v.cj;
                if (designTopRegion(xs, ts, pi, pj) == 0) {
                    v.bevelEdge = aPillarCell(xs[pi], xs[pi + 1], ts[pj], ts[pj + 1]);
                    v.wallEdge = innerPillarCell(xs, ts, pi, pj);
                }
                loop[k] = v;
            }
            finishWindowLoop(loop, xs, ts, result);
            result.loops.push_back(std::move(loop));
        }
        return result;
    }
    void designGlassPane() {
        part(std::string(designSurfaceIdentity(designCurve)) + "/glass");
        materialSolid = 1;
        material(Color{.09f, .16f, .21f, .90f}, 80);
        windows = glassOpenings();
        const auto& boundary = windows.grid;
        std::vector<double> xs, ts;
        designSamples(xs, ts);
        const int nx = static_cast<int>(xs.size()), ny = static_cast<int>(ts.size());
        const auto glassCell = [&](int i, int j) { return designTopRegion(xs, ts, i, j) == 1; };
        const auto faceNormal = [&](int i, int j, bool inner) {
            const auto found = boundary.find({i, j});
            const Vec n = found == boundary.end() ? stationNormal(xs[i], ts[j]) : found->second.normal;
            return inner ? n * -1 : n;
        };
        // Interior samples stay on the inset surface. Boundary samples follow the
        // frit rail. The 22 mm edge cell cannot keep both, so the next interior
        // row moves with the rail and the sheet stays one ordered face.
        std::map<std::pair<int, int>, Vec> outer, inner;
        const auto ensure = [&](int i, int j) {
            const auto key = std::pair{i, j};
            if (outer.count(key))
                return;
            const auto found = boundary.find(key);
            if (found != boundary.end()) {
                outer[key] = found->second.fritInner;
                inner[key] = found->second.fritInnerDeep;
                return;
            }
            const Vec p = stationTop(xs[i], ts[j]);
            const Vec n = stationNormal(xs[i], ts[j]);
            outer[key] = p - n * glassInset;
            inner[key] = p - n * (glassInset + glassThickness);
        };
        for (int i = 0; i + 1 < nx; ++i)
            for (int j = 0; j + 1 < ny; ++j) {
                if (!glassCell(i, j))
                    continue;
                ensure(i, j);
                ensure(i + 1, j);
                ensure(i + 1, j + 1);
                ensure(i, j + 1);
            }
        const auto tangentGap = [](Vec a, Vec b, Vec n) {
            Vec d = b - a;
            d = d - n * dot(d, n);
            return std::sqrt(dot(d, d));
        };
        for (int pass = 0; pass < 6; ++pass) {
            for (int i = 0; i + 1 < nx; ++i)
                for (int j = 0; j + 1 < ny; ++j) {
                    if (!glassCell(i, j))
                        continue;
                    const int ci[4]{i, i + 1, i + 1, i};
                    const int cj[4]{j, j, j + 1, j + 1};
                    for (int e = 0; e < 4; ++e) {
                        const int i0 = ci[e], j0 = cj[e], i1 = ci[(e + 1) % 4], j1 = cj[(e + 1) % 4];
                        const bool b0 = boundary.count({i0, j0}), b1 = boundary.count({i1, j1});
                        if (b0 == b1)
                            continue;
                        const int ib = b0 ? i0 : i1, jb = b0 ? j0 : j1;
                        const int ii = b0 ? i1 : i0, ji = b0 ? j1 : j0;
                        if (boundary.count({ii, ji}))
                            continue;
                        const Vec n = stationNormal(xs[ii], ts[ji]);
                        const double gap = tangentGap(outer[{ib, jb}], outer[{ii, ji}], n);
                        if (gap >= .006)
                            continue;
                        Vec away = outer[{ii, ji}] - outer[{ib, jb}];
                        away = away - n * dot(away, n);
                        if (dot(away, away) < 1e-12)
                            away = stationTop(xs[ii], ts[ji]) - boundary.at({ib, jb}).surface;
                        away = unit(away - n * dot(away, n));
                        const double push = .006 - gap + .001;
                        outer[{ii, ji}] = outer[{ii, ji}] + away * push;
                        inner[{ii, ji}] = inner[{ii, ji}] + away * push;
                    }
                }
        }
        for (const bool useInner : {false, true}) {
            glBegin(DisplayPrimitive::Triangles);
            for (int i = 0; i + 1 < nx; ++i)
                for (int j = 0; j + 1 < ny; ++j) {
                    if (!glassCell(i, j))
                        continue;
                    const auto& sheet = useInner ? inner : outer;
                    const auto rounded = std::find_if(windows.rounds.begin(), windows.rounds.end(),
                                                      [&](const auto& corner) { return corner.cell == GridIndex{i, j}; });
                    if (rounded != windows.rounds.end()) {
                        const auto cell = windowCell(i, j);
                        std::vector<WindowPoint> pane;
                        for (std::size_t k = 0; k < cell.size(); ++k) {
                            const auto id = cell[k];
                            if (id != rounded->corner) {
                                pane.push_back({sheet.at(id), faceNormal(id.first, id.second, useInner)});
                                continue;
                            }
                            const auto& arc = rounded->arc;
                            const bool forward = cell[(k + cell.size() - 1) % cell.size()] == rounded->before;
                            for (std::size_t at = 0; at < arc.size(); ++at) {
                                const auto& v = arc[forward ? at : arc.size() - 1 - at];
                                pane.push_back({useInner ? v.fritInnerDeep : v.fritInner, v.normal * (useInner ? -1 : 1)});
                            }
                        }
                        emitWindowFan(pane);
                        continue;
                    }
                    const Vec a = sheet.at({i, j}), b = sheet.at({i + 1, j}), c = sheet.at({i + 1, j + 1}), d = sheet.at({i, j + 1});
                    const Vec na = faceNormal(i, j, useInner), nb = faceNormal(i + 1, j, useInner);
                    const Vec nc = faceNormal(i + 1, j + 1, useInner), nd = faceNormal(i, j + 1, useInner);
                    emitDesignTriangle(a, b, c, na, nb, nc);
                    emitDesignTriangle(a, c, d, na, nc, nd);
                }
            glEnd();
            if (!packet.empty() && packet.back().vertices.empty())
                packet.pop_back();
        }
    }
    void emitSectionSweep(const std::vector<std::array<Vec, 4>>& section, bool closed) {
        if (section.size() < 2)
            return;
        const auto centroid = [](const std::array<Vec, 4>& s) { return (s[0] + s[1] + s[2] + s[3]) * .25; };
        const int n = static_cast<int>(section.size());
        const int last = closed ? n : n - 1;
        for (int i = 0; i < last; ++i) {
            const int j = (i + 1) % n;
            const Vec mid = (centroid(section[i]) + centroid(section[j])) * .5;
            for (int k = 0; k < 4; ++k) {
                const int k2 = (k + 1) % 4;
                const Vec a = section[i][k], b = section[j][k], c = section[j][k2], d = section[i][k2];
                quadFacing(a, b, c, d, (a + b + c + d) * .25 - mid);
            }
        }
    }
    void emitClosedRingSweep(const std::vector<std::array<Vec, 4>>& rings) {
        if (rings.size() < 3)
            return;
        const int n = static_cast<int>(rings.size());
        for (int i = 0; i < n; ++i) {
            const auto& a = rings[i];
            const auto& b = rings[(i + 1) % n];
            const Vec mid = (a[0] + a[1] + a[2] + a[3] + b[0] + b[1] + b[2] + b[3]) * .125;
            for (int k = 0; k < 4; ++k) {
                const int k2 = (k + 1) % 4;
                const Vec p = a[k], q = b[k], r = b[k2], s = a[k2];
                const Vec face = (p + q + r + s) * .25;
                // Split on the shorter diagonal so a reversed opening walk cannot
                // fold the long side-glass leading edge through the opposite wall.
                const Vec pr = r - p, qs = s - q;
                if (dot(qs, qs) + 1e-16 < dot(pr, pr))
                    quadFacing(q, r, s, p, face - mid);
                else
                    quadFacing(p, q, r, s, face - mid);
            }
        }
    }
    void emitOpenRingSweep(const std::vector<std::array<Vec, 4>>& rings) {
        if (rings.size() < 2)
            return;
        const int n = static_cast<int>(rings.size());
        for (int i = 0; i + 1 < n; ++i) {
            const auto& a = rings[i];
            const auto& b = rings[i + 1];
            const Vec mid = (a[0] + a[1] + a[2] + a[3] + b[0] + b[1] + b[2] + b[3]) * .125;
            for (int k = 0; k < 4; ++k) {
                const int k2 = (k + 1) % 4;
                const Vec p = a[k], q = b[k], r = b[k2], s = a[k2];
                quadFacing(p, q, r, s, (p + q + r + s) * .25 - mid);
            }
        }
        const auto cap = [&](const std::array<Vec, 4>& ring, Vec outward) {
            quadFacing(ring[0], ring[1], ring[2], ring[3], outward);
        };
        const Vec startOut = (rings[0][0] + rings[0][1] + rings[0][2] + rings[0][3]) * .25 - (rings[1][0] + rings[1][1] + rings[1][2] + rings[1][3]) * .25;
        const Vec endOut = (rings[n - 1][0] + rings[n - 1][1] + rings[n - 1][2] + rings[n - 1][3]) * .25 - (rings[n - 2][0] + rings[n - 2][1] + rings[n - 2][2] + rings[n - 2][3]) * .25;
        cap(rings.front(), startOut);
        cap(rings.back(), endOut);
    }
    struct CloseoutFrame {
        Vec origin, normal, inward, tangent;
        double pull = 1;
    };
    Vec openingHint(const OpeningVertex& a, const OpeningVertex& b, double s) const {
        Vec hint = a.edgeIn;
        if (dot(hint, hint) < 1e-12)
            hint = a.inward * (1. - s) + b.inward * s;
        if (dot(hint, hint) < 1e-12)
            hint = cross(a.normal, b.surface - a.surface);
        return hint;
    }
    CloseoutFrame frameOnEdge(const OpeningVertex& a, const OpeningVertex& b, double s) const {
        CloseoutFrame f;
        const double x = a.x * (1. - s) + b.x * s, t = a.t * (1. - s) + b.t * s;
        f.origin = designTop(designCurve, x, t);
        f.normal = designTopNormal(x, t);
        f.tangent = b.surface - a.surface;
        if (dot(f.tangent, f.tangent) < 1e-16)
            f.tangent = b.paneOuter - a.paneOuter;
        f.tangent = unit(f.tangent);
        f.inward = cross(f.normal, f.tangent);
        f.inward = f.inward - f.normal * dot(f.inward, f.normal);
        if (dot(f.inward, f.inward) < 1e-16)
            f.inward = openingHint(a, b, s);
        f.inward = unit(f.inward);
        if (dot(f.inward, openingHint(a, b, s)) < 0)
            f.inward = f.inward * -1;
        f.pull = 1;
        return f;
    }
    CloseoutFrame miterFrame(const CloseoutFrame& incoming, const CloseoutFrame& outgoing, const OpeningVertex& corner) const {
        CloseoutFrame f;
        f.origin = corner.surface;
        f.normal = unit(incoming.normal + outgoing.normal);
        if (dot(f.normal, f.normal) < 1e-12)
            f.normal = corner.normal;
        f.tangent = incoming.tangent + outgoing.tangent;
        if (dot(f.tangent, f.tangent) < 1e-12)
            f.tangent = outgoing.tangent;
        f.tangent = unit(f.tangent);
        f.inward = incoming.inward + outgoing.inward;
        f.inward = f.inward - f.normal * dot(f.inward, f.normal);
        if (dot(f.inward, f.inward) < 1e-12)
            f.inward = cross(f.normal, f.tangent);
        f.inward = unit(f.inward);
        if (dot(f.inward, incoming.inward + outgoing.inward) < 0)
            f.inward = f.inward * -1;
        const double align = std::max(dot(f.inward, incoming.inward), dot(f.inward, outgoing.inward));
        // Keep the band width through an ordinary corner. A sharp turn shortens
        // the miter instead of letting the offset section cross itself.
        f.pull = align > .58 ? 1. / align : 1.;
        if (f.pull > 1.65)
            f.pull = 1.;
        return f;
    }
    OpeningVertex stationOnEdge(const OpeningVertex& a, const OpeningVertex& b, double s, const CloseoutFrame& frame) const {
        OpeningVertex v = a;
        const auto lerp = [s](Vec p, Vec q) { return p * (1. - s) + q * s; };
        v.x = a.x * (1. - s) + b.x * s;
        v.t = a.t * (1. - s) + b.t * s;
        v.opening = lerp(a.opening, b.opening);
        v.shellOuter = lerp(a.shellOuter, b.shellOuter);
        // Inserted stations stay on the tessellated opening chord. The analytic
        // frame origin walks off that chord at the B windshield corner.
        v.surface = v.opening;
        v.normal = frame.normal;
        v.inward = frame.inward;
        v.edgeIn = frame.inward;
        v.miter = frame.pull;
        v.paneOuter = lerp(a.paneOuter, b.paneOuter);
        v.fritInner = lerp(a.fritInner, b.fritInner);
        v.paneOuterDeep = lerp(a.paneOuterDeep, b.paneOuterDeep);
        v.fritInnerDeep = lerp(a.fritInnerDeep, b.fritInnerDeep);
        v.role = a.role;
        return v;
    }
    std::vector<OpeningVertex> miterOpening(const std::vector<OpeningVertex>& loop) const {
        const int n = static_cast<int>(loop.size());
        std::vector<OpeningVertex> out;
        out.reserve(static_cast<std::size_t>(n) * 3);
        const auto edgeLength = [](const OpeningVertex& a, const OpeningVertex& b) {
            const Vec d = b.surface - a.surface;
            return std::sqrt(dot(d, d));
        };
        for (int i = 0; i < n; ++i) {
            const auto& prev = loop[(i + n - 1) % n];
            const auto& cur = loop[i];
            const auto& next = loop[(i + 1) % n];
            if (!cur.grid) {
                out.push_back(cur);
                continue;
            }
            const CloseoutFrame incoming = frameOnEdge(prev, cur, 1);
            const CloseoutFrame outgoing = frameOnEdge(cur, next, 0);
            const double turn = std::acos(std::clamp(dot(incoming.tangent, outgoing.tangent), -1., 1.));
            const bool corner = turn > 8. * pi / 180. || prev.role != cur.role;
            if (!corner) {
                OpeningVertex v = cur;
                const CloseoutFrame incomingStraight = frameOnEdge(prev, cur, 1);
                const CloseoutFrame outgoingStraight = frameOnEdge(cur, next, 0);
                v.normal = unit(incomingStraight.normal + outgoingStraight.normal);
                v.inward = unit(incomingStraight.inward + outgoingStraight.inward);
                if (dot(v.inward, outgoingStraight.inward) < 0)
                    v.inward = outgoingStraight.inward;
                v.edgeIn = v.inward;
                v.surface = cur.surface;
                v.miter = 1;
                out.push_back(v);
                continue;
            }
            const double inLen = edgeLength(prev, cur), outLen = edgeLength(cur, next);
            const double pull = std::min(.010, .32 * std::min(inLen, outLen));
            const double inS = inLen > 1e-6 ? std::max(0., 1. - pull / inLen) : 1.;
            const double outS = outLen > 1e-6 ? std::min(1., pull / outLen) : 0.;
            if (inS > 1e-4 && inS < 1. - 1e-4)
                out.push_back(stationOnEdge(prev, cur, inS, frameOnEdge(prev, cur, inS)));
            OpeningVertex miter = cur;
            const CloseoutFrame joint = miterFrame(incoming, outgoing, cur);
            miter.normal = joint.normal;
            miter.inward = joint.inward;
            miter.edgeIn = joint.inward;
            miter.miter = joint.pull;
            miter.role = cur.role != 'S' ? cur.role : prev.role;
            out.push_back(miter);
            if (outS > 1e-4 && outS < 1. - 1e-4) {
                // Blend the miter into the outgoing edge so the thin bead does
                // not fold between the corner section and the next rail.
                const double blendS = outS * .5;
                OpeningVertex blend = stationOnEdge(cur, next, blendS, frameOnEdge(cur, next, blendS));
                blend.role = cur.role;
                // Average the miter into the outgoing rail only when that does
                // not reverse the section. Curve B's A-pillar turn reverses.
                blend.inward = unit(joint.inward + blend.inward);
                blend.normal = unit(joint.normal + blend.normal);
                blend.paneOuter = miter.paneOuter * .5 + blend.paneOuter * .5;
                blend.fritInner = miter.fritInner * .5 + blend.fritInner * .5;
                blend.paneOuterDeep = miter.paneOuterDeep * .5 + blend.paneOuterDeep * .5;
                blend.fritInnerDeep = miter.fritInnerDeep * .5 + blend.fritInnerDeep * .5;
                out.push_back(blend);
                OpeningVertex ahead = stationOnEdge(cur, next, outS, frameOnEdge(cur, next, outS));
                ahead.role = cur.role;
                out.push_back(ahead);
            }
        }
        return out;
    }
    void applyOpeningRail(OpeningVertex& v, Vec inward, double pull) const {
        v.inward = unit(inward);
        v.edgeIn = v.inward;
        v.miter = pull;
        const Vec pane = v.surface + v.inward * (glassClearance * pull);
        const Vec frit = v.surface + v.inward * ((glassClearance + glassFrit) * pull);
        v.paneOuter = pane - v.normal * glassInset;
        v.fritInner = frit - v.normal * glassInset;
        v.paneOuterDeep = v.paneOuter - v.normal * glassThickness;
        v.fritInnerDeep = v.fritInner - v.normal * glassThickness;
    }
    void rebuildOpeningRails(std::vector<OpeningVertex>& loop) const {
        const int n = static_cast<int>(loop.size());
        const std::vector<OpeningVertex> src = loop;
        for (int i = 0; i < n; ++i) {
            const auto& prev = src[(i + n - 1) % n];
            const auto& cur = src[i];
            const auto& next = src[(i + 1) % n];
            if (!cur.grid) {
                applyOpeningRail(loop[i], cur.inward, 1);
                continue;
            }
            const CloseoutFrame incoming = frameOnEdge(prev, cur, 1);
            const CloseoutFrame outgoing = frameOnEdge(cur, next, 0);
            const double turn = std::acos(std::clamp(dot(incoming.tangent, outgoing.tangent), -1., 1.));
            if (turn > 8. * pi / 180.) {
                const CloseoutFrame joint = miterFrame(incoming, outgoing, cur);
                applyOpeningRail(loop[i], joint.inward, joint.pull);
            } else {
                Vec inward = unit(incoming.inward + outgoing.inward);
                if (dot(inward, outgoing.inward) < 0)
                    inward = outgoing.inward;
                applyOpeningRail(loop[i], inward, 1);
            }
        }
    }
    std::array<Vec, 4> sealSection(const OpeningVertex& v) const {
        // Keep the bead inside the opening so the inset face does not cut the shell.
        const Vec lip = v.surface + v.inward * .00075 + v.normal * .00015;
        const Vec lipDeep = v.surface + v.inward * .00075 - v.normal * .0015;
        const Vec meet = v.paneOuter;
        const Vec heel = meet - v.inward * .00055 - v.normal * .0011;
        return {lip, meet, heel, lipDeep};
    }
    std::array<Vec, 4> fritSection(const OpeningVertex& v) const {
        return {v.paneOuter, v.fritInner, v.fritInnerDeep, v.paneOuterDeep};
    }
    std::array<Vec, 4> pillarSection(const OpeningVertex& v, bool atUpperTangent) const {
        const Vec hover = v.normal * .0022;
        const Vec root = v.surface + hover - v.inward * .0012;
        std::array<Vec, 4> section{root, root + v.normal * .0032, root + v.normal * .0032 - v.inward * .0024, root - v.inward * .0024};
        if (atUpperTangent)
            for (auto& point : section)
                point = v.shellOuter + (point - v.shellOuter) * .25;
        return section;
    }
    void emitSealBackReturn(const std::vector<OpeningVertex>& loop, const std::vector<std::array<Vec, 4>>& sealRing) {
        const int n = static_cast<int>(loop.size());
        for (int i = 0; i < n; ++i) {
            const auto& a = loop[i];
            const auto& b = loop[(i + 1) % n];
            // Follow the same mitered stations as the bead. The cabin lip
            // returns to the tessellated opening without a second drop that
            // folds at the corners or cuts the shell.
            constexpr int deep = 3;
            const Vec aDeep = sealRing[i][deep], bDeep = sealRing[(i + 1) % n][deep];
            quadFacing(aDeep, bDeep, b.opening, a.opening, a.inward);
        }
    }
    void emitPillarSkirt(const std::vector<OpeningVertex>& loop, const std::vector<std::size_t>& index,
                         const std::vector<std::array<Vec, 4>>& ring) {
        for (std::size_t i = 0; i + 1 < index.size(); ++i) {
            const auto& a = loop[index[i]];
            const auto& b = loop[index[i + 1]];
            quadFacing(ring[i][3], ring[i + 1][3], b.shellOuter, a.shellOuter, a.normal);
        }
    }
    void windowCloseout() {
        windows = glassOpenings();
        for (const auto& sharp : windows.loops) {
            if (sharp.size() < 3)
                continue;
            // Each station keeps one local frame: outward normal, inward, edge
            // tangent. Corners insert a bisector miter so the four section
            // corners do not swap sides.
            auto loop = miterOpening(sharp);
            std::vector<std::array<Vec, 4>> sealRing, fritRing;
            sealRing.reserve(loop.size());
            fritRing.reserve(loop.size());
            for (const auto& v : loop) {
                sealRing.push_back(sealSection(v));
                fritRing.push_back(fritSection(v));
            }
            markVisual("glass-seal");
            material(rubber, 8);
            glBegin(DisplayPrimitive::Triangles);
            emitClosedRingSweep(sealRing);
            emitSealBackReturn(loop, sealRing);
            orientTriangleBatch();
            glEnd();
            clearVisual();
            markVisual("glass-frit");
            material(Color{.02f, .025f, .03f}, 6);
            glBegin(DisplayPrimitive::Triangles);
            emitClosedRingSweep(fritRing);
            orientTriangleBatch();
            glEnd();
            clearVisual();
            std::vector<char> taken(loop.size(), 0);
            std::size_t origin = 0;
            for (std::size_t i = 0; i < loop.size(); ++i)
                if (loop[i].role == 'S') {
                    origin = i;
                    break;
                }
            for (std::size_t step = 0; step < loop.size(); ++step) {
                const std::size_t start = (origin + step) % loop.size();
                if (taken[start] || loop[start].role == 'S')
                    continue;
                const char role = loop[start].role;
                std::vector<std::size_t> index;
                std::size_t cursor = start;
                while (!taken[cursor] && loop[cursor].role == role) {
                    taken[cursor] = 1;
                    index.push_back(cursor);
                    cursor = (cursor + 1) % loop.size();
                    if (cursor == start)
                        break;
                }
                if (cursor != start && (index.empty() || index.back() != cursor)) {
                    index.push_back(cursor);
                    taken[cursor] = 1;
                }
                // The painted arc and its seal continue around the roof. End the pillar garnish at the tangent.
                std::size_t first = 0, last = index.size();
                while (first + 1 < last && loop[index[first]].upperArcEdge)
                    ++first;
                while (first + 1 < last && loop[index[last - 2]].upperArcEdge)
                    --last;
                if (last - first < 2)
                    continue;
                index.resize(last);
                index.erase(index.begin(), index.begin() + first);
                std::vector<std::array<Vec, 4>> pillarRing;
                pillarRing.reserve(index.size());
                const bool taperStart = loop[(index.front() + loop.size() - 1) % loop.size()].upperArcEdge;
                const bool taperEnd = loop[index.back()].upperArcEdge;
                for (std::size_t i = 0; i < index.size(); ++i)
                    pillarRing.push_back(pillarSection(loop[index[i]], (taperStart && i == 0) || (taperEnd && i + 1 == index.size())));
                markVisual("pillar");
                material(graphite, 14);
                glBegin(DisplayPrimitive::Triangles);
                emitOpenRingSweep(pillarRing);
                emitPillarSkirt(loop, index, pillarRing);
                orientTriangleBatch();
                glEnd();
                clearVisual();
            }
        }
    }
    static constexpr double gapHalfX = .0018;
    static constexpr double doorSillRow = .1610;
    static constexpr double archReturnRow = .026;

    // The row traverses the flank [0,1], the shoulder radius [1,2] and
    // the outer window sill [2,3]. The three shutlines end independently.
    static double centerDoorX(double row) {
        const double u = std::min(1., row);
        return -.25 + .033 * u * u * (3. - 2. * u) + .012 * std::max(0., row - 2.);
    }
    // The front cut is a plane through the cowl, outside the mirror foot.
    // The rear cut advances round the arch's leading slope in projected XYZ.
    static double doorAcross(int door, double x, double z) {
        if (door == 0)
            return x + .375 * z - .88;
        const double q = std::clamp((z - .598) / .30, 0., 1.);
        return x + 1.055 + .080 * q * (2. - q);
    }
    struct DoorPoint {
        double x, row;
        Vec p, n;
    };
    static DoorPoint interpolateDoorPoint(const DoorPoint& a, const DoorPoint& b, double f) {
        return {std::lerp(a.x, b.x, f), std::lerp(a.row, b.row, f), a.p + (b.p - a.p) * f, a.n + (b.n - a.n) * f};
    }
    template <class Distance>
    static std::vector<DoorPoint> clipDoorPolygon(const std::vector<DoorPoint>& polygon, Distance distance, bool curved = false) {
        std::vector<DoorPoint> clipped;
        for (std::size_t i = 0; i < polygon.size(); ++i) {
            const auto& a = polygon[i];
            const auto& b = polygon[(i + 1) % polygon.size()];
            const double da = distance(a), db = distance(b);
            if (da >= 0)
                clipped.push_back(a);
            if ((da > 0 && db < 0) || (da < 0 && db > 0)) {
                if (!curved) {
                    clipped.push_back(interpolateDoorPoint(a, b, da / (da - db)));
                    continue;
                }
                double lo = 0., hi = 1.;
                for (int step = 0; step < 38; ++step) {
                    const double mid = .5 * (lo + hi);
                    if ((distance(interpolateDoorPoint(a, b, mid)) < 0) == (da < 0))
                        lo = mid;
                    else
                        hi = mid;
                }
                clipped.push_back(interpolateDoorPoint(a, b, .5 * (lo + hi)));
            }
        }
        return clipped;
    }
    static void addDoorFace(std::vector<DoorTriangle>& faces, DisplayVertex a, DisplayVertex b, DisplayVertex c, Vec facing, bool smooth) {
        const Vec n = cross(b.position - a.position, c.position - a.position);
        if (dot(n, n) < 1e-18)
            return;
        const bool flip = dot(n, facing) < 0;
        if (flip)
            std::swap(b, c);
        if (!smooth)
            a.normal = b.normal = c.normal = unit(n) * (flip ? -1. : 1.);
        faces.push_back({a, b, c});
    }
    // Clip the original display triangles, keeping the surrounding paint on its
    // original planes. Both the paint and all five lands use the same cut.
    static bool cutDoorCell(const std::array<DoorPoint, 4>& cell, std::vector<DoorTriangle>& paintFaces, std::vector<DoorTriangle>& groove, bool reverseRows, bool atPillar) {
        const auto [x0, x1] = std::pair{cell[0].x, cell[1].x};
        const auto [r0, r1] = std::pair{cell[0].row, cell[2].row};
        for (int door = 0; door < 3; ++door) {
            const double start = door == 2 ? 0. : doorSillRow;
            if ((door != 0 && r0 >= 3. - 1e-10) || r1 <= start)
                continue;
            if (door == 1) {
                const double a = centerDoorX(r0), b = centerDoorX(r1);
                if (x0 >= std::max(a, b) + gapHalfX || x1 <= std::min(a, b) - gapHalfX)
                    continue;
            } else {
                double low = 1., high = -1.;
                for (const auto& p : cell) {
                    const double across = doorAcross(door, p.x, p.p.z);
                    low = std::min(low, across);
                    high = std::max(high, across);
                }
                if (low >= gapHalfX || high <= -gapHalfX)
                    continue;
            }
            const double bevelEnd = door == 2 ? .00102 : .00112;
            const double offsets[]{-gapHalfX, -bevelEnd, -.00086, .00086, bevelEnd, gapHalfX};
            constexpr double bevelDepth = .00068;
            constexpr double depths[]{0., bevelDepth, .0035, .0035, bevelDepth, 0.};
            constexpr double pathStations[]{.22, .32, .52, .66, .82, .95, 4., 5., 6., 7.};
            std::vector<double> rows{r0, r1};
            if (start > r0)
                rows.push_back(start);
            if (door == 2 && r0 < archReturnRow && r1 > archReturnRow) {
                constexpr int returnSteps = 6;
                for (int step = 1; step <= returnSteps; ++step)
                    rows.push_back(archReturnRow * step / returnSteps);
            }
            for (double r : pathStations)
                if (r > r0 && r < r1)
                    rows.push_back(r);
            std::sort(rows.begin(), rows.end());
            // Keep the source diagonal when the cut's row order runs
            // opposite to the original quad's row order.
            const std::array<std::array<DoorPoint, 3>, 2> facets = reverseRows
                                                                       ? std::array<std::array<DoorPoint, 3>, 2>{{{cell[3], cell[2], cell[1]}, {cell[3], cell[1], cell[0]}}}
                                                                       : std::array<std::array<DoorPoint, 3>, 2>{{{cell[0], cell[1], cell[2]}, {cell[0], cell[2], cell[3]}}};
            for (const auto& facet : facets) {
                const std::vector<DoorPoint> triangle(facet.begin(), facet.end());
                for (std::size_t k = 1; k < rows.size(); ++k) {
                    const double lo = rows[k - 1], hi = rows[k];
                    auto band = clipDoorPolygon(triangle, [&](const DoorPoint& p) { return p.row - lo; });
                    band = clipDoorPolygon(band, [&](const DoorPoint& p) { return hi - p.row; });
                    const auto across = [&](const DoorPoint& p) {
                        if (door == 1)
                            return p.x - std::lerp(centerDoorX(lo), centerDoorX(hi), (p.row - lo) / (hi - lo));
                        return doorAcross(door, p.x, p.p.z);
                    };
                    const auto emit = [&](const std::vector<DoorPoint>& polygon, double d0, double d1, double off0, double off1,
                                          std::vector<DoorTriangle>& faces, bool smooth) {
                        const auto vertexAt = [&](const DoorPoint& p) {
                            const Vec n = unit(p.n);
                            const double inJamb = atPillar && door == 0 ? std::max(0., 1. - (p.x - x0) / .018) : 0.;
                            Vec recess = n - Vec{inJamb * (n.x + .20), 0., 0.};
                            if (door == 2 && p.row < .15) {
                                // Match the direction of the rolled lip's
                                // mounting face at the opening. Carry the
                                // whole bevel to the lip on that shallow return.
                                const double u = p.row / .15;
                                const double blend = u * u * (3. - 2. * u);
                                const Vec radius = unit(Vec{p.x + wheelX, 0., p.p.z - .35});
                                const Vec archLand = Vec{0., std::copysign(1., p.p.y), 0.} - radius * .102;
                                recess = archLand + (recess - archLand) * blend;
                            }
                            double depth = std::lerp(d0, d1, std::clamp((across(p) - off0) / (off1 - off0), 0., 1.));
                            if (door == 0 && p.row > 2.) {
                                // The front opening crosses the backed pillar
                                // rail. Bring the floor up within the liner
                                // while retaining the original outer facets.
                                const double u = std::min(1., p.row - 2.);
                                depth = std::lerp(depth, std::min(depth, .0021), u);
                            }
                            if (door == 2 && p.row < archReturnRow) {
                                // Only the floor rises to the lip. The
                                // visible bevel keeps its full lands.
                                const double u = p.row / archReturnRow;
                                depth = std::min(depth, bevelDepth) + std::max(0., depth - bevelDepth) * (u * u * (3. - 2. * u));
                            }
                            return DisplayVertex{p.p - recess * depth, n};
                        };
                        for (std::size_t i = 2; i < polygon.size(); ++i) {
                            const auto p = vertexAt(polygon[0]), q = vertexAt(polygon[i - 1]), r = vertexAt(polygon[i]);
                            // The shallower neighbour lies on the solid side of
                            // a wall. Point its face into the gap, across the cut.
                            const Vec wallFacing{(d1 - d0) * 1000., 0., 0.};
                            addDoorFace(faces, p, q, r, p.normal + q.normal + r.normal + wallFacing, smooth);
                        }
                        if (smooth)
                            return;
                        // End returns meet the existing skirt and window trim.
                        // At the wheel opening the rolled arch lip owns the end.
                        for (std::size_t i = 0; i < polygon.size(); ++i) {
                            const auto& p = polygon[i];
                            const auto& q = polygon[(i + 1) % polygon.size()];
                            const auto same = [](double a, double b, double at) { return std::abs(a - at) < 1e-9 && std::abs(b - at) < 1e-9; };
                            Vec facing{};
                            if (lo == doorSillRow && same(p.row, q.row, lo))
                                facing = {0, 0, 1};
                            else if (door != 0 && std::abs(hi - 3.) < 1e-9 && same(p.row, q.row, hi))
                                facing = {0, p.p.y, -1};
                            else if (door == 0 && atPillar && same(p.x, q.x, x0))
                                facing = {1, 0, 0};
                            else
                                continue;
                            const auto innerP = vertexAt(p), innerQ = vertexAt(q);
                            const DisplayVertex outerP{p.p, unit(p.n)}, outerQ{q.p, unit(q.n)};
                            addDoorFace(faces, outerP, outerQ, innerQ, facing, false);
                            addDoorFace(faces, outerP, innerQ, innerP, facing, false);
                        }
                    };
                    if (hi <= start) {
                        emit(band, 0, 0, 0, 1, paintFaces, true);
                        continue;
                    }
                    emit(clipDoorPolygon(band, [&](const DoorPoint& p) { return offsets[0] - across(p); }, door == 2), 0, 0, 0, 1, paintFaces, true);
                    emit(clipDoorPolygon(band, [&](const DoorPoint& p) { return across(p) - offsets[5]; }, door == 2), 0, 0, 0, 1, paintFaces, true);
                    for (int j = 0; j < 5; ++j) {
                        auto part = clipDoorPolygon(band, [&](const DoorPoint& p) { return across(p) - offsets[j]; }, door == 2);
                        part = clipDoorPolygon(part, [&](const DoorPoint& p) { return offsets[j + 1] - across(p); }, door == 2);
                        emit(part, depths[j], depths[j + 1], offsets[j], offsets[j + 1], groove, false);
                    }
                }
            }
            return true;
        }
        return false;
    }
    void ensureDesignShell() {
        if (designShellCache.empty() || designShellCacheCurve != designCurve) {
            StudioDraw body;
            body.component = "body-shell";
            body.designCurve = designCurve;
            body.designSkin(0);
        }
    }
    void emitDoorSlots(double sign) {
        markVisual("panel-gap");
        material(graphite, 12);
        glBegin(DisplayPrimitive::Triangles);
        for (const auto& tri : doorGapCache[sign > 0])
            for (const auto& v : tri) {
                normal(v.normal);
                vertex(v.position);
            }
        orientTriangleBatch();
        glEnd();
        clearVisual();
    }
    Vec closestOnShell(Vec p, Vec* normalOut = nullptr) const {
        double best = 1e300;
        Vec hit = p;
        Vec hitN{0, p.y >= 0 ? 1. : -1., 0};
        const auto consider = [&](Vec a, Vec b, Vec c) {
            const Vec ab = b - a, ac = c - a, ap = p - a;
            const double d00 = dot(ab, ab), d01 = dot(ab, ac), d11 = dot(ac, ac), d20 = dot(ap, ab), d21 = dot(ap, ac);
            const double denom = d00 * d11 - d01 * d01;
            Vec q = a;
            if (std::abs(denom) >= 1e-18) {
                double v = (d11 * d20 - d01 * d21) / denom;
                double w = (d00 * d21 - d01 * d20) / denom;
                double u = 1. - v - w;
                if (u >= 0 && v >= 0 && w >= 0) {
                    q = a * u + b * v + c * w;
                } else {
                    const auto onEdge = [&](Vec e0, Vec e1) {
                        const Vec edge = e1 - e0;
                        const double len = dot(edge, edge);
                        const double t = len < 1e-18 ? 0. : std::clamp(dot(p - e0, edge) / len, 0., 1.);
                        return e0 + edge * t;
                    };
                    const Vec q0 = onEdge(a, b), q1 = onEdge(b, c), q2 = onEdge(c, a);
                    q = q0;
                    if (dot(q1 - p, q1 - p) < dot(q - p, q - p))
                        q = q1;
                    if (dot(q2 - p, q2 - p) < dot(q - p, q - p))
                        q = q2;
                }
            }
            const double d = dot(q - p, q - p);
            if (d < best) {
                best = d;
                hit = q;
                hitN = unit(cross(b - a, c - a));
                if (hitN.y * (p.y >= 0 ? 1. : -1.) < 0)
                    hitN = hitN * -1;
            }
        };
        if (designShellCacheCurve == designCurve) {
            for (const auto& tri : designShellCache)
                consider(tri[0], tri[1], tri[2]);
            if (best < 1e299) {
                if (normalOut)
                    *normalOut = hitN;
                return hit;
            }
        }
        for (const auto& batch : packet) {
            if (batch.component != "body-shell" || batch.vertices.empty())
                continue;
            const auto ids = studioDisplayIndices(batch);
            for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                const Vec a = displayPoint(batch.matrix, batch.vertices[ids[i]].position);
                const Vec b = displayPoint(batch.matrix, batch.vertices[ids[i + 1]].position);
                const Vec c = displayPoint(batch.matrix, batch.vertices[ids[i + 2]].position);
                const Vec ab = b - a, ac = c - a, ap = p - a;
                const double d00 = dot(ab, ab), d01 = dot(ab, ac), d11 = dot(ac, ac), d20 = dot(ap, ab), d21 = dot(ap, ac);
                const double denom = d00 * d11 - d01 * d01;
                Vec q = a;
                if (std::abs(denom) >= 1e-18) {
                    double v = (d11 * d20 - d01 * d21) / denom;
                    double w = (d00 * d21 - d01 * d20) / denom;
                    double u = 1. - v - w;
                    if (u >= 0 && v >= 0 && w >= 0) {
                        q = a * u + b * v + c * w;
                    } else {
                        const auto onEdge = [&](Vec e0, Vec e1) {
                            const Vec edge = e1 - e0;
                            const double len = dot(edge, edge);
                            const double t = len < 1e-18 ? 0. : std::clamp(dot(p - e0, edge) / len, 0., 1.);
                            return e0 + edge * t;
                        };
                        const Vec q0 = onEdge(a, b), q1 = onEdge(b, c), q2 = onEdge(c, a);
                        q = q0;
                        if (dot(q1 - p, q1 - p) < dot(q - p, q - p))
                            q = q1;
                        if (dot(q2 - p, q2 - p) < dot(q - p, q - p))
                            q = q2;
                    }
                }
                const double d = dot(q - p, q - p);
                if (d < best) {
                    best = d;
                    hit = q;
                    hitN = unit(cross(b - a, c - a));
                    if (hitN.y * (p.y >= 0 ? 1. : -1.) < 0)
                        hitN = hitN * -1;
                }
            }
        }
        if (normalOut)
            *normalOut = hitN;
        return hit;
    }
    void doorHandle(double x, double u, double s) {
        Vec n = designSideNormal(x, u, s, 0, 0);
        if (n.y * s < 0)
            n = n * -1;
        const Vec axial = unit(designSide(designCurve, x + .02, u, s) - designSide(designCurve, x - .02, u, s));
        const Vec across = unit(cross(n, axial));
        markVisual("door-handle");
        material(paint, 48);
        glBegin(DisplayPrimitive::Triangles);
        const Vec uStep = designSide(designCurve, x, std::min(.96, u + .02), s) - designSide(designCurve, x, std::max(.04, u - .02), s);
        const double uPerM = .04 / std::max(1e-6, std::sqrt(dot(uStep, uStep)));
        const auto skinAt = [&](double a, double c, Vec& nHit) {
            Vec p = closestOnShell(designSide(designCurve, std::clamp(x + a, -2.2, 2.2), std::clamp(u + c * uPerM, .05, .95), s), &nHit);
            if (nHit.y * s < 0)
                nHit = nHit * -1;
            return p;
        };
        // Seat the pad on the real shell triangles. The outer top edge is a
        // 0.6 mm chamfer on that seated section, not a production tolerance.
        constexpr double chamfer = .0006;
        constexpr double seat = .00004;
        const double ha = .045, hc = .0105, rise = .0022, padCornerRadius = .004;
        constexpr int na = 24, nc = 8;
        const auto gid = [nc](int i, int j) { return i * (nc + 1) + j; };
        std::vector<Vec> grid(static_cast<std::size_t>((na + 1) * (nc + 1)));
        std::vector<Vec> gridN(grid.size());
        for (int i = 0; i <= na; ++i)
            for (int j = 0; j <= nc; ++j) {
                const double c = -hc + 2. * hc * j / nc;
                const double cornerRow = std::max(0., std::abs(c) - (hc - padCornerRadius));
                const double halfLength = ha - padCornerRadius + std::sqrt(std::max(0., padCornerRadius * padCornerRadius - cornerRow * cornerRow));
                const double a = halfLength * (2. * i / na - 1.);
                grid[gid(i, j)] = skinAt(a, c, gridN[gid(i, j)]);
                grid[gid(i, j)] = grid[gid(i, j)] + gridN[gid(i, j)] * seat;
            }
        Vec baseCenter{};
        for (const auto& p : grid)
            baseCenter = baseCenter + p;
        baseCenter = baseCenter * (1. / grid.size());
        for (int i = 0; i < na; ++i)
            for (int j = 0; j < nc; ++j) {
                const Vec a = grid[gid(i, j)], b = grid[gid(i + 1, j)], c = grid[gid(i + 1, j + 1)], d = grid[gid(i, j + 1)];
                quadFacing(a, d, c, b, n * -1);
            }
        std::vector<Vec> root, rootN;
        const auto pushRoot = [&](int i, int j) {
            root.push_back(grid[gid(i, j)]);
            rootN.push_back(gridN[gid(i, j)]);
        };
        for (int i = 0; i <= na; ++i)
            pushRoot(i, 0);
        for (int j = 1; j <= nc; ++j)
            pushRoot(na, j);
        for (int i = na - 1; i >= 0; --i)
            pushRoot(i, nc);
        for (int j = nc - 1; j >= 1; --j)
            pushRoot(0, j);
        std::vector<Vec> lip(root.size()), top(root.size());
        for (std::size_t k = 0; k < root.size(); ++k) {
            Vec inward = baseCenter - root[k];
            inward = inward - rootN[k] * dot(inward, rootN[k]);
            if (dot(inward, inward) < 1e-16)
                inward = axial;
            inward = unit(inward);
            lip[k] = root[k] + rootN[k] * (rise - chamfer);
            top[k] = root[k] + rootN[k] * rise + inward * chamfer;
        }
        Vec topCenter{};
        for (const auto& p : top)
            topCenter = topCenter + p;
        topCenter = topCenter * (1. / top.size());
        for (std::size_t k = 0; k < root.size(); ++k) {
            const std::size_t k2 = (k + 1) % root.size();
            const Vec outward = unit((root[k] + root[k2]) * .5 - baseCenter);
            quadFacing(root[k], root[k2], lip[k2], lip[k], outward);
            quadFacing(lip[k], lip[k2], top[k2], top[k], unit(outward + rootN[k]));
            triFacing(topCenter, top[k], top[k2], rootN[k]);
        }
        orientTriangleBatch();
        glEnd();
        clearVisual();
        Vec originN{};
        const Vec origin = closestOnShell(designSide(designCurve, x, u, s), &originN);
        if (originN.y * s < 0)
            originN = originN * -1;
        const auto at = [&](double a, double c, double h) { return origin + axial * a + across * c + originN * (h + seat); };
        const auto closestOnTri = [](Vec p, Vec a, Vec b, Vec c) {
            const Vec ab = b - a, ac = c - a, ap = p - a;
            const double d00 = dot(ab, ab), d01 = dot(ab, ac), d11 = dot(ac, ac), d20 = dot(ap, ab), d21 = dot(ap, ac);
            const double denom = d00 * d11 - d01 * d01;
            if (std::abs(denom) >= 1e-18) {
                const double v = (d11 * d20 - d01 * d21) / denom;
                const double w = (d00 * d21 - d01 * d20) / denom;
                const double u = 1. - v - w;
                if (u >= 0 && v >= 0 && w >= 0)
                    return a * u + b * v + c * w;
            }
            const auto onEdge = [&](Vec e0, Vec e1) {
                const Vec edge = e1 - e0;
                const double len = dot(edge, edge);
                const double t = len < 1e-18 ? 0. : std::clamp(dot(p - e0, edge) / len, 0., 1.);
                return e0 + edge * t;
            };
            Vec q = onEdge(a, b);
            const Vec q1 = onEdge(b, c), q2 = onEdge(c, a);
            if (dot(q1 - p, q1 - p) < dot(q - p, q - p))
                q = q1;
            if (dot(q2 - p, q2 - p) < dot(q - p, q - p))
                q = q2;
            return q;
        };
        // The pad top is the mounting face. Land each upright on that face
        // instead of the center tangent plane.
        const auto onPadTop = [&](Vec p) {
            Vec hit = topCenter;
            double best = 1e300;
            for (std::size_t k = 0; k < top.size(); ++k) {
                const Vec q = closestOnTri(p, topCenter, top[k], top[(k + 1) % top.size()]);
                const double d = dot(q - p, q - p);
                if (d < best) {
                    best = d;
                    hit = q;
                }
            }
            return hit;
        };
        const Vec start0 = onPadTop(at(-.032, 0, rise));
        const Vec start1 = onPadTop(at(.032, 0, rise));
        markVisual("door-handle");
        // Local to the display handle. The shared cylinder stays a square tube.
        // Grip ends wrap the posts; exposed ends keep a 0.6 mm chamfer and a cap.
        constexpr double endChamfer = .0006;
        const auto chamferedCylinder = [&](Vec a, Vec b, double radius, Color c, int n, bool chamferA, bool chamferB) {
            materialSolid = ++materialSolidCount;
            const Vec w = unit(b - a), u = unit(cross(w, std::abs(w.z) < .9 ? Vec{0, 0, 1} : Vec{0, 1, 0})), v = cross(w, u);
            const auto radial = [&](int i) {
                const double t = 2 * pi * (i % n) / n;
                return u * std::cos(t) + v * std::sin(t);
            };
            const double cutA = chamferA ? endChamfer : 0., cutB = chamferB ? endChamfer : 0.;
            const Vec aWall = a + w * cutA, bWall = b - w * cutB;
            const double capA = chamferA ? radius - endChamfer : radius, capB = chamferB ? radius - endChamfer : radius;
            material(c);
            glBegin(DisplayPrimitive::QuadStrip);
            for (int i = 0; i <= n; ++i) {
                const Vec r = radial(i);
                normal(r);
                vertex(bWall + r * radius);
                vertex(aWall + r * radius);
            }
            glEnd();
            if (chamferA) {
                glBegin(DisplayPrimitive::QuadStrip);
                for (int i = 0; i <= n; ++i) {
                    const Vec r = radial(i);
                    normal(unit(r - w));
                    vertex(aWall + r * radius);
                    vertex(a + r * capA);
                }
                glEnd();
            }
            if (chamferB) {
                glBegin(DisplayPrimitive::QuadStrip);
                for (int i = 0; i <= n; ++i) {
                    const Vec r = radial(i);
                    normal(unit(r + w));
                    vertex(b + r * capB);
                    vertex(bWall + r * radius);
                }
                glEnd();
            }
            normal(w * -1);
            glBegin(DisplayPrimitive::TriangleFan);
            vertex(a);
            for (int i = 0; i <= n; ++i)
                vertex(a + radial((n - i) % n) * capA);
            glEnd();
            normal(w);
            glBegin(DisplayPrimitive::TriangleFan);
            vertex(b);
            for (int i = 0; i <= n; ++i)
                vertex(b + radial(i) * capB);
            glEnd();
        };
        chamferedCylinder(start0, at(-.032, 0, .009), .0035, graphite, 10, false, true);
        chamferedCylinder(start1, at(.032, 0, .009), .0035, graphite, 10, false, true);
        chamferedCylinder(at(-.038, 0, .009), at(.038, 0, .009), .0048, paint, 12, true, true);
    }
    void mirrorAssembly(double s) {
        constexpr double xMount = .40, uMount = .93;
        const Vec eyePoint{0, .38, 1.16}, glassCenter{.50, s * 1.055, 1.055};
        Vec gn = unit(eyePoint - glassCenter);
        if (gn.x > -.2)
            gn = unit(gn + Vec{-.55, 0, 0});
        if (gn.y * s > -.08)
            gn = unit(gn + Vec{0, -s * .4, 0});
        gn = unit(gn);
        const Vec lx = gn * -1;
        Vec ly = unit(cross(Vec{0, 0, 1}, lx));
        const Vec outboard{0, s, 0};
        if (dot(ly, outboard) < 0)
            ly = ly * -1;
        Vec lz = unit(cross(lx, ly));
        if (lz.z < 0)
            lz = lz * -1;

        constexpr int baseSamples = 40, outerBegin = 15, outerEnd = 25;
        constexpr int outerIntervals = outerEnd - outerBegin;
        constexpr int na = baseSamples + outerIntervals;
        constexpr double shellHalfWidth = .0935, shellHalfHeight = .0525;
        constexpr double lipRadius = .002;
        constexpr double grooveStart = 1.424, grooveEnd = 1.456;
        const Vec opening = glassCenter + gn * .004;
        // Sweep the backshell outboard while holding the optical point and its
        // tangent plane. Equal movement of both lateral extrema keeps the span.
        constexpr double lensHalfWidth = .072;
        constexpr double sweep = .011 / (lensHalfWidth * lensHalfWidth);
        const auto sweepPoint = [&](Vec p, Vec n) {
            const double u = dot(p - glassCenter, ly);
            const double jacobian = 1. + 2. * sweep * u;
            return WindowPoint{p + ly * (sweep * u * u), unit(n + ly * (dot(n, ly) * (1. / jacobian - 1.)))};
        };
        const auto azimuth = [](int j) {
            // Subdivide only the exposed outboard sector. The inner stations
            // around the housing-to-wing joint keep their original angles.
            const double station = j <= outerBegin                  ? j
                                   : j <= outerEnd + outerIntervals ? outerBegin + .5 * (j - outerBegin)
                                                                    : j - outerIntervals;
            return -pi + 2 * pi * station / baseSamples;
        };
        const auto radial = [&](double a) {
            return unit(ly * (std::cos(a) / shellHalfWidth) + lz * (std::sin(a) / shellHalfHeight));
        };
        const auto shellPoint = [&](double t, double a) {
            const double st = std::sin(t), ct = std::cos(t);
            const double belly = 8. * std::pow(st, 6) * ct * ct * std::pow(std::max(0., -std::sin(a)), 4);
            const Vec chin{.010, -s * .051, -.026};
            const double groove = t > grooveStart && t < grooveEnd
                                      ? .00040 * std::pow(std::sin(pi * (t - grooveStart) / (grooveEnd - grooveStart)), 2)
                                      : 0.;
            return opening + lx * (lipRadius + .118 * ct) + chin * belly +
                   ly * (std::cos(a) * shellHalfWidth * st * (1. + .18 * ct * ct)) +
                   lz * (std::sin(a) * shellHalfHeight * st) - radial(a) * groove;
        };
        const auto shellAt = [&](double t, double a) {
            constexpr double h = 1e-5;
            const Vec p = shellPoint(t, a);
            if (t == 0.)
                return sweepPoint(p, lx);
            const Vec along = (shellPoint(t + h, a) - shellPoint(t - h, a)) * (.5 / h);
            const Vec around = (shellPoint(t, a + h) - shellPoint(t, a - h)) * (.5 / h);
            Vec n = unit(cross(along, around));
            if (dot(cross(ly, lz), lx) < 0)
                n = n * -1;
            return sweepPoint(p, n);
        };
        const auto face = [&](WindowPoint a, WindowPoint b, WindowPoint c, WindowPoint d) {
            emitDesignTriangle(a.p, b.p, c.p, a.n, b.n, c.n);
            emitDesignTriangle(a.p, c.p, d.p, a.n, c.n, d.n);
        };
        const auto beginMirror = [&](const char* id, Color color, int shine) {
            markVisual(id);
            material(color, shine);
            glBegin(DisplayPrimitive::Triangles);
        };
        const auto endMirror = [&] {
            glEnd();
            clearVisual();
        };

        // The smooth housing chart has an oval opening in the lower inboard
        // quadrant. The wing and housing use the same positions and normals there.
        constexpr std::array stations{0., .055, .115, .19, .27, .36, .46, .57, .68, .79, .90, 1.00, 1.08,
                                      1.16, 1.24, 1.32, 1.39, grooveStart, 1.432, 1.44, 1.448, grooveEnd, 1.49, 1.53, pi / 2};
        constexpr int t0 = 10, t1 = 16, a0 = 4, a1 = 14;
        constexpr int sectionCount = 2 * (t1 - t0 + a1 - a0);
        using Section = std::array<Vec, sectionCount>;
        struct BellyPoint {
            double t, a, dt, da;
        };
        std::array<BellyPoint, sectionCount> belly{};
        int boundaryIndex = 0;
        const auto addBellyPoint = [&](int i, int j) {
            const double t = stations[i], a = azimuth(j);
            const double tc = (stations[t0] + stations[t1]) * .5, ac = (azimuth(a0) + azimuth(a1)) * .5;
            const double ht = (stations[t1] - stations[t0]) * .5, ha = (azimuth(a1) - azimuth(a0)) * .5;
            const double r = .68 / std::hypot((t - tc) / ht, (a - ac) / ha);
            const double it = tc + (t - tc) * r, ia = ac + (a - ac) * r;
            belly[boundaryIndex++] = {it, ia, t - it, a - ia};
        };
        for (int j = a0; j < a1; ++j)
            addBellyPoint(t0, j);
        for (int i = t0; i < t1; ++i)
            addBellyPoint(i, a1);
        for (int j = a1; j > a0; --j)
            addBellyPoint(t1, j);
        for (int i = t1; i > t0; --i)
            addBellyPoint(i, a0);
        const auto atBelly = [&](int k, double u) {
            const auto& b = belly[k];
            return shellAt(b.t + b.dt * u, b.a + b.da * u);
        };

        const auto lip = [&](double u, double a) {
            const double angle = u * pi / 2;
            const Vec r = radial(a);
            return sweepPoint(shellPoint(pi / 2, a) + gn * (lipRadius * std::sin(angle)) - r * (lipRadius * (1. - std::cos(angle))),
                              unit(r * std::cos(angle) + gn * std::sin(angle)));
        };
        const auto lensAt = [&](double r, double a) {
            constexpr double halfHeight = .040, sag = .0007;
            return sweepPoint(glassCenter + ly * (r * std::cos(a) * lensHalfWidth) + lz * (r * std::sin(a) * halfHeight) + gn * (sag * r * r),
                              unit(gn - ly * (2 * sag * r * std::cos(a) / lensHalfWidth) - lz * (2 * sag * r * std::sin(a) / halfHeight)));
        };
        const auto returnPoint = [&](double u, double a) {
            const Vec lensEdge = lensAt(1., a).p;
            const Vec start = lip(1., a).p;
            const Vec straight = start + (lensEdge - start) * u;
            const double inset = dot(lensEdge - start, lx);
            return straight + lx * (inset * (u * u * (3. - 2. * u) - u));
        };
        const auto rimReturn = [&](double u, double a) {
            constexpr double h = 1e-5;
            const Vec inward = (returnPoint(u + h, a) - returnPoint(u - h, a)) * (.5 / h);
            const Vec around = (returnPoint(u, a + h) - returnPoint(u, a - h)) * (.5 / h);
            Vec n = unit(cross(inward, around));
            if (dot(n, gn) < 0)
                n = n * -1;
            return WindowPoint{returnPoint(u, a), n};
        };
        const auto band = [&](const auto& at, double u0, double u1) {
            for (int j = 0; j < na; ++j) {
                const auto a = azimuth(j), b = azimuth((j + 1) % na);
                face(at(u0, a), at(u1, a), at(u1, b), at(u0, b));
            }
        };

        beginMirror("mirror-shell", paint, 64);
        for (int j = 0; j < na; ++j) {
            const auto a = shellAt(stations[1], azimuth(j)), b = shellAt(stations[1], azimuth((j + 1) % na));
            const auto pole = shellAt(0., 0.);
            emitDesignTriangle(pole.p, a.p, b.p, pole.n, a.n, b.n);
        }
        for (int i = 1; i + 1 < static_cast<int>(stations.size()); ++i) {
            if (stations[i] >= grooveStart && stations[i + 1] <= grooveEnd)
                continue;
            for (int j = 0; j < na; ++j) {
                if (i >= t0 && i < t1 && j >= a0 && j < a1)
                    continue;
                const auto a = azimuth(j), b = azimuth((j + 1) % na);
                face(shellAt(stations[i], a), shellAt(stations[i + 1], a),
                     shellAt(stations[i + 1], b), shellAt(stations[i], b));
            }
        }
        constexpr std::array bellyRows{0., .12, .30, .58, 1.};
        for (std::size_t i = 0; i + 1 < bellyRows.size(); ++i)
            for (int k = 0; k < sectionCount; ++k) {
                const int next = (k + 1) % sectionCount;
                face(atBelly(k, bellyRows[i]), atBelly(k, bellyRows[i + 1]),
                     atBelly(next, bellyRows[i + 1]), atBelly(next, bellyRows[i]));
            }
        for (int i = 0; i < 4; ++i)
            band(lip, i / 4., (i + 1) / 4.);
        band(rimReturn, 0., .06);
        endMirror();

        beginMirror("mirror-split", graphite, 18);
        for (int i = 17; i < 21; ++i)
            band(shellAt, stations[i], stations[i + 1]);
        endMirror();

        beginMirror("mirror-cavity", Color{.03f, .035f, .04f}, 8);
        band(rimReturn, .06, .34);
        band(rimReturn, .34, .67);
        band(rimReturn, .67, 1.);
        endMirror();
        style.blend = true;
        beginMirror("mirror-lens", Color{.10f, .14f, .16f, .70f}, 96);
        for (int j = 0; j < na; ++j) {
            const auto c = lensAt(0., 0.), a = lensAt(.55, azimuth(j)), b = lensAt(.55, azimuth((j + 1) % na));
            emitDesignTriangle(c.p, a.p, b.p, c.n, a.n, b.n);
        }
        band(lensAt, .55, 1.);
        endMirror();
        style.blend = false;

        // Project the entire skirt against the actual door/shoulder triangles
        // in the lateral direction. The tapered toe covers the original mount.
        const Vec mount = designSide(designCurve, xMount, uMount, s);
        const double rootZ = mount.z + .050;
        std::vector<std::array<Vec, 3>> doorSkin;
        for (const auto& tri : designShellCache) {
            if (std::min({tri[0].y * s, tri[1].y * s, tri[2].y * s}) >= .70 &&
                std::min({tri[0].x, tri[1].x, tri[2].x}) < xMount + .13 &&
                std::max({tri[0].x, tri[1].x, tri[2].x}) > xMount - .04 &&
                std::min({tri[0].z, tri[1].z, tri[2].z}) < rootZ + .045 &&
                std::max({tri[0].z, tri[1].z, tri[2].z}) > rootZ - .045)
                doorSkin.push_back(tri);
        }
        const auto xzCross = [](Vec a, Vec b) { return a.x * b.z - a.z * b.x; };
        const auto seat = [&](Vec p) {
            double y = 0.;
            for (const auto& tri : doorSkin) {
                const Vec a = tri[0], u = tri[1] - a, v = tri[2] - a;
                const double denominator = xzCross(u, v);
                if (std::abs(denominator) < 1e-12)
                    continue;
                const double f = xzCross(p - a, v) / denominator;
                const double g = xzCross(u, p - a) / denominator;
                if (f >= -1e-9 && g >= -1e-9 && f + g <= 1. + 1e-9)
                    y = std::max(y, (a.y + f * u.y + g * v.y) * s);
            }
            if (y == 0.)
                throw std::invalid_argument("mirror foot misses outer door skin");
            // Keep the touching meshes distinct at sub-mesh precision.
            constexpr double seatClearance = .000002;
            return Vec{p.x, s * (y + seatClearance), p.z};
        };
        const Vec rootCenter = seat({xMount + .043, 0., rootZ});
        const auto foot = [&](int k) {
            const double a = 2 * pi * k / sectionCount, v = std::sin(a);
            return Vec{rootCenter.x + .036 * v + .058 * (1. + .25 * v) * std::cos(a), 0., rootZ + .035 * v};
        };
        std::array<WindowPoint, sectionCount> joint{};
        Section alongShell;
        Vec jointCenter{};
        for (int k = 0; k < sectionCount; ++k) {
            joint[k] = atBelly(k, 0.);
            alongShell[k] = unit(atBelly(k, .001).p - joint[k].p);
            jointCenter = jointCenter + joint[k].p * (1. / sectionCount);
        }
        const Vec axis = unit(jointCenter - rootCenter);
        const Vec span = unit(Vec{1, 0, 0} - axis * axis.x), height = unit(cross(span, axis)) * s;
        const auto projected = [&](Vec p) { return p - axis * dot(p, axis); };

        // Find the order-preserving correspondence of the two loops in the
        // plane normal to the sweep. The optical axes differ on left and right.
        int shift = 0, order = 1;
        double best = 1e300;
        Section seated, jointDirection, footDirection;
        for (int k = 0; k < sectionCount; ++k) {
            seated[k] = seat(foot(k));
            jointDirection[k] = unit(projected(joint[k].p - jointCenter));
            footDirection[k] = unit(projected(seated[k] - rootCenter));
        }
        for (int step : {-1, 1})
            for (int offset = 0; offset < sectionCount; ++offset) {
                double score = 0.;
                for (int k = 0; k < sectionCount; ++k) {
                    const Vec delta = jointDirection[k] - footDirection[(offset + sectionCount + step * k) % sectionCount];
                    score += dot(delta, delta);
                }
                if (score < best) {
                    best = score;
                    order = step;
                    shift = offset;
                }
            }

        constexpr double seatRise = .0014, rollRise = .0038, rollInset = .0018;
        constexpr int rollSteps = 5, sweepSteps = 8, blendSteps = 8;
        constexpr int last = rollSteps + sweepSteps + blendSteps;
        std::array<Section, last + 1> wing;
        const Vec neckCenter = jointCenter - axis * .048;
        const auto hermite = [](Vec a, Vec b, Vec da, Vec db, double u) {
            const double u2 = u * u, u3 = u2 * u;
            return a * (2 * u3 - 3 * u2 + 1) + da * (u3 - 2 * u2 + u) +
                   b * (-2 * u3 + 3 * u2) + db * (u3 - u2);
        };
        for (int k = 0; k < sectionCount; ++k) {
            const int index = (shift + sectionCount + order * k) % sectionCount;
            const Vec root = foot(index);
            const Vec inset = unit(Vec{rootCenter.x - root.x, 0., rootCenter.z - root.z});
            wing[0][k] = seated[index];
            wing[1][k] = seated[index] + outboard * seatRise;
            for (int i = 2; i <= rollSteps; ++i) {
                const double u = double(i - 1) / (rollSteps - 1);
                const double insetEase = u * u * (3. - 2. * u);
                wing[i][k] = seat(root + inset * (rollInset * insetEase)) + outboard * (seatRise + rollRise * u);
            }
            const Vec jointPoint = joint[k].p;
            const Vec delta = jointPoint - jointCenter;
            const double a = std::atan2(dot(delta, height), dot(delta, span));
            const Vec neck = neckCenter + span * (.032 * std::cos(a)) + height * (.014 * std::sin(a));
            for (int i = 1; i <= sweepSteps; ++i)
                wing[rollSteps + i][k] = hermite(wing[rollSteps][k], neck, outboard * .035, axis * .080, double(i) / sweepSteps);
            for (int i = 1; i <= blendSteps; ++i) {
                const double u = 1. - std::pow(1. - double(i) / blendSteps, 1.7);
                wing[rollSteps + sweepSteps + i][k] = hermite(neck, jointPoint, axis * .045, alongShell[k] * .040, u);
            }
        }
        const double orientation = -s * order;
        const auto wingAt = [&](int i, int k) {
            if (i == last)
                return joint[k];
            const Vec along = wing[i + 1][k] - wing[std::max(0, i - 1)][k];
            const Vec around = wing[i][(k + 1) % sectionCount] - wing[i][(k + sectionCount - 1) % sectionCount];
            return WindowPoint{wing[i][k], unit(cross(around, i <= 1 ? outboard : along)) * orientation};
        };
        const auto wingTriangle = [&](WindowPoint a, WindowPoint b, WindowPoint c) {
            if (orientation > 0.)
                std::swap(b, c);
            for (const auto& p : {a, b, c}) {
                normal(p.n);
                vertex(p.p);
            }
        };
        beginMirror("mirror-stalk", paint, 40);
        for (int k = 0; k < sectionCount; ++k) {
            const int next = (k + 1) % sectionCount;
            const Vec a = wing[0][k], edge = wing[0][next] - a;
            std::vector<double> breaks;
            for (const auto& tri : doorSkin)
                for (int i = 0; i < 3; ++i) {
                    const Vec v = tri[(i + 1) % 3] - tri[i], from = tri[i] - a;
                    const double denominator = xzCross(edge, v);
                    if (std::abs(denominator) < 1e-12)
                        continue;
                    const double t = xzCross(from, v) / denominator, q = xzCross(from, edge) / denominator;
                    if (t > 1e-5 && t < 1. - 1e-5 && q >= 0. && q <= 1.)
                        breaks.push_back(t);
                }
            // Once the seat is split at all skin edges, each piece lies on its
            // supporting triangle. The roll rises from it without a shared face.
            std::sort(breaks.begin(), breaks.end());
            breaks.erase(std::unique(breaks.begin(), breaks.end(), [](double x, double y) { return y - x < 1e-5; }), breaks.end());
            // Apply the same subdivision through the rounded seat so that its
            // narrow sections follow the supporting skin across the entire edge.
            const auto seatAt = [&](int row, double t) {
                const auto first = wingAt(row, k), lastPoint = wingAt(row, next);
                if (t == 0.)
                    return first;
                if (t == 1.)
                    return lastPoint;
                const Vec root = a + edge * t;
                const Vec inset = unit(Vec{rootCenter.x - root.x, 0., rootCenter.z - root.z});
                const double u = double(std::max(0, row - 1)) / (rollSteps - 1);
                const double retreat = rollInset * u * u * (3. - 2. * u);
                const double rise = row == 0 ? 0. : seatRise + rollRise * u;
                return WindowPoint{seat(root + inset * retreat) + outboard * rise, unit(first.n * (1. - t) + lastPoint.n * t)};
            };
            breaks.push_back(1.);
            double prev = 0.;
            const auto c = wingAt(rollSteps + 1, next), d = wingAt(rollSteps + 1, k);
            wingTriangle(seatAt(rollSteps, 0.), d, c);
            for (const double t : breaks) {
                for (int row = 0; row < rollSteps; ++row) {
                    const auto p = seatAt(row, prev), q = seatAt(row + 1, prev);
                    const auto r = seatAt(row + 1, t), end = seatAt(row, t);
                    wingTriangle(p, q, r);
                    wingTriangle(p, r, end);
                }
                wingTriangle(seatAt(rollSteps, prev), c, seatAt(rollSteps, t));
                prev = t;
            }
        }
        for (int i = rollSteps + 1; i < last; ++i)
            for (int k = 0; k < sectionCount; ++k) {
                const int next = (k + 1) % sectionCount;
                const auto a = wingAt(i, k), b = wingAt(i + 1, k), c = wingAt(i + 1, next), d = wingAt(i, next);
                wingTriangle(a, b, c);
                wingTriangle(a, c, d);
            }
        endMirror();
    }
    void emitSolidQuad(Vec a, Vec b, Vec c, Vec d, Vec hint) {
        quadFacing(a, b, c, d, hint);
    }
    void emitLampRims() {
        // 0.8 mm chamfer on the cut shell edge. The lamp gasket seats on this rim.
        constexpr double chamfer = 0.0008;
        material(paint, 100);
        glBegin(DisplayPrimitive::Triangles);
        for (const bool front : {true, false})
            for (const double sign : {-1., 1.}) {
                const double x = front ? 2.35 : -2.35;
                const auto w = lampWindow(front, sign);
                const auto at = [&](double u, double t) {
                    const Vec p = designEnd(designCurve, x, u, t);
                    const Vec n = designEndNormal(x, u, t);
                    return std::pair{p, n};
                };
                const int nu = 10, nt = 16;
                std::vector<std::pair<Vec, Vec>> outer, inner;
                const auto pushEdge = [&](double u, double t) {
                    const auto sample = at(u, t);
                    outer.push_back(sample);
                    // Inward on the face, then a short return into the opening.
                    const double uc = 0.5 * (w.u0 + w.u1), tc = 0.5 * (w.t0 + w.t1);
                    const Vec toward = designEnd(designCurve, x, uc, tc) - sample.first;
                    Vec radial = toward - sample.second * dot(toward, sample.second);
                    if (dot(radial, radial) < 1e-16)
                        radial = toward;
                    radial = unit(radial);
                    inner.push_back({sample.first + radial * chamfer - sample.second * chamfer, unit(radial - sample.second)});
                };
                for (int i = 0; i < nt; ++i)
                    pushEdge(w.u0, w.t0 + (w.t1 - w.t0) * i / nt);
                for (int i = 0; i < nu; ++i)
                    pushEdge(w.u0 + (w.u1 - w.u0) * i / nu, w.t1);
                for (int i = 0; i < nt; ++i)
                    pushEdge(w.u1, w.t1 - (w.t1 - w.t0) * i / nt);
                for (int i = 0; i < nu; ++i)
                    pushEdge(w.u1 - (w.u1 - w.u0) * i / nu, w.t0);
                const Vec hint = front ? Vec{1, 0, 0} : Vec{-1, 0, 0};
                for (std::size_t i = 0; i < outer.size(); ++i) {
                    const std::size_t j = (i + 1) % outer.size();
                    quadFacing(outer[i].first, outer[j].first, inner[j].first, inner[i].first, hint);
                }
            }
        orientTriangleBatch();
        glEnd();
        if (!packet.empty() && packet.back().vertices.empty())
            packet.pop_back();
    }
    void designLamp(bool front, double sign) {
        const double x = front ? 2.35 : -2.35;
        const auto w = lampWindow(front, sign);
        const Vec outward = front ? Vec{1, 0, 0} : Vec{-1, 0, 0};
        const double inward = front ? -1. : 1.;
        const auto skin = [&](double u, double t, double along) {
            auto p = designEnd(designCurve, x, u, t);
            p.x += along;
            return p;
        };
        const auto loop = [&](double insetU, double insetT, double along, int nu, int nt) {
            std::vector<Vec> pts;
            const double u0 = w.u0 + insetU, u1 = w.u1 - insetU, t0 = w.t0 + insetT, t1 = w.t1 - insetT;
            for (int i = 0; i < nt; ++i)
                pts.push_back(skin(u0, t0 + (t1 - t0) * i / nt, along));
            for (int i = 0; i < nu; ++i)
                pts.push_back(skin(u0 + (u1 - u0) * i / nu, t1, along));
            for (int i = 0; i < nt; ++i)
                pts.push_back(skin(u1, t1 - (t1 - t0) * i / nt, along));
            for (int i = 0; i < nu; ++i)
                pts.push_back(skin(u1 - (u1 - u0) * i / nu, t0, along));
            return pts;
        };
        const auto ring = [&](const std::vector<Vec>& a, const std::vector<Vec>& b, Vec hint) {
            for (std::size_t i = 0; i < a.size(); ++i) {
                const std::size_t j = (i + 1) % a.size();
                quadFacing(a[i], a[j], b[j], b[i], hint);
            }
        };
        const auto sheet = [&](double insetU, double insetT, double along, int rows, int cols, bool reverse) {
            glBegin(DisplayPrimitive::Quads);
            for (int i = 0; i < rows; ++i)
                for (int j = 0; j < cols; ++j) {
                    const double uA = w.u0 + insetU + (w.u1 - w.u0 - 2 * insetU) * i / rows;
                    const double uB = w.u0 + insetU + (w.u1 - w.u0 - 2 * insetU) * (i + 1) / rows;
                    const double tA = w.t0 + insetT + (w.t1 - w.t0 - 2 * insetT) * j / cols;
                    const double tB = w.t0 + insetT + (w.t1 - w.t0 - 2 * insetT) * (j + 1) / cols;
                    const Vec a = skin(uA, tA, along), b = skin(uB, tA, along), c = skin(uB, tB, along), d = skin(uA, tB, along);
                    if (reverse)
                        quad(a, d, c, b);
                    else
                        quad(a, b, c, d);
                }
            glEnd();
        };
        // Continuous wrap sections follow the end face, the 8 mm corner, then a tapering side run.
        const double xEnd = front ? 2.35 : -2.35;
        const double tOuter = sign > 0 ? w.t1 : w.t0;
        const double tCorner = sign * 0.992;
        const double uMid = 0.5 * (w.u0 + w.u1);
        const double half0 = 0.5 * (w.u1 - w.u0);
        const auto wrapStation = [&](double s, double u, double lift) {
            Vec p{}, n{};
            if (s <= 0.42) {
                const double t = tOuter + (tCorner - tOuter) * (s / 0.42);
                p = designEnd(designCurve, xEnd, u, t);
                n = designEndNormal(xEnd, u, t);
            } else if (s <= 0.58) {
                const Vec sharp = designSide(designCurve, xEnd, u, sign);
                const auto join = joinBoundary(sharp, designSideNormal(xEnd, u, sign), designEndNormal(xEnd, u, sign));
                const double a = (s - 0.42) / 0.16;
                p = arcOn(join.center, join.onSecond, join.onFirst, a, join.radius);
                n = unit(p - join.center);
            } else {
                const double x = xEnd + (front ? -1. : 1.) * 0.11 * ((s - 0.58) / 0.42);
                p = designSide(designCurve, x, u, sign);
                n = designSideNormal(x, u, sign);
            }
            return std::pair{p + n * lift, n};
        };
        const auto wrapU = [&](double s, int j, int nU) {
            const double half = half0 * (1. - 0.52 * std::max(0., (s - 0.55) / 0.45));
            return (uMid - half) + 2. * half * j / nU;
        };
        const auto emitWrapSheet = [&](double liftOut, double liftIn, int nS, int nU) {
            std::vector<std::vector<Vec>> outer(nS + 1, std::vector<Vec>(nU + 1)), inner(nS + 1, std::vector<Vec>(nU + 1)), hint(nS + 1, std::vector<Vec>(nU + 1));
            for (int i = 0; i <= nS; ++i)
                for (int j = 0; j <= nU; ++j) {
                    const double s = double(i) / nS;
                    const auto o = wrapStation(s, wrapU(s, j, nU), liftOut);
                    const auto inn = wrapStation(s, wrapU(s, j, nU), liftIn);
                    outer[i][j] = o.first;
                    inner[i][j] = inn.first;
                    hint[i][j] = o.second;
                }
            constexpr double chamfer = 0.0006;
            std::vector<Vec> lip0(nS + 1), lip1(nS + 1), wall0(nS + 1), wall1(nS + 1);
            for (int i = 0; i <= nS; ++i) {
                const Vec along0 = outer[i][1] - outer[i][0], along1 = outer[i][nU - 1] - outer[i][nU];
                const double len0 = std::sqrt(dot(along0, along0)), len1 = std::sqrt(dot(along1, along1));
                lip0[i] = outer[i][0] + along0 * (len0 > 1e-9 ? chamfer / len0 : 0);
                lip1[i] = outer[i][nU] + along1 * (len1 > 1e-9 ? chamfer / len1 : 0);
                wall0[i] = outer[i][0] + (inner[i][0] - outer[i][0]) * 0.5;
                wall1[i] = outer[i][nU] + (inner[i][nU] - outer[i][nU]) * 0.5;
            }
            for (int i = 0; i < nS; ++i) {
                quadFacing(lip0[i], lip0[i + 1], outer[i + 1][1], outer[i][1], hint[i][0]);
                for (int j = 1; j < nU - 1; ++j)
                    quadFacing(outer[i][j], outer[i + 1][j], outer[i + 1][j + 1], outer[i][j + 1], hint[i][j]);
                quadFacing(outer[i][nU - 1], outer[i + 1][nU - 1], lip1[i + 1], lip1[i], hint[i][nU]);
                quadFacing(lip0[i], wall0[i], wall0[i + 1], lip0[i + 1], hint[i][0]);
                quadFacing(wall0[i], inner[i][0], inner[i + 1][0], wall0[i + 1], hint[i][0]);
                quadFacing(lip1[i], lip1[i + 1], wall1[i + 1], wall1[i], hint[i][nU]);
                quadFacing(wall1[i], wall1[i + 1], inner[i + 1][nU], inner[i][nU], hint[i][nU]);
            }
            for (int i = 0; i < nS; ++i)
                for (int j = 0; j < nU; ++j)
                    quadFacing(inner[i][j], inner[i][j + 1], inner[i + 1][j + 1], inner[i + 1][j], hint[i][j] * -1.);
            for (int end : {0, nS}) {
                const Vec hintEnd = hint[end][nU / 2] * (end ? 1. : -1.);
                std::vector<Vec> loopPts;
                loopPts.push_back(lip0[end]);
                for (int j = 1; j < nU; ++j)
                    loopPts.push_back(outer[end][j]);
                loopPts.push_back(lip1[end]);
                loopPts.push_back(wall1[end]);
                loopPts.push_back(inner[end][nU]);
                for (int j = nU - 1; j >= 0; --j)
                    loopPts.push_back(inner[end][j]);
                loopPts.push_back(wall0[end]);
                Vec center{};
                for (const Vec p : loopPts)
                    center = center + p;
                center = center * (1. / loopPts.size());
                for (std::size_t k = 0; k < loopPts.size(); ++k)
                    triFacing(center, loopPts[k], loopPts[(k + 1) % loopPts.size()], hintEnd);
            }
        };
        markVisual(front ? "head-lamp-wrap" : "tail-lamp-wrap");
        material(graphite, 18);
        glBegin(DisplayPrimitive::Triangles);
        emitWrapSheet(0.0014, 0.0004, 14, 10);
        orientTriangleBatch();
        glEnd();
        clearVisual();

        markVisual(front ? "head-lamp-gasket" : "tail-lamp-gasket");
        material(graphite, 12);
        glBegin(DisplayPrimitive::Triangles);
        {
            const auto outer = loop(0.004, 0.006, 0.0004, 8, 12);
            const auto inner = loop(0.018, 0.028, -0.0016 * (front ? 1. : -1.), 8, 12);
            ring(outer, inner, outward);
            const auto back = loop(0.018, 0.028, inward * 0.006, 8, 12);
            ring(inner, back, outward * -1);
        }
        orientTriangleBatch();
        glEnd();
        // Dark backing closes the visible gap between the gasket outer edge and the wrap.
        glBegin(DisplayPrimitive::Triangles);
        {
            const double tGasket = tOuter + (sign > 0 ? -0.006 : 0.006);
            constexpr int nB = 10;
            std::vector<Vec> gasket(nB + 1), inner(nB + 1), outerLip(nB + 1), backG(nB + 1), backI(nB + 1), backO(nB + 1);
            for (int j = 0; j <= nB; ++j) {
                const double u = wrapU(0, j, nB);
                gasket[j] = skin(u, tGasket, 0.0004);
                inner[j] = wrapStation(0, u, 0.0004).first;
                outerLip[j] = wrapStation(0, u, 0.0014).first;
                backG[j] = gasket[j] + outward * -0.0012;
                backI[j] = inner[j] + outward * -0.0012;
                backO[j] = outerLip[j] + outward * -0.0012;
            }
            for (int j = 0; j < nB; ++j) {
                quadFacing(gasket[j], gasket[j + 1], inner[j + 1], inner[j], outward);
                quadFacing(inner[j], inner[j + 1], outerLip[j + 1], outerLip[j], outward);
                quadFacing(backG[j], backI[j], backI[j + 1], backG[j + 1], outward * -1);
                quadFacing(backI[j], backO[j], backO[j + 1], backI[j + 1], outward * -1);
                quadFacing(gasket[j], backG[j], backG[j + 1], gasket[j + 1], outward);
                quadFacing(outerLip[j], outerLip[j + 1], backO[j + 1], backO[j], outward);
            }
            const auto cap = [&](int j, Vec hint) {
                const Vec pts[] = {gasket[j], inner[j], outerLip[j], backO[j], backI[j], backG[j]};
                triFacing(pts[0], pts[1], pts[4], hint);
                triFacing(pts[0], pts[4], pts[5], hint);
                triFacing(pts[1], pts[2], pts[3], hint);
                triFacing(pts[1], pts[3], pts[4], hint);
            };
            cap(0, outward * -1);
            cap(nB, outward);
        }
        orientTriangleBatch();
        glEnd();
        clearVisual();

        markVisual(front ? "head-lamp-cavity" : "tail-lamp-cavity");
        material(Color{.045f, .05f, .055f}, 8);
        glBegin(DisplayPrimitive::Triangles);
        {
            const auto mouth = loop(0.020, 0.032, inward * 0.004, 8, 12);
            const auto throat = loop(0.028, 0.042, inward * 0.034, 8, 12);
            ring(mouth, throat, outward * -1);
        }
        orientTriangleBatch();
        glEnd();
        sheet(0.030, 0.046, inward * 0.036, 6, 10, !front);
        clearVisual();

        markVisual(front ? "head-lamp-optic" : "tail-lamp-optic");
        material(front ? aluminium : Color{.42f, .08f, .06f}, 48);
        for (int i = 0; i < 2; ++i) {
            const double t = 0.5 * (w.t0 + w.t1) + sign * (i == 0 ? -0.08 : 0.08);
            const double u = 0.5 * (w.u0 + w.u1);
            const Vec back = skin(u, t, inward * 0.036);
            const Vec c = skin(u, t, inward * 0.028);
            // The post lands on the cavity floor. The cup stays behind the curved inner lens.
            cylinder(back, c, 0.0045, graphite, 10);
            cylinder(c, c + Vec{inward * -0.006, 0, 0}, front ? 0.012 : 0.011, front ? aluminium : Color{.42f, .08f, .06f}, 14);
        }
        clearVisual();

        markVisual(front ? "head-lamp-guide" : "tail-lamp-guide");
        material(front ? Color{.72f, .78f, .82f} : Color{.55f, .08f, .06f}, 64);
        std::vector<std::pair<Vec, Vec>> guideFeet;
        glBegin(DisplayPrimitive::Triangles);
        {
            const double tGuide = sign > 0 ? w.t0 + 0.055 : w.t1 - 0.055;
            std::vector<Vec> a, b, c, d;
            const auto guidePoint = [&](double u, double t, double zOff) {
                auto p = skin(u, t, inward * 0.012);
                p.z += zOff;
                return p;
            };
            for (int i = 0; i <= 12; ++i) {
                const double u = w.u0 + 0.04 + (w.u1 - w.u0 - 0.08) * i / 12;
                a.push_back(guidePoint(u, tGuide, 0.0022));
                b.push_back(guidePoint(u, tGuide + sign * 0.018, 0.0022));
                c.push_back(guidePoint(u, tGuide + sign * 0.018, -0.0022));
                d.push_back(guidePoint(u, tGuide, -0.0022));
            }
            for (int i = 0; i < 12; ++i) {
                quadFacing(a[i], a[i + 1], b[i + 1], b[i], Vec{0, 0, 1});
                quadFacing(b[i], b[i + 1], c[i + 1], c[i], Vec{0, sign, 0});
                quadFacing(c[i], c[i + 1], d[i + 1], d[i], Vec{0, 0, -1});
                quadFacing(d[i], d[i + 1], a[i + 1], a[i], Vec{0, -sign, 0});
            }
            quadFacing(a.front(), b.front(), c.front(), d.front(), Vec{-inward, 0, 0});
            quadFacing(a.back(), d.back(), c.back(), b.back(), outward);
            // Outer light strip shares the wrap stations and stays behind the lens.
            constexpr int gS = 14, gU = 4;
            std::vector<std::vector<Vec>> gA(gS + 1, std::vector<Vec>(gU + 1)), gB(gS + 1, std::vector<Vec>(gU + 1));
            std::vector<std::vector<Vec>> gC(gS + 1, std::vector<Vec>(gU + 1)), gD(gS + 1, std::vector<Vec>(gU + 1));
            for (int i = 0; i <= gS; ++i)
                for (int j = 0; j <= gU; ++j) {
                    const double s = double(i) / gS;
                    const double uLo = wrapU(s, 7, 10), uHi = wrapU(s, 9, 10);
                    const double u = uLo + (uHi - uLo) * j / gU;
                    gA[i][j] = wrapStation(s, u, 0.0022).first;
                    gB[i][j] = wrapStation(s, u, 0.0022).first;
                    gC[i][j] = wrapStation(s, u, 0.0016).first;
                    gD[i][j] = wrapStation(s, u, 0.0016).first;
                }
            for (int i = 0; i < gS; ++i)
                for (int j = 0; j < gU; ++j) {
                    const Vec hint = wrapStation(double(i) / gS, wrapU(double(i) / gS, 8, 10), 0).second;
                    quadFacing(gA[i][j], gA[i + 1][j], gA[i + 1][j + 1], gA[i][j + 1], hint);
                    quadFacing(gD[i][j], gD[i][j + 1], gD[i + 1][j + 1], gD[i + 1][j], hint * -1.);
                }
            for (int i = 0; i < gS; ++i) {
                const Vec hint = wrapStation(double(i) / gS, wrapU(double(i) / gS, 8, 10), 0).second;
                quadFacing(gA[i][0], gD[i][0], gD[i + 1][0], gA[i + 1][0], hint);
                quadFacing(gA[i][gU], gA[i + 1][gU], gD[i + 1][gU], gD[i][gU], hint);
            }
            for (int j = 0; j < gU; ++j) {
                const Vec hint = wrapStation(0, wrapU(0, 8, 10), 0).second;
                quadFacing(gA[0][j], gA[0][j + 1], gD[0][j + 1], gD[0][j], hint);
                quadFacing(gA[gS][j], gD[gS][j], gD[gS][j + 1], gA[gS][j + 1], hint);
            }
            guideFeet.clear();
            for (int i : {2, 9}) {
                const double u = w.u0 + 0.04 + (w.u1 - w.u0 - 0.08) * i / 12;
                const Vec foot = skin(u, tGuide, inward * 0.036);
                guideFeet.push_back({foot, (a[i] + d[i]) * 0.5});
            }
        }
        orientTriangleBatch();
        glEnd();
        for (const auto& foot : guideFeet)
            cylinder(foot.first, foot.second, 0.0022, graphite, 8);
        clearVisual();

        markVisual(front ? "head-lamp-lens" : "tail-lamp-lens");
        style.blend = true;
        material(front ? Color{.70f, .76f, .80f, .38f} : Color{.42f, .05f, .04f, .62f}, 96);
        glBegin(DisplayPrimitive::Triangles);
        {
            constexpr int nu = 8, nt = 12;
            const double u0 = w.u0 + 0.016, u1 = w.u1 - 0.016;
            const double t0 = sign > 0 ? w.t0 + 0.026 : w.t0 + 0.010;
            const double t1 = sign > 0 ? w.t1 - 0.010 : w.t1 - 0.026;
            const auto grid = [&](double along) {
                std::vector<std::vector<Vec>> pts(nu + 1, std::vector<Vec>(nt + 1));
                for (int i = 0; i <= nu; ++i)
                    for (int j = 0; j <= nt; ++j)
                        pts[i][j] = skin(u0 + (u1 - u0) * i / nu, t0 + (t1 - t0) * j / nt, along);
                return pts;
            };
            const auto frontG = grid(0.0010);
            const auto backG = grid(inward * 0.0032);
            for (int i = 0; i < nu; ++i)
                for (int j = 0; j < nt; ++j) {
                    quadFacing(frontG[i][j], frontG[i + 1][j], frontG[i + 1][j + 1], frontG[i][j + 1], outward);
                    quadFacing(backG[i][j], backG[i][j + 1], backG[i + 1][j + 1], backG[i + 1][j], outward * -1);
                }
            const auto wall = [&](Vec a, Vec b, Vec c, Vec d) { quadFacing(a, b, c, d, outward); };
            for (int j = 0; j < nt; ++j)
                wall(frontG[0][j], backG[0][j], backG[0][j + 1], frontG[0][j + 1]);
            for (int i = 0; i < nu; ++i)
                wall(frontG[i][nt], frontG[i + 1][nt], backG[i + 1][nt], backG[i][nt]);
            for (int j = nt; j > 0; --j)
                wall(frontG[nu][j], frontG[nu][j - 1], backG[nu][j - 1], backG[nu][j]);
            for (int i = nu; i > 0; --i)
                wall(frontG[i][0], frontG[i - 1][0], backG[i - 1][0], backG[i][0]);
            // Carry the outer lens band around the corner, outside the guide, and close only the rim.
            constexpr int lS = 14, lU = 10;
            std::vector<std::vector<Vec>> lensOut(lS + 1, std::vector<Vec>(lU + 1)), lensIn(lS + 1, std::vector<Vec>(lU + 1));
            for (int i = 0; i <= lS; ++i)
                for (int j = 0; j <= lU; ++j) {
                    const double s = double(i) / lS;
                    const double u = wrapU(s, j, lU);
                    lensOut[i][j] = wrapStation(s, u, 0.0032).first;
                    lensIn[i][j] = wrapStation(s, u, 0.0026).first;
                }
            for (int i = 0; i < lS; ++i)
                for (int j = 0; j < lU; ++j) {
                    const Vec hint = wrapStation(double(i) / lS, wrapU(double(i) / lS, j, lU), 0).second;
                    quadFacing(lensOut[i][j], lensOut[i + 1][j], lensOut[i + 1][j + 1], lensOut[i][j + 1], hint);
                    quadFacing(lensIn[i][j], lensIn[i][j + 1], lensIn[i + 1][j + 1], lensIn[i + 1][j], hint * -1.);
                }
            for (int i = 0; i < lS; ++i) {
                const Vec hint = wrapStation(double(i) / lS, wrapU(double(i) / lS, 5, lU), 0).second;
                quadFacing(lensOut[i][0], lensIn[i][0], lensIn[i + 1][0], lensOut[i + 1][0], hint);
                quadFacing(lensOut[i][lU], lensOut[i + 1][lU], lensIn[i + 1][lU], lensIn[i][lU], hint);
            }
            for (int j = 0; j < lU; ++j) {
                const Vec hint = wrapStation(0, wrapU(0, j, lU), 0).second;
                quadFacing(lensOut[0][j], lensOut[0][j + 1], lensIn[0][j + 1], lensIn[0][j], hint);
                quadFacing(lensOut[lS][j], lensIn[lS][j], lensIn[lS][j + 1], lensOut[lS][j + 1], hint);
            }
        }
        orientTriangleBatch();
        glEnd();
        style.blend = false;
        clearVisual();
    }
    void designBumperAndTail(bool electric) {
        const Color skirt = graphite;
        // Front lower opening: thick lip and a recessed inner layer. No equal metal bars.
        markVisual("front-bumper");
        material(graphite, 16);
        glBegin(DisplayPrimitive::Quads);
        for (int i = 0; i < 8; ++i)
            for (int j = 0; j < 28; ++j) {
                const double u0 = .10 + .28 * i / 8, u1 = .10 + .28 * (i + 1) / 8;
                const double t0 = -.70 + 1.40 * j / 28, t1 = -.70 + 1.40 * (j + 1) / 28;
                if (insideBumperWindow(2.35, 0.5 * (u0 + u1), 0.5 * (t0 + t1)))
                    continue;
                auto p = [&](double u, double t) {
                    auto q = designEnd(designCurve, 2.35, u, t);
                    q.x += .003;
                    return q;
                };
                quad(p(u0, t0), p(u1, t0), p(u1, t1), p(u0, t1));
            }
        glEnd();
        material(Color{.04f, .045f, .05f}, 8);
        patch([&](double u, double v) {
            auto p = designEnd(designCurve, 2.35, .145 + .15 * u, -.52 + 1.04 * v);
            p.x -= .022;
            return p;
        },
              6, 20);
        glBegin(DisplayPrimitive::Triangles);
        {
            const auto rim = [&](double u, double t, double along) {
                auto p = designEnd(designCurve, 2.35, u, t);
                p.x += along;
                return p;
            };
            std::vector<Vec> outer, inner, deep;
            const int n = 24;
            const auto push = [&](double u, double t) {
                outer.push_back(rim(u, t, .003));
                inner.push_back(rim(u, t, -.004));
                deep.push_back(rim(u, t, -.022));
            };
            for (int i = 0; i < n; ++i)
                push(.145, -.52 + 1.04 * i / n);
            for (int i = 0; i < n; ++i)
                push(.145 + .15 * i / n, .52);
            for (int i = 0; i < n; ++i)
                push(.295, .52 - 1.04 * i / n);
            for (int i = 0; i < n; ++i)
                push(.295 - .15 * i / n, -.52);
            for (std::size_t i = 0; i < outer.size(); ++i) {
                const std::size_t j = (i + 1) % outer.size();
                quadFacing(outer[i], outer[j], inner[j], inner[i], Vec{1, 0, 0});
                quadFacing(inner[i], inner[j], deep[j], deep[i], Vec{0, 0, -1});
            }
        }
        orientTriangleBatch();
        glEnd();
        clearVisual();

        markVisual("side-skirt");
        material(skirt, 14);
        // Follow the design-shell stations. A 24-sample chord with a 2 mm vertex
        // offset left the visible outer face inside the denser shell.
        std::vector<double> shellX, shellT;
        designSamples(shellX, shellT);
        const auto addStation = [](std::vector<double>& stations, double x) {
            for (double existing : stations)
                if (std::abs(existing - x) < 1e-9)
                    return;
            stations.push_back(x);
        };
        const std::vector<double> skirtU{0.04, 0.08, 0.15, 0.16};
        for (const double sign : {-1., 1.}) {
            std::vector<double> stations;
            addStation(stations, -1.85);
            addStation(stations, 1.85);
            for (double x : shellX)
                if (x > -1.85 + 1e-9 && x < 1.85 - 1e-9)
                    addStation(stations, x);
            for (double cut : {.88, -.25, -1.10})
                for (double x : {cut - gapHalfX, cut + gapHalfX})
                    if (x > -1.85 && x < 1.85)
                        addStation(stations, x);
            std::sort(stations.begin(), stations.end());
            std::vector<double> run;
            const auto sample = [&](double x, double u) {
                const Vec n = designSideNormal(x, u, sign);
                return designSide(designCurve, x, u, sign) + n * .002;
            };
            const auto flush = [&] {
                if (run.size() < 2) {
                    run.clear();
                    return;
                }
                constexpr double thick = .004, chamfer = .0006;
                const Vec down{0, 0, -1}, up{0, 0, 1};
                glBegin(DisplayPrimitive::Triangles);
                for (std::size_t i = 0; i + 1 < run.size(); ++i) {
                    for (std::size_t k = 0; k + 1 < skirtU.size(); ++k) {
                        const Vec n = designSideNormal(0.5 * (run[i] + run[i + 1]), 0.5 * (skirtU[k] + skirtU[k + 1]), sign);
                        quadFacing(sample(run[i], skirtU[k]), sample(run[i + 1], skirtU[k]), sample(run[i + 1], skirtU[k + 1]), sample(run[i], skirtU[k + 1]), n);
                    }
                    const Vec n0 = designSideNormal(run[i], .04, sign);
                    const Vec n1 = designSideNormal(run[i + 1], .04, sign);
                    const Vec lo0 = sample(run[i], .04), lo1 = sample(run[i + 1], .04);
                    const Vec loC0 = lo0 - n0 * chamfer + down * chamfer, loC1 = lo1 - n1 * chamfer + down * chamfer;
                    quadFacing(lo0, loC0, loC1, lo1, down - n0);
                    quadFacing(loC0, lo0 - n0 * thick, lo1 - n1 * thick, loC1, down);
                    const Vec t0 = designSideNormal(run[i], .16, sign);
                    const Vec t1 = designSideNormal(run[i + 1], .16, sign);
                    const Vec hi0 = sample(run[i], .16), hi1 = sample(run[i + 1], .16);
                    const Vec hiC0 = hi0 - t0 * chamfer + up * chamfer, hiC1 = hi1 - t1 * chamfer + up * chamfer;
                    quadFacing(hi0, hi1, hiC1, hiC0, up - t0);
                    quadFacing(hiC0, hiC1, hi1 - t1 * thick, hi0 - t0 * thick, up);
                }
                const auto cap = [&](double x, double along) {
                    const Vec hint{along, 0, 0};
                    for (std::size_t k = 0; k + 1 < skirtU.size(); ++k) {
                        const Vec n0 = designSideNormal(x, skirtU[k], sign);
                        const Vec n1 = designSideNormal(x, skirtU[k + 1], sign);
                        const Vec a = sample(x, skirtU[k]), b = sample(x, skirtU[k + 1]);
                        const Vec ac = a - n0 * chamfer + hint * chamfer, bc = b - n1 * chamfer + hint * chamfer;
                        quadFacing(a, b, bc, ac, hint - n0);
                        quadFacing(ac, bc, b - n1 * thick, a - n0 * thick, hint);
                    }
                };
                cap(run.front(), -1);
                cap(run.back(), 1);
                const auto cornerPatch = [&](double x, double u, double along, Vec rise) {
                    const Vec n = designSideNormal(x, u, sign);
                    const Vec outer = sample(x, u);
                    const Vec topC = outer - n * chamfer + rise * chamfer;
                    const Vec endC = outer - n * chamfer + Vec{along, 0, 0} * chamfer;
                    const Vec corner = outer - n * chamfer + rise * chamfer + Vec{along, 0, 0} * chamfer;
                    const Vec mount = outer - n * thick;
                    quadFacing(outer, topC, corner, endC, rise + Vec{along, 0, 0} - n);
                    triFacing(topC, corner, mount, rise - n);
                    triFacing(corner, endC, mount, Vec{along, 0, 0} - n);
                };
                cornerPatch(run.front(), .16, -1, up);
                cornerPatch(run.front(), .04, -1, down);
                cornerPatch(run.back(), .16, 1, up);
                cornerPatch(run.back(), .04, 1, down);
                orientTriangleBatch();
                glEnd();
                run.clear();
            };
            for (double x : stations) {
                if (std::abs(std::abs(x) - wheelX) < .48) {
                    flush();
                    continue;
                }
                run.push_back(x);
            }
            flush();
        }
        clearVisual();

        designRearLower(electric);
    }
    // Exposed diffuser edges are continuously joined to the paint, seat or
    // undertray. Keep the fascia/undertray break to a two-land chamfer.
    Vec rearReturnStart(double t) const {
        return rearPanelPoint(t, 0) + Vec{.0016, 0, -.0012};
    }
    Vec rearReturnPoint(double t, double s) const {
        const Vec back = rearReturnStart(t);
        // Keep the return advancing in X even where the tail wraps forward of
        // the original floor edge. The corner lands farther onto that floor.
        constexpr double floorX = -2.2, blend = .010;
        const double advance = back.x + .030 - floorX;
        const double v = std::clamp((advance + blend) / (2 * blend), 0., 1.);
        const double floorJoin = floorX + blend * v * v + std::max(0., advance - blend);
        const Vec front{floorJoin, .70 * t / rearDiffuserHalfT, .22};
        return back + (front - back) * s;
    }
    Vec rearReturnNormal(double t, double s) const {
        const Vec across = rearReturnPoint(t + .0001, s) - rearReturnPoint(t - .0001, s);
        const Vec forward = rearReturnPoint(t, 1) - rearReturnStart(t);
        return unit(cross(across, forward));
    }
    std::vector<Vec> rearExhaustBoundary(double side, const std::vector<double>& stations) const {
        std::vector<Vec> boundary;
        const auto withinBay = [](double t) { return t >= exhaustInnerT && t <= exhaustOuterT; };
        for (const double t : stations)
            if (withinBay(t) && t < exhaustOuterT)
                boundary.push_back(rearPanelPoint(side * t, 0));
        for (int j = 0; j < rearPanelRows; ++j)
            boundary.push_back(rearPanelPoint(side * exhaustOuterT, double(j) / rearPanelRows));
        for (auto i = stations.rbegin(); i != stations.rend(); ++i)
            if (withinBay(*i) && *i > exhaustInnerT)
                boundary.push_back(rearPanelPoint(side * *i, 1));
        for (int j = rearPanelRows; j > 0; --j)
            boundary.push_back(rearPanelPoint(side * exhaustInnerT, double(j) / rearPanelRows));
        return boundary;
    }
    void designRearOutlet(Vec center, const std::vector<Vec>& boundary) {
        constexpr double tipOuter = .044, tipInner = .038, mountDepth = .040, lipRadius = .0012;
        const Vec mouth = center + Vec{-.042, 0, 0};
        const Vec rearward{-1, 0, 0};
        std::vector<Vec> radials, opening;
        radials.reserve(boundary.size());
        opening.reserve(boundary.size());
        for (const Vec p : boundary) {
            const Vec r = unit(Vec{0, p.y - center.y, p.z - center.z});
            const Vec edge = center + r * exhaustOpeningRadius;
            radials.push_back(r);
            opening.push_back(rearEndAtYZ(edge));
        }

        markVisual("rear-diffuser");
        material(graphite, 14);
        glBegin(DisplayPrimitive::Quads);
        std::vector<Vec> transition, boundaryNormals, transitionNormals, openingNormals;
        for (std::size_t i = 0; i < opening.size(); ++i) {
            const Vec mid = rearEndAtYZ((boundary[i] + opening[i]) * .5);
            transition.push_back(mid);
            boundaryNormals.push_back(rearEndNormalAt(boundary[i]));
            transitionNormals.push_back(rearEndNormalAt(mid));
            openingNormals.push_back(rearEndNormalAt(opening[i]));
        }
        for (std::size_t i = 0; i < opening.size(); ++i) {
            const std::size_t j = (i + 1) % opening.size();
            emitDesignQuad(boundary[i], boundary[j], transition[j], transition[i],
                           boundaryNormals[i], boundaryNormals[j], transitionNormals[j], transitionNormals[i]);
            emitDesignQuad(transition[i], transition[j], opening[j], opening[i],
                           transitionNormals[i], transitionNormals[j], openingNormals[j], openingNormals[i]);
        }
        glEnd();

        const auto axial = [&](std::size_t i, double depth, double radius) {
            return mouth + Vec{depth, 0, 0} + radials[i] * radius;
        };
        materialSolid = ++materialSolidCount;
        markVisual("exhaust-seat");
        material(graphite, 16);
        const auto seatFace = [&](std::size_t i, double f) {
            if (f == 0)
                return opening[i];
            if (f == 1)
                return axial(i, mountDepth, tipOuter);
            const double r = exhaustOpeningRadius + (tipOuter - exhaustOpeningRadius) * f;
            const Vec surface = rearEndAtYZ(center + radials[i] * r);
            const double blend = f * f * (3. - 2. * f);
            return surface + Vec{(mouth.x + mountDepth - surface.x) * blend, 0, 0};
        };
        const auto seatNormal = [&](std::size_t i, double f) {
            if (f == 0)
                return openingNormals[i];
            const auto count = opening.size();
            const Vec along = seatFace(i, std::min(f + .001, 1.)) - seatFace(i, f - .001);
            const Vec across = seatFace((i + 1) % count, f) - seatFace((i + count - 1) % count, f);
            const Vec n = unit(cross(across, along));
            return n.x > 0 ? n * -1 : n;
        };
        glBegin(DisplayPrimitive::Quads);
        constexpr std::array seatRows{0., .18, .44, .72, 1.};
        for (std::size_t i = 0; i < opening.size(); ++i) {
            const std::size_t j = (i + 1) % opening.size();
            for (std::size_t row = 0; row + 1 < seatRows.size(); ++row) {
                const double a = seatRows[row], b = seatRows[row + 1];
                emitDesignQuad(seatFace(i, a), seatFace(j, a), seatFace(j, b), seatFace(i, b),
                               seatNormal(i, a), seatNormal(j, a), seatNormal(j, b), seatNormal(i, b));
            }
        }
        glEnd();
        glBegin(DisplayPrimitive::Triangles);
        for (std::size_t i = 0; i < opening.size(); ++i) {
            const std::size_t j = (i + 1) % opening.size();
            const Vec radial = radials[i] + radials[j];
            const Vec mountI = axial(i, mountDepth, tipOuter), mountJ = axial(j, mountDepth, tipOuter);
            const Vec thickness{.005, 0, 0};
            quadFacing(mountI, mountJ, mountJ + thickness, mountI + thickness, radial * -1);
            quadFacing(mountI + thickness, mountJ + thickness, opening[j] + thickness, opening[i] + thickness, rearward * -1);
            quadFacing(opening[i], opening[j], opening[j] + thickness, opening[i] + thickness, radial);
        }
        orientTriangleBatch();
        glEnd();

        struct Section {
            double depth, radius, normalX, normalR;
        };
        const auto sweep = [&](const auto& sections) {
            for (std::size_t k = 0; k + 1 < sections.size(); ++k) {
                const Section a = sections[k], b = sections[k + 1];
                for (std::size_t i = 0; i < radials.size(); ++i) {
                    const std::size_t j = (i + 1) % radials.size();
                    const auto n = [&](std::size_t l, Section s) { return Vec{s.normalX, 0, 0} + radials[l] * s.normalR; };
                    emitDesignQuad(axial(i, a.depth, a.radius), axial(j, a.depth, a.radius),
                                   axial(j, b.depth, b.radius), axial(i, b.depth, b.radius),
                                   n(i, a), n(j, a), n(j, b), n(i, b));
                }
            }
        };
        markVisual("exhaust-tip");
        material(Color{.25f, .28f, .30f}, 42);
        glBegin(DisplayPrimitive::Quads);
        std::array<Section, 10> lip;
        lip.front() = {mountDepth, tipOuter, 0, 1};
        // Roll each metal rim edge by 1.2 mm. The face land between the arcs
        // has real radial thickness and joins the inner wall without a seam.
        for (int k = 0; k < 4; ++k) {
            const double a = .5 * pi * k / 3;
            const double x = lipRadius * (1 - std::sin(a));
            const double r = lipRadius * (1 - std::cos(a));
            lip[1 + k] = {x, tipOuter - r, -std::sin(a), std::cos(a)};
            lip[8 - k] = {x, tipInner + r, -std::sin(a), -std::cos(a)};
        }
        lip.back() = {.006, tipInner, 0, -1};
        sweep(lip);
        glEnd();

        markVisual("exhaust-liner");
        material(Color{.028f, .030f, .032f}, 8);
        glBegin(DisplayPrimitive::Quads);
        const std::array<Section, 4> lining{{{.006, tipInner, 0, -1}, {.034, .0375, -.025, -1}, {.080, .035, -.07, -1}, {.115, .0315, -.07, -1}}};
        sweep(lining);
        glEnd();

        markVisual("exhaust-cavity");
        material(Color{.012f, .014f, .016f}, 5);
        glBegin(DisplayPrimitive::Quads);
        const std::array<Section, 4> chamber{{lining.back(), {.139, .030, -.14, -1}, {.144, .027, -.75, -.65}, {.145, .024, -1, 0}}};
        sweep(chamber);
        glEnd();
        glBegin(DisplayPrimitive::Triangles);
        const Vec bottom = mouth + Vec{chamber.back().depth, 0, 0};
        for (std::size_t i = 0; i < radials.size(); ++i)
            triFacing(bottom, bottom + radials[i] * chamber.back().radius,
                      bottom + radials[(i + 1) % radials.size()] * chamber.back().radius, rearward);
        orientTriangleBatch();
        glEnd();
        clearVisual();
    }
    void designRearFins() {
        struct Fin {
            double t, start, end, halfWidth, drop;
        };
        constexpr std::array<Fin, 5> fins{{{-.43, -.35, .81, .0046, .015}, {-.17, -.58, .88, .0052, .019}, {0, -.22, .75, .0037, .012}, {.17, -.58, .88, .0052, .019}, {.43, -.35, .81, .0046, .015}}};
        markVisual("rear-fin");
        material(graphite, 14);
        glBegin(DisplayPrimitive::Triangles);
        constexpr double cut = .00065;
        for (const auto& fin : fins) {
            const auto ring = [&](double f, double width, double drop, double topInset = 0.) {
                const Vec root = rearReturnPoint(fin.t, f);
                // The root enters the undertray. Both end caps also retreat
                // at the upper land so the two exposed edges have a chamfer.
                const double tip = width * .58;
                return std::array<Vec, 8>{
                    root + Vec{0, -width + cut, .0014 - topInset}, root + Vec{0, width - cut, .0014 - topInset},
                    root + Vec{0, width, .00065 - topInset}, root + Vec{0, tip, -drop + cut},
                    root + Vec{0, tip - cut, -drop}, root + Vec{0, cut - tip, -drop},
                    root + Vec{0, -tip, -drop + cut}, root + Vec{0, -width, .00065 - topInset}};
            };
            constexpr double topEndInset = .001;
            constexpr double fasciaClearanceStation = -.045, mountStation = .06;
            const double rearShoulder = fin.start + .022;
            const double approach = (fasciaClearanceStation - rearShoulder) / (mountStation - rearShoulder);
            // Lower the exposed crest as it passes under the fascia edge.
            // The root still beds into the return along the mounting run.
            const std::array rings = {
                ring(fin.start, fin.halfWidth * .73 - cut, fin.drop * .44 - cut, topEndInset),
                ring(rearShoulder, fin.halfWidth * .73, fin.drop * .44),
                ring(fasciaClearanceStation, fin.halfWidth * (.73 + .27 * approach), fin.drop * (.44 + .56 * approach), .002),
                ring(mountStation, fin.halfWidth, fin.drop),
                ring(.49, fin.halfWidth * .85, fin.drop * .48),
                ring(fin.end - .022, fin.halfWidth * .68, .0028),
                ring(fin.end, fin.halfWidth * .68 - cut, .0028 - cut, topEndInset)};
            constexpr std::array<Vec, 8> hints{{{0, 0, 1}, {0, 1, 1}, {0, 1, 0}, {0, 1, -1}, {0, 0, -1}, {0, -1, -1}, {0, -1, 0}, {0, -1, 1}}};
            for (std::size_t k = 0; k + 1 < rings.size(); ++k) {
                const bool capChamfer = k == 0 || k + 2 == rings.size();
                for (std::size_t i = 0; i < hints.size(); ++i) {
                    const auto j = (i + 1) % hints.size();
                    const auto n = [&](std::size_t section, std::size_t corner) {
                        const auto first = capChamfer ? k : std::max(std::size_t{1}, section - 1);
                        const auto last = capChamfer ? k + 1 : std::min(rings.size() - 2, section + 1);
                        const Vec span = rings[section][j] - rings[section][i];
                        const Vec along = rings[last][corner] - rings[first][corner];
                        const Vec normalAtCorner = unit(cross(span, along));
                        return dot(normalAtCorner, hints[i]) < 0 ? normalAtCorner * -1 : normalAtCorner;
                    };
                    const Vec a = rings[k][i], b = rings[k][j], c = rings[k + 1][j], d = rings[k + 1][i];
                    const Vec na = n(k, i), nb = n(k, j), nc = n(k + 1, j), nd = n(k + 1, i);
                    emitDesignTriangle(a, b, c, na, nb, nc);
                    emitDesignTriangle(a, c, d, na, nc, nd);
                }
            }
            for (std::size_t i = 1; i + 1 < hints.size(); ++i) {
                triFacing(rings.front()[0], rings.front()[i], rings.front()[i + 1], {-1, 0, 0});
                triFacing(rings.back()[0], rings.back()[i], rings.back()[i + 1], {1, 0, 0});
            }
        }
        orientTriangleBatch();
        glEnd();
        clearVisual();
    }
    void designRearLower(bool electric) {
        std::vector<double> xs, ts;
        designSamples(xs, ts);
        const auto stations = rearPanelStations(ts);
        markVisual("rear-diffuser");
        material(graphite, 14);
        const auto n = [&](double t, double row) { return designEndNormal(rearEndX, row * rearDiffuserTop(t), t); };
        glBegin(DisplayPrimitive::Quads);
        for (std::size_t i = 1; i + 2 < stations.size(); ++i) {
            const double a = stations[i], b = stations[i + 1];
            const double middle = std::abs(.5 * (a + b));
            if (!electric && middle > exhaustInnerT && middle < exhaustOuterT)
                continue;
            for (int j = 0; j < rearPanelRows; ++j) {
                const double lo = double(j) / rearPanelRows, hi = double(j + 1) / rearPanelRows;
                emitDesignQuad(rearPanelPoint(a, lo), rearPanelPoint(a, hi), rearPanelPoint(b, hi), rearPanelPoint(b, lo),
                               n(a, lo), n(a, hi), n(b, hi), n(b, lo));
            }
        }
        glEnd();
        // At each outer end the rows meet at a single point. Join the
        // neighboring column with triangles before the diffuser rolls away.
        glBegin(DisplayPrimitive::Triangles);
        for (const auto side : {std::size_t{0}, stations.size() - 1}) {
            const double tEnd = stations[side], tInner = stations[side == 0 ? 1 : side - 1];
            for (int j = 0; j < rearPanelRows; ++j) {
                const double lo = double(j) / rearPanelRows, hi = double(j + 1) / rearPanelRows;
                emitDesignTriangle(rearPanelPoint(tEnd, 0), rearPanelPoint(tInner, lo), rearPanelPoint(tInner, hi),
                                   n(tEnd, 0), n(tInner, lo), n(tInner, hi));
            }
        }
        glEnd();
        clearVisual();
        const auto diffuserSolid = materialSolid;
        if (!electric)
            for (const double side : {-1., 1.}) {
                materialSolid = diffuserSolid;
                designRearOutlet(exhaustCenter(side), rearExhaustBoundary(side, stations));
            }

        markVisual("rear-return");
        material(graphite, 14);
        glBegin(DisplayPrimitive::Quads);
        for (std::size_t i = 0; i + 1 < stations.size(); ++i) {
            const double a = stations[i], b = stations[i + 1];
            const Vec q0 = rearPanelPoint(a, 0), q1 = rearPanelPoint(b, 0);
            const Vec m0 = q0 + Vec{.0006, 0, -.0007}, m1 = q1 + Vec{.0006, 0, -.0007};
            const Vec faceA = designEndNormal(rearEndX, 0, a), faceB = designEndNormal(rearEndX, 0, b);
            const Vec trayA = rearReturnNormal(a, 0), trayB = rearReturnNormal(b, 0);
            const Vec rollA = unit(faceA + trayA), rollB = unit(faceB + trayB);
            emitDesignQuad(q0, q1, m1, m0, faceA, faceB, rollB, rollA);
            emitDesignQuad(m0, m1, rearReturnStart(b), rearReturnStart(a), rollA, rollB, trayB, trayA);
            emitDesignQuad(rearReturnStart(a), rearReturnStart(b), rearReturnPoint(b, 1), rearReturnPoint(a, 1),
                           trayA, trayB, rearReturnNormal(b, 1), rearReturnNormal(a, 1));
        }
        glEnd();
        clearVisual();
        const auto trimSolid = materialSolid;
        materialSolid = diffuserSolid;
        designRearFins();
        materialSolid = trimSolid;
    }
    void trim(bool electric) {
        const auto face = [&](double x, double u, double t) {
            return presentation == DisplayPresentation::Design ? designEnd(designCurve, x, u, t) : endFace(x, u, t);
        };
        const auto deck = [&](double x, double t) {
            return presentation == DisplayPresentation::Design ? designTop(designCurve, x, t) : top(x, t);
        };
        const auto flank = [&](double x, double u, double sign) {
            return presentation == DisplayPresentation::Design ? designSide(designCurve, x, u, sign) : side(x, u, sign);
        };
        if (presentation == DisplayPresentation::Design)
            ensureDesignShell();
        for (double s : {-1., 1.}) {
            // Rolled lip on the shell opening: outer skin, 4.5 mm radius, inboard return.
            // The liner sits deeper in the well so the two skins do not share a plane.
            for (double axle : {-wheelX, wheelX})
                archFurniture(axle, s);
            if (presentation == DisplayPresentation::Design) {
                // 3.6 mm by 3.5 mm visual sample. Not a measured production gap.
                emitDoorSlots(s);
                doorHandle(.42, .42, s);
                doorHandle(-.62, .42, s);
                mirrorAssembly(s);
            } else
                // 3.5 mm visual sample grooves follow the side surface. They are not a measured production gap.
                for (double x : {-.25, .88, -1.12}) {
                    std::vector<Vec> gap;
                    for (int k = 1; k <= 16; ++k)
                        gap.push_back(flank(x, .08 + .72 * k / 16., s));
                    channel(gap, .002, .0035, graphite, "panel-gap");
                }
            // The shoulder is a surface highlight. A graphite belt is not drawn on the design skin.
            if (presentation != DisplayPresentation::Design) {
                std::vector<Vec> belt;
                const auto flushBelt = [&] {
                    if (belt.size() >= 2)
                        channel(belt, .0032, .0025, graphite, "beltline");
                    belt.clear();
                };
                for (int k = 0; k <= 28; ++k) {
                    const double x = -1.5 + 2.45 * k / 28.;
                    if (std::abs(x - wheelX) < .50 || std::abs(x + wheelX) < .50) {
                        flushBelt();
                        continue;
                    }
                    belt.push_back(flank(x, .76, s));
                }
                flushBelt();
            }
            if (presentation != DisplayPresentation::Design) {
                for (double x : {.15, -.75})
                    housing({x, s * (width(x) + .007), .80}, {.065, .012, .012}, graphite);
                pipe({{.65, s * .80, .99}, {.56, s * 1.02, 1.03}}, .016, graphite);
                housing({.49, s * 1.04, 1.04}, {.105, .065, .036}, paint);
                markVisual("mirror-lens");
                style.blend = true;
                material(Color{.04f, .05f, .06f, .62f}, 80);
                {
                    const double y = s * (1.04 + .065 + .003);
                    glBegin(DisplayPrimitive::Quads);
                    quad({.40, y, 1.02}, {.58, y, 1.02}, {.58, y, 1.06}, {.40, y, 1.06});
                    glEnd();
                }
                style.blend = false;
                clearVisual();
            }
            if (presentation == DisplayPresentation::Design) {
                designLamp(true, s);
                designLamp(false, s);
            } else {
                // Head lamp: cavity, gasket, lens and two optics. No unlit light-strip.
                markVisual("head-lamp");
                material(graphite, 10);
                patch([=](double u, double v) {auto p=face(2.35,.66+.18*u,s*(.34+.56*v));p.x-=.012;return p; }, 4, 12, s > 0);
                material(Color{.07f, .08f, .09f}, 18);
                patch([=](double u, double v) {auto p=face(2.35,.70+.10*u,s*(.42+.42*v));p.x-=.004;return p; }, 3, 8, s > 0);
                style.blend = true;
                material(Color{.68f, .74f, .78f, .40f}, 96);
                patch([=](double u, double v) {auto p=face(2.35,.67+.16*u,s*(.36+.54*v));p.x+=.009;return p; }, 4, 12, s > 0);
                style.blend = false;
                for (int i = 0; i < 2; ++i) {
                    auto p = face(2.35, .74, s * (.50 + i * .16));
                    p.x += .001;
                    cylinder(p, p + Vec{.005, 0, 0}, .016, aluminium, 12);
                }
                clearVisual();
                markVisual("tail-lamp");
                material(graphite, 10);
                patch([=](double u, double v) {auto p=face(-2.35,.70+.14*u,s*(.24+.64*v));p.x+=.010;return p; }, 4, 12, s < 0);
                style.blend = true;
                material(Color{.18f, .025f, .018f, .76f}, 36);
                patch([=](double u, double v) {auto p=face(-2.35,.73+.10*u,s*(.28+.58*v));p.x-=.008;return p; }, 3, 12, s < 0);
                style.blend = false;
                clearVisual();
            }
            if (presentation != DisplayPresentation::Design)
                box({0, s * .88, .27}, {.91, .025, .025}, graphite);
            if (presentation == DisplayPresentation::Design)
                continue;
            // A / B / C pillars sit on the glazing boundary so the roof is not a floating cap.
            for (const auto& pillar : {std::array<double, 4>{.42, .90, s * .72, s * .72}, std::array<double, 4>{-.22, -.22, s * .55, s * .90}, std::array<double, 4>{-1.55, -.90, s * .66, s * .66}}) {
                std::vector<Vec> spine;
                const bool upright = std::abs(pillar[1] - pillar[0]) < 1e-9;
                const int steps = upright ? 8 : 10;
                for (int i = 0; i <= steps; ++i) {
                    const double t = double(i) / steps;
                    const double x = pillar[0] + t * (pillar[1] - pillar[0]);
                    const double y = pillar[2] + t * (pillar[3] - pillar[2]);
                    auto p = deck(x, y);
                    p.z += .005;
                    spine.push_back(p);
                }
                channel(spine, .009, .0015, graphite, "pillar");
            }
        }
        if (presentation == DisplayPresentation::Design)
            windowCloseout();
        else
            // Ceramic frit and seal follow the same openings as the glazing, offset off the glass.
            for (const auto bounds : {std::array<double, 4>{.36, .94, -.78, .78}, std::array<double, 4>{-1.65, -.82, -.73, .73}}) {
                for (int e = 0; e < 4; ++e) {
                    std::vector<Vec> edge;
                    for (int i = 0; i <= 10; ++i) {
                        const double t = i / 10.;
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
                        auto p = deck(x, y);
                        p.z += .004;
                        edge.push_back(p);
                    }
                    channel(edge, .006, .001, graphite, "glass-frit");
                }
            }
        if (presentation == DisplayPresentation::Design) {
            designBumperAndTail(electric);
        } else {
            material(graphite);
            patch([=](double u, double v) {auto p=face(2.35,.13+(electric?.19:.32)*u,-.73+1.46*v);p.x+=.005;return p; }, 12, 48, true);
            if (!electric)
                for (int i = -12; i <= 12; ++i) {
                    auto a = face(2.35, .16, i * .053), b = face(2.35, .42, i * .053);
                    a.x += .009;
                    b.x += .009;
                    cylinder(a, b, .0035, aluminium, 8);
                }
            material(graphite);
            patch([&](double u, double v) {auto p=face(-2.35,.03+.20*u,-.84+1.68*v);p.x-=.006;return p; }, 8, 40);
            for (int i = -3; i <= 3; ++i)
                box({-2.30, i * .18, .27}, {.13, .009, .05}, graphite);
            if (!electric)
                for (double s : {-1., 1.})
                    cylinder({-2.27, s * .65, .31}, {-2.44, s * .65, .31}, .047, steel);
        }
        if (presentation != DisplayPresentation::Design) {
            // Rear lower return gives the native bumper a visible edge thickness.
            markVisual("rear-return");
            material(graphite, 12);
            patch([&](double u, double v) {auto p=face(-2.35,.02+.10*u,-.86+1.72*v);p.x+=.006*(1-u);p.z-=.012*u;return p; }, 4, 16);
            clearVisual();
        }
        // Low integrated rear lip follows the original body's deck.
        material(paint, 80);
        patch([&](double u, double v) {const double x=-2.34+.14*u;auto p=deck(x,-.94+1.88*v);p.z+=.025*std::sin(pi*u);return p; }, 10, 48);
    }
    // The floor side is the same plane as the engineering rear-well wall. Step that
    // run inboard and close the jog so the seam stays shut and the wall keeps a gap.
    void cabinFloor() {
        materialSolid = ++materialSolidCount;
        material(graphite, 32);
        const double xRear = cabinFloorCenter.x - cabinFloorHalf.x;
        const double xFront = cabinFloorCenter.x + cabinFloorHalf.x;
        const double yOuter = cabinFloorHalf.y;
        const double zLo = cabinFloorCenter.z - cabinFloorHalf.z;
        const double zHi = cabinFloorCenter.z + cabinFloorHalf.z;
        constexpr double gap = .008;
        // 25 mm past the 0.425 m arch, where the inner wall is already below the slab.
        const double xCut = -wheelX + .45;
        const double yIn = yOuter - gap;
        const auto p = [](double x, double y, double z) { return Vec{x, y, z}; };
        glBegin(DisplayPrimitive::Quads);
        const auto slab = [&](double y0, double y1, double z, bool top) {
            if (top)
                quad(p(xCut, y0, z), p(xFront, y0, z), p(xFront, y1, z), p(xCut, y1, z));
            else
                quad(p(xCut, y0, z), p(xCut, y1, z), p(xFront, y1, z), p(xFront, y0, z));
        };
        for (const double z : {zLo, zHi}) {
            const bool top = z == zHi;
            slab(-yIn, yIn, z, top);
            slab(yIn, yOuter, z, top);
            slab(-yOuter, -yIn, z, top);
        }
        quad(p(xRear, -yIn, zLo), p(xRear, yIn, zLo), p(xCut, yIn, zLo), p(xCut, -yIn, zLo));
        quad(p(xRear, -yIn, zHi), p(xCut, -yIn, zHi), p(xCut, yIn, zHi), p(xRear, yIn, zHi));
        quad(p(xFront, -yIn, zLo), p(xFront, yIn, zLo), p(xFront, yIn, zHi), p(xFront, -yIn, zHi));
        quad(p(xFront, yIn, zLo), p(xFront, yOuter, zLo), p(xFront, yOuter, zHi), p(xFront, yIn, zHi));
        quad(p(xFront, -yOuter, zLo), p(xFront, -yIn, zLo), p(xFront, -yIn, zHi), p(xFront, -yOuter, zHi));
        quad(p(xRear, yIn, zLo), p(xRear, -yIn, zLo), p(xRear, -yIn, zHi), p(xRear, yIn, zHi));
        quad(p(xFront, yOuter, zLo), p(xCut, yOuter, zLo), p(xCut, yOuter, zHi), p(xFront, yOuter, zHi));
        quad(p(xCut, -yOuter, zLo), p(xFront, -yOuter, zLo), p(xFront, -yOuter, zHi), p(xCut, -yOuter, zHi));
        quad(p(xCut, yIn, zLo), p(xRear, yIn, zLo), p(xRear, yIn, zHi), p(xCut, yIn, zHi));
        quad(p(xRear, -yIn, zLo), p(xCut, -yIn, zLo), p(xCut, -yIn, zHi), p(xRear, -yIn, zHi));
        quad(p(xCut, yOuter, zLo), p(xCut, yIn, zLo), p(xCut, yIn, zHi), p(xCut, yOuter, zHi));
        quad(p(xCut, -yIn, zLo), p(xCut, -yOuter, zLo), p(xCut, -yOuter, zHi), p(xCut, -yIn, zHi));
        glEnd();
    }
    // The side returns lap the back of the bulkhead and follow the inside of
    // the opaque shoulder. Keep the original bulkhead and its center opening.
    void cowlSideCloseouts(Vec bulkheadHalf, double bulkheadY, double bulkheadZ) {
        ensureDesignShell();
        constexpr double lap = .015, gap = .003, skinGap = .0045, thickness = .019, bevel = .001;
        const double bulkheadRear = firewallX - bulkheadHalf.x;
        const double front = bulkheadRear - gap;
        const double back = front - thickness;
        const double inner = bulkheadY + bulkheadHalf.y - lap;
        const double bottom = bulkheadZ - bulkheadHalf.z;
        const double upper = bulkheadZ + bulkheadHalf.z;
        // Clip the real skin, liner and door reveal to the plate's thickness.
        // On the clipped polygons, the minimum of y minus the linear edge
        // between two height stations occurs at a polygon vertex.
        std::vector<std::vector<Vec>> skin;
        const auto clipX = [](const std::vector<Vec>& polygon, double x, double direction) {
            std::vector<Vec> clipped;
            for (std::size_t i = 0; i < polygon.size(); ++i) {
                const Vec a = polygon[i], b = polygon[(i + 1) % polygon.size()];
                if ((a.x - x) * direction >= 0)
                    clipped.push_back(a);
                if ((a.x - x) * (b.x - x) < 0)
                    clipped.push_back(a + (b - a) * ((x - a.x) / (b.x - a.x)));
            }
            return clipped;
        };
        for (const auto& tri : designCowlSkinCache) {
            auto polygon = clipX(clipX({tri.begin(), tri.end()}, back, 1), front, -1);
            if (polygon.size() >= 3)
                skin.push_back(std::move(polygon));
        }
        const std::array heights{bottom, .50, .60, .69, .75, .78, .81, .83, .85, .87, .89, .90, .91, upper};
        std::array<double, heights.size()> edgeY, extraGap{};
        edgeY.fill(std::numeric_limits<double>::infinity());
        for (const auto& polygon : skin)
            for (std::size_t i = 0; i < polygon.size(); ++i) {
                const Vec a = polygon[i], b = polygon[(i + 1) % polygon.size()];
                for (std::size_t j = 0; j < heights.size(); ++j) {
                    const double z = heights[j];
                    if ((z - a.z) * (z - b.z) > 0)
                        continue;
                    const double y = a.z == b.z ? std::min(a.y, b.y) : a.y + (b.y - a.y) * (z - a.z) / (b.z - a.z);
                    edgeY[j] = std::min(edgeY[j], y);
                }
            }
        if (std::any_of(edgeY.begin(), edgeY.end(), [](double y) { return !std::isfinite(y); }))
            throw std::invalid_argument("missing design shell at cowl side return");
        for (const auto& polygon : skin)
            for (const Vec p : polygon) {
                const auto next = std::upper_bound(heights.begin(), heights.end(), p.z);
                if (next == heights.begin() || next == heights.end())
                    continue;
                const auto j = static_cast<std::size_t>(next - heights.begin());
                const double f = (p.z - heights[j - 1]) / (heights[j] - heights[j - 1]);
                const double missing = std::lerp(edgeY[j - 1], edgeY[j], f) - p.y;
                extraGap[j - 1] = std::max(extraGap[j - 1], missing);
                extraGap[j] = std::max(extraGap[j], missing);
            }

        std::vector<Vec> section{{0, inner, bottom}};
        for (std::size_t i = 0; i < heights.size(); ++i)
            section.push_back({0, edgeY[i] - extraGap[i] - skinGap, heights[i]});
        section.push_back({0, inner, upper});
        const auto edgeNormal = [](Vec delta) { return unit(Vec{0, delta.z, -delta.y}); };
        std::vector<Vec> rim;
        for (std::size_t i = 0; i < section.size(); ++i) {
            const Vec p = section[i];
            const Vec before = unit(p - section[(i + section.size() - 1) % section.size()]);
            const Vec after = unit(section[(i + 1) % section.size()] - p);
            // The four transverse corners take the same 1 mm cut as the face rim.
            if (i < 2 || i + 2 >= section.size()) {
                rim.push_back(p - before * bevel);
                rim.push_back(p + after * bevel);
            } else {
                rim.push_back(p);
            }
        }

        markVisual("cowl-side-closeout");
        material(graphite, 18);
        for (const double side : {-1., 1.}) {
            materialSolid = ++materialSolidCount;
            const auto at = [&](double x, Vec p) { return Vec{x, side * p.y, p.z}; };
            std::vector<Vec> face;
            for (std::size_t i = 0; i < rim.size(); ++i) {
                const Vec p = rim[i];
                const Vec n0 = edgeNormal(p - rim[(i + rim.size() - 1) % rim.size()]);
                const Vec n1 = edgeNormal(rim[(i + 1) % rim.size()] - p);
                face.push_back(p - (n0 + n1) * (bevel / (1 + dot(n0, n1))));
            }
            const Vec center{0, inner + .06, (bottom + upper) * .5};
            glBegin(DisplayPrimitive::Triangles);
            for (std::size_t i = 0; i < rim.size(); ++i) {
                const std::size_t j = (i + 1) % rim.size();
                const Vec n = at(0, edgeNormal(rim[j] - rim[i]));
                const Vec a = at(back + bevel, rim[i]), b = at(back + bevel, rim[j]);
                const Vec c = at(front - bevel, rim[i]), d = at(front - bevel, rim[j]);
                const Vec e = at(back, face[i]), f = at(back, face[j]), g = at(front, face[i]), h = at(front, face[j]);
                quadFacing(a, b, d, c, n);
                quadFacing(e, f, b, a, n - Vec{1, 0, 0});
                quadFacing(c, d, h, g, n + Vec{1, 0, 0});
                triFacing(at(back, center), e, f, {-1, 0, 0});
                const Vec faceForward{1, 0, 0};
                const Vec hub = at(front, center);
                if (j != 0) {
                    triFacing(hub, g, h, faceForward);
                    continue;
                }
                // Form a locating bead within the inner lap. Its rounded crest
                // seats on the rear wall while the surrounding faces retain clearance.
                const std::array outer{g, h, hub};
                const std::array foot{at(front, {0, inner + .003, bulkheadZ + .16}),
                                      at(front, {0, inner + .003, bulkheadZ - .16}),
                                      at(front, {0, inner + .014, bulkheadZ})};
                for (std::size_t k = 0; k < outer.size(); ++k) {
                    const std::size_t next = (k + 1) % outer.size();
                    quadFacing(outer[k], outer[next], foot[next], foot[k], faceForward);
                }
                constexpr double beadRadius = .0008, shoulder = beadRadius * .7071067811865475;
                const double ridgeY = inner + .006, shoulderX = bulkheadRear - beadRadius + shoulder;
                const auto rail = [&](double x, double y, double zOffset) { return at(x, {0, y, bulkheadZ + zOffset}); };
                const std::array topRail{rail(shoulderX, ridgeY - shoulder, .09), rail(bulkheadRear, ridgeY, .09), rail(shoulderX, ridgeY + shoulder, .09)};
                const std::array bottomRail{rail(shoulderX, ridgeY - shoulder, -.09), rail(bulkheadRear, ridgeY, -.09), rail(shoulderX, ridgeY + shoulder, -.09)};
                quadFacing(foot[0], foot[1], bottomRail[0], topRail[0], faceForward);
                for (std::size_t k = 0; k + 1 < topRail.size(); ++k) {
                    quadFacing(topRail[k], bottomRail[k], bottomRail[k + 1], topRail[k + 1], faceForward);
                    triFacing(foot[0], topRail[k], topRail[k + 1], faceForward);
                    triFacing(foot[1], bottomRail[k], bottomRail[k + 1], faceForward);
                }
                triFacing(foot[0], topRail.back(), foot[2], faceForward);
                triFacing(foot[1], bottomRail.back(), foot[2], faceForward);
                triFacing(topRail.back(), bottomRail.back(), foot[2], faceForward);
            }
            glEnd();
        }
        clearVisual();
    }
    void rearParcelCloseout(Vec shelfCenter, Vec shelfHalf, double cardRear, double cardOuter) {
        // Carry the parcel shelf up to the underside of the first opaque deck
        // station behind the backlight. The forward wings wrap around the
        // shelf corners to seat against the aft edges of the door cards.
        constexpr double windowSill = -1.67, quarterSill = -1.55, bevel = .002, thickness = .026;
        constexpr double deckInset = .96, cardSeat = .94;
        const double shelfRear = shelfCenter.x - shelfHalf.x;
        const double shelfTop = shelfCenter.z + shelfHalf.z;
        const double wingStart = shelfHalf.y / cardOuter;
        constexpr std::array shellX{-1.71, windowSill, -1.63, -1.59, quarterSill};
        constexpr std::array shellT{-deckInset, -.78, -.76, -.73, -.55, -.36, -.18,
                                    0., .18, .36, .55, .73, .76, .78, deckInset};
        const auto blend = [](double x) {
            const double v = std::clamp(x, 0., 1.);
            return v * v * (3. - 2. * v);
        };
        std::vector<double> across{-cardSeat, -.87, -wingStart, -.63, .63, wingStart, .87, cardSeat};
        for (const double t : shellT)
            across.push_back(t / deckInset);
        std::sort(across.begin(), across.end());
        across.erase(std::unique(across.begin(), across.end()), across.end());
        constexpr int along = 12;
        struct PanelPoint {
            Vec top, topShoulder, bottomShoulder, bottom;
        };
        using Panel = std::array<std::vector<PanelPoint>, along + 1>;
        const auto emitPanel = [&](const Panel& panel, Vec face, Vec start, Color finish) {
            const auto join = [&](int i, std::size_t j, int k, std::size_t l, Vec outward) {
                const auto& a = panel[i][j];
                const auto& b = panel[k][l];
                quadFacing(a.top, b.top, b.topShoulder, a.topShoulder, outward + face);
                quadFacing(a.topShoulder, b.topShoulder, b.bottomShoulder, a.bottomShoulder, outward);
                quadFacing(a.bottomShoulder, b.bottomShoulder, b.bottom, a.bottom, outward - face);
            };
            materialSolid = ++materialSolidCount;
            material(finish, 14);
            style.specular = {.032f, .033f, .035f, 1};
            glBegin(DisplayPrimitive::Triangles);
            const std::size_t last = panel.front().size() - 1;
            const auto faceNormal = [&](int i, std::size_t j) {
                const Vec alongTangent = panel[std::min(along, i + 1)][j].top - panel[std::max(0, i - 1)][j].top;
                const Vec acrossTangent = panel[i][std::min(last, j + 1)].top - panel[i][j > 0 ? j - 1 : j].top;
                const Vec n = unit(cross(alongTangent, acrossTangent));
                return dot(n, face) >= 0 ? n : n * -1;
            };
            for (int i = 0; i < along; ++i) {
                for (std::size_t j = 0; j < last; ++j) {
                    const auto& a = panel[i][j];
                    const auto& b = panel[i + 1][j];
                    const auto& c = panel[i + 1][j + 1];
                    const auto& d = panel[i][j + 1];
                    // The broad molded faces share normals across each grid
                    // edge. The perimeter retains the distinct bevel faces.
                    const Vec na = faceNormal(i, j), nb = faceNormal(i + 1, j);
                    const Vec nc = faceNormal(i + 1, j + 1), nd = faceNormal(i, j + 1);
                    emitDesignTriangle(a.top, b.top, c.top, na, nb, nc);
                    emitDesignTriangle(a.top, c.top, d.top, na, nc, nd);
                    emitDesignTriangle(a.bottom, b.bottom, c.bottom, na * -1, nb * -1, nc * -1);
                    emitDesignTriangle(a.bottom, c.bottom, d.bottom, na * -1, nc * -1, nd * -1);
                }
                join(i, 0, i + 1, 0, {0, -1, 0});
                join(i, last, i + 1, last, {0, 1, 0});
            }
            for (std::size_t j = 0; j < last; ++j) {
                join(0, j, 0, j + 1, start);
                join(along, j, along, j + 1, start * -1);
            }
            orientTriangleBatch();
            glEnd();
        };
        Panel panel;
        for (const double t : across) {
            const double w = blend((std::abs(t) - wingStart) / (cardSeat - wingStart));
            const double frontX = std::lerp(shelfRear, cardRear, w);
            const double frontZ = shelfTop + .065 * w;
            const double deckT = t * deckInset;
            // Wrap onto the quarter shoulder outside the backlight. Keep the
            // felt face just below the shell so the original seal stays proud.
            const double wrap = blend((std::abs(deckT) - .73) / .05);
            const double rearX = std::lerp(windowSill, quarterSill, wrap);
            const double deckHalf = designTop(designCurve, rearX, deckInset).y;
            const auto next = std::upper_bound(shellT.begin() + 1, shellT.end() - 1, deckT);
            const double low = *(next - 1), high = *next;
            const auto deckRow = [&](double x) {
                return std::lerp(designTop(designCurve, x, low).z,
                                 designTop(designCurve, x, high).z, (deckT - low) / (high - low));
            };
            const auto deckAt = [&](double x) {
                const auto station = std::upper_bound(shellX.begin() + 1, shellX.end() - 1, x);
                const double begin = *(station - 1), end = *station;
                return std::lerp(deckRow(begin), deckRow(end), (x - begin) / (end - begin));
            };
            const double sealClearance = std::lerp(.006, .002, wrap);
            const double deckZ = deckAt(rearX) - sealClearance;
            const double bevelU = bevel / (frontX - rearX);
            for (int i = 0; i < along; ++i) {
                // The felt tray rises into the quarter trim and stays below
                // the backlight seal. Bevel both faces into the 26 mm section.
                const double u = double(i) / (along - 1);
                const double y = std::lerp(cardOuter, deckHalf, blend(u));
                const double z = std::lerp(frontZ, deckZ, u * u * (2. - u));
                const double x = std::lerp(frontX, rearX, u);
                const double inwardU = std::lerp(bevelU, 1. - bevelU, u);
                const double inwardX = std::lerp(frontX, rearX, inwardU);
                const double inwardY = (std::lerp(cardOuter, deckHalf, blend(inwardU)) - bevel) * t;
                panel[i].push_back({{inwardX, inwardY, z}, {x, y * t, z - bevel}, {x, y * t, z - thickness + bevel}, {inwardX, inwardY, z - thickness}});
            }
            // The mounting flange extends beneath the opaque deck behind
            // the seal. The visible felt edge stays clear of the glazing.
            constexpr double flangeLength = .018;
            const double flangeX = rearX - flangeLength;
            const double flangeY = designTop(designCurve, flangeX, deckT).y;
            const double flangeZ = deckAt(flangeX) - .002;
            panel.back().push_back({{flangeX + bevel, flangeY - bevel * t, flangeZ},
                                    {flangeX, flangeY, flangeZ - bevel},
                                    {flangeX, flangeY, flangeZ - thickness + bevel},
                                    {flangeX + bevel, flangeY - bevel * t, flangeZ - thickness}});
        }
        markVisual("rear-parcel-closeout");
        emitPanel(panel, {0, 0, 1}, {1, 0, 0}, {.052f, .059f, .063f});

        // The shorter lower return fits between the parcel shelf underside
        // and the cabin floor, inside the seat and wheel-well envelope.
        const double floorTop = cabinFloorCenter.z + cabinFloorHalf.z;
        const double shelfBottom = shelfCenter.z - shelfHalf.z;
        constexpr double lowerThickness = .022, floorWidth = .56;
        Panel returnPanel;
        for (const double t : {-1., -.9, -.78, -.6, -.3, 0., .3, .6, .78, .9, 1.})
            for (int i = 0; i <= along; ++i) {
                const double u = double(i) / along;
                const double w = 1. - t * t;
                const double x = std::lerp(-1.275 + .045 * w, -1.323 + .035 * w, u);
                const double y = std::lerp(shelfHalf.y, floorWidth, u) * t;
                const double z = std::lerp(shelfBottom, floorTop, u);
                const double inZ = std::lerp(shelfBottom - bevel, floorTop + bevel, u);
                returnPanel[i].push_back({{x, y - bevel * t, inZ}, {x - bevel, y, z}, {x - lowerThickness + bevel, y, z}, {x - lowerThickness, y - bevel * t, inZ}});
            }
        emitPanel(returnPanel, {1, 0, 0}, {0, 0, 1}, graphite);
        clearVisual();
    }
    void cabin() {
        cabinFloor();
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
        constexpr Vec sideBulkheadHalf{.015, .25, .25};
        constexpr double sideBulkheadY = .43, sideBulkheadZ = .68;
        for (double side : {-1., 1.})
            box({firewallX, side * sideBulkheadY, sideBulkheadZ}, sideBulkheadHalf, graphite);
        box({firewallX, 0, .805}, {.015, .18, .125}, graphite);
        if (presentation == DisplayPresentation::Design) {
            // Door cards and a parcel shelf sit behind the glazing so the cabin
            // does not read straight through to the ground. The floor slab is unchanged.
            constexpr double cardX = -.45, cardY = .60;
            constexpr Vec cardHalf{.70, .035, .18};
            constexpr Vec shelfCenter{-1.32, 0, .74}, shelfHalf{.16, .48, .025};
            for (double side : {-1., 1.})
                box({cardX, side * cardY, .70}, cardHalf, graphite);
            box(shelfCenter, shelfHalf, graphite);
            cowlSideCloseouts(sideBulkheadHalf, sideBulkheadY, sideBulkheadZ);
            rearParcelCloseout(shelfCenter, shelfHalf, cardX - cardHalf.x, cardY + cardHalf.y);
        }
    }
    void wheel(double x, double y) {
        const double s = y > 0 ? 1 : -1;
        // Engineering tyre mesh. Motion role only; the vertices stay the shared master.
        assemblyRole = "wheel-tyre";
        material(rubber);
        drawSharedGeometry(3, {x, y, .35});
        assemblyRole.clear();
        constexpr int around = 64;
        const auto placed = [&](double radial, double angle, double axial) {
            Vec p{x + radial * std::cos(angle), y + s * axial, .35 + radial * std::sin(angle)};
            if (p.z < 0)
                p.z = 0;
            return p;
        };
        // Visual section stays outside the engineering torus. The crown between the
        // grooves is the engineering surface, so the near tread does not bury a ring
        // inside it or add fine stripes to the far view.
        // capStart/capEnd close only a free boundary. A material change shares that ring.
        // Inner, outer, and caps share one section order. A hint from the carcass
        // flips the concave groove wall against its neighbour, so the index order
        // itself carries the orientation. The left wheel mirrors axial Y.
        const auto revolve = [&](const std::vector<std::pair<double, double>>& section, bool capStart, bool capEnd) {
            const auto innerOf = [&](double radial, double axial) {
                const double du = .275 - radial, dv = -axial, n = std::hypot(du, dv);
                const double su = n < 1e-9 ? -1 : du / n, sv = n < 1e-9 ? 0 : dv / n;
                double thick = .0015, r2 = radial + su * thick, a2 = axial + sv * thick;
                const double span = .075 * .075 - a2 * a2;
                if (span > 0)
                    r2 = std::max(r2, .275 + std::sqrt(span) + .0004);
                return std::pair{a2, r2};
            };
            std::vector<std::vector<Vec>> outer(section.size()), inner(section.size());
            for (std::size_t k = 0; k < section.size(); ++k) {
                outer[k].resize(around);
                inner[k].resize(around);
                const auto back = innerOf(section[k].second, section[k].first);
                for (int i = 0; i < around; ++i) {
                    const double a = 2 * pi * i / around;
                    outer[k][i] = placed(section[k].second, a, section[k].first);
                    inner[k][i] = placed(back.second, a, back.first);
                }
            }
            glBegin(DisplayPrimitive::Triangles);
            const auto emitOriented = [&](Vec p, Vec q, Vec r) {
                const Vec n = cross(q - p, r - p);
                if (dot(n, n) < 1e-18)
                    return;
                normal(unit(n));
                vertex(p);
                vertex(q);
                vertex(r);
            };
            const auto shellTri = [&](Vec p, Vec q, Vec r) {
                if (s > 0)
                    emitOriented(p, r, q);
                else
                    emitOriented(p, q, r);
            };
            for (std::size_t k = 0; k + 1 < section.size(); ++k)
                for (int i = 0; i < around; ++i) {
                    const int j = (i + 1) % around;
                    shellTri(outer[k][i], outer[k][j], outer[k + 1][j]);
                    shellTri(outer[k][i], outer[k + 1][j], outer[k + 1][i]);
                    shellTri(inner[k][i], inner[k + 1][i], inner[k + 1][j]);
                    shellTri(inner[k][i], inner[k + 1][j], inner[k][j]);
                }
            const auto capRing = [&](std::size_t end, bool start) {
                for (int i = 0; i < around; ++i) {
                    const int j = (i + 1) % around;
                    if (start) {
                        shellTri(outer[0][i], inner[0][i], inner[0][j]);
                        shellTri(outer[0][i], inner[0][j], outer[0][j]);
                    } else {
                        shellTri(outer[end][i], outer[end][j], inner[end][j]);
                        shellTri(outer[end][i], inner[end][j], inner[end][i]);
                    }
                }
            };
            if (capStart && section.size() >= 2)
                capRing(0, true);
            if (capEnd && section.size() >= 2)
                capRing(section.size() - 1, false);
            glEnd();
        };
        // Axial is outboard-positive in the section, then multiplied by the wheel side.
        // The groove sits where the engineering torus has already fallen away, so the
        // channel is outside that surface. The crown between the grooves stays the tyre.
        const std::vector<std::pair<double, double>> sideIn{
            {-.083, .248}, {-.077, .272}, {-.074, .300}, {-.068, .326}, {-.062, .336}, {-.056, .340}, {-.052, .333}, {-.048, .333}, {-.044, .342}};
        const std::vector<std::pair<double, double>> sideOut{
            {.044, .342}, {.048, .333}, {.052, .333}, {.056, .340}, {.062, .336}, {.068, .326}, {.074, .300}, {.078, .272}, {.084, .248}};
        markVisual("tire-bead", "wheel-tread");
        material(Color{.048f, .050f, .052f}, 10);
        revolve({sideIn[0], sideIn[1], sideIn[2]}, true, false);
        revolve({sideOut[6], sideOut[7], sideOut[8]}, false, true);
        clearVisual();
        markVisual("tire-sidewall", "wheel-tread");
        material(Color{.030f, .033f, .036f}, 4);
        revolve({sideIn[2], sideIn[3], sideIn[4]}, false, false);
        revolve({sideOut[4], sideOut[5], sideOut[6]}, false, false);
        clearVisual();
        markVisual("tire-shoulder", "wheel-tread");
        material(Color{.026f, .030f, .033f}, 8);
        revolve({sideIn[4], sideIn[5]}, false, false);
        revolve({sideOut[3], sideOut[4]}, false, false);
        clearVisual();
        markVisual("tire-groove", "wheel-tread");
        material(Color{.018f, .020f, .022f}, 5);
        revolve({sideIn[5], sideIn[6], sideIn[7], sideIn[8]}, false, true);
        revolve({sideOut[0], sideOut[1], sideOut[2], sideOut[3]}, true, false);
        clearVisual();
        // Rotor faces stay at 40–54 mm. A 1 mm round replaces the 18-side edge.
        markVisual("brake-disc", "wheel-rotor");
        material(graphite, 28);
        {
            constexpr int n = 64;
            const auto ring = [&](int i, double radius, double axial) {
                const double a = 2 * pi * ((i % n + n) % n) / n;
                return Vec{x + radius * std::cos(a), y + s * axial, .35 + radius * std::sin(a)};
            };
            const auto band = [&](double rA, double zA, double rB, double zB, auto hintAt) {
                for (int i = 0; i < n; ++i)
                    quadFacing(ring(i, rA, zA), ring(i + 1, rA, zA), ring(i + 1, rB, zB), ring(i, rB, zB), hintAt(i));
            };
            glBegin(DisplayPrimitive::Triangles);
            band(.167, .054, .078, .054, [&](int) { return Vec{0, s, 0}; });
            band(.078, .040, .167, .040, [&](int) { return Vec{0, -s, 0}; });
            for (int k = 0; k < 4; ++k) {
                const double a0 = .5 * pi * k / 4, a1 = .5 * pi * (k + 1) / 4;
                band(.167 + .001 * std::sin(a0), .053 + .001 * std::cos(a0), .167 + .001 * std::sin(a1), .053 + .001 * std::cos(a1), [&](int i) {
                    const double a = 2 * pi * (i + .5) / n;
                    return Vec{std::cos(a), s * .2, std::sin(a)};
                });
            }
            band(.168, .053, .168, .041, [&](int i) {
                const double a = 2 * pi * (i + .5) / n;
                return Vec{std::cos(a), 0, std::sin(a)};
            });
            // Back fillet meets the cylinder end (168, 41) and the face corner (167, 40).
            const auto backOuter = [](int k) {
                if (k <= 0)
                    return std::pair<double, double>{0.168, 0.041};
                if (k >= 4)
                    return std::pair<double, double>{0.167, 0.040};
                const double a = .5 * pi * k / 4.;
                return std::pair<double, double>{0.167 + .001 * std::cos(a), 0.041 - .001 * std::sin(a)};
            };
            for (int k = 0; k < 4; ++k) {
                const auto p = backOuter(k), q = backOuter(k + 1);
                band(p.first, p.second, q.first, q.second, [&](int i) {
                    const double a = 2 * pi * (i + .5) / n;
                    return Vec{std::cos(a), -s * .15, std::sin(a)};
                });
            }
            // Inner 78 mm face edge joins the 79 mm wall through the same 1 mm round.
            const auto innerFront = [](int k) {
                if (k <= 0)
                    return std::pair<double, double>{0.078, 0.054};
                if (k >= 4)
                    return std::pair<double, double>{0.079, 0.053};
                const double a = .5 * pi * k / 4.;
                return std::pair<double, double>{0.079 - .001 * std::cos(a), 0.054 - .001 * std::sin(a)};
            };
            for (int k = 0; k < 4; ++k) {
                const auto p = innerFront(k), q = innerFront(k + 1);
                band(p.first, p.second, q.first, q.second, [&](int i) {
                    const double a = 2 * pi * (i + .5) / n;
                    return Vec{-std::cos(a), s * .15, -std::sin(a)};
                });
            }
            band(.079, .053, .079, .041, [&](int i) {
                const double a = 2 * pi * (i + .5) / n;
                return Vec{-std::cos(a), 0, -std::sin(a)};
            });
            const auto innerBack = [](int k) {
                if (k <= 0)
                    return std::pair<double, double>{0.079, 0.041};
                if (k >= 4)
                    return std::pair<double, double>{0.078, 0.040};
                const double a = .5 * pi * k / 4.;
                return std::pair<double, double>{0.079 - .001 * std::sin(a), 0.040 + .001 * std::cos(a)};
            };
            for (int k = 0; k < 4; ++k) {
                const auto p = innerBack(k), q = innerBack(k + 1);
                band(p.first, p.second, q.first, q.second, [&](int i) {
                    const double a = 2 * pi * (i + .5) / n;
                    return Vec{-std::cos(a), -s * .15, -std::sin(a)};
                });
            }
            glEnd();
        }
        clearVisual();
        // One root and five Y spokes. Branch offset is an arc length, same unit as the half-width.
        // Each tip loop is a rim inner quad, so the fork meets the rim instead of stopping short.
        markVisual("wheel-spoke", "wheel-rotor");
        material(aluminium, 48);
        {
            const auto at = [&](double radius, double angle, double axial) {
                return Vec{x + radius * std::cos(angle), y + s * axial, .35 + radius * std::sin(angle)};
            };
            const auto loft = [&](const std::vector<Vec>& a, const std::vector<Vec>& b) {
                Vec mid{};
                for (std::size_t k = 0; k < a.size(); ++k)
                    mid = mid + a[k] + b[k];
                mid = mid * (0.5 / static_cast<double>(a.size()));
                for (std::size_t k = 0; k < a.size(); ++k) {
                    const std::size_t j = (k + 1) % a.size();
                    quadFacing(a[k], b[k], b[j], a[j], (a[k] + a[j] + b[k] + b[j]) * .25 - mid);
                }
            };
            constexpr int rimN = 40;
            struct RimSta {
                double axial, outerR, innerR;
            };
            // Hole corners stay on the original inner edge. The lip after that edge is an
            // 0.8 mm arc so the exposed rim corner is not a square polyline.
            const RimSta rimSta[]{
                {0.0780, 0.2360, 0.2340},
                {0.0820, 0.2410, 0.2390},
                {0.0860, 0.2480, 0.2460},
                {0.0980, 0.2500, 0.2480},
                {0.098250287, 0.250002020, 0.248002020},
                {0.098488948, 0.249926597, 0.247926597},
                {0.098692622, 0.249781116, 0.247781116},
                {0.098841371, 0.249579817, 0.247579817},
                {0.1000, 0.2420, 0.2400},
            };
            constexpr int rimCount = static_cast<int>(sizeof(rimSta) / sizeof(rimSta[0]));
            constexpr int holeSeg = 2;
            const auto wrap = [](int i) { return (i % rimN + rimN) % rimN; };
            const auto rimAngle = [&](int index, double reference) {
                double a = 2 * pi * wrap(index) / rimN;
                while (a - reference > pi)
                    a -= 2 * pi;
                while (reference - a > pi)
                    a += 2 * pi;
                return a;
            };
            const auto rimInner = [&](int sec, int ang) {
                const double th = 2 * pi * wrap(ang) / rimN;
                return at(rimSta[sec].innerR, th, rimSta[sec].axial);
            };
            const auto rimOuter = [&](int sec, int ang) {
                const double th = 2 * pi * wrap(ang) / rimN;
                return at(rimSta[sec].outerR, th, rimSta[sec].axial);
            };
            constexpr double rootR = .0556, rootRi = .036, rootZ0 = .084, rootZ1 = .100;
            constexpr double stemZ = .092, stemH = .005, stemW = .011, forkR = .115;
            constexpr double spokeCrown = 0.0014, spokeRad = 0.0006;
            const auto stemSection = [&](double radius, double angle) {
                const double hw = stemW, span = hw - spokeRad;
                const double zT = stemZ + stemH, zB = stemZ - stemH;
                const auto zc = [&](double ss) {
                    const double u = ss / span;
                    return zT + spokeCrown * (1. - u * u);
                };
                const auto p = [&](double ss, double z) { return at(radius, angle + ss / radius, z); };
                return std::vector<Vec>{
                    p(0, zc(0)),
                    p(hw * .5, zc(hw * .5)),
                    p(span, zT),
                    p(hw, zT - spokeRad),
                    p(hw, zB + spokeRad),
                    p(span, zB),
                    p(0, zB),
                    p(-span, zB),
                    p(-hw, zB + spokeRad),
                    p(-hw, zT - spokeRad),
                    p(-span, zT),
                    p(-hw * .5, zc(hw * .5)),
                };
            };
            const auto fanToEdge = [&](const std::vector<Vec>& P, Vec A, Vec B, Vec hint) {
                const int n = static_cast<int>(P.size());
                if (n < 2)
                    return;
                if (n == 2) {
                    quadFacing(P[0], P[1], B, A, hint);
                    return;
                }
                triFacing(P[0], P[1], A, hint);
                for (int i = 1; i < n - 1; ++i)
                    triFacing(P[i], P[i + 1], B, hint);
                triFacing(P[1], B, A, hint);
            };
            const auto stripOpen = [&](const std::vector<Vec>& a, const std::vector<Vec>& b, Vec hint) {
                for (std::size_t k = 0; k + 1 < a.size(); ++k)
                    quadFacing(a[k], b[k], b[k + 1], a[k + 1], hint);
            };
            std::vector<int> holes;
            std::vector<std::vector<Vec>> rootLoops(5), forkLoops(5);
            for (int sp = 0; sp < 5; ++sp) {
                const double base = 2 * pi * sp / 5.;
                rootLoops[sp] = stemSection(rootR, base);
                forkLoops[sp] = stemSection(forkR, base);
            }
            glBegin(DisplayPrimitive::Triangles);
            std::vector<double> angs;
            for (int sp = 0; sp < 5; ++sp) {
                const double base = 2 * pi * sp / 5., half = stemW / rootR;
                angs.insert(angs.end(), {base - half, base, base + half});
            }
            for (std::size_t i = 0; i < angs.size(); ++i) {
                const double a = angs[i], b = angs[(i + 1) % angs.size()];
                const Vec in{-std::cos(a), 0, -std::sin(a)};
                quadFacing(at(rootRi, a, rootZ0), at(rootRi, b, rootZ0), at(rootRi, b, rootZ1), at(rootRi, a, rootZ1), in);
                quadFacing(at(rootRi, a, rootZ1), at(rootRi, b, rootZ1), at(rootR, b, rootZ1), at(rootR, a, rootZ1), {0, s, 0});
                quadFacing(at(rootR, a, rootZ0), at(rootR, b, rootZ0), at(rootRi, b, rootZ0), at(rootRi, a, rootZ0), {0, -s, 0});
            }
            for (int sp = 0; sp < 5; ++sp) {
                const double base = 2 * pi * sp / 5., half = stemW / rootR;
                const int next = (sp + 1) % 5;
                const double nextBase = 2 * pi * next / 5.;
                const auto& loop = rootLoops[sp];
                const auto& nxt = rootLoops[next];
                const Vec TM = at(rootR, base, rootZ1), TR = at(rootR, base + half, rootZ1), TL = at(rootR, base - half, rootZ1);
                const Vec BM = at(rootR, base, rootZ0), BR = at(rootR, base + half, rootZ0), BL = at(rootR, base - half, rootZ0);
                const Vec TLN = at(rootR, nextBase - half, rootZ1), BLN = at(rootR, nextBase - half, rootZ0);
                const Vec radial{std::cos(base + half), 0, std::sin(base + half)};
                fanToEdge({loop[0], loop[1], loop[2]}, TM, TR, radial);
                fanToEdge({loop[0], loop[11], loop[10]}, TM, TL, Vec{std::cos(base - half), 0, std::sin(base - half)});
                fanToEdge({loop[5], loop[6]}, BR, BM, radial);
                fanToEdge({loop[6], loop[7]}, BM, BL, Vec{std::cos(base - half), 0, std::sin(base - half)});
                const std::vector<Vec> right{loop[2], loop[3], loop[4], loop[5]};
                const std::vector<Vec> leftNext{nxt[10], nxt[9], nxt[8], nxt[7]};
                stripOpen(right, leftNext, radial);
                quadFacing(loop[2], TR, TLN, nxt[10], radial);
                quadFacing(loop[5], BR, BLN, nxt[7], radial);
                const auto mid = stemSection(.082, base);
                loft(loop, mid);
                loft(mid, forkLoops[sp]);
                const double forkHalf = stemW / forkR;
                for (int sideBranch = 0; sideBranch < 2; ++sideBranch) {
                    const int i0 = sp * 8 + (sideBranch == 0 ? -2 : 2);
                    holes.push_back(wrap(i0));
                    const double aFree0 = sideBranch == 0 ? base - forkHalf : base + forkHalf;
                    const double aShare0 = base;
                    const int iFree = sideBranch == 0 ? i0 : i0 + 1;
                    const int iShare = sideBranch == 0 ? i0 + 1 : i0;
                    const double tipFree = rimAngle(iFree, base), tipShare = rimAngle(iShare, base);
                    const auto& fork = forkLoops[sp];
                    const std::vector<Vec> start = sideBranch == 0
                                                       ? std::vector<Vec>{fork[0], fork[11], fork[10], fork[9], fork[8], fork[7], fork[6]}
                                                       : std::vector<Vec>{fork[0], fork[1], fork[2], fork[3], fork[4], fork[5], fork[6]};
                    const auto bladeSection = [&](double u) {
                        const double radius = forkR + (.21 - forkR) * u;
                        const double aFree = aFree0 + (tipFree - aFree0) * u;
                        const double aShare = aShare0 + (tipShare - aShare0) * u;
                        const double zLo = (stemZ - stemH) + (.086 - (stemZ - stemH)) * u;
                        const double zHi = (stemZ + stemH) + (.098 - (stemZ + stemH)) * u;
                        const double travel = aFree - aShare;
                        const double angRad = std::min(spokeRad / std::max(radius, 1e-4), std::abs(travel) * .3);
                        const double zRad = std::min(spokeRad, std::abs(zHi - zLo) * .3);
                        const double dir = travel >= 0 ? 1. : -1.;
                        const double aCham = aFree - dir * angRad;
                        const double aMid = (aFree + aShare) * .5;
                        const double crown = spokeCrown * (1. - .35 * u);
                        return std::vector<Vec>{
                            at(radius, aShare, zHi),
                            at(radius, aMid, zHi + crown),
                            at(radius, aCham, zHi),
                            at(radius, aFree, zHi - zRad),
                            at(radius, aFree, zLo + zRad),
                            at(radius, aCham, zLo),
                            at(radius, aShare, zLo),
                        };
                    };
                    const Vec freeLow = rimInner(holeSeg, iFree), freeHigh = rimInner(holeSeg + 1, iFree);
                    const Vec shareHigh = rimInner(holeSeg + 1, iShare), shareLow = rimInner(holeSeg, iShare);
                    auto prev = bladeSection(.72);
                    auto tip = prev;
                    tip[0] = shareHigh;
                    tip[3] = freeHigh;
                    tip[5] = freeLow;
                    tip[6] = shareLow;
                    const auto inset = [&](int index, Vec A, Vec B, double u) {
                        const Vec chord = A * (1. - u) + B * u;
                        tip[index] = prev[index] * .4 + chord * .6;
                    };
                    inset(1, shareHigh, freeHigh, .34);
                    inset(2, shareHigh, freeHigh, .7);
                    inset(4, freeHigh, freeLow, .5);
                    const std::vector<std::vector<Vec>> blade{start, bladeSection(.35), prev, tip};
                    for (std::size_t i = 0; i + 1 < blade.size(); ++i)
                        loft(blade[i], blade[i + 1]);
                    const Vec capHint{0, s, 0};
                    const auto capChain = [&](std::initializer_list<int> ids) {
                        std::vector<int> idx(ids);
                        if (idx.size() < 3)
                            return;
                        const Vec A = tip[idx.front()];
                        for (std::size_t i = 1; i + 1 < idx.size(); ++i)
                            triFacing(A, tip[idx[i]], tip[idx[i + 1]], capHint);
                    };
                    capChain({0, 1, 2, 3});
                    capChain({3, 4, 5});
                }
            }
            orientTriangleBatch();
            glEnd();
            clearVisual();
            markVisual("rim", "wheel-rotor");
            material(aluminium, 64);
            glBegin(DisplayPrimitive::Triangles);
            std::vector<std::vector<Vec>> outer(rimCount, std::vector<Vec>(rimN)), inner = outer;
            for (int k = 0; k < rimCount; ++k)
                for (int i = 0; i < rimN; ++i) {
                    outer[k][i] = rimOuter(k, i);
                    inner[k][i] = rimInner(k, i);
                }
            const auto skipped = [&](int k, int i) {
                return k == holeSeg && std::find(holes.begin(), holes.end(), i) != holes.end();
            };
            for (int k = 0; k + 1 < rimCount; ++k)
                for (int i = 0; i < rimN; ++i) {
                    const int j = (i + 1) % rimN;
                    const double a = 2 * pi * (i + .5) / rimN;
                    const Vec rad{std::cos(a), 0, std::sin(a)};
                    quadFacing(outer[k][i], outer[k][j], outer[k + 1][j], outer[k + 1][i], rad);
                    if (!skipped(k, i))
                        quadFacing(inner[k][i], inner[k + 1][i], inner[k + 1][j], inner[k][j], rad * -1);
                }
            for (int i = 0; i < rimN; ++i) {
                const int j = (i + 1) % rimN;
                const int last = rimCount - 1;
                quadFacing(outer[0][i], inner[0][i], inner[0][j], outer[0][j], outer[0][i] - outer[1][i]);
                quadFacing(outer[last][i], outer[last][j], inner[last][j], inner[last][i], outer[last][i] - outer[last - 1][i]);
            }
            orientTriangleBatch();
            glEnd();
        }
        clearVisual();
        // The support follows the root ring's real polygon, 0.8 mm inside every vertex,
        // then steps down to the cap. The cap neck is a 32-edge loop and the support
        // neck is 15; they meet on the plane, not on one shared circle of vertices.
        markVisual("hub-support", "wheel-rotor");
        material(aluminium, 36);
        {
            const auto at = [&](double radius, double angle, double axial) {
                return Vec{x + radius * std::cos(angle), y + s * axial, .35 + radius * std::sin(angle)};
            };
            const double half = 0.011 / 0.0556;
            std::vector<double> ang;
            for (int sp = 0; sp < 5; ++sp) {
                const double base = 2 * pi * sp / 5.;
                ang.insert(ang.end(), {base - half, base, base + half});
            }
            constexpr double bore = 0.010, neck = 0.026, inset = 0.0008;
            const double rOut = 0.036 - inset;
            glBegin(DisplayPrimitive::Triangles);
            for (int i = 0; i < static_cast<int>(ang.size()); ++i) {
                const int j = (i + 1) % static_cast<int>(ang.size());
                const double a0 = ang[i], a1 = ang[j];
                const Vec hint{std::cos((a0 + a1) * .5), 0, std::sin((a0 + a1) * .5)};
                quadFacing(at(rOut, a0, .090), at(rOut, a1, .090), at(rOut, a1, .100), at(rOut, a0, .100), hint);
                quadFacing(at(rOut, a0, .100), at(rOut, a1, .100), at(neck, a1, .100), at(neck, a0, .100), {0, s, 0});
                quadFacing(at(neck, a0, .100), at(neck, a1, .100), at(neck, a1, .1132), at(neck, a0, .1132), hint);
                quadFacing(at(bore, a0, .1132), at(bore, a1, .1132), at(neck, a1, .1132), at(neck, a0, .1132), {0, s, 0});
                quadFacing(at(bore, a0, .1132), at(bore, a0, .090), at(bore, a1, .090), at(bore, a1, .1132), hint * -1);
                quadFacing(at(bore, a0, .090), at(rOut, a0, .090), at(rOut, a1, .090), at(bore, a1, .090), {0, -s, 0});
            }
            orientTriangleBatch();
            glEnd();
        }
        clearVisual();
        markVisual("center-cap", "wheel-rotor");
        material(graphite, 18);
        {
            constexpr int hn = 32;
            constexpr double z0 = 0.1132, zTop = 0.120, rNeck = 0.026, rOut = 0.030, rad = 0.0006;
            const auto at = [&](double radius, double angle, double axial) {
                return Vec{x + radius * std::cos(angle), y + s * axial, .35 + radius * std::sin(angle)};
            };
            // Bottom annulus starts at the support neck, so the two end faces do not stack.
            // The neck circle closes into a blind cup; the visible top is a separate solid disc.
            const double zSide = zTop - rad, zCup = zTop - 0.0008;
            std::vector<std::pair<double, double>> profile{{rNeck, z0}, {rOut, z0}, {rOut, zSide}};
            for (int k = 1; k <= 3; ++k) {
                const double a = .5 * pi * k / 3.;
                profile.push_back({(rOut - rad) + rad * std::cos(a), zSide + rad * std::sin(a)});
            }
            glBegin(DisplayPrimitive::Triangles);
            for (int i = 0; i < hn; ++i) {
                const int j = (i + 1) % hn;
                const double a0 = 2 * pi * i / hn, a1 = 2 * pi * j / hn;
                for (std::size_t k = 0; k + 1 < profile.size(); ++k) {
                    const double dr = profile[k + 1].first - profile[k].first, da = profile[k + 1].second - profile[k].second;
                    const double mid = (a0 + a1) * .5;
                    // Material is to the right of this walk. (da, -dr) is outward in (radius, axial).
                    const Vec hint{da * std::cos(mid), s * (-dr), da * std::sin(mid)};
                    quadFacing(at(profile[k].first, a0, profile[k].second), at(profile[k].first, a1, profile[k].second),
                               at(profile[k + 1].first, a1, profile[k + 1].second), at(profile[k + 1].first, a0, profile[k + 1].second), hint);
                }
                quadFacing(at(rNeck, a0, z0), at(rNeck, a1, z0), at(rNeck, a1, zCup), at(rNeck, a0, zCup), Vec{-std::cos((a0 + a1) * .5), 0, -std::sin((a0 + a1) * .5)});
                const Vec cup{x, y + s * zCup, .35};
                triFacing(cup, at(rNeck, a0, zCup), at(rNeck, a1, zCup), {0, -s, 0});
                const auto lip = profile.back();
                const Vec top{x, y + s * zTop, .35};
                triFacing(top, at(lip.first, a1, lip.second), at(lip.first, a0, lip.second), {0, s, 0});
            }
            orientTriangleBatch();
            glEnd();
        }
        clearVisual();
        markVisual("bolt-seat", "wheel-rotor");
        material(steel, 36);
        glBegin(DisplayPrimitive::Triangles);
        for (int bolt = 0; bolt < 5; ++bolt) {
            const double ba = 2 * pi * (bolt + .5) / 5.;
            const Vec c{x + .022 * std::cos(ba), y, .35 + .022 * std::sin(ba)};
            constexpr int hn = 12;
            constexpr double rIn = 0.0046, rOut = 0.0060, rad = 0.0006, z0 = 0.120, z1 = 0.1242;
            const auto bat = [&](double radius, double theta, double axial) {
                return Vec{c.x + radius * std::cos(theta), y + s * axial, c.z + radius * std::sin(theta)};
            };
            std::vector<std::pair<double, double>> profile{{rIn, z0}, {rOut, z0}, {rOut, z1 - rad}};
            for (int k = 1; k <= 3; ++k) {
                const double a = .5 * pi * k / 3.;
                profile.push_back({(rOut - rad) + rad * std::cos(a), (z1 - rad) + rad * std::sin(a)});
            }
            profile.push_back({rIn, z1});
            for (int i = 0; i < hn; ++i) {
                const int j = (i + 1) % hn;
                const double a0 = 2 * pi * i / hn, a1 = 2 * pi * j / hn;
                for (std::size_t k = 0; k + 1 < profile.size(); ++k) {
                    const double dr = profile[k + 1].first - profile[k].first, da = profile[k + 1].second - profile[k].second;
                    const double mid = (a0 + a1) * .5;
                    const Vec hint{da * std::cos(mid), s * (-dr), da * std::sin(mid)};
                    quadFacing(bat(profile[k].first, a0, profile[k].second), bat(profile[k].first, a1, profile[k].second),
                               bat(profile[k + 1].first, a1, profile[k + 1].second), bat(profile[k + 1].first, a0, profile[k + 1].second), hint);
                }
                quadFacing(bat(rIn, a0, z1), bat(rIn, a0, z0), bat(rIn, a1, z0), bat(rIn, a1, z1), Vec{-std::cos((a0 + a1) * .5), 0, -std::sin((a0 + a1) * .5)});
            }
        }
        orientTriangleBatch();
        glEnd();
        markVisual("bolt-head", "wheel-rotor");
        material(steel, 42);
        glBegin(DisplayPrimitive::Triangles);
        for (int bolt = 0; bolt < 5; ++bolt) {
            const double ba = 2 * pi * (bolt + .5) / 5.;
            const Vec c{x + .022 * std::cos(ba), y, .35 + .022 * std::sin(ba)};
            constexpr int hn = 12;
            constexpr double rOut = 0.0046, rad = 0.0006, z0 = 0.1242, z1 = 0.1300;
            const auto bat = [&](double radius, double theta, double axial) {
                return Vec{c.x + radius * std::cos(theta), y + s * axial, c.z + radius * std::sin(theta)};
            };
            std::vector<std::pair<double, double>> profile{{rOut, z0}, {rOut, z1 - rad}};
            for (int k = 1; k <= 3; ++k) {
                const double a = .5 * pi * k / 3.;
                profile.push_back({(rOut - rad) + rad * std::cos(a), (z1 - rad) + rad * std::sin(a)});
            }
            for (int i = 0; i < hn; ++i) {
                const int j = (i + 1) % hn;
                const double a0 = 2 * pi * i / hn, a1 = 2 * pi * j / hn;
                const Vec hint{std::cos((a0 + a1) * .5), 0, std::sin((a0 + a1) * .5)};
                for (std::size_t k = 0; k + 1 < profile.size(); ++k)
                    quadFacing(bat(profile[k].first, a0, profile[k].second), bat(profile[k].first, a1, profile[k].second),
                               bat(profile[k + 1].first, a1, profile[k + 1].second), bat(profile[k + 1].first, a0, profile[k + 1].second), hint);
                const auto top = profile.back();
                const Vec center{c.x, y + s * z1, c.z};
                triFacing(center, bat(top.first, a1, top.second), bat(top.first, a0, top.second), {0, s, 0});
                const Vec bottom{c.x, y + s * z0, c.z};
                triFacing(bottom, bat(rOut, a0, z0), bat(rOut, a1, z0), {0, -s, 0});
            }
        }
        orientTriangleBatch();
        glEnd();
        clearVisual();
        // Pads stay 0.3 mm off both disc faces. The bridge meets them and its outer corners are radiused.
        // Vertices stay on the pad stations, so the running clearance is not filled in.
        {
            const double ca = pi / 5.;
            const auto corner = [&](double radial, double tangential, double axial) {
                return Vec{x + radial * std::cos(ca) - tangential * std::sin(ca), y + s * axial, .35 + radial * std::sin(ca) + tangential * std::cos(ca)};
            };
            const double r0 = .128, r1 = .1685, rOut = .186, tEar = .026, tB = .016, rad = .0016;
            const double zIn0 = .0370, zIn1 = .0397, zOut0 = .0543, zOut1 = .0570;
            const Vec mid = corner((r0 + rOut) * .5, 0, .047);
            std::vector<std::pair<double, double>> profile;
            profile.push_back({r1, -tB});
            for (int k = 0; k <= 4; ++k) {
                const double a = -.5 * pi * (1. - k / 4.);
                profile.push_back({(rOut - rad) + rad * std::cos(a), (-tB + rad) + rad * std::sin(a)});
            }
            profile.push_back({rOut, tB - rad});
            for (int k = 1; k <= 4; ++k) {
                const double a = .5 * pi * k / 4.;
                profile.push_back({(rOut - rad) + rad * std::cos(a), (tB - rad) + rad * std::sin(a)});
            }
            profile.push_back({r1, tB});
            const double zs[4]{zIn0, zIn1, zOut0, zOut1};
            std::vector<std::vector<Vec>> ring(4);
            for (int zi = 0; zi < 4; ++zi)
                for (const auto& pt : profile)
                    ring[zi].push_back(corner(pt.first, pt.second, zs[zi]));
            const int np = static_cast<int>(profile.size());
            markVisual("caliper", "wheel-caliper");
            material(blue, 28);
            glBegin(DisplayPrimitive::Triangles);
            const auto padFace = [&](double z, double dir) {
                const Vec hint{0, s * dir, 0};
                const double ts[4]{-tEar, -tB, tB, tEar};
                for (int k = 0; k < 3; ++k) {
                    const Vec a = corner(r0, ts[k], z), b = corner(r1, ts[k], z), c = corner(r1, ts[k + 1], z), d = corner(r0, ts[k + 1], z);
                    if (dir > 0)
                        quadFacing(a, b, c, d, hint);
                    else
                        quadFacing(a, d, c, b, hint);
                }
            };
            const auto pad = [&](double z0, double z1) {
                padFace(z0, -1);
                padFace(z1, 1);
                const double seams[4]{-tEar, -tB, tB, tEar};
                for (int k = 0; k < 3; ++k)
                    quadFacing(corner(r0, seams[k], z0), corner(r0, seams[k], z1), corner(r0, seams[k + 1], z1), corner(r0, seams[k + 1], z0), corner(r0, 0, z0) - mid);
                quadFacing(corner(r1, -tEar, z0), corner(r1, -tB, z0), corner(r1, -tB, z1), corner(r1, -tEar, z1), corner(r1, -tEar, z0) - mid);
                quadFacing(corner(r1, tB, z0), corner(r1, tEar, z0), corner(r1, tEar, z1), corner(r1, tB, z1), corner(r1, tEar, z0) - mid);
                quadFacing(corner(r0, -tEar, z0), corner(r1, -tEar, z0), corner(r1, -tEar, z1), corner(r0, -tEar, z1), corner(r0, -tEar, z0) - mid);
                quadFacing(corner(r0, tEar, z0), corner(r0, tEar, z1), corner(r1, tEar, z1), corner(r1, tEar, z0), corner(r0, tEar, z0) - mid);
            };
            pad(zIn0, zIn1);
            pad(zOut0, zOut1);
            orientTriangleBatch();
            glEnd();
            material(aluminium, 40);
            glBegin(DisplayPrimitive::Triangles);
            for (int zi = 0; zi < 3; ++zi)
                for (int k = 0; k + 1 < np; ++k)
                    quadFacing(ring[zi][k], ring[zi + 1][k], ring[zi + 1][k + 1], ring[zi][k + 1], (ring[zi][k] + ring[zi][k + 1]) * .5 - mid);
            // The bridge's inner span shares the profile's end edges. Walk those edges the other way.
            quadFacing(ring[1][np - 1], ring[2][np - 1], ring[2][0], ring[1][0], corner(r1, 0, .047) - mid);
            const auto cap = [&](int zi, double dir) {
                const Vec hint{0, s * dir, 0};
                for (int k = 1; k + 1 < np; ++k) {
                    if (dir > 0)
                        triFacing(ring[zi][0], ring[zi][k], ring[zi][k + 1], hint);
                    else
                        triFacing(ring[zi][0], ring[zi][k + 1], ring[zi][k], hint);
                }
            };
            cap(0, -1);
            cap(3, 1);
            orientTriangleBatch();
            glEnd();
        }
        clearVisual();
    }

    // Shared engine surfaces support four explicit modes: assembled, inspection,
    // cutaway and exploded. The -Y side is open in the latter two for legible internals.
    void engineStatic(int mode, bool bay) {
        const auto layout = engineLayout(static_cast<EngineMode>(mode));
        const bool cut = layout.cutaway, explode = mode == 3;
        const double headLift = layout.headLiftM, coverLift = layout.coverLiftM;
        const auto key = [](const char* prefix, double x, double side = 0) { return std::string(prefix) + "/" + std::to_string(x) + "/" + std::to_string(side); };
        const auto socket = [&](const std::string& pipeName, int last, const std::string& other, Vec p, Vec half) {
            contact(pipeName + "/segment-" + std::to_string(last), other, p, half);
            contact(pipeName + "/clamp-" + std::to_string(last), other, p, half);
        };
        assemblyRole = "case-material";
        for (const auto& wall : assemblyCaseWalls(static_cast<EngineMode>(mode))) {
            part(std::string("case/") + wall.component);
            constructionInstance = wall.instance;
            constructionCell = wall.cell;
            box(wall.center, wall.half, std::string_view(wall.component) == "sump" || std::string_view(wall.component) == "cover" ? graphite : aluminium);
        }
        assemblyRole = "bore-liner";
        for (double x : cylinderX) {
            part(key("liner", x));
            tube({x, 0, .54}, {x, 0, .70}, boreRadiusM + caseWallM, boreRadiusM, aluminium, cut);
        }
        assemblyRole = "fixed-fitting";
        for (double x : cylinderX)
            for (double s : {-1., 1.}) {
                const auto rib = key("block-rib", x, s), boss = key("block-boss", x, s);
                if (!cut || s > 0) {
                    part(rib);
                    box({x, s * .17, .60}, {.009, .014, .10}, aluminium);
                    contact(rib, "case/block", {x, s * .163, .60}, {.010, .024, .101});
                }
                part(key("block-bolt", x, s));
                cylinder({x, s * .13, .706}, {x, s * .13, .719}, .011, steel, 6);
                if (!cut) {
                    part(boss);
                    housing({x, s * .16, .57}, {.055, .024, .037}, aluminium);
                    contact(boss, "case/block", {x, s * .163, .57}, {.056, .025, .038});
                    contact(boss, rib, {x, s * .17, .57}, {.010, .025, .038});
                }
            }
        glPushMatrix();
        glTranslated(0, 0, layout.sumpLiftM);
        glPopMatrix();
        glPushMatrix();
        glTranslated(0, 0, headLift);
        if (mode != 0) {
            for (double x : cylinderX)
                for (double s : {-1., 1.}) {
                    part(key("head-post", x, s));
                    cylinder({x, s * .13, .72}, {x, s * .13, .795}, .009, steel, 8);
                }
        }
        assemblyRole = "cam-shaft";
        for (double y : {-.065, .065}) {
            part(key("cam-shaft", y));
            cylinder({.69, y, .80}, {1.63, y, .80}, .014, steel);
        }
        assemblyRole = "fixed-fitting";
        for (double x : cylinderX) {
            part(key("ignition-stem", x));
            cylinder({x, 0, .774}, {x, 0, .83}, .009, steel, 12);
            part(key("ignition-coil", x));
            housing({x, 0, .842}, {.034, .033, .018}, graphite);
            contact(materialPart, key("ignition-stem", x), {x, 0, .827}, {.010, .010, .004});
        }
        glPopMatrix();
        if (layout.coverVisible) {
            glPushMatrix();
            glTranslated(0, 0, coverLift);
            for (double y : {-.115, .115}) {
                part(key("cover-rail", y));
                box({1.155, y, .872}, {.36, .008, .002}, aluminium);
                contact(materialPart, "case/cover", {1.155, y, .869}, {.361, .009, .004});
            }
            for (double x : cylinderX) {
                part(key("cover-cap", x));
                housing({x, 0, .872}, {.036, .035, .009}, blue);
                contact(materialPart, "case/cover", {x, 0, .868}, {.037, .036, .005});
            }
            part("oil-filler");
            cylinder({1.5, -.115, .865}, {1.5, -.115, .883}, .027, graphite);
            contact(materialPart, "case/cover", {1.5, -.115, .868}, {.028, .028, .004});
            contact(materialPart, key("cover-rail", -.115), {1.5, -.115, .872}, {.028, .009, .005});
            glPopMatrix();
        }
        const auto construction = engineBayConstruction(static_cast<EngineMode>(mode));
        sourceBayConnections(construction, bay, false);
        part("turbo-exhaust");
        turboScroll({1.20, -.33, .62 + headLift}, bronze);
        part("turbo-compressor");
        turboScroll({1.20, -.44, .62 + headLift}, aluminium);
        part("turbo-shaft");
        cylinder({1.20, -.33, .62 + headLift}, {1.20, -.44, .62 + headLift}, .022, steel);
        part("turbo-inlet");
        tube({1.20, -.482, .62 + headLift}, {1.20, -.56, .62 + headLift}, .036, .028, graphite);
        contact(materialPart, "turbo-compressor/axial-throat", {1.20, -.486, .62 + headLift}, {.040, .012, .040});
        part("turbo-inlet-clamp");
        torus({1.20, -.565, .62 + headLift}, {0, 1, 0}, .036, .004, aluminium, 32);
        contact("turbo-inlet", materialPart, {1.20, -.56, .62 + headLift}, {.044, .013, .044});
        part("turbo-outlet");
        tube({1.20, -.288, .62 + headLift}, {1.20, -.26, .62 + headLift}, .031, .023, bronze);
        contact(materialPart, "turbo-exhaust/axial-throat", {1.20, -.284, .62 + headLift}, {.035, .008, .035});
        sourceBayConnections(construction, bay, true);
        // Machined accessory pulleys, belt and a compact oil-filter canister.
        for (const Vec p : {Vec{1.65, 0, .45}, Vec{1.65, .20, .52}, Vec{1.65, -.15, .56}}) {
            assemblyRole = p.y == 0 ? "crank-hub" : "fixed-fitting";
            part(key("pulley-hub", p.y));
            cylinder(p, p + Vec{.025, 0, 0}, .044, graphite, 32);
        }
        assemblyRole = "accessory-belt";
        part("accessory-belt");
        accessoryBelt();
        assemblyRole = "fixed-fitting";
        part("oil-filter");
        // The canister clears the .184 rib/boss envelope by 3 mm. Only its
        // real mounting neck bridges that gap; the canister has no case waiver.
        cylinder({1.27, .23, .48}, {1.27, .23, .58}, .043, graphite);
        part("oil-filter-mount-neck");
        tube({1.27, .17, .55}, {1.27, .23, .55}, .016, .010, aluminium);
        contact(materialPart, "oil-filter", {1.27, .2085, .55}, {.020, .0255, .020});
        contact(materialPart, key("block-rib", 1.27, 1), {1.27, .177, .55}, {.013, .011, .020});
        if (!cut)
            contact(materialPart, key("block-boss", 1.27, 1), {1.27, .177, .55}, {.020, .011, .020});
        for (double x : {.83, 1.50})
            for (double s : {-1., 1.}) {
                const auto mount = key("engine-mount", x, s);
                part(mount);
                pipe({{x, s * .15, .49}, {x, s * .25, .49}, {x, s * .30, .43}}, .026, aluminium);
                if (!cut || s > 0)
                    contact(mount + "/segment-0", "case/block", {x, s * .165, .48}, {.030, .045, .040});
                if (layout.sumpVisible && layout.sumpLiftM == 0)
                    contact(mount + "/segment-0", "case/sump-flange", {x, s * .17, .46}, {.030, .040, .025});
                const double ribX = x == .83 ? .81 : 1.50;
                if (!cut || s > 0)
                    contact(mount + "/segment-0", key("block-rib", ribX, s), {x, s * .17, .49}, {.032, .040, .035});
                part(mount + "/rubber");
                cylinder({x, s * .30, .40}, {x, s * .30, .45}, .037, rubber);
                socket(mount, 1, materialPart, {x, s * .30, .43}, {.041, .055, .035});
                part(mount + "/pin");
                cylinder({x, s * .30, .45}, {x, s * .30, .46}, .010, steel, 6);
                contact(materialPart, mount + "/rubber", {x, s * .30, .45}, {.012, .012, .012});
                contact(mount + "/segment-1", materialPart, {x, s * .30, .45}, {.012, .012, .012});
            }
        if (explode)
            for (double x : {.73, 1.58})
                for (double y : {-.14, .14})
                    line({{x, y, .38}, {x, y, 1.42}}, {.25f, .50f, .59f}, 1);
        if (!bay)
            return;
        for (int i = 0; i < 34; ++i) {
            part("radiator-fin/" + std::to_string(i));
            box({1.947, -.50 + i * .0303, .58}, {.003, .003, .16}, aluminium);
            contact(materialPart, "radiator", {1.945, -.50 + i * .0303, .58}, {.006, .004, .161});
        }
        for (double y : {-.25, .25}) {
            const auto fan = key("fan", y);
            part(fan + "/ring");
            torus({1.84, y, .58}, {1, 0, 0}, .15, .012, graphite);
            for (int i = 0; i < 7; ++i) {
                const double a = 2 * pi * i / 7;
                part(fan + "/blade-" + std::to_string(i));
                cylinder({1.83, y, .58}, {1.83, y + .13 * std::cos(a), .58 + .13 * std::sin(a)}, .015, graphite, 8);
                contact(materialPart, fan + "/ring", {1.835, y + .13 * std::cos(a), .58 + .13 * std::sin(a)}, {.022, .021, .021});
                for (int j = 0; j < i; ++j)
                    contact(materialPart, fan + "/blade-" + std::to_string(j), {1.83, y, .58}, {.016, .040, .040});
            }
        }
        for (int i = 0; i < 18; ++i) {
            part("intercooler-fin/" + std::to_string(i));
            box({2.086, -.46 + i * .054, .34}, {.002, .004, .053}, graphite);
            contact(materialPart, "intercooler", {2.085, -.46 + i * .054, .34}, {.005, .005, .054});
        }
        part("reservoir-cap");
        cylinder({.90, .65, .710}, {.90, .65, .750}, .025, graphite);
        contact(materialPart, "reservoir", {.90, .65, .715}, {.029, .029, .009});
        part("fuel-rail");
        pipe({{.65, .24, .70}, {.73, .22, .86}, {1.60, .22, .86}}, .009, graphite);
        for (double x : cylinderX) {
            const auto harness = key("ignition-harness", x);
            constexpr double wire = .006, railTop = .874, routingGap = .002;
            const double level = railTop + routingGap + wire;
            const std::array<Vec, 4> points{{{x, .22, .86}, {x, .22, level}, {x, 0, level}, {x, 0, .865}}};
            for (int segment = 0; segment < 3; ++segment) {
                part(harness + "/segment-" + std::to_string(segment));
                cylinder(points[segment], points[segment + 1], wire, graphite, 16);
                if (segment)
                    contact(materialPart, harness + "/segment-" + std::to_string(segment - 1), points[segment], {.010, .010, .010});
            }
            contact(harness + "/segment-0", "fuel-rail/segment-1", points[0], {.019, .019, .019});
            part(harness + "/clamp-0"); // Actual low-profile saddle on the rail.
            box({x, .115, .877}, {.010, .012, .003}, steel);
            contact(materialPart, key("cover-rail", .115), {x, .115, .875}, {.014, .016, .007});
            contact(materialPart, harness + "/segment-1", {x, .115, .879}, {.014, .016, .007});
            part(harness + "/clamp-1"); // Closed terminal boot, not a permission-only socket.
            // The boot enters the coil by 4 mm, then surrounds the unchanged
            // .865 wire terminal and cover cap. Its top stays at .883.
            box({x, .015, .8695}, {.012, .030, .0135}, rubber);
            const Vec bootCenter{x, .015, .8695}, bootHalf{.016, .034, .0175};
            for (const auto& host : {std::string("case/cover"), key("cover-cap", x), key("ignition-coil", x)})
                contact(materialPart, host, bootCenter, bootHalf);
            for (const auto& host : {std::string("case/cover"), key("cover-cap", x)})
                contact(harness + "/segment-2", host, bootCenter, bootHalf);
            contact(harness + "/segment-1", key("cover-cap", x), bootCenter, bootHalf);
            contact(materialPart, harness + "/segment-1", bootCenter, bootHalf);
            contact(materialPart, harness + "/segment-2", bootCenter, bootHalf);
        }
        for (double s : {-1., 1.}) {
            part(key("strut-tower", s));
            housing({1.42, s * .68, .76}, {.10, .10, .055}, paint);
            const auto frame = key("cooling-frame", s);
            const Vec a{1.51, s * .66, .73}, b{1.90, s * .66, .73}, c{1.90, s * .54, .73};
            part(frame);
            pipe({a, b, c}, .008, aluminium);
            supportJoint(frame + "/segment-0", key("strut-tower", s), a, b, .008);
            supportJoint(frame + "/segment-1", "radiator", c, b, .008);
            supportJoint(frame + "/clamp-1", "radiator", c, b, .008);
            const auto bracket = key("intercooler-frame", s);
            // Lower only the assumed terminal by 5 mm. Including the complete
            // .0115 m clamp envelope, this leaves >=3.5 mm to the cold neck and
            // >=5.5 mm to the hot neck, without a shared-host contact exemption.
            const Vec d{2.04, s * .66, .73}, e{2.04, s * .66, .29}, f{2.04, s * .49, .285};
            part(bracket);
            pipe({b, d, e, f}, .008, aluminium);
            for (const auto* member : {"/segment-0", "/segment-1", "/clamp-0"})
                supportJoint(bracket + "/segment-0", frame + member, b, d, .008);
            supportJoint(bracket + "/segment-2", "intercooler", f, e, .008);
            supportJoint(bracket + "/clamp-2", "intercooler", f, e, .008);
            const auto fanSupport = key("fan-support", s);
            const Vec fanEnd{1.84, s * .410, .58}, radiatorEnd{1.86, s * .54, .58};
            const Vec fanBend{1.815, s * .410, .58}, radiatorBend{1.815, s * .54, .58};
            part(fanSupport);
            pipe({fanEnd, fanBend, radiatorBend, radiatorEnd}, .008, aluminium);
            supportJoint(fanSupport + "/segment-0", key("fan", s * .25) + "/ring", fanEnd, fanBend, .008);
            // The retained endpoint is outside the actual rounded radiator,
            // despite being inside its AABB. A real assumed annular seat bridges
            // this gap; no transitive segment/radiator permission is emitted.
            const auto seat = fanSupport + "/radiator-seat";
            part(seat);
            tube({1.852, s * .54, .58}, {1.880, s * .54, .58}, .012, .006, aluminium);
            supportJoint(fanSupport + "/segment-2", seat, radiatorEnd, radiatorBend, .008);
            supportJoint(fanSupport + "/clamp-2", seat, radiatorEnd, radiatorBend, .008);
            supportJoint(seat, "radiator", {1.880, s * .54, .58}, {1.852, s * .54, .58}, .012);
            // Unlike the narrower segment, the unchanged clamp's outer radius
            // actually intersects the rounded housing. Retain its direct local
            // attachment, independently demonstrated by remove/restore tests.
            supportJoint(fanSupport + "/clamp-2", "radiator", radiatorEnd, radiatorBend, .008);
        }
        const auto airbox = std::find_if(construction.bodies.begin(), construction.bodies.end(), [](const auto& body) { return body.id == "airbox"; });
        if (airbox == construction.bodies.end())
            throw std::logic_error("required source airbox for support attachment missing");
        for (double z : {.74, .78}) {
            part(key("airbox-support", z));
            const Vec a{1.51, -.60, z}, b{airbox->center.x - airbox->half.x + .010, -.54, z};
            cylinder(a, b, .008, aluminium, 16);
            supportJoint(materialPart, key("strut-tower", -1), a, b, .008);
            supportJoint(materialPart, "airbox", b, a, .008);
        }
        part("reservoir-support");
        const Vec supportA{1.33, .65, .72}, supportB{.96, .65, .68};
        cylinder(supportA, supportB, .008, aluminium, 16);
        supportJoint(materialPart, key("strut-tower", 1), supportA, supportB, .008);
        supportJoint(materialPart, "reservoir", supportB, supportA, .008);
        assemblyRole = "bell-material";
        part("bell");
        tube({transmissionCenter.x - transmissionHalf.x, 0, crankZ}, {transmissionCenter.x + transmissionHalf.x, 0, crankZ}, bellOuterRadiusM, bellInnerRadiusM, aluminium);
        if (layout.sumpVisible && layout.sumpLiftM == 0)
            for (const auto& land : assemblyCaseConstruction(static_cast<EngineMode>(mode)).cells)
                if (std::string_view(land.component) == "bell-mount") {
                    // The finite mating envelope includes one existing casing
                    // wall thickness around each integral land, including its
                    // machined edge skins. It is derived before pair testing.
                    const Vec half = land.half + Vec{caseWallM, caseWallM, caseWallM};
                    contact("bell", "case/bell-mount", land.center, half);
                    contact("bell", "case/sump-flange", land.center, half);
                }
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
                for (double d : {-crankWebOffsetM, crankWebOffsetM}) {
                    cylinder({x + d, 0, crankZ}, {x + d, p.crankPin.y, p.crankPin.z}, crankWebRadiusM, steel, 16);
                    cylinder({x + d, 0, crankZ}, {x + std::copysign(journalHalfGapM, d), 0, crankZ}, crankHubRadiusM, steel, 16);
                }
                cylinder(p.crankPin + Vec{-.035, 0, 0}, p.crankPin + Vec{.035, 0, 0}, .018, bronze);
                cylinder(p.crankPin, p.wristPin, rodRadiusM, aluminium, 16);
                cylinder(p.wristPin + Vec{0, -.045, 0}, p.wristPin + Vec{0, .045, 0}, .010, steel, 16);
                tube(p.wristPin + Vec{0, 0, -pistonSkirtDepthM}, p.wristPin + Vec{0, 0, .030}, pistonRadiusM, pistonCavityRadiusM, aluminium);
                cylinder(p.wristPin + Vec{0, 0, .030}, p.wristPin + Vec{0, 0, .035}, pistonRadiusM, aluminium, 40);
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
                        torus(valve + Vec{0, 0, springStartM + k * .0045}, {0, 0, 1}, .009, .0015, steel, 14);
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
    switch (r.presentation) {
    case DisplayPresentation::Native:
    case DisplayPresentation::Design:
        break;
    default:
        throw std::invalid_argument("unknown display presentation");
    }
    switch (r.designCurve) {
    case DesignCurve::A:
    case DesignCurve::B:
        break;
    default:
        throw std::invalid_argument("unknown design curve");
    }
    if (r.presentation != DisplayPresentation::Design && r.designCurve != DesignCurve::A)
        throw std::invalid_argument("comparison curve B is only a design-presentation recapture");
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
    if (!r.mechanismGeometryAvailable && (c == DisplayComponent::EngineStatic || c == DisplayComponent::EngineMoving || c == DisplayComponent::EngineBay || c == DisplayComponent::ElectricBay || c == DisplayComponent::SceneEngine))
        return {};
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
    b.presentation = r.presentation;
    b.designCurve = r.designCurve;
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
        if (r.presentation == DisplayPresentation::Design) {
            b.designHoodInner();
            break;
        }
        b.material(graphite);
        {
            const auto& g = studioGeometry();
            // Retain the original authored inner-panel inset (x 1.05..2.23,
            // |t|<=.71) while connecting it to the exact outer perimeter. A
            // vertical full-width return cuts through the neighbouring fender
            // when the varying-width hood rotates, as the continuous QA shows.
            std::map<std::pair<std::uint32_t, std::uint32_t>, std::pair<int, std::pair<std::uint32_t, std::uint32_t>>> edges;
            b.glBegin(DisplayPrimitive::Triangles);
            for (const auto& f : g.faces)
                if (f.component == 0 && f.patch == BodyPatch::Hood) {
                    for (int k : {2, 1, 0}) {
                        const auto p = hoodInnerPoint(g.vertices[f.vertex[k]]);
                        b.normal({0, 0, -1});
                        b.vertex(p);
                    }
                    for (int k = 0; k < 3; ++k) {
                        const auto a = f.vertex[k], c = f.vertex[(k + 1) % 3];
                        auto& e = edges[std::minmax(a, c)];
                        ++e.first;
                        e.second = {a, c};
                    }
                }
            b.glEnd();
            b.glBegin(DisplayPrimitive::Quads);
            for (const auto& [key, e] : edges)
                if (e.first == 1) {
                    const auto p = g.vertices[e.second.first], q = g.vertices[e.second.second];
                    b.quad(q, p, hoodInnerPoint(p), hoodInnerPoint(q));
                }
            b.glEnd();
        }
        break;
    case DisplayComponent::HoodSupports:
        for (double s : {-1., 1.}) {
            b.assemblyRole = "support-rail";
            b.box({1.48, s * .71, .64}, {.67, .045, .10}, graphite);
            b.assemblyRole = "support-strut";
            b.cylinder(hoodSupportAnchor(s), openedHood(hoodSupportAttachment(s), r.hoodDegrees), .009, steel);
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
struct HoodRange {
    double low, high;
};
struct HoodTriangle {
    std::array<Vec, 3> p;
    std::string component;
    Vec low, high;
    double clearance = 0;
    bool envelope = false;
    double diskRadius = 0;
    Vec diskCenter{};
    double diskHalfX = 0;
};
const Vec hoodHinge{1.02, 0, top(1.02, 0).z};
HoodRange hoodOutward(double low, double high) {
    return {std::nextafter(low, -std::numeric_limits<double>::infinity()), std::nextafter(high, std::numeric_limits<double>::infinity())};
}
HoodRange hoodAdd(HoodRange a, HoodRange b) {
    return hoodOutward(a.low + b.low, a.high + b.high);
}
HoodRange hoodScale(HoodRange a, double scale) {
    return scale >= 0 ? hoodOutward(a.low * scale, a.high * scale) : hoodOutward(a.high * scale, a.low * scale);
}
std::pair<HoodRange, HoodRange> hoodSinCos(double angle) {
    // Domain [0,65*pi/180] <1.2. The degree-19/18 Taylor remainders are bounded
    // by 3e-16/2e-17. There are <128 elementary operations per recurrence/sum;
    // 512*epsilon*absolute-term-sum bounds their accumulated rounding, even
    // when long double == double. Conversion endpoints are rounded outward.
    const long double x = angle, xx = x * x;
    long double st = x, ct = 1, s = st, c = ct, absoluteS = std::abs(st), absoluteC = 1;
    for (int k = 1; k <= 9; ++k) {
        st = st * xx / ((2 * k) * (2 * k + 1));
        ct = ct * xx / ((2 * k - 1) * (2 * k));
        s += (k % 2 ? -st : st);
        c += (k % 2 ? -ct : ct);
        absoluteS += std::abs(st);
        absoluteC += std::abs(ct);
    }
    const long double se = 512 * std::numeric_limits<long double>::epsilon() * (absoluteS + 1) + 3e-16L;
    const long double ce = 512 * std::numeric_limits<long double>::epsilon() * (absoluteC + 1) + 2e-17L;
    return {hoodOutward(static_cast<double>(s - se), static_cast<double>(s + se)), hoodOutward(static_cast<double>(c - ce), static_cast<double>(c + ce))};
}
HoodRange hoodTrigRange(double constant, double cosine, double sine, double low, double high) {
    const auto [sl, cl] = hoodSinCos(low);
    const auto [sh, ch] = hoodSinCos(high);
    // sin is increasing and cos decreasing throughout this frozen hood domain.
    auto r = hoodAdd(HoodRange{constant, constant}, hoodAdd(hoodScale({ch.low, cl.high}, cosine), hoodScale({sl.low, sh.high}, sine)));
    // DES-056 scale <=8m; fixed outward guard, never adapted to a failing pair.
    r.low -= 1e-12;
    r.high += 1e-12;
    return r;
}
HoodRange hoodProjection(Vec p, Vec axis, double low, double high) {
    const auto d = p - hoodHinge;
    return hoodTrigRange(dot(axis, hoodHinge) + axis.y * d.y, axis.x * d.x + axis.z * d.z,
                         -axis.x * d.z + axis.z * d.x, low, high);
}
std::array<Vec, 3> hoodRotated(const std::array<Vec, 3>& p, double t) {
    std::array<Vec, 3> out;
    for (int k = 0; k < 3; ++k) {
        const auto d = p[k] - hoodHinge;
        out[k] = hoodHinge + Vec{std::cos(t) * d.x - std::sin(t) * d.z, d.y, std::sin(t) * d.x + std::cos(t) * d.z};
    }
    return out;
}
std::vector<Vec> hoodAxes(const std::array<Vec, 3>& a, const std::array<Vec, 3>& b) {
    std::vector<Vec> axes{{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    const auto na = cross(a[1] - a[0], a[2] - a[0]), nb = cross(b[1] - b[0], b[2] - b[0]);
    axes.push_back(na);
    axes.push_back(nb);
    for (int i = 0; i < 3; ++i) {
        axes.push_back(cross(a[(i + 1) % 3] - a[i], na));
        axes.push_back(cross(b[(i + 1) % 3] - b[i], nb));
        for (int j = 0; j < 3; ++j)
            axes.push_back(cross(a[(i + 1) % 3] - a[i], b[(j + 1) % 3] - b[j]));
    }
    return axes;
}
bool hoodSeparated(const HoodTriangle& moving, const HoodTriangle& fixed, double low, double high, double& gap) {
    const auto mid = hoodRotated(moving.p, (low + high) / 2);
    bool shared = false;
    if (fixed.clearance == 0)
        for (const auto p : moving.p)
            for (const auto q : fixed.p)
                shared = shared || (p.x == q.x && p.y == q.y && p.z == q.z);
    const double tolerance = shared ? 1e-9 : 0;
    auto axes = hoodAxes(mid, fixed.p);
    if (fixed.diskRadius > 0)
        for (const auto p : mid)
            axes.push_back({0, p.y - fixed.diskCenter.y, p.z - fixed.diskCenter.z});
    for (auto axis : axes) {
        const double n = std::sqrt(dot(axis, axis));
        if (n < 1e-14)
            continue;
        axis = axis * (1 / n);
        HoodRange a{8, -8}, b{8, -8};
        for (auto p : moving.p) {
            const auto r = hoodProjection(p, axis, low, high);
            a.low = std::min(a.low, r.low);
            a.high = std::max(a.high, r.high);
        }
        if (fixed.diskRadius > 0) {
            const double center = dot(fixed.diskCenter, axis), r = fixed.diskHalfX * std::abs(axis.x) + fixed.diskRadius * std::hypot(axis.y, axis.z);
            b = {center - r - 1e-12, center + r + 1e-12};
        } else
            for (auto p : fixed.p) {
                const double v = dot(p, axis);
                b.low = std::min(b.low, v);
                b.high = std::max(b.high, v);
            }
        const double separation = std::max(a.low - b.high, b.low - a.high) - 1e-12;
        if (separation + tolerance >= fixed.clearance) {
            gap = shared ? std::max(0., separation) : separation;
            return true;
        }
    }
    return false;
}
HoodTriangle hoodTriangle(std::array<Vec, 3> p, const std::string& id, double clearance) {
    Vec lo{8, 8, 8}, hi{-8, -8, -8};
    for (auto v : p) {
        lo = {std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z)};
        hi = {std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z)};
    }
    return {p, id, lo, hi, clearance};
}
bool hoodBoxesOverlap(Vec a, Vec b, Vec c, Vec d, double margin = .001) {
    return a.x <= d.x + margin && c.x <= b.x + margin && a.y <= d.y + margin && c.y <= b.y + margin && a.z <= d.z + margin && c.z <= b.z + margin;
}
struct HoodNode {
    Vec low{8, 8, 8}, high{-8, -8, -8};
    int left = -1, right = -1;
    std::size_t begin = 0, end = 0;
};
class HoodTree {
    const std::vector<HoodTriangle>& triangles;
    std::vector<std::size_t> order;
    std::vector<HoodNode> nodes;
    int build(std::size_t begin, std::size_t end) {
        HoodNode node;
        node.begin = begin;
        node.end = end;
        for (auto i = begin; i < end; ++i) {
            const auto& t = triangles[order[i]];
            node.low = {std::min(node.low.x, t.low.x), std::min(node.low.y, t.low.y), std::min(node.low.z, t.low.z)};
            node.high = {std::max(node.high.x, t.high.x), std::max(node.high.y, t.high.y), std::max(node.high.z, t.high.z)};
        }
        const int index = static_cast<int>(nodes.size());
        nodes.push_back(node);
        if (end - begin > 8) {
            const auto size = node.high - node.low;
            const int axis = size.x > size.y ? (size.x > size.z ? 0 : 2) : (size.y > size.z ? 1 : 2);
            const auto coord = [axis](Vec p) { return axis == 0 ? p.x : axis == 1 ? p.y
                                                                                  : p.z; };
            const auto mid = begin + (end - begin) / 2;
            std::nth_element(order.begin() + begin, order.begin() + mid, order.begin() + end, [&](auto a, auto b) { return coord(triangles[a].low + triangles[a].high) < coord(triangles[b].low + triangles[b].high); });
            const int left = build(begin, mid), right = build(mid, end);
            nodes[index].left = left;
            nodes[index].right = right;
        }
        return index;
    }
    void query(int node, Vec low, Vec high, std::vector<std::size_t>& out) const {
        const auto& n = nodes[node];
        if (!hoodBoxesOverlap(low, high, n.low, n.high))
            return;
        if (n.left >= 0) {
            query(n.left, low, high, out);
            query(n.right, low, high, out);
            return;
        }
        for (auto i = n.begin; i < n.end; ++i) {
            const auto k = order[i];
            if (hoodBoxesOverlap(low, high, triangles[k].low, triangles[k].high))
                out.push_back(k);
        }
    }

  public:
    explicit HoodTree(const std::vector<HoodTriangle>& t)
        : triangles(t), order(t.size()) {
        std::iota(order.begin(), order.end(), 0);
        if (!t.empty())
            build(0, t.size());
    }
    std::vector<std::size_t> query(Vec low, Vec high) const {
        std::vector<std::size_t> out;
        if (!nodes.empty())
            query(0, low, high, out);
        return out;
    }
};
bool hoodSupportCertificate(HoodPackagingAudit& result, const HoodTriangle& triangle, bool rotating, Vec anchor, Vec end) {
    struct Cell {
        double a, b, u, v;
    };
    std::vector<Cell> cells{{0, 65 * pi / 180, 0, 1}};
    while (!cells.empty()) {
        const auto c = cells.back();
        cells.pop_back();
        if (result.certifiedCells + result.subdivisions >= 2000000) {
            result.detail = "support continuous-domain cell budget exhausted";
            return false;
        }
        const double mid = (c.a + c.b) / 2;
        const auto movedEnd = hoodRotated({end, end, end}, mid)[0];
        const auto points = rotating ? hoodRotated(triangle.p, mid) : triangle.p;
        const auto direction = movedEnd - anchor;
        double maxLengthSquared = 0;
        for (const Vec axis : std::array<Vec, 3>{{{1, 0, 0}, {0, 1, 0}, {0, 0, 1}}}) {
            const auto r = hoodProjection(end, axis, c.a, c.b);
            const double d = dot(anchor, axis), extent = std::max(std::abs(r.low - d), std::abs(r.high - d));
            maxLengthSquared += extent * extent;
        }
        const double maxLength = std::nextafter(std::sqrt(maxLengthSquared), std::numeric_limits<double>::infinity()) + 1e-12;
        // The only support/hood contact region is a 30mm ball around the actual
        // underside joint. A full circular cross-section fits only by Pythagoras.
        if (rotating && (1 - c.u) * maxLength <= std::sqrt(.030 * .030 - .009 * .009) - 1e-12) {
            ++result.certifiedCells;
            continue;
        }
        std::vector<Vec> axes{{1, 0, 0}, {0, 1, 0}, {0, 0, 1}, cross(points[1] - points[0], points[2] - points[0])};
        for (int k = 0; k < 3; ++k) {
            const auto edge = points[(k + 1) % 3] - points[k];
            axes.push_back(cross(direction, edge));
            const auto p = points[k], d = p - anchor;
            const double t = std::clamp(dot(d, direction) / dot(direction, direction), c.u, c.v);
            axes.push_back(p - (anchor + direction * t));
        }
        bool separated = false;
        for (auto axis : axes) {
            const double n = std::sqrt(dot(axis, axis));
            if (n < 1e-14)
                continue;
            axis = axis * (1 / n);
            const auto endpoint = hoodProjection(end, axis, c.a, c.b);
            const double origin = dot(anchor, axis);
            const double low = std::min((1 - c.u) * origin + c.u * endpoint.low, (1 - c.v) * origin + c.v * endpoint.low);
            const double high = std::max((1 - c.u) * origin + c.u * endpoint.high, (1 - c.v) * origin + c.v * endpoint.high);
            // Radius perpendicular to the shaft. The axis-direction dot lower
            // bound is conservative over the whole theta cell, including turns.
            const double dlo = endpoint.low - origin, dhi = endpoint.high - origin;
            const double absDot = dlo <= 0 && dhi >= 0 ? 0 : std::max(0., std::min(std::abs(dlo), std::abs(dhi)) / maxLength - 1e-12);
            const double radius = .009 * std::nextafter(std::sqrt(std::max(0., 1 - absDot * absDot)), std::numeric_limits<double>::infinity());
            HoodRange t{8, -8};
            for (auto p : triangle.p) {
                const auto r = rotating ? hoodProjection(p, axis, c.a, c.b) : HoodRange{dot(p, axis) - 1e-12, dot(p, axis) + 1e-12};
                t.low = std::min(t.low, r.low);
                t.high = std::max(t.high, r.high);
            }
            // The support/hood pair is a registered joint: zero penetration
            // outside its local ball, not a global 1mm gap imposed on a joint.
            // Unconnected support/bay/body pairs retain the 1mm diagnostic gate.
            if (std::max(t.low - high - radius, low - radius - t.high) >= (rotating ? 0 : .001) + 1e-12) {
                separated = true;
                break;
            }
        }
        if (separated) {
            ++result.certifiedCells;
            continue;
        }
        if (c.b - c.a < 1e-7 && (c.v - c.u) * maxLength < 1e-7) {
            result.detail = "support separation unresolved outside local attachment ball";
            result.movingComponent = "support-strut";
            result.fixedComponent = triangle.component;
            result.witnessDegrees = mid * 180 / pi;
            result.witnessMoving = {anchor + direction * c.u, anchor + direction * c.v, movedEnd};
            result.witnessFixed = points;
            result.witnessNominal = {anchor, end, {c.u, c.v, 0}};
            Vec lo{8, 8, 8}, hi{-8, -8, -8};
            for (auto p : points) {
                lo = {std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z)};
                hi = {std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z)};
            }
            const Vec delta{std::max({lo.x - movedEnd.x, movedEnd.x - hi.x, 0.}), std::max({lo.y - movedEnd.y, movedEnd.y - hi.y, 0.}), std::max({lo.z - movedEnd.z, movedEnd.z - hi.z, 0.})};
            if (!triangle.envelope && dot(delta, delta) > .030 * .030) {
                StudioDisplayRequest r;
                r.surface = DisplaySurface::ModelStudio;
                r.hoodDegrees = mid * 180 / pi;
                for (const auto& batch : makeStudioDisplayComponent(DisplayComponent::HoodSupports, r))
                    if (batch.assemblyRole == "support-strut" && !batch.vertices.empty() && dot(batch.vertices.front().position - anchor, batch.vertices.front().position - anchor) < .02 * .02) {
                        const auto ids = studioDisplayIndices(batch);
                        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                            std::array<Vec, 3> p;
                            for (int k = 0; k < 3; ++k)
                                p[k] = batch.vertices[ids[i + k]].position;
                            if (studioTriangleIntersection(p, points, false)) {
                                result.status = "FAIL";
                                result.detail = "exact support material interference outside local joint";
                                result.witnessMoving = p;
                                return false;
                            }
                        }
                    }
            }
            return false;
        }
        ++result.subdivisions;
        const double sweepRadius = std::sqrt(dot(end - hoodHinge, end - hoodHinge));
        if ((c.v - c.u) * maxLength > (c.b - c.a) * sweepRadius) {
            const double m = (c.u + c.v) / 2;
            cells.push_back({c.a, c.b, m, c.v});
            cells.push_back({c.a, c.b, c.u, m});
        } else {
            cells.push_back({mid, c.b, c.u, c.v});
            cells.push_back({c.a, mid, c.u, c.v});
        }
    }
    return true;
}
} // namespace
HoodPackagingAudit auditStudioHoodPackaging(const StudioDisplayRequest& request, const DisplayPacket& packet) {
    validateStudioDisplay(packet);
    HoodPackagingAudit result;
    if (request.surface != DisplaySurface::ModelStudio || request.object != DisplayObject::Body || request.mode != EngineMode::Assembled || request.hoodDegrees != 0) {
        result.status = "FAIL";
        result.detail = "full sweep requires nominal closed body input, not a teaching explosion or pre-opened packet";
        return result;
    }
    if (!request.mechanismGeometryAvailable) {
        result.status = "FAIL";
        result.detail = "required mechanism geometry unavailable";
        return result;
    }
    for (const auto name : std::array<const char*, 9>{"body-shell", "hood", "hood-inner", "glass", "trim", "interior", "wheel", "hood-supports", request.electric ? "electric-bay" : "engine-bay"}) {
        if (std::none_of(packet.begin(), packet.end(), [&](const auto& b) { return b.component == name && !b.vertices.empty(); })) {
            result.status = "FAIL";
            result.detail = std::string("required canonical component missing: ") + name;
            return result;
        }
    }
    const auto expected = makeStudioDisplay(request);
    if (packet.size() != expected.size()) {
        result.status = "FAIL";
        result.detail = "canonical packaging batch inventory incomplete";
        return result;
    }
    for (std::size_t i = 0; i < packet.size(); ++i) {
        const auto& a = packet[i];
        const auto& b = expected[i];
        if (a.component != b.component || a.primitive != b.primitive || a.matrix != b.matrix || a.vertices.size() != b.vertices.size() || a.assemblyRole != b.assemblyRole || a.materialPart != b.materialPart || a.materialSolid != b.materialSolid) {
            result.status = "FAIL";
            result.detail = "canonical packaging topology or transform differs";
            return result;
        }
        for (std::size_t k = 0; k < a.vertices.size(); ++k) {
            const auto p = a.vertices[k].position, q = b.vertices[k].position;
            if (p.x != q.x || p.y != q.y || p.z != q.z) {
                result.status = "FAIL";
                result.detail = "canonical packaging coordinates differ from source";
                return result;
            }
        }
    }
    std::vector<HoodTriangle> hood, fixed;
    for (const auto& batch : packet) {
        if (batch.assemblyRole == "support-strut")
            continue; // Independently checked as a ruled tube below.
        if (batch.primitive == DisplayPrimitive::Points || batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip)
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            std::array<Vec, 3> p;
            for (int k = 0; k < 3; ++k)
                p[k] = displayPoint(batch.matrix, batch.vertices[ids[i + k]].position);
            if (dot(cross(p[1] - p[0], p[2] - p[0]), cross(p[1] - p[0], p[2] - p[0])) < 1e-28)
                continue;
            const bool moving = batch.component == "hood" || batch.component == "hood-inner";
            const bool bay = batch.component == "engine-bay" || batch.component == "electric-bay" || batch.component == "engine-moving";
            auto triangle = hoodTriangle(p, batch.component, bay ? .001 : 0);
            (moving ? hood : fixed).push_back(std::move(triangle));
        }
    }
    if (hood.empty() || fixed.empty()) {
        result.status = "FAIL";
        result.detail = "required hood or complete packaging material missing";
        return result;
    }
    const HoodTree skinTree(hood);
    for (std::size_t i = 0; i < hood.size(); ++i)
        for (const auto j : skinTree.query(hood[i].low, hood[i].high)) {
            if (j <= i || !hoodBoxesOverlap(hood[i].low, hood[i].high, hood[j].low, hood[j].high, 0))
                continue;
            ++result.candidates;
            if (studioTriangleIntersection(hood[i].p, hood[j].p, true)) {
                result.status = "FAIL";
                result.detail = "occupied hood skin self-intersection beyond the exact shared simplex";
                result.movingComponent = hood[i].component;
                result.fixedComponent = hood[j].component;
                result.witnessMoving = hood[i].p;
                result.witnessFixed = hood[j].p;
                return result;
            }
            ++result.certifiedCells;
        }
    if (!request.electric) {
        const auto mechanism = makeStudioAssembly();
        const auto envelopes = assemblyMovingEnvelopes(mechanism);
        constexpr int faces[][3]{{0, 2, 1}, {0, 3, 2}, {4, 5, 6}, {4, 6, 7}, {0, 1, 5}, {0, 5, 4}, {1, 2, 6}, {1, 6, 5}, {2, 3, 7}, {2, 7, 6}, {3, 0, 4}, {3, 4, 7}};
        for (const auto& e : envelopes) {
            if (std::any_of(mechanism.accessories.begin(), mechanism.accessories.end(), [&](const auto& a) { return std::string_view(a.id) == e.component; }))
                continue;
            const auto lo = e.center - e.half, hi = e.center + e.half;
            const Vec v[]{{lo.x, lo.y, lo.z}, {hi.x, lo.y, lo.z}, {hi.x, hi.y, lo.z}, {lo.x, hi.y, lo.z}, {lo.x, lo.y, hi.z}, {hi.x, lo.y, hi.z}, {hi.x, hi.y, hi.z}, {lo.x, hi.y, hi.z}};
            for (const auto& f : faces) {
                auto t = hoodTriangle({v[f[0]], v[f[1]], v[f[2]]}, e.component, .001);
                t.envelope = true;
                fixed.push_back(std::move(t));
            }
        }
        for (const auto& accessory : mechanism.accessories) {
            const double r = accessory.radiusM + .012;
            const auto c = accessory.center;
            auto t = hoodTriangle({c - Vec{.012, r, r}, c + Vec{.012, r, r}, c + Vec{.012, -r, r}}, accessory.id, .001);
            t.envelope = true;
            t.diskRadius = r;
            t.diskCenter = c;
            t.diskHalfX = .012;
            fixed.push_back(std::move(t));
        }
    }
    const HoodTree tree(fixed);
    result.minimumCertifiedGapM = .001;
    for (const auto& triangle : hood) {
        Vec lo{8, 8, 8}, hi{-8, -8, -8};
        for (const auto p : triangle.p)
            for (int k = 0; k < 3; ++k) {
                const Vec axis = k == 0 ? Vec{1, 0, 0} : k == 1 ? Vec{0, 1, 0}
                                                                : Vec{0, 0, 1};
                const auto r = hoodProjection(p, axis, 0, 65 * pi / 180);
                if (k == 0) {
                    lo.x = std::min(lo.x, r.low);
                    hi.x = std::max(hi.x, r.high);
                }
                if (k == 1) {
                    lo.y = std::min(lo.y, r.low);
                    hi.y = std::max(hi.y, r.high);
                }
                if (k == 2) {
                    lo.z = std::min(lo.z, r.low);
                    hi.z = std::max(hi.z, r.high);
                }
            }
        for (const auto index : tree.query(lo, hi)) {
            ++result.candidates;
            const auto& obstacle = fixed[index];
            std::vector<std::pair<double, double>> cells{{0, 65 * pi / 180}};
            while (!cells.empty()) {
                const auto [a, b] = cells.back();
                cells.pop_back();
                double gap = 0;
                if (result.certifiedCells + result.subdivisions >= 2000000) {
                    result.detail = "preregistered interval-cell budget exhausted";
                    return result;
                }
                if (hoodSeparated(triangle, obstacle, a, b, gap)) {
                    ++result.certifiedCells;
                    result.minimumCertifiedGapM = std::min(result.minimumCertifiedGapM, gap);
                    continue;
                }
                const double mid = (a + b) / 2;
                const auto moved = hoodRotated(triangle.p, mid);
                if (!obstacle.envelope && studioTriangleIntersection(moved, obstacle.p, true)) {
                    result.status = "FAIL";
                    result.detail = "exact represented-triangle interference witness";
                    result.movingComponent = triangle.component;
                    result.fixedComponent = obstacle.component;
                    result.witnessDegrees = mid * 180 / pi;
                    result.witnessMoving = moved;
                    result.witnessFixed = obstacle.p;
                    result.witnessNominal = triangle.p;
                    return result;
                }
                if (b - a < 1e-7) {
                    result.detail = "continuous separation unresolved at minimum cell width";
                    result.movingComponent = triangle.component;
                    result.fixedComponent = obstacle.component;
                    result.witnessDegrees = mid * 180 / pi;
                    result.witnessMoving = moved;
                    result.witnessFixed = obstacle.p;
                    result.witnessNominal = triangle.p;
                    return result;
                }
                ++result.subdivisions;
                cells.push_back({mid, b});
                cells.push_back({a, mid});
            }
        }
    }
    for (double side : {-1., 1.}) {
        const Vec anchor = hoodSupportAnchor(side), end = hoodSupportAttachment(side);
        Vec lo = anchor, hi = anchor;
        for (int k = 0; k < 3; ++k) {
            const Vec axis = k == 0 ? Vec{1, 0, 0} : k == 1 ? Vec{0, 1, 0}
                                                            : Vec{0, 0, 1};
            const auto r = hoodProjection(end, axis, 0, 65 * pi / 180);
            if (k == 0) {
                lo.x = std::min(lo.x, r.low) - .009;
                hi.x = std::max(hi.x, r.high) + .009;
            }
            if (k == 1) {
                lo.y = std::min(lo.y, r.low) - .009;
                hi.y = std::max(hi.y, r.high) + .009;
            }
            if (k == 2) {
                lo.z = std::min(lo.z, r.low) - .009;
                hi.z = std::max(hi.z, r.high) + .009;
            }
        }
        for (auto i : tree.query(lo, hi)) {
            ++result.candidates;
            if (!hoodSupportCertificate(result, fixed[i], false, anchor, end))
                return result;
        }
        for (const auto& triangle : hood) {
            ++result.candidates;
            if (!hoodSupportCertificate(result, triangle, true, anchor, end))
                return result;
        }
    }
    result.passed = true;
    result.status = "PASS";
    result.detail = "complete canonical hood skin/folds and hidden bay triangles; full [0,65] continuous separating-axis certificates; all-phase engine envelopes";
    return result;
}
std::string studioHoodPackagingAuditJson(const HoodPackagingAudit& r) {
    std::ostringstream s;
    s << std::setprecision(17) << "{\"domain\":" << std::quoted(nominalAssemblyDomainId) << ",\"phaseDomainDegrees\":[0,720],\"hoodDomainDegrees\":[0,65],\"sourceInputSha256\":\"" << studioDisplaySourceFingerprint() << "\",\"passed\":" << (r.passed ? "true" : "false") << ",\"status\":" << std::quoted(r.status)
      << ",\"detail\":" << std::quoted(r.detail) << ",\"candidates\":" << r.candidates << ",\"certifiedCells\":" << r.certifiedCells << ",\"subdivisions\":" << r.subdivisions
      << ",\"fixedMaterialPairs\":" << r.fixedMaterialPairs << ",\"fixedTriangleTests\":" << r.fixedTriangleTests << ",\"fixedContainmentTests\":" << r.fixedContainmentTests
      << ",\"minimumCertifiedGapM\":" << r.minimumCertifiedGapM << ",\"movingComponent\":" << std::quoted(r.movingComponent) << ",\"fixedComponent\":" << std::quoted(r.fixedComponent) << ",\"witnessDegrees\":" << r.witnessDegrees;
    const auto points = [&](const char* name, const std::array<Vec, 3>& p) {s<<",\""<<name<<"\":[";for(int i=0;i<3;++i){if(i)s<<',';s<<'['<<p[i].x<<','<<p[i].y<<','<<p[i].z<<']';}s<<']'; };
    points("witnessMoving", r.witnessMoving);
    points("witnessFixed", r.witnessFixed);
    points("witnessNominal", r.witnessNominal);
    s << '}';
    return s.str();
}
std::vector<StudioMaterialContact> studioEngineContacts(EngineMode mode) {
    StudioDraw builder;
    builder.engineStatic(static_cast<int>(mode), mode == EngineMode::Assembled);
    return builder.contacts;
}
namespace {
StudioMaterialAudit engineFixedMaterial(EngineMode mode, const DisplayPacket& packet,
                                        StudioMaterialInventory* inventory = nullptr,
                                        const StudioMaterialCollectionLimits* limits = nullptr) {
    std::map<std::size_t, StudioMaterialSolid> grouped;
    constexpr std::array<std::string_view, 7> roles{"case-material", "bore-liner", "bell-material", "fixed-fitting", "cam-shaft", "crank-hub", "accessory-belt"};
    for (const auto& batch : packet) {
        if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        if (batch.materialSolid == 0 || batch.materialPart.empty() || std::find(roles.begin(), roles.end(), batch.assemblyRole) == roles.end()) {
            StudioMaterialAudit result;
            result.detail = "required primitive material identity missing";
            return result;
        }
        auto& solid = grouped[batch.materialSolid];
        if (!solid.part.empty() && solid.part != batch.materialPart) {
            StudioMaterialAudit result;
            result.status = GeometryStatus::Fail;
            result.detail = "one material solid has inconsistent authored parts";
            return result;
        }
        const bool fitting = batch.assemblyRole != "case-material" && batch.assemblyRole != "bore-liner" && batch.assemblyRole != "bell-material";
        if (!solid.triangles.empty() && solid.fitting != fitting) {
            StudioMaterialAudit result;
            result.status = GeometryStatus::Fail;
            result.detail = "one material solid has inconsistent fitting classification";
            return result;
        }
        solid.part = batch.materialPart;
        solid.fitting = fitting;
        if ((!solid.triangles.empty() && (solid.constructionInstance != batch.constructionInstance || solid.constructionCell != batch.constructionCell)) ||
            (batch.assemblyRole == "case-material" && (batch.constructionInstance.empty() || batch.constructionCell.empty()))) {
            StudioMaterialAudit result;
            result.status = GeometryStatus::Fail;
            result.detail = "missing or inconsistent authored construction cell identity";
            return result;
        }
        solid.constructionInstance = batch.constructionInstance;
        solid.constructionCell = batch.constructionCell;
        if (inventory && !solid.role.empty() && solid.role != batch.assemblyRole) {
            StudioMaterialAudit result;
            result.detail = "one material solid has inconsistent authored roles";
            return result;
        }
        solid.id = batch.materialSolid;
        solid.role = batch.assemblyRole;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            std::array<Vec, 3> triangle;
            for (int k = 0; k < 3; ++k)
                triangle[k] = displayPoint(batch.matrix, batch.vertices[ids[i + k]].position);
            solid.triangles.push_back(triangle);
        }
    }
    std::vector<StudioMaterialSolid> solids;
    for (auto& [id, solid] : grouped)
        solids.push_back(std::move(solid));
    if (inventory) {
        *inventory = collectStudioFixedMaterial(solids, studioEngineContacts(mode), *limits, assemblyCaseConstruction(mode));
        return inventory->audit;
    }
    return auditStudioFixedMaterial(solids, studioEngineContacts(mode), assemblyCaseConstruction(mode));
}
} // namespace
StudioMaterialAudit auditStudioEngineFixedMaterial(EngineMode mode, const DisplayPacket& packet) {
    StudioDisplayRequest request;
    request.surface = DisplaySurface::ModelStudio;
    request.object = mode == EngineMode::Assembled ? DisplayObject::Body : DisplayObject::Engine;
    request.mode = mode;
    request.effects = false;
    try {
        const auto expected = makeStudioDisplayComponent(mode == EngineMode::Assembled ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
        const auto actualPayload = studioDisplayPayload(packet, request), expectedPayload = studioDisplayPayload(expected, request);
        if (actualPayload.manifest != expectedPayload.manifest || actualPayload.binary != expectedPayload.binary) {
            StudioMaterialAudit result;
            result.status = GeometryStatus::Fail;
            result.detail = "incomplete or altered canonical fixed material inventory";
            return result;
        }
    } catch (const std::invalid_argument& e) {
        StudioMaterialAudit result;
        result.status = GeometryStatus::Fail;
        result.detail = e.what();
        return result;
    }
    return engineFixedMaterial(mode, packet);
}
StudioMaterialAudit auditStudioEngineFixedMaterial(EngineMode mode, const DisplayPacket& packet, const std::vector<StudioMaterialContact>& claimed) {
    const auto expected = studioEngineContacts(mode);
    const auto same = [](Vec a, Vec b) { return a.x == b.x && a.y == b.y && a.z == b.z; };
    if (claimed.size() != expected.size() || !std::equal(claimed.begin(), claimed.end(), expected.begin(), [&](const auto& a, const auto& b) { return a.firstPart == b.firstPart && a.secondPart == b.secondPart && same(a.center, b.center) && same(a.half, b.half); })) {
        StudioMaterialAudit result;
        result.status = GeometryStatus::Fail;
        result.detail = "claimed joint table differs from source connection geometry";
        return result;
    }
    return auditStudioEngineFixedMaterial(mode, packet);
}
StudioMaterialInventory collectStudioEngineFixedMaterial(EngineMode mode, const DisplayPacket& packet,
                                                         const StudioMaterialCollectionLimits& limits) {
    StudioMaterialInventory result;
    result.stage = "canonical-inventory";
    result.mode = static_cast<int>(mode);
    result.sourceInputSha256 = studioDisplaySourceFingerprint();
    StudioDisplayRequest request;
    request.surface = DisplaySurface::ModelStudio;
    request.object = mode == EngineMode::Assembled ? DisplayObject::Body : DisplayObject::Engine;
    request.mode = mode;
    request.effects = false;
    StudioDisplayPayload actualPayload, expectedPayload;
    try {
        const auto expected = makeStudioDisplayComponent(mode == EngineMode::Assembled ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
        actualPayload = studioDisplayPayload(packet, request);
        expectedPayload = studioDisplayPayload(expected, request);
    } catch (const std::invalid_argument& e) {
        result.audit.status = GeometryStatus::Fail;
        result.stopReason = result.audit.detail = std::string("invalid canonical fixed material packet: ") + e.what();
        return result;
    }
    result.assetManifestSha256 = vehicle::common::sha256(actualPayload.manifest);
    result.assetBinarySha256 = vehicle::common::sha256(actualPayload.binary);
    if (actualPayload.manifest != expectedPayload.manifest || actualPayload.binary != expectedPayload.binary) {
        result.audit.status = GeometryStatus::Fail;
        result.stopReason = result.audit.detail = "incomplete or altered canonical fixed material inventory";
        return result;
    }
    const auto audit = engineFixedMaterial(mode, packet, &result, &limits);
    result.audit = audit;
    result.mode = static_cast<int>(mode);
    result.canonicalInventory = true;
    result.sourceInputSha256 = studioDisplaySourceFingerprint();
    result.assetManifestSha256 = vehicle::common::sha256(actualPayload.manifest);
    result.assetBinarySha256 = vehicle::common::sha256(actualPayload.binary);
    if (!result.preflightValid)
        result.stopReason = audit.detail;
    return result;
}
namespace {
HoodPackagingAudit enginePackagingWithFixed(EngineMode mode, const DisplayPacket& packet, const StudioMaterialAudit& fixed) {
    AssemblyRequest a;
    a.mode = mode;
    const auto mechanism = makeStudioAssembly(a);
    HoodPackagingAudit result;
    for (const auto& bound : assemblyClearances(mechanism))
        if (bound.lowerBoundM < .001) {
            result.status = "FAIL";
            result.detail = bound.pair;
            return result;
        }
    for (const auto& bound : assemblyMaterialClearances(mechanism))
        if (bound.lowerBoundM < .001) {
            result.status = "FAIL";
            result.detail = bound.pair;
            return result;
        }
    result.fixedMaterialPairs = fixed.pairs;
    result.fixedTriangleTests = fixed.triangleTests;
    result.fixedContainmentTests = fixed.containmentTests;
    if (fixed.status != GeometryStatus::Pass || !fixed.coverageComplete) {
        result.status = fixed.status == GeometryStatus::Pass ? "UNKNOWN" : geometryStatusName(fixed.status);
        result.detail = fixed.coverageComplete ? fixed.detail : "incomplete material coverage: " + fixed.detail;
        result.movingComponent = fixed.firstPart;
        result.fixedComponent = fixed.secondPart;
        result.witnessMoving = fixed.firstWitness;
        result.witnessFixed = fixed.secondWitness;
        return result;
    }
    const auto envelopes = assemblyMovingEnvelopes(mechanism);
    for (const auto& batch : packet) {
        if (batch.assemblyRole == "case-material" || batch.assemblyRole == "bore-liner" || batch.assemblyRole == "bell-material")
            continue;
        if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        const auto indices = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < indices.size(); i += 3) {
            std::array<Vec, 3> p;
            for (int k = 0; k < 3; ++k)
                p[k] = displayPoint(batch.matrix, batch.vertices[indices[i + k]].position);
            const auto tri = hoodTriangle(p, batch.assemblyRole, .001);
            for (const auto& e : envelopes) {
                const std::string_view id = e.component;
                if (batch.assemblyRole == "crank-hub" && (id == "journal" || id == "crank-web" || id == "crank-pulley"))
                    continue;
                if (batch.assemblyRole == "cam-shaft" && (id == "cam" || id == "cam-shaft") && e.center.y * (p[0].y + p[1].y + p[2].y) > 0)
                    continue;
                if (!hoodBoxesOverlap(tri.low, tri.high, e.center - e.half, e.center + e.half))
                    continue;
                ++result.candidates;
                const auto accessory = std::find_if(mechanism.accessories.begin(), mechanism.accessories.end(), [&](const auto& x) { return std::string_view(x.id) == id; });
                std::array<Vec, 3> dummy{e.center - e.half, e.center + e.half, e.center + Vec{e.half.x, -e.half.y, e.half.z}};
                auto axes = hoodAxes(p, dummy);
                for (int k = 0; k < 3; ++k)
                    for (const Vec axis : std::array<Vec, 3>{{{1, 0, 0}, {0, 1, 0}, {0, 0, 1}}})
                        axes.push_back(cross(p[(k + 1) % 3] - p[k], axis));
                if (accessory != mechanism.accessories.end())
                    for (auto q : p)
                        axes.push_back({0, q.y - e.center.y, q.z - e.center.z});
                double best = -8;
                for (auto axis : axes) {
                    const double n = std::sqrt(dot(axis, axis));
                    if (n < 1e-14)
                        continue;
                    axis = axis * (1 / n);
                    double low = 8, high = -8;
                    for (auto q : p) {
                        const double d = dot(q, axis);
                        low = std::min(low, d);
                        high = std::max(high, d);
                    }
                    const double center = dot(e.center, axis);
                    const double radius = accessory == mechanism.accessories.end() ? std::abs(axis.x) * e.half.x + std::abs(axis.y) * e.half.y + std::abs(axis.z) * e.half.z : .012 * std::abs(axis.x) + (accessory->radiusM + .012) * std::hypot(axis.y, axis.z);
                    best = std::max(best, std::max(low - center - radius, center - radius - high) - 1e-12);
                }
                if (best < .001) {
                    result.detail = "all-phase fitting separation inconclusive";
                    result.movingComponent = e.component;
                    result.fixedComponent = batch.assemblyRole;
                    result.witnessFixed = p;
                    result.witnessNominal = dummy;
                    result.minimumCertifiedGapM = best;
                    return result;
                }
                ++result.certifiedCells;
                result.minimumCertifiedGapM = std::min(result.minimumCertifiedGapM, best);
            }
        }
    }
    result.passed = true;
    result.status = "PASS";
    result.detail = "all-phase mechanism/case/liner/bell certificates; complete fixed material boundaries and containment with finite source-authored unions";
    return result;
}
} // namespace
HoodPackagingAudit auditStudioEnginePackaging(EngineMode mode) {
    StudioDisplayRequest request;
    request.surface = DisplaySurface::ModelStudio;
    request.object = mode == EngineMode::Assembled ? DisplayObject::Body : DisplayObject::Engine;
    request.mode = mode;
    request.effects = false;
    const auto packet = makeStudioDisplayComponent(mode == EngineMode::Assembled ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
    return enginePackagingWithFixed(mode, packet, auditStudioEngineFixedMaterial(mode, packet));
}
StudioEnginePackagingPhase auditStudioEnginePackagingPhase(const StudioMaterialCollectionLimits& limits) {
    StudioEnginePackagingPhase phase;
    std::array<DisplayPacket, 4> packets;
    for (int mode = 0; mode < 4; ++mode) {
        if (std::chrono::steady_clock::now() >= limits.deadline) {
            phase.material.passed = false;
            break;
        }
        StudioDisplayRequest request;
        request.surface = DisplaySurface::ModelStudio;
        request.object = mode == 0 ? DisplayObject::Body : DisplayObject::Engine;
        request.mode = static_cast<EngineMode>(mode);
        request.effects = false;
        try {
            packets[mode] = makeStudioDisplayComponent(mode == 0 ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
            if (!phase.material.append(collectStudioEngineFixedMaterial(request.mode, packets[mode], limits)))
                break;
        } catch (const std::logic_error& error) {
            StudioMaterialInventory blocked;
            blocked.mode = mode;
            blocked.sourceInputSha256 = studioDisplaySourceFingerprint();
            blocked.stage = "source-construction-error";
            blocked.audit.detail = blocked.stopReason = error.what();
            phase.material.append(std::move(blocked));
            break;
        }
    }
    phase.material.passed = phase.material.passed && phase.material.modes.size() == 4;
    if (phase.material.passed)
        for (int mode = 0; mode < 4; ++mode)
            phase.continuous.push_back(enginePackagingWithFixed(static_cast<EngineMode>(mode), packets[mode], phase.material.modes[mode].audit));
    return phase;
}
std::string studioVerifiedAssemblyManifest(const StudioAssembly& a, bool electric) {
    auto json = studioAssemblyManifest(a);
    const std::string hashKey = "\"assemblyHash\":\"";
    const auto hashPosition = json.find(hashKey);
    if (hashPosition == std::string::npos)
        throw std::logic_error("mechanism identity missing");
    const auto mechanismHash = json.substr(hashPosition + hashKey.size(), 64);
    std::string identityBytes = "studio-nominal-vehicle-assembly-2";
    identityBytes.push_back('\0');
    identityBytes += mechanismHash;
    identityBytes += studioDisplaySourceFingerprint();
    identityBytes.push_back(electric ? 1 : 0);
    json.replace(hashPosition + hashKey.size(), 64, vehicle::common::sha256(identityBytes));
    json.pop_back();
    json += ",\"mechanismHash\":\"" + mechanismHash + "\",\"nativeMaterialSourceInputSha256\":\"" + std::string(studioDisplaySourceFingerprint()) + "\",\"powertrainFamily\":\"" + (electric ? "electric-bay" : "i4") + "\"}";
    if (!a.cylinders)
        return json;
    const auto& r = a.request;
    const auto d = r.dimensions;
    const auto& t = r.engineToBody;
    const bool nominal = d.crankRadiusM == crankRadius && d.rodLengthM == rodLength && d.crankHeightM == crankZ &&
                         t.translation.x == 0 && t.translation.y == 0 && t.translation.z == 0 && t.rotation == std::array<double, 4>{1, 0, 0, 0};
    const auto replace = [&](const char* name, const std::string& status) {
        const std::string token = std::string("\"") + name + "\":\"UNKNOWN\"";
        const auto p = json.find(token);
        if (p == std::string::npos)
            throw std::logic_error("assembly manifest audit field missing");
        json.replace(p, token.size(), std::string("\"") + name + "\":\"" + status + '"');
    };
    if (!nominal) {
        replace("engine720SolidCollision", "FAIL");
        replace("hoodPowerPackaging", "UNKNOWN");
        return json;
    }
    static const auto engines = [] {std::array<HoodPackagingAudit,4> out;for(int i=0;i<4;++i)out[i]=auditStudioEnginePackaging(static_cast<EngineMode>(i));return out; }();
    static const auto hoods = [] {std::array<HoodPackagingAudit,2> out;for(int i=0;i<2;++i){StudioDisplayRequest r;r.surface=DisplaySurface::ModelStudio;r.electric=i!=0;r.effects=false;r.crankRadians=0;out[i]=auditStudioHoodPackaging(r,makeStudioDisplay(r));}return out; }();
    const auto& engine = engines.at(static_cast<int>(r.mode));
    const auto& hood = hoods[electric ? 1 : 0];
    replace("engine720SolidCollision", engine.status);
    replace("hoodPowerPackaging", hood.status);
    json.pop_back();
    json += ",\"nominalDomain\":\"" + std::string(nominalAssemblyDomainId) + "\",\"hoodAuditState\":\"nominal-engineering-only\",\"engineCycleAudit\":" + studioHoodPackagingAuditJson(engine) + ",\"hoodPackagingAudit\":" + studioHoodPackagingAuditJson(hood) + '}';
    return json;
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
      << ",\"engineeringBodyId\":" << std::quoted(engineeringBodyId);
    if (r.presentation == DisplayPresentation::Design)
        s << ",\"presentation\":\"design\",\"presentationLabel\":\"造型展示\",\"designSurfaceId\":" << std::quoted(designSurfaceIdentity(r.designCurve))
          << ",\"designCurve\":" << std::quoted(r.designCurve == DesignCurve::B ? "B" : "A");
    s << ",\"scientificStatus\":\"UNKNOWN\",\"completeCollision\":\"UNKNOWN\",\"sweepStatus\":\"UNKNOWN\",\"solverReady\":false,\"mapEligible\":false,\"classification\":\"assumed display-only geometry, not a CFD boundary\",\"units\":\"metre\",\"frame\":\"right-handed X forward Y left Z up\",\"normalTransform\":\"inverse transpose of batch matrix, normalize\",\"groups\":[";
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
        s << "{\"component\":" << std::quoted(b.component) << ",\"canonicalPart\":" << std::quoted(b.canonicalPart) << ",\"owner\":" << std::quoted(b.owner) << ",\"instance\":" << std::quoted(b.instance) << ",\"source\":" << std::quoted(b.source)
          << ",\"assemblyRole\":" << std::quoted(b.assemblyRole) << ",\"materialPart\":" << std::quoted(b.materialPart) << ",\"materialSolid\":" << b.materialSolid
          << ",\"constructionInstance\":" << std::quoted(b.constructionInstance) << ",\"constructionCell\":" << std::quoted(b.constructionCell)
          << ",\"primitive\":" << std::quoted(primitiveName(b.primitive)) << ",\"glPrimitive\":" << static_cast<unsigned>(b.primitive) << ",\"visible\":" << (b.visible ? "true" : "false") << ",\"vertexStart\":" << vertexStart << ",\"vertexCount\":" << b.vertices.size() << ",\"indexStart\":" << indexStart << ",\"indexCount\":" << indices.size() << ",\"matrix\":";
        matrixJson(s, b.matrix);
        s << ",\"rgba\":";
        numbers(s, std::array{b.style.rgba.r, b.style.rgba.g, b.style.rgba.b, b.style.rgba.a});
        s << ",\"specular\":";
        numbers(s, b.style.specular);
        s << ",\"materialClass\":" << std::quoted(b.style.bodyPaint ? "body-paint" : "native-fixed") << ",\"shininess\":" << b.style.shininess << ",\"lighting\":" << (b.style.lighting ? "true" : "false") << ",\"blend\":" << (b.style.blend ? "true" : "false") << ",\"lineWidth\":" << b.style.lineWidth << ",\"pointSize\":" << b.style.pointSize << '}';
        assembly << b.component << b.canonicalPart << b.owner << b.instance << b.visible;
        assembly << std::quoted(b.materialPart) << ':' << b.materialSolid << ':' << std::quoted(b.assemblyRole);
        assembly << ':' << std::quoted(b.constructionInstance) << ':' << std::quoted(b.constructionCell);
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
