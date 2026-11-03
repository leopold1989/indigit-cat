#pragma once

#include "vehicle/extended.hpp"
#include "vehicle/display_parts.hpp"
#include "vehicle/scientific_colormap.hpp"
#include "pressure_surface_import.hpp"
#include "mean_flow_import.hpp"
#include "vehicle/tunnel_presentation.hpp"

#include <QOpenGLWidget>
#include <QJsonArray>
#include <QJsonObject>
#include <QPointF>
#include <QStringList>
#include <QVariantMap>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <deque>
#include <functional>
#include <memory>
#include <optional>
#include <vector>

class QPainter;
class QKeyEvent;
class QMouseEvent;
class QWheelEvent;
class QTimer;
class QThread;

// Presentation adapter only. The parent publishes value snapshots on the GUI
// thread and calls update(); this widget never advances or modifies a solver.
// When supplied, extendedState.motion is the authoritative common snapshot.
// All procedural dimensions/materials are original, assumed display geometry,
// not manufacturer CAD, a parameter source, or a suspension/CFD model.
// Original G80-inspired surfaces and the extended ICE AWD construction are
// unvalidated visual approximations; legacy ICE and EV retain RWD schematics.
class VehicleScene : public QOpenGLWidget {
  public:
    vehicle::Snapshot state;
    bool electric = true;
    unsigned frameCount = 0;
    // Opt-in instrumentation. CPU and optional GPU samples share frame indices.
    // GPU scope excludes the child HUD, composition and presentation. Missing
    // results stay null; no blocking wait or CPU substitution. Never a clock.
    void beginFrameTiming(std::size_t limit = 0);
    void stopFrameTiming();
    void pollGpuTiming();
    QJsonObject frameTimingInfo() const;
    std::vector<double> renderStartMs; // steady_clock start of each paintGL, ms since epoch
    std::vector<double> renderTimesMs; // paintGL CPU duration, ms
    std::vector<std::optional<double>> gpuTimesMs;
    struct FrameContent {
        bool glValid, windTunnel, enhancedSmoke, fallback, inputCurrent;
        int density;
        std::size_t ribbons, samples, puffs, generations;
        double sourceTimeS;
    };
    // Per-frame workload identity prevents an empty/fallback pass from being
    // reported as a successful enhanced-smoke performance measurement.
    std::vector<FrameContent> frameContents;
    std::optional<vehicle::ExtendedSnapshot> extendedState;
    bool showAirflow = true, showThermal = true, showStructure = false;
    bool showPowerInspector = false, showPressure = true;
    bool showForces = false, showCameraHelp = false; // display annotations only
    bool showDisplayDetails = false;                 // verbose HUD only; validity summary stays visible
    bool explodedView = false;
    double explodeFraction = 0.65;
    bool sectionEnabled = false;
    int sectionAxis = 0;
    double sectionOffsetM = 0.0;
    bool sectionRetainPositive = false;
    bool showPartHotspots = false;
    bool measureMode = false;
    bool showPowerFlow = false;
    bool showHud = true;
    bool showOrientation = true;
    vehicle::display::BodyProfile bodyProfile = vehicle::display::BodyProfile::Fastback;
    // Display-only: use the original sculpted studio shell in the driving/tunnel views.
    bool sculptedBody = false;
    void importPressure(const QString& path);
    void clearPressure(const QString& reason = QStringLiteral("局部压力：缺失"));
    QString pressureSummary();
    QString displayDetailsText() const;
    QImage thermalLegendImage() const;
    // Read-only display inspection, including the actual cached per-face color.
    // Never exposes or changes solver state; compatibility is checked first.
    std::optional<vehicle::display::scientific::Scale> pressureScale();
    std::optional<vehicle::display::scientific::Color> pressureFaceColor(std::size_t face);
    // Read-only access to the frozen imported surface for QA/provenance views.
    std::shared_ptr<const ImportedPressure> pressureField() const;

    bool windTunnel = false; // display mode only; accepted solver state unchanged
    void setTunnelMode(vehicle::display::TunnelMode mode);
    vehicle::display::TunnelMode tunnelMode() const { return tunnelMode_; }
    void importMeanFlows(const QStringList& paths);
    void cancelMeanFlowImport();
    bool meanFlowImportBusy() const { return meanFlowWorker_ != nullptr || !pendingMeanFlowPaths_.empty(); }
    std::function<void()> meanFlowChanged;
    void clearMeanFlows();
    QStringList meanFlowSlices() const;
    void selectMeanFlow(int index);
    int selectedMeanFlow() const { return selectedMeanFlow_; }
    QString meanFlowSummary() const;
    void playMeanFlow(bool playing);
    bool meanFlowPlaying() const { return sliceClock_.playing; }
    void resetMeanFlow();
    bool smokeOnly = false;  // isolate smoke; retain its original obstacles and input data
    int airflowDensity = 1;  // bounded display density, never a physical input
    double crossWindMps = 0; // frozen body +Y air input (flat-road layer)
    bool mappedFlow = false; // use signed mapped relativeX/Y, never its norm
    // Display selection only; never enters experiment configuration or snapshots.
#if VEHICLE_INTERNAL_ORIGINAL_BODY
    bool neutralBody = true;
#else
    bool neutralBody = true;
#endif

