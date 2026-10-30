#pragma once

#include <QAbstractButton>
#include <QComboBox>
#include <QDoubleSpinBox>
#include <QObject>
#include <QPointer>
#include <QPushButton>
#include <QVariantMap>
#include <functional>

namespace vehicle::desktop {

// GUI-thread adapter. The host supplies accepted refresh snapshots, including
// parametersEnabled=actionAvailability.edit; it retains all session/scene state.
class CardPanelBridge : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap ui READ ui NOTIFY stateChanged)
    Q_PROPERTY(QVariantList speedHistory READ speedHistory NOTIFY stateChanged)

  public:
    struct Bindings {
        QPointer<QObject> host; // Required lifetime guard for every operation/callback.
        QPointer<QPushButton> start, pause, step, reset;
        QPointer<QDoubleSpinBox> wind, crosswind, mass, throttle, brake, grade;
        QPointer<QComboBox> density, tunnel; // density indices 0..2; tunnel road=0/tunnel=1.
        QPointer<QAbstractButton> airflow, smokeOnly, structure, thermal;
        // Optional host wrapper for additional tunnel/flag coupling. It must use
        // the existing control signal path; tunnel remains the readback source.
        std::function<void(bool)> setTunnel;
        std::function<bool(const QString&, const QString&, const QVariantMap&)> partCommand;
        std::function<void()> showClassic;
        std::function<void()> showTunnelControls;
    };

    // A thread-contract violation throws std::logic_error before reading widgets,
    // including in release builds. Construct with the GUI host on its thread.
    explicit CardPanelBridge(Bindings bindings, QObject* parent = nullptr);
    QVariantMap ui() const { return ui_; }
    QVariantList speedHistory() const { return history_; }
    Q_INVOKABLE bool command(QString name);
    Q_INVOKABLE bool number(QString name, double value);
    Q_INVOKABLE bool flag(QString name, bool enabled);
    Q_INVOKABLE bool partCommand(QString action, QString id, QVariantMap values);
    Q_INVOKABLE void showClassic();
    // snapshot replaces host-owned fields. Repeated identical (time,speed)
    // refreshes do not add samples; a backwards time starts a new UI trend.
    // Scene fields (parts including spinRateDegPerSec, selectedInstance, etc.)
    // pass through unchanged; the bridge owns no display-part state machine.
    void pushTelemetry(QVariantMap snapshot);

  signals:
    void stateChanged();

  private:
    bool guiThread() const;
    bool reject(const QString& diagnostic);
    void refresh(bool historyChanged = false);
    Bindings bindings_;
    QVariantMap snapshot_, ui_;
    QVariantList history_;
    QString diagnostic_;
    QVariant lastTime_, lastSpeed_;
};

} // namespace vehicle::desktop
