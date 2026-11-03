#pragma once

#include <QByteArray>
#include <QJsonObject>
#include <QObject>
#include <QProcessEnvironment>
#include <QStringList>
#include <memory>

namespace vehicle::desktop {
struct CfdJobObserverState;

enum class CfdJobAction { Preflight,
                          Start,
                          Status,
                          Cancel,
                          Continue };

struct CfdJobSelection {
    QString jobFile;
    QString jobId;
    QString runId;
    qint64 generation = -1;
    bool operator==(const CfdJobSelection&) const = default;
};

struct CfdJobClientOptions {
    QString pythonExecutable;
    QString serviceDirectory;
    QProcessEnvironment environment;
    // Local observation deadline, not a replacement for service/run budgets.
    int requestTimeoutMs = 0;
    qsizetype stdoutLimitBytes = 0;
    qsizetype stderrLimitBytes = 0;
};

struct CfdJobReply {
    enum class Outcome { Report,
                         FailedToStart,
                         ProcessFailure,
                         OutputLimit,
                         Timeout,
                         MalformedProtocol,
                         IdentityMismatch };
    quint64 requestId = 0;
    CfdJobSelection selection;
    CfdJobAction action = CfdJobAction::Status;
    QString program;
    QStringList arguments;
    QString workingDirectory;
    qint64 processId = 0;
    int exitCode = -1;
    bool normalExit = false;
    bool stale = false;
    Outcome outcome = Outcome::ProcessFailure;
    QString diagnostic;
    QByteArray standardOutput;
    QByteArray standardError;
    qint64 stdoutBytes = 0;
    qint64 stderrBytes = 0;
    QJsonObject report;
    // Actual original-handle audit data only; not native/full CFD authority.
    bool originalProcessPinned = false;
    bool originalExitObserved = false;
    QJsonObject originalExitObservation;
};

// Presentation adapter, confined to the application thread. A Report is an observed
// CLI response, never a claim that the run completed or cleanup was verified.
// Keep the application event loop alive until closed(); destruction suppresses
// delivery but lets application-owned operations drain to their finite deadlines.
class CfdJobClient final : public QObject {
    Q_OBJECT
  public:
    explicit CfdJobClient(CfdJobClientOptions options, QObject* parent = nullptr);
    ~CfdJobClient() override;
    bool selectJob(CfdJobSelection selection, QString* error = nullptr);
    // Zero means rejected (closed, missing selection, or two commands in flight).
    quint64 request(CfdJobAction action, QString* error = nullptr);
    void close();
    int pendingRequests() const { return pending_; }

  signals:
    // Audit/lifetime channel; stale is a snapshot at emission, possibly before
    // request() returns. Later requests do not change that snapshot. Use
    // replyReady, which rechecks identity at settlement, to update a run.
    void requestStarted(vehicle::desktop::CfdJobReply reply);
    void replyReady(vehicle::desktop::CfdJobReply reply);
    // Audit/lifetime channel, including stale replies. Never use it to update a run.
    void requestSettled(vehicle::desktop::CfdJobReply reply);
    void closed();

  private:
    void settle(CfdJobReply reply, quint64 selectionEpoch);
    void notifyClosed();
    std::shared_ptr<CfdJobObserverState> observerState_;
    CfdJobClientOptions options_;
    CfdJobSelection selection_;
    quint64 selectionEpoch_ = 0;
    quint64 nextRequest_ = 0;
    quint64 latestRequest_ = 0;
    int pending_ = 0;
    bool closing_ = false;
    bool closedEmitted_ = false;
};
} // namespace vehicle::desktop

Q_DECLARE_METATYPE(vehicle::desktop::CfdJobReply)
