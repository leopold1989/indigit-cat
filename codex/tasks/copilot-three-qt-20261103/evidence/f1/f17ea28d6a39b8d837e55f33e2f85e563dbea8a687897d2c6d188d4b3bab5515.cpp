#include "model_studio.hpp"
#include "desktop_theme.hpp"
#include "vehicle/studio_model.hpp"
#include "vehicle/studio_assembly.hpp"
#include "vehicle/studio_display.hpp"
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
#include <QFile>
#include <QFormLayout>
#include <QFontInfo>
#include <QFontMetrics>
#include <QScreen>
#include <QGroupBox>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QKeySequence>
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

void captureEngineering(int part, Vec translation = {}) {
    const auto& g = studioGeometry();
    std::string key = "body-part-" + std::to_string(part);
    if (part == 3)
        key = std::string("tyre_") + (translation.x > 0 ? "F" : "R") + (translation.y > 0 ? "L" : "R");
    auto& submitted = geometrySubmitted[key];
    if (!submitted.empty())
        return;
    for (const auto& f : g.faces) {
        const int category = f.patch == BodyPatch::Hood ? 2 : f.patch == BodyPatch::Glass ? 1
                                                                                          : 0;
        if (part == 3 ? f.component != 1 : (f.component != 0 || category != part))
            continue;
        for (auto id : f.vertex)
            submitted.push_back(g.vertices[id] + translation);
    }
    ++submissionRevision;
}
StudioDisplayRequest studioRequest() {
    StudioDisplayRequest r;
    r.surface = DisplaySurface::ModelStudio;
    return r;
}
void upperBody(int part) {
    captureEngineering(part);
    const auto c = part == 0 ? DisplayComponent::BodyShell : part == 1 ? DisplayComponent::Glass
                                                                       : DisplayComponent::Hood;
    renderDisplayPacket(makeStudioDisplayComponent(c, studioRequest()));
}
void bodyShell() {
    upperBody(0);
}
void trim(bool electric) {
    auto r = studioRequest();
    r.electric = electric;
    renderDisplayPacket(makeStudioDisplayComponent(DisplayComponent::Trim, r));
}
void cabin() {
    renderDisplayPacket(makeStudioDisplayComponent(DisplayComponent::Interior, studioRequest()));
}
void wheel(double x, double y) {
    captureEngineering(3, {x, y, .35});
    renderDisplayPacket(makeStudioDisplayComponent(DisplayComponent::Wheel, studioRequest(), {x, y, 0}));
}
void engineStatic(int mode, bool bay) {
    auto r = studioRequest();
    r.object = bay ? DisplayObject::Body : DisplayObject::Engine;
    r.mode = static_cast<EngineMode>(mode);
    renderDisplayPacket(makeStudioDisplayComponent(bay ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, r));
}
void engineMoving(int mode, double angle, bool effects) {
    auto r = studioRequest();
    r.object = DisplayObject::Engine;
    r.mode = static_cast<EngineMode>(mode);
    r.crankRadians = angle;
    r.effects = effects;
    renderDisplayPacket(makeStudioDisplayComponent(DisplayComponent::EngineMoving, r));
}
DisplayPacket* displayTrace = nullptr;
DisplayMatrix displayTraceTransform = displayIdentity();
void appendTrace(const DisplayPacket& packet) {
    if (!displayTrace)
        return;
    for (auto b : packet) {
        b.matrix = displayMultiply(displayTraceTransform, b.matrix);
        displayTrace->push_back(std::move(b));
    }
}

