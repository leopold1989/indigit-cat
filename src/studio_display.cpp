#include "vehicle/studio_display.hpp"
#include "studio_display_internal.hpp"
#include "vehicle/studio_geometry.hpp"
#include "vehicle/display_parts.hpp"
#include "vehicle/neutral_body.hpp"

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
        glBegin(DisplayPrimitive::QuadStrip);
        for (int i = 0; i <= n; ++i) {
            const Vec r = radial(i);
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
    detail::validateRequest(r);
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
    detail::validateRequest(r);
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
    detail::validateRequest(r);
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

std::vector<StudioMaterialContact> studioEngineContacts(EngineMode mode) {
    StudioDraw builder;
    builder.engineStatic(static_cast<int>(mode), mode == EngineMode::Assembled);
    return builder.contacts;
}
} // namespace vehicle::studio