    // Legacy snapshots do not carry air velocity. Parent should publish the
    // frozen config's road +t wind here (m/s, positive = tailwind). Extended
    // snapshots instead supply signed relativeAirSpeedMps = vehicle - air.
    double windMps = 0;

    explicit VehicleScene(QWidget* parent = nullptr);
    ~VehicleScene() override;
    // Internal native acceptance entry; never changes a running solver.
    static int tunnelQa(const QStringList& arguments);
    // Deterministic inspection presets: 0 front, 1 rear, 2 high, 3-5 sides.
    // Changes presentation only; leaves snapshots and display toggles intact.
    void setInspectionView(int view);
    struct CameraState {
        double azimuthDeg, elevationDeg, distanceM;
        bool operator==(const CameraState&) const = default;
    };
    CameraState cameraState() const;
    void setCameraState(CameraState camera, bool notify = false);
    std::function<void(CameraState)> cameraChanged;
    void setTurntable(bool enabled);
    bool turntable() const { return turntable_; }
    void clearMeasurements();
    bool addMeasurementPointAt(const QPointF& position);
    bool saveViewportImage(const QString& path, QString* error = nullptr);
    QJsonArray partHotspots() const;
    QJsonObject inspectionState() const;
    QJsonObject partStateJson() const;
    bool selectDisplayPart(const QString& id);
    bool displayPartCommand(const QString& action, const QString& id, const QVariantMap& values);
    void advanceDisplayParts(double seconds);
    std::function<void(bool)> turntableChanged;
    std::function<void()> inspectionStateChanged;