QJsonObject studioQaProcessIdentity() {
    const auto fileHash = [](const QString& path) {QFile file(path);if(!file.open(QIODevice::ReadOnly))throw std::runtime_error("native identity file unreadable");return QString::fromStdString(vehicle::common::sha256(file.readAll().toStdString())); };
    const auto program = QApplication::applicationFilePath();
    QJsonObject out{{"pid", double(QApplication::applicationPid())}, {"program", program}, {"binarySha256", fileHash(program)}, {"cwd", QDir::currentPath()}, {"qtVersion", qVersion()}, {"sourceInputSha256", studioDisplaySourceFingerprint()}, {"argv", QJsonArray::fromStringList(QApplication::arguments().mid(1))}};
#if defined(__GNUC__)
    out["compiler"] = QString::fromLatin1(__VERSION__);
#elif defined(_MSC_VER)
    out["compiler"] = QStringLiteral("MSVC %1").arg(_MSC_VER);
#endif
#ifdef Q_OS_WIN
    FILETIME created{}, exited{}, kernel{}, user{};
    if (!GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel, &user))
        throw std::runtime_error("native process creation identity unavailable");
    ULARGE_INTEGER ticks{};
    ticks.LowPart = created.dwLowDateTime;
    ticks.HighPart = created.dwHighDateTime;
    out["creationFileTime100ns"] = QString::number(ticks.QuadPart);
    QJsonArray modules;
    for (const wchar_t* name : {L"Qt6Core.dll", L"Qt6Gui.dll", L"Qt6Widgets.dll", L"Qt6OpenGL.dll", L"Qt6OpenGLWidgets.dll", L"Qt6Qml.dll", L"Qt6Quick.dll", L"Qt6QuickWidgets.dll", L"libstdc++-6.dll", L"libgcc_s_seh-1.dll", L"libwinpthread-1.dll", L"qwindows.dll"}) {
        const auto module = GetModuleHandleW(name);
        QJsonObject entry{{"name", QString::fromWCharArray(name)}, {"loaded", module != nullptr}};
        if (module) {
            std::array<wchar_t, 32768> buffer{};
            const auto n = GetModuleFileNameW(module, buffer.data(), DWORD(buffer.size()));
            if (!n || n == buffer.size())
                throw std::runtime_error("native module path unavailable");
            const auto p = QString::fromWCharArray(buffer.data(), int(n));
            entry["path"] = p;
            entry["sha256"] = fileHash(p);
        }
        modules.append(entry);
    }
    out["loadedModules"] = modules;
#endif
    return out;
}

class StudioView final : public QOpenGLWidget {
  public:
    int object = 0, engineMode = 0, materialMode = 0;
    double hoodDegrees = 0, cycleDegrees = 30, yaw = -35, pitch = 19, distance = 7.6;
    bool orthographic = false, light = false, effects = true;
    bool mechanismGeometryAvailable = true;
    int teachingRpm = 15;
    unsigned frames = 0;
    double lastCpuMs = 0;
    QString error, glVendor, glRenderer, glVersion;
    bool overlayTextFits = true, traceEnabled = false;
    std::array<DisplayPacket, 11> compiledDisplay_;
    DisplayPacket frameDisplay_;
    QString lastDisplayBufferHash;
    StudioDisplayRequest displayRequest() const {
        auto r = studioRequest();
        r.object = engine() ? DisplayObject::Engine : DisplayObject::Body;
        r.electric = object == 1;
        r.mode = engine() ? static_cast<EngineMode>(engineMode) : EngineMode::Assembled;
        r.hoodDegrees = engine() ? 0 : hoodDegrees;
        r.crankRadians = cycleDegrees * pi / 180;
        r.effects = engine() && effects;
        r.mechanismGeometryAvailable = mechanismGeometryAvailable;
        return r;
    }
    void callDisplayList(int id) {
        glCallList(lists_ + id);
        appendTrace(compiledDisplay_[id]);
    }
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
        request.mechanismGeometryAvailable = mechanismGeometryAvailable;
        return makeStudioAssembly(request);
    }
    QJsonObject metadata() const {
        const auto shared = assembly();
        auto manifest = QJsonDocument::fromJson(QByteArray::fromStdString(studioVerifiedAssemblyManifest(shared, object == 1))).object();
        manifest["instantiated"] = object != 1 && mechanismGeometryAvailable;
        QJsonArray joints;
        if (shared.cylinders && object != 1)
            for (const auto& p : *shared.cylinders)
                joints.append(QJsonObject{{"crankPin", QJsonArray{p.crankPin.x,p.crankPin.y,p.crankPin.z}},
                                          {"wristPin", QJsonArray{p.wristPin.x,p.wristPin.y,p.wristPin.z}},
                                          {"intakeLiftM",p.intakeLift},{"exhaustLiftM",p.exhaustLift},{"stroke",strokeName(p.stroke)}});
        return {{"glVendor", glVendor}, {"glRenderer", glRenderer}, {"glVersion", glVersion}, {"nativeDisplaySourceInputSha256", studioDisplaySourceFingerprint()}, {"nativeDisplayBufferSha256", lastDisplayBufferHash}, {"nativeDisplayBatches", int(frameDisplay_.size())}, {"mechanismAssembly", manifest}, {"mechanismJoints", joints}, {"teachingRpm", teachingRpm}, {"teachingEffectsEnabled", effects}, {"processVisuals", "assumed teaching cues; not combustion, CFD, flow rate, temperature or power"}, {"bodyId", engineeringBodyId}, {"parentDisplayIdentity", bodyId}, {"geometryManifest", geometryMetadata()}, {"qtSubmittedCoordinatesSha256", submittedHash()}, {"displayTransformState", hoodDegrees > .1 ? "teaching-open-hood" : "closed"}, {"engineId", object == 1 ? electricBayId : engineId}, {"parameterSource", "assumed"}, {"validation", "unvalidated"}, {"scope", "original display asset; no solver or CFD connection"}, {"object", object}, {"engineMode", engineMode}, {"hoodDegrees", hoodDegrees}, {"cycleDegrees", cycleDegrees}, {"crankCycleDegrees", 720}, {"firingOrder", object == 1 ? QJsonValue() : QJsonValue(QStringLiteral("1-3-4-2"))}, {"orthographic", orthographic}, {"frameCount", int(frames)}, {"lastPaintCpuMs", lastCpuMs}, {"fontFamily", QFontInfo(font()).family()}, {"fontPointSize", font().pointSizeF()}, {"logicalDpi", logicalDpiY()}, {"devicePixelRatio", devicePixelRatioF()}, {"yaw", yaw}, {"pitch", pitch}, {"distance", distance}, {"glError", error}};
    }
    bool save(const QString& path) {
        const QImage img = grabFramebuffer();
        if (img.isNull() || !img.save(path))
            return false;
        if (traceEnabled && mechanismGeometryAvailable) {
            const auto display = studioDisplayPayload(frameDisplay_, displayRequest());
            const auto saveBytes = [&](const QString& name, const std::string& bytes) {QSaveFile file(name);return file.open(QIODevice::WriteOnly)&&file.write(bytes.data(),qint64(bytes.size()))==qint64(bytes.size())&&file.commit(); };
            if (!saveBytes(path + ".display.bin", display.binary) || !saveBytes(path + ".display.json", display.manifest))
                return false;
            lastDisplayBufferHash = QString::fromStdString(vehicle::common::sha256(display.binary));
        } else if (traceEnabled) {
            lastDisplayBufferHash.clear();
            QSaveFile unavailable(path + ".display.unavailable.json");
            const auto bytes = QJsonDocument(QJsonObject{{"status", "unavailable"}, {"mechanismGeometryAvailable", false}, {"placeholderEntities", 0}, {"sourceInputSha256", studioDisplaySourceFingerprint()}}).toJson();
            if (!unavailable.open(QIODevice::WriteOnly) || unavailable.write(bytes) != bytes.size() || !unavailable.commit())
                return false;
        }
        QSaveFile f(path + ".json");
        const auto b = QJsonDocument(metadata()).toJson();
        return f.open(QIODevice::WriteOnly) && f.write(b) == b.size() && f.commit();
    }

  protected:
    void initializeGL() override {
        const auto glText = [](GLenum id) {const auto* value=glGetString(id);return value?QString::fromLatin1(reinterpret_cast<const char*>(value)):QString{}; };
        glVendor = glText(GL_VENDOR);
        glRenderer = glText(GL_RENDERER);
        glVersion = glText(GL_VERSION);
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
        const auto compile = [&](int id, auto draw) {compiledDisplay_[id].clear();displayTrace=traceEnabled?&compiledDisplay_[id]:nullptr;glNewList(lists_+id,GL_COMPILE);draw();glEndList();displayTrace=nullptr; };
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
        frameDisplay_.clear();
        displayTrace = traceEnabled ? &frameDisplay_ : nullptr;
        displayTraceTransform = displayIdentity();
        if (engine()) {
            if (mechanismGeometryAvailable) {
                callDisplayList(6 + engineMode);
                engineMoving(engineMode, cycleDegrees * pi / 180, effects);
            }
        } else {
            callDisplayList(0);
            callDisplayList(3 + (object == 1));
            callDisplayList(5);
            callDisplayList(10);
            if (hoodDegrees > .1) {
                if (object == 0 && mechanismGeometryAvailable) {
                    engineStatic(0, true);
                    engineMoving(0, cycleDegrees * pi / 180, false);
                } else if (object == 1 && mechanismGeometryAvailable) {
                    renderDisplayPacket(makeStudioDisplayComponent(DisplayComponent::ElectricBay, displayRequest()));
                }
                renderDisplayPacket(makeStudioDisplayComponent(DisplayComponent::HoodSupports, displayRequest()));
            }
            glPushMatrix();
            applyAssemblyTransform(hoodTransform(hoodDegrees));
            {
                const auto t = hoodTransform(hoodDegrees);
                const Vec o = t.apply({}), x = t.apply({1, 0, 0}) - o, y = t.apply({0, 1, 0}) - o, z = t.apply({0, 0, 1}) - o;
                displayTraceTransform = {x.x, x.y, x.z, 0, y.x, y.y, y.z, 0, z.x, z.y, z.z, 0, o.x, o.y, o.z, 1};
            }
            callDisplayList(2);
            // The inner skin and folded edge provide visible thickness when opened.
            if (hoodDegrees > .1) {
                renderDisplayPacket(makeStudioDisplayComponent(DisplayComponent::HoodInner, displayRequest()));
            }
            glPopMatrix();
            displayTraceTransform = displayIdentity();
            glEnable(GL_BLEND);
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
            callDisplayList(1);
            glDisable(GL_BLEND);
        }
        glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
        glEnable(GL_COLOR_MATERIAL);
        displayTrace = nullptr;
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
        if (engine() && engineMode >= 2 && mechanismGeometryAvailable) {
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
        save->setShortcut(QKeySequence::Save);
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
        // Keep the normal picker keyboard/accessibility controls in Qt on every
        // platform; the native shell dialog is not targetable on this host.
        connect(save, &QPushButton::clicked, this, [this] {const auto path=QFileDialog::getSaveFileName(this,QStringLiteral("保存原创展示视图"),"model-studio.png","PNG (*.png)",nullptr,QFileDialog::DontUseNativeDialog);if(!path.isEmpty()&&!canvas->save(path)){detail->setText(QStringLiteral("保存失败：请检查目标目录和磁盘空间。"));} });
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

void renderDisplayPacket(const DisplayPacket& packet) {
    appendTrace(packet);
    glPushAttrib(GL_ENABLE_BIT | GL_CURRENT_BIT | GL_LIGHTING_BIT | GL_LINE_BIT | GL_POINT_BIT | GL_COLOR_BUFFER_BIT);
    for (const auto& b : packet) {
        if (!b.visible)
            continue;
        glPushMatrix();
        glMultMatrixd(b.matrix.data());
        const auto& s = b.style;
        glColor4f(s.rgba.r, s.rgba.g, s.rgba.b, s.rgba.a);
        glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, s.specular.data());
        glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, s.shininess);
        if (s.lighting)
            glEnable(GL_LIGHTING);
        else
            glDisable(GL_LIGHTING);
        if (s.blend) {
            glEnable(GL_BLEND);
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        }
        glLineWidth(s.lineWidth);
        glPointSize(s.pointSize);
        glBegin(static_cast<GLenum>(b.primitive));
        for (const auto& v : b.vertices) {
            glNormal3d(v.normal.x, v.normal.y, v.normal.z);
            glVertex3d(v.position.x, v.position.y, v.position.z);
        }
        glEnd();
        glPopMatrix();
    }
    glPopAttrib();
}

void renderDisplayBody(bool electric) {
    StudioDisplayRequest r;
    r.electric = electric;
    for (const auto c : {DisplayComponent::BodyShell, DisplayComponent::Trim, DisplayComponent::Hood, DisplayComponent::Glass})
        renderDisplayPacket(makeStudioDisplayComponent(c, r));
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
    {
        QSaveFile file(QDir(directory).filePath("native-start.json"));
        const auto bytes = QJsonDocument(studioQaProcessIdentity()).toJson();
        if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
            return 3;
    }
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
    window->canvas->traceEnabled = true;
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
            window->hood->setValue(32);
            capture("hood-32");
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
            const auto availablePixels = window->canvas->grabFramebuffer();
            window->canvas->mechanismGeometryAvailable = false;
            capture("engine-missing-geometry");
            if (!window->canvas->frameDisplay_.empty() || window->canvas->assembly().cylinders || availablePixels == window->canvas->grabFramebuffer())
                throw std::runtime_error("missing mechanism geometry produced placeholder solids");
            window->canvas->mechanismGeometryAvailable = true;
            window->canvas->repaint();
            if (window->canvas->frameDisplay_.empty())
                throw std::runtime_error("restored mechanism geometry remains missing");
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