  protected:
    void initializeGL() override;
    void paintGL() override;
    void keyPressEvent(QKeyEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void wheelEvent(QWheelEvent* event) override;

  private:
    vehicle::display::TunnelMode tunnelMode_ = vehicle::display::TunnelMode::RoadSimulation;
    vehicle::display::SliceClock sliceClock_;
    vehicle::display::FanPhase roadFan_, measuredFan_;
    double fanPhaseRad_ = 0;
    double measuredFanPhaseRad_ = 0;
    QTimer* sliceTimer_ = nullptr;
    std::chrono::steady_clock::time_point sliceLast_{};
    struct MeasuredSlice {
        std::shared_ptr<const vehicle::flow_io::MeanFlow> field;
        std::vector<vehicle::flow_io::TraceResult> traces;
        std::vector<std::array<double, 3>> glyphs;
        std::vector<std::array<double, 2>> maskedGlyphs;
        double displayScale = 1;
        double durationS = 0;
    };
    std::vector<MeasuredSlice> measuredSlices_;
    int selectedMeanFlow_ = -1;
    QString meanFlowDiagnostic_;
    QThread* meanFlowWorker_ = nullptr; // GUI owner; joined before scene destruction.
    std::shared_ptr<std::atomic_bool> meanFlowCancel_;
    QStringList pendingMeanFlowPaths_;
    std::uint64_t meanFlowGeneration_ = 0;
    void startMeanFlowImport();
    void drawMeasuredSlice(QPainter& painter) const;
    void drawMeasuredPlane() const;
    struct RenderCache;
    std::unique_ptr<RenderCache> renderCache_;
    vehicle::display::DisplayParts displayParts_;
    bool partsActive_ = false;
    bool publishedExploded_ = false;
    double publishedExplodeFraction_ = .65;
    bool configuredElectric_ = false, configuredNeutral_ = false, configuredAwd_ = false;
    double configuredSteerRad_ = 0;
    int configuredProfile_ = -1;
    QString partDiagnostic_;
    QTimer* displayTimer_ = nullptr;
    std::chrono::steady_clock::time_point displayLast_{};
    void configureDisplayParts();
    void wakeDisplayClock();
    bool displayDisplaced() const;
    void syncLegacyDisplayEdits();
    vehicle::display::PartTransform partTransform(const QString& id, const QString& instance = {}) const;
    double sourceWheelAngle(const QString& instance) const;
    std::array<double, 3> displayPoint(const std::array<double, 3>& point, const QString& id, const QString& instance = {}) const;
    std::vector<vehicle::display::PartVector> displayBoundsCorners(const QString& id, const QString& instance = {}) const;
    std::optional<CameraState> enteringCamera_;
    CameraState focusFrom_{};
    double focusElapsedS_ = .4, focusDistanceM_ = 1.2, focusYawDeg_ = -38;
    std::array<double, 3> cameraTarget_{0, 0, .72}, focusFromTarget_{0, 0, .72};
    void focusDisplayPart();
    void clearDisplayFocus(bool overview);
    bool vectorDragging_ = false;
    int dragAxis_ = -1;
    QPointF vectorDragStart_;
    std::array<double, 3> vectorDragBefore_{};
    std::array<double, 3> vectorDragRightMPerPixel_{}, vectorDragUpMPerPixel_{};
    std::array<QPointF, 3> vectorDragAxisScreen_{};
    std::array<double, 3> vectorDragAxisDepthRatio_{};
    double vectorDragProgress_ = 1;
    std::array<std::optional<vehicle::display::PartVector>, 12> vectorEditBefore_{};
    QString pickedPart_, pickedInstance_, measurePartA_, measurePartB_, measureInstanceA_, measureInstanceB_;
    struct SmokeRenderResources;
    std::unique_ptr<SmokeRenderResources> smoke_;
    struct GpuTiming;
    std::unique_ptr<GpuTiming> gpuTiming_;
    bool recordFrameTiming_ = false;
    unsigned timingGeneration_ = 0;
    std::size_t timingLimit_ = 0;
    bool qaNoGpuTiming_ = false;
    void beginGpuFrame(std::size_t frame);
    void endGpuFrame();
    void collectGpuTiming();
    bool qaBadShader_ = false;
    int qaDepthFailure_ = 0;
    bool qaBadLink_ = false;
    static int tunnelTurbineQa(const QString& directory);
    static int tunnelDepthQa(const QString& directory);
    static int tunnelPresentationQa(const QString& directory);
    static int tunnelHudQa(const QString& directory);
    static int tunnelMatrixQa(const QString& directory);
    static int tunnelLifecycleQa(const QString& directory);
    static int tunnelPairedQa(const QString& directory);
    static int tunnelFallbackQa(const QString& directory);
    static int tunnelTimingQa(const QString& directory);
    bool drawSmoke(const vehicle::display::FlowInput& flow);
    void drawSculptedCar(const std::optional<vehicle::ExtendedSnapshot>& ext, const vehicle::Snapshot& s,
                         bool validMotion);
    void releaseGL();
    struct Hotspot {
        QString id, label, detail;
        QPointF screen;
        std::array<double, 3> anchor{};
        bool visible = false;
    };
    std::array<Hotspot, 6> hotspots_{};
    int selectedHotspot_ = -1;
    void rebuildHotspots(const double* model, const double* projection);
    void drawInspectionOverlay(QPainter& painter, int width, int height, int top) const;
    bool pickBodyPoint(const QPointF& position, std::array<double, 3>& point);
    void refreshMeasurementState();
    std::optional<std::array<double, 3>> measureA_, measureB_;
    QString measureStatus_ = QStringLiteral("测量：关闭");
    double measureDistanceM_ = -1;
    QString pickDiagnostic_ = QStringLiteral("未尝试");
    double powerFlowW_ = 0;
    bool turntable_ = false;
    QTimer* turntableTimer_ = nullptr;
    std::chrono::steady_clock::time_point turntableLast_{};
    std::array<double, 16> lastModel_{}, lastProjection_{};
    int lastViewport_[4]{};
    bool lastProjectionValid_ = false;
    QWidget* hud_ = nullptr;
    bool glReady_ = false;
    std::shared_ptr<const ImportedPressure> pressure_;
    QString pressureStatus_ = QStringLiteral("局部压力：缺失");
    struct PressureVertex {
        float x, y, z, r, g, b;
    };
    std::vector<PressureVertex> pressureVertices_;
    void checkPressureCompatibility();
    vehicle::display::scientific::Scale pressureScale_;
    void drawPressure() const;
    void drawPressureLegend(QPainter& painter) const;
    void drawSmokeLegend(QPainter& painter) const;

    void drawPowerInspector();
    QRect powerInspectorRect() const;
    double azimuthDeg_ = -38;
    double elevationDeg_ = 22;
    double distanceM_ = 8.4;
    QPointF lastMouse_;
    // Display-only bounded ring of accepted world CG positions (X, Y) [m],
    // sampled from published extended snapshots. Not solver state; cleared
    // when snapshot time goes backwards (reset) or the model changes.
    static constexpr std::size_t trailCapacity_ = 4096;
    std::deque<std::array<double, 2>> trail_;
    double trailLastTimeS_ = -1;
    void updateTrail();
    void drawTrail() const;
};
