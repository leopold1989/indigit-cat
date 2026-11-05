#include "cfd_job_client.hpp"

#include "strict_json.hpp"
#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QFile>
#include <QCryptographicHash>
#include <QByteArrayView>
#include <QJsonArray>
#include <QSet>
#include <QHash>
#include <QDirIterator>
#include <QJsonDocument>
#include <QPointer>
#include <QProcess>
#include <QThread>
#include <QTimer>
#include <algorithm>
#include <functional>
#include <limits>
#include <memory>
#include <cmath>
#ifdef Q_OS_WIN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef PSAPI_VERSION
#define PSAPI_VERSION 2
#endif
#include <windows.h>
#include <psapi.h>
#endif
#include <stdexcept>
#include <utility>

namespace vehicle::desktop {
// Original caller state is a native object, never reconstructed from CLI JSON.
struct CfdJobObserverState {
    struct OriginalProcess {
#ifdef Q_OS_WIN
        HANDLE process = nullptr;
        HANDLE job = nullptr;
        DWORD pid = 0;
        quint64 creation = 0;
        QString image;
        ~OriginalProcess() {
            if (process)
                CloseHandle(process);
            if (job)
                CloseHandle(job);
        }
        bool configureJob(quint64 memory, DWORD cpuRate, DWORD processes, QString& error) {
            if (!memory || !cpuRate || cpuRate > 10000 || !processes || processes > 16) {
                error = QStringLiteral("Explicit finite Windows observer job limits required");
                return false;
            }
            job = CreateJobObjectW(nullptr, nullptr);
            JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
            limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE |
                                                      JOB_OBJECT_LIMIT_JOB_MEMORY | JOB_OBJECT_LIMIT_ACTIVE_PROCESS;
            limits.BasicLimitInformation.ActiveProcessLimit = processes;
            limits.JobMemoryLimit = static_cast<SIZE_T>(memory);
            JOBOBJECT_CPU_RATE_CONTROL_INFORMATION cpu{};
            cpu.ControlFlags = JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP;
            cpu.CpuRate = cpuRate;
            if (!job || !SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limits, sizeof limits) ||
                !SetInformationJobObject(job, JobObjectCpuRateControlInformation, &cpu, sizeof cpu)) {
                error = QStringLiteral("Cannot establish original Windows job limits: %1").arg(GetLastError());
                return false;
            }
            return true;
        }
        bool assignAndResume(QString& error) {
            HANDLE control = OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE | PROCESS_SUSPEND_RESUME, FALSE, pid);
            using Resume = LONG(WINAPI*)(HANDLE);
            const auto resume = reinterpret_cast<Resume>(GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "NtResumeProcess"));
            const bool ok = control && job && AssignProcessToJobObject(job, control) && resume && resume(control) == 0;
            const DWORD failure = GetLastError();
            if (control)
                CloseHandle(control);
            if (!ok)
                error = QStringLiteral("Original suspended child assignment/resume failed: %1").arg(failure);
            return ok;
        }
        static quint64 ticks(const FILETIME& value) {
            return static_cast<quint64>(value.dwLowDateTime) |
                   (static_cast<quint64>(value.dwHighDateTime) << 32);
        }
        bool pin(qint64 launchedPid, const QString& expectedImage, QString& error) {
            if (process || launchedPid <= 0 || static_cast<quint64>(launchedPid) > MAXDWORD) {
                error = QStringLiteral("Missing or repeated original child identity");
                return false;
            }
            const DWORD access = SYNCHRONIZE | PROCESS_QUERY_INFORMATION | PROCESS_VM_READ;
            HANDLE opened = OpenProcess(access, FALSE, static_cast<DWORD>(launchedPid));
            if (!opened) {
                error = QStringLiteral("Cannot retain original child handle: %1").arg(GetLastError());
                return false;
            }
            process = opened;
            pid = static_cast<DWORD>(launchedPid);
            FILETIME born{}, exited{}, kernel{}, user{};
            if (GetProcessId(process) != pid || WaitForSingleObject(process, 0) != WAIT_TIMEOUT ||
                !GetProcessTimes(process, &born, &exited, &kernel, &user)) {
                error = QStringLiteral("Original child already exited or its handle changed");
                return false;
            }
            creation = ticks(born);
            wchar_t path[32768]{};
            DWORD length = 32768;
            if (!QueryFullProcessImageNameW(process, 0, path, &length)) {
                error = QStringLiteral("Cannot read original child image: %1").arg(GetLastError());
                return false;
            }
            image = QString::fromWCharArray(path, static_cast<int>(length));
            if (QFileInfo(image).canonicalFilePath().compare(
                    QFileInfo(expectedImage).canonicalFilePath(), Qt::CaseInsensitive) != 0) {
                error = QStringLiteral("Original child image differs from the fixed interpreter");
                return false;
            }
            struct BasicProcess {
                PVOID reserved;
                PVOID peb;
                PVOID reserved2[2];
                ULONG_PTR uniquePid;
                ULONG_PTR parentPid;
            } basic{};
            using Query = LONG(WINAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
            const auto query = reinterpret_cast<Query>(GetProcAddress(
                GetModuleHandleW(L"ntdll.dll"), "NtQueryInformationProcess"));
            ULONG returned = 0;
            if (!query || query(process, 0, &basic, sizeof basic, &returned) != 0 ||
                basic.uniquePid != pid || basic.parentPid != GetCurrentProcessId()) {
                error = QStringLiteral("Pinned process is not this caller's original direct child");
                return false;
            }
            return true;
        }
        bool readFinal(int observedCode, QJsonObject& data, QString& error) const {
            // STILL_ACTIVE's numeric value is not used as a wait predicate.
            if (!process || WaitForSingleObject(process, 0) != WAIT_OBJECT_0) {
                error = QStringLiteral("Original retained process handle has not signalled");
                return false;
            }
            FILETIME born{}, exited{}, kernel{}, user{};
            DWORD code = 0;
            PROCESS_MEMORY_COUNTERS_EX memory{};
            memory.cb = sizeof memory;
            IO_COUNTERS io{};
            if (GetProcessId(process) != pid ||
                !GetProcessTimes(process, &born, &exited, &kernel, &user) ||
                ticks(born) != creation || ticks(exited) <= creation ||
                !GetExitCodeProcess(process, &code) ||
                code != static_cast<DWORD>(observedCode) ||
                !K32GetProcessMemoryInfo(process, reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&memory), sizeof memory) ||
                !GetProcessIoCounters(process, &io)) {
                error = QStringLiteral("Original birth/exit/resource readback failed: %1").arg(GetLastError());
                return false;
            }
            if (creation > static_cast<quint64>(std::numeric_limits<qint64>::max()) ||
                ticks(exited) > static_cast<quint64>(std::numeric_limits<qint64>::max())) {
                error = QStringLiteral("Unsupported FILETIME range; no truncated birth proof");
                return false;
            }
            data = QJsonObject{
                {"pid", static_cast<qint64>(pid)},
                {"creationTime_100ns", static_cast<qint64>(creation)},
                {"exitTime_100ns", static_cast<qint64>(ticks(exited))},
                {"imagePath", image},
                {"signalled", true},
                {"exitCodeUnsigned", static_cast<qint64>(code)},
                {"kernelTime_100ns", static_cast<qint64>(ticks(kernel))},
                {"userTime_100ns", static_cast<qint64>(ticks(user))},
                {"peakWorkingSet_bytes", static_cast<qint64>(memory.PeakWorkingSetSize)},
                {"readTransfer_bytes", static_cast<qint64>(io.ReadTransferCount)},
                {"writeTransfer_bytes", static_cast<qint64>(io.WriteTransferCount)},
                {"scope", QStringLiteral("original direct Windows coordinator only; other actors and caller costs still required")}};
            if (job) {
                JOBOBJECT_BASIC_ACCOUNTING_INFORMATION accounting{};
                JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
                if (!QueryInformationJobObject(job, JobObjectBasicAccountingInformation, &accounting, sizeof accounting, nullptr) ||
                    !QueryInformationJobObject(job, JobObjectExtendedLimitInformation, &limits, sizeof limits, nullptr)) {
                    error = QStringLiteral("Original Windows job final accounting unavailable");
                    return false;
                }
                data.insert("jobActiveProcesses", static_cast<qint64>(accounting.ActiveProcesses));
                data.insert("jobTotalProcesses", static_cast<qint64>(accounting.TotalProcesses));
                data.insert("jobCpu_s", (accounting.TotalKernelTime.QuadPart + accounting.TotalUserTime.QuadPart) / 10000000.0);
                data.insert("jobPeakMemory_bytes", static_cast<qint64>(limits.PeakJobMemoryUsed));
            }
            return true;
        }
#else
        bool pin(qint64, const QString&, QString& error) {
            error = QStringLiteral("Registered original-handle observer requires Windows");
            return false;
        }
        bool readFinal(int, QJsonObject&, QString& error) const {
            error = QStringLiteral("No Windows original-handle observation");
            return false;
        }
#endif
        bool forced = false;
        bool bound = false;
        bool fullClosureVerified = false;
        QJsonObject finalKernelData;
        QJsonObject finalUsage;
        QString parentManifestSha256;
        QString runId;
        QString failure;
    };
    // The actual native object is retained by the original client. The DTO in
    // CfdJobReply is audit data and cannot be loaded back into this state.
    std::shared_ptr<OriginalProcess> latestRuntime;
    std::shared_ptr<OriginalProcess> lastVerified;
};

namespace {
double hostMonotonic() {
#ifdef Q_OS_WIN
    LARGE_INTEGER frequency{}, counter{};
    if (QueryPerformanceFrequency(&frequency) && QueryPerformanceCounter(&counter) && frequency.QuadPart > 0)
        return static_cast<double>(counter.QuadPart) / static_cast<double>(frequency.QuadPart);
#endif
    return std::numeric_limits<double>::quiet_NaN();
}

struct RuntimeLaunch {
    bool requested = false;
    QString nonce;
    double started = 0;
    double deadline = 0;
    quint64 memory = 0;
    quint32 cpuRate = 0;
    quint32 processes = 0;
    QString jobFile;
    QString requestHash;
    QString windowsRoot;
    QString parentRunId;
    double callerInitialCpu = std::numeric_limits<double>::quiet_NaN();
};

QJsonObject callerKernelUsage() {
#ifdef Q_OS_WIN
    FILETIME born{}, ended{}, kernel{}, user{};
    PROCESS_MEMORY_COUNTERS_EX memory{};
    memory.cb = sizeof memory;
    wchar_t path[32768]{};
    DWORD size = 32768;
    if (!GetProcessTimes(GetCurrentProcess(), &born, &ended, &kernel, &user) ||
        !K32GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&memory), sizeof memory) ||
        !QueryFullProcessImageNameW(GetCurrentProcess(), 0, path, &size))
        throw std::runtime_error("Actual original caller resource/identity scope unavailable");
    return QJsonObject{{"cpu_s", (CfdJobObserverState::OriginalProcess::ticks(kernel) +
                                  CfdJobObserverState::OriginalProcess::ticks(user)) /
                                     10000000.0},
                       {"peakMemory_bytes", static_cast<qint64>(memory.PeakWorkingSetSize)},
                       {"pid", static_cast<qint64>(GetCurrentProcessId())},
                       {"creationTime_100ns", static_cast<qint64>(CfdJobObserverState::OriginalProcess::ticks(born))},
                       {"imagePath", QString::fromWCharArray(path, static_cast<int>(size))}};
#else
    throw std::runtime_error("Registered original caller kernel scope requires Windows");
#endif
}

QJsonObject readMetadata(const QString& path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly) || file.size() <= 0 || file.size() > 1048576)
        throw std::runtime_error("Missing or oversized frozen runtime metadata");
    const auto raw = file.read(1048577);
    const auto strict = dynamic_io::parse(std::string_view(raw.constData(), raw.size()));
    if (strict.kind != dynamic_io::Json::Kind::Object)
        throw std::runtime_error("Frozen metadata must be one strict object");
    return QJsonDocument::fromJson(raw).object();
}

RuntimeLaunch runtimeLaunch(const CfdJobSelection& selection, const CfdJobClientOptions& options,
                            CfdJobAction action, double started) {
    RuntimeLaunch result;
    if (action != CfdJobAction::Start && action != CfdJobAction::Continue)
        return result;
    const auto document = readMetadata(selection.jobFile);
    const auto artifacts = document["inputArtifacts"].toArray();
    QJsonObject binding, capability;
    for (const auto& item : artifacts) {
        const auto artifact = item.toObject();
        const auto role = artifact["role"].toString();
        if (role != "service_runtime_binding" && role != "windows_writer_proof")
            continue;
        const auto relative = artifact["path"].toString();
        const auto parent = QFileInfo(selection.jobFile).canonicalPath();
        const auto target = QFileInfo(QDir(parent).filePath(relative)).canonicalFilePath();
        if (relative.isEmpty() || QDir::isAbsolutePath(relative) || target.isEmpty() ||
            !target.startsWith(parent + "/", Qt::CaseInsensitive))
            throw std::runtime_error("Runtime metadata escaped the frozen package");
        QFile file(target);
        if (!file.open(QIODevice::ReadOnly) || file.size() > 1048576)
            throw std::runtime_error("Runtime artifact unavailable/over bound");
        const auto raw = file.read(1048577);
        if (raw.size() != artifact["bytes"].toInteger(-1) ||
            QString::fromLatin1(QCryptographicHash::hash(raw, QCryptographicHash::Sha256).toHex()) != artifact["sha256"].toString())
            throw std::runtime_error("Runtime artifact byte binding changed");
        const auto parsed = readMetadata(target);
        if (role == "service_runtime_binding")
            binding = parsed;
        else
            capability = parsed;
    }
    if (binding.isEmpty() || capability["windowsLimits"].toObject().isEmpty())
        return result; // Diagnostic CLI still rejects missing capability itself.
    if (document["jobId"] != selection.jobId || document["runId"] != selection.runId ||
        document["generation"].toInteger(-1) != selection.generation || binding["runId"] != selection.runId)
        throw std::runtime_error("Original observer request identity differs from frozen job");
    const auto budget = document["budget"].toObject();
    const auto limits = capability["windowsLimits"].toObject();
    const auto wall = budget["wall_s"].toInteger(-1);
    const auto memory = limits["memory_bytes"].toInteger(-1);
    const auto cpu = limits["cpuRate"].toInteger(-1);
    const auto processes = limits["activeProcesses"].toInteger(-1);
    if (!std::isfinite(started) || wall <= 0 || wall > 7200 || memory <= 0 ||
        memory > budget["memory_bytes"].toInteger(-1) || cpu <= 0 || cpu > 10000 || processes <= 0 || processes > 16)
        throw std::runtime_error("Original observer clock/resource envelope is not finite");
    result = {true, binding["nonce"].toString(), started, started + (std::min)(static_cast<double>(wall), options.requestTimeoutMs / 1000.0), static_cast<quint64>(memory), static_cast<quint32>(cpu), static_cast<quint32>(processes), selection.jobFile, {}, binding["windowsRoot"].toString()};
    result.parentRunId = document["parentRunId"].toString();
    QFile original(selection.jobFile);
    if (!original.open(QIODevice::ReadOnly))
        throw std::runtime_error("Original request bytes unavailable");
    result.requestHash = QString::fromLatin1(QCryptographicHash::hash(original.read(1048577), QCryptographicHash::Sha256).toHex());
    if (result.nonce.isEmpty())
        throw std::runtime_error("Original observer nonce missing");
    return result;
}

QString hashReadonly(const QString& path, double deadline, qint64 expectedBytes = -1) {
    if (!std::isfinite(deadline) || hostMonotonic() >= deadline)
        throw std::runtime_error("Original observer deadline exhausted");
    QFileInfo info(path);
    if (!info.isFile() || info.isSymLink() || (expectedBytes >= 0 && info.size() != expectedBytes))
        throw std::runtime_error("Readonly original type/length changed");
#ifdef Q_OS_WIN
    HANDLE held = CreateFileW(reinterpret_cast<LPCWSTR>(path.utf16()), GENERIC_READ, FILE_SHARE_READ,
                              nullptr, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, nullptr);
    if (held == INVALID_HANDLE_VALUE)
        throw std::runtime_error("Cannot pin readonly original");
    struct HandleGuard {
        HANDLE value;
        ~HandleGuard() { CloseHandle(value); }
    } guard{held};
    BY_HANDLE_FILE_INFORMATION actual{};
    const bool safe = GetFileInformationByHandle(held, &actual) && actual.nNumberOfLinks == 1 &&
                      !(actual.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT);
    const auto size = (static_cast<quint64>(actual.nFileSizeHigh) << 32) | actual.nFileSizeLow;
    if (!safe || (expectedBytes >= 0 && size != static_cast<quint64>(expectedBytes)))
        throw std::runtime_error("Original alias/link identity unsupported");
    QCryptographicHash hash(QCryptographicHash::Sha256);
    char buffer[32768];
    quint64 count = 0;
    for (;;) {
        if (hostMonotonic() >= deadline)
            throw std::runtime_error("Readonly original consumed original deadline");
        DWORD read = 0;
        if (!ReadFile(held, buffer, sizeof buffer, &read, nullptr))
            throw std::runtime_error("Pinned original read failed");
        if (!read)
            break;
        hash.addData(QByteArrayView(buffer, read));
        count += read;
    }
    BY_HANDLE_FILE_INFORMATION after{};
    if (!GetFileInformationByHandle(held, &after) || count != size ||
        after.nNumberOfLinks != 1 || after.dwFileAttributes != actual.dwFileAttributes ||
        after.nFileSizeHigh != actual.nFileSizeHigh || after.nFileSizeLow != actual.nFileSizeLow ||
        CfdJobObserverState::OriginalProcess::ticks(after.ftLastWriteTime) !=
            CfdJobObserverState::OriginalProcess::ticks(actual.ftLastWriteTime))
        throw std::runtime_error("Pinned original changed while reading");
    return QString::fromLatin1(hash.result().toHex());
#else
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        throw std::runtime_error("Readonly original unavailable");
    QCryptographicHash hash(QCryptographicHash::Sha256);
    while (!file.atEnd()) {
        if (hostMonotonic() >= deadline)
            throw std::runtime_error("Readonly original consumed original deadline");
        const auto bytes = file.read(32768);
        if (bytes.isEmpty() && file.error() != QFileDevice::NoError)
            throw std::runtime_error("Readonly original read failed");
        hash.addData(bytes);
    }
    return QString::fromLatin1(hash.result().toHex());
#endif
}

QJsonObject strictObject(const QByteArray& raw) {
    const auto parsed = dynamic_io::parse(std::string_view(raw.constData(), raw.size()));
    if (parsed.kind != dynamic_io::Json::Kind::Object)
        throw std::runtime_error("Expected one strict original object");
    return QJsonDocument::fromJson(raw).object();
}

QJsonObject readonlyWal(const QString& root, const RuntimeLaunch& runtime, const CfdJobReply& reply) {
    QFile file(QDir(root).filePath("journal.jsonl"));
    if (!file.open(QIODevice::ReadOnly))
        throw std::runtime_error("Original live journal unavailable");
    const auto headerRaw = file.readLine(1048577);
    const auto header = strictObject(headerRaw);
    if (!headerRaw.endsWith('\n') || header["runId"] != reply.selection.runId ||
        header["generation"].toInteger(-1) != reply.selection.generation || header["writerNonce"] != runtime.nonce)
        throw std::runtime_error("Original WAL owner/bootstrap changed");
    QString previous = QString::fromLatin1(QCryptographicHash::hash(headerRaw, QCryptographicHash::Sha256).toHex());
    QHash<QString, QJsonObject> reservations, paths;
    QHash<qint64, QString> cutoffs;
    cutoffs.insert(0, previous);
    qint64 seq = 0, journalBytes = headerRaw.size(), growth = 0;
    while (!file.atEnd()) {
        if (hostMonotonic() >= runtime.deadline)
            throw std::runtime_error("Readonly WAL exhausted original observer deadline");
        const auto raw = file.readLine(1048577);
        if (raw.size() > 1048576 || !raw.endsWith('\n'))
            throw std::runtime_error("Original WAL has incomplete/oversized tail");
        const auto row = strictObject(raw);
        if (row["seq"].toInteger(-1) != ++seq || row["previousRecordHash"] != previous ||
            row["runId"] != reply.selection.runId || row["writerNonce"] != runtime.nonce ||
            row["generation"].toInteger(-1) != reply.selection.generation)
            throw std::runtime_error("Original WAL continuity/owner failed");
        const auto op = row["opId"].toString();
        const auto target = row["targetFileId"].toString().section('@', 0, 0);
        const auto count = row["precharge_bytes"].toInteger(-1);
        if (count < 0 || row["journalPrecharge_bytes"].toInteger(-1) < 0)
            throw std::runtime_error("Invalid original WAL reservation");
        if (row["outcome"] == "reserved") {
            if (reservations.contains(op))
                throw std::runtime_error("Original reservation replay");
            reservations.insert(op, row);
        } else if (row["outcome"] == "committed") {
            if (!reservations.contains(op))
                throw std::runtime_error("Unreserved original commit");
            const auto reserved = reservations.take(op);
            const auto before = reserved["logicalBefore_bytes"].toInteger(-1);
            const auto after = row["logicalAfter_bytes"].toInteger(-1);
            if (before < 0 || after < before || after - before > count ||
                reserved["targetFileId"].toString().section('@', 0, 0) != target ||
                row["precharge_bytes"] != reserved["precharge_bytes"] || row["kind"] != reserved["kind"])
                throw std::runtime_error("Original commit exceeds/changes reserved operation");
            paths.insert(target, QJsonObject{{"bytes", after}, {"sha256", row["reason"]}});
            growth += after - before;
        } else {
            throw std::runtime_error("Unknown original WAL outcome");
        }
        previous = QString::fromLatin1(QCryptographicHash::hash(raw, QCryptographicHash::Sha256).toHex());
        cutoffs.insert(seq, previous);
        journalBytes += raw.size();
    }
    if (!reservations.empty() || cutoffs.value(reply.report["ledgerSeq"].toInteger(-1)) != reply.report["ledgerHash"].toString())
        throw std::runtime_error("Unknown original tail or mismatched pre-output cutoff");
    QFile publications(QDir(root).filePath("control/publications.jsonl"));
    if (paths.contains("control/publications.jsonl")) {
        if (!publications.open(QIODevice::ReadOnly))
            throw std::runtime_error("Original publication history missing");
        QHash<QString, QJsonObject> intents;
        while (!publications.atEnd()) {
            const auto raw = publications.readLine(1048577);
            if (raw.size() > 1048576 || !raw.endsWith('\n'))
                throw std::runtime_error("Unknown publication tail");
            const auto event = strictObject(raw);
            const auto op = event["opId"].toString();
            if (event["outcome"] == "intent" && !intents.contains(op))
                intents.insert(op, event);
            else if (event["outcome"] == "committed" && intents.contains(op)) {
                const auto intent = intents.take(op);
                if (intent["source"] != event["source"] || intent["target"] != event["target"])
                    throw std::runtime_error("Publication intent/commit differ");
                const auto source = event["source"].toString(), target = event["target"].toString();
                const auto keys = paths.keys();
                for (const auto& key : keys)
                    if (key == source || key.startsWith(source + "/")) {
                        const auto next = target + key.mid(source.size());
                        if (paths.contains(next))
                            throw std::runtime_error("Publication alias/conflict");
                        paths.insert(next, paths.take(key));
                    }
            } else
                throw std::runtime_error("Unknown/replayed publication operation");
        }
        if (!intents.empty())
            throw std::runtime_error("Unresolved publication intent");
    }
    qint64 live = journalBytes;
    QSet<QString> expected;
    expected.insert("journal.jsonl");
    for (auto it = paths.cbegin(); it != paths.cend(); ++it) {
        const auto relative = it.key();
        QString actual;
        if (relative == "service-control/active.claim") {
            actual = QDir(QFileInfo(root).path()).filePath("active.claim");
            if (QFileInfo::exists(QDir(root).filePath(relative)))
                actual = QDir(root).filePath(relative);
        } else if (relative == "service-control/" + reply.selection.runId + ".seal.json")
            actual = QDir(QFileInfo(root).path()).filePath(reply.selection.runId + ".seal.json");
        else {
            actual = QDir(root).filePath(relative);
            expected.insert(relative);
        }
        if (QDir::isAbsolutePath(relative) || relative.contains("..") || relative.contains('\\') ||
            hashReadonly(actual, runtime.deadline, it.value()["bytes"].toInteger(-1)) != it.value()["sha256"].toString())
            throw std::runtime_error("Actual same-writer tail original changed");
        live += it.value()["bytes"].toInteger();
    }
    QSet<QString> actualFiles;
    QDirIterator actual(root, QDir::Files | QDir::Hidden | QDir::System, QDirIterator::Subdirectories);
    while (actual.hasNext())
        actualFiles.insert(QDir(root).relativeFilePath(actual.next()));
    if (actualFiles != expected || live > header["limit_bytes"].toInteger(-1))
        throw std::runtime_error("Unmetered final file or logical partition overflow");
    return QJsonObject{{"ledgerSeq", seq}, {"ledgerHash", previous}, {"positiveGrowth_bytes", growth + journalBytes}, {"logicalLive_bytes", live}, {"pending_bytes", 0}};
}

QJsonObject verifyObservedCandidate(const RuntimeLaunch& runtime, const CfdJobReply& reply,
                                    const std::shared_ptr<CfdJobObserverState::OriginalProcess>& original,
                                    const std::shared_ptr<CfdJobObserverState>& state) {
    if (!runtime.requested || !original || !original->bound || original->forced ||
        !reply.originalProcessPinned || !reply.originalExitObserved || reply.exitCode != 0 ||
        reply.report["event"] != "sealed_candidate" || reply.report["executionVerified"] != false ||
        reply.report["requestSha256"] != runtime.requestHash)
        throw std::runtime_error("No original bound candidate/actual exit");
    const auto root = QDir(runtime.windowsRoot).filePath(reply.selection.runId);
    const auto sealed = QDir(root).filePath("sealed");
    const auto manifestPath = QDir(sealed).filePath("manifest.json");
    const auto receiptPath = QDir(runtime.windowsRoot).filePath(reply.selection.runId + ".seal.json");
    if (hashReadonly(manifestPath, runtime.deadline) != reply.report["manifestSha256"].toString() ||
        hashReadonly(receiptPath, runtime.deadline) != reply.report["receiptSha256"].toString())
        throw std::runtime_error("Final immutable manifest/receipt hashes changed");
    const auto manifest = readMetadata(manifestPath);
    const auto receipt = readMetadata(receiptPath);
    if (manifest["jobId"] != reply.selection.jobId || manifest["runId"] != reply.selection.runId ||
        manifest["generation"].toInteger(-1) != reply.selection.generation ||
        receipt["runId"] != reply.selection.runId || receipt["generation"].toInteger(-1) != reply.selection.generation ||
        receipt["completeness"] != "full" || receipt["verified"] != false ||
        receipt["manifestSha256"] != reply.report["manifestSha256"])
        throw std::runtime_error("Full original payload commitment is missing");
    QSet<QString> ids, paths;
    QHash<QString, QJsonObject> artifacts;
    auto list = manifest["inputArtifacts"].toArray();
    for (const auto& value : manifest["outputArtifacts"].toArray())
        list.append(value);
    for (const auto& item : list) {
        const auto artifact = item.toObject();
        const auto id = artifact["id"].toString();
        const auto relative = artifact["path"].toString();
        const auto path = QFileInfo(QDir(sealed).filePath(relative)).canonicalFilePath();
        if (id.isEmpty() || relative.isEmpty() || ids.contains(id) || paths.contains(relative.toCaseFolded()) ||
            QDir::isAbsolutePath(relative) || !path.startsWith(QFileInfo(sealed).canonicalFilePath() + "/", Qt::CaseInsensitive))
            throw std::runtime_error("Frozen inventory has missing/duplicate/escaped originals");
        if (hashReadonly(path, runtime.deadline, artifact["bytes"].toInteger(-1)) != artifact["sha256"].toString())
            throw std::runtime_error("Actual frozen original bytes changed");
        ids.insert(id);
        paths.insert(relative.toCaseFolded());
        artifacts.insert(id, artifact);
    }
    const auto nativeId = reply.report["nativeUsageRef"].toString();
    if (!artifacts.contains(nativeId))
        throw std::runtime_error("Actual final native resource original missing");
    const auto native = readMetadata(QDir(sealed).filePath(artifacts[nativeId]["path"].toString()));
    const auto scope = native["scopeCoverage"].toObject();
    if (native["allActorsFinal"] != true || scope["allNativeTransportAndUnitActors"] != true ||
        scope["nativePayloadMonotone"] != true || !scope["missing"].toArray().isEmpty() ||
        !native["cpu_s"].isDouble() || !std::isfinite(native["cpu_s"].toDouble()) || native["cpu_s"].toDouble(-1) < 0 ||
        native["positiveOutput_bytes"].toInteger(-1) < 0 || native["peakMemory_bytes"].toInteger(-1) < 0)
        throw std::runtime_error("Actual final native actor/counter coverage incomplete");
    const auto wal = readonlyWal(root, runtime, reply);
    if (readMetadata(QDir(root).filePath("control/candidate-output.raw")) != reply.report)
        throw std::runtime_error("Private candidate output differs from the charged original tail");
    if (!original->finalKernelData.contains("jobCpu_s") || original->finalKernelData["jobActiveProcesses"].toInteger(-1) != 0)
        throw std::runtime_error("Actual original whole Windows child cohort is not empty/accounted");
    QJsonObject parentUsage;
    if (!runtime.parentRunId.isEmpty()) {
        if (!state->lastVerified || !state->lastVerified->fullClosureVerified || state->lastVerified->runId != runtime.parentRunId)
            throw std::runtime_error("Original live verified parent observation was lost");
        QJsonObject check;
        QString error;
        if (!state->lastVerified->readFinal(state->lastVerified->finalKernelData["exitCodeUnsigned"].toInt(), check, error))
            throw std::runtime_error("Original retained parent handle cannot be reverified");
        parentUsage = state->lastVerified->finalUsage;
    }
    const auto originalJob = readMetadata(runtime.jobFile);
    if (hashReadonly(runtime.jobFile, runtime.deadline) != runtime.requestHash ||
        originalJob["inputArtifacts"] != manifest["inputArtifacts"])
        throw std::runtime_error("Original request or admitted inputs changed before final observation");
    const auto budget = originalJob["budget"].toObject();
    const auto kernel = original->finalKernelData;
    const double wall = hostMonotonic() - runtime.started;
    if (!std::isfinite(wall) || hostMonotonic() >= runtime.deadline ||
        kernel["jobPeakMemory_bytes"].toInteger(-1) + native["peakMemory_bytes"].toInteger(-1) > budget["memory_bytes"].toInteger(-1))
        throw std::runtime_error("Actual final wall/memory exceeds original envelope");
    const auto caller = callerKernelUsage();
    const double callerCpu = caller["cpu_s"].toDouble(-1) - runtime.callerInitialCpu;
    if (!std::isfinite(callerCpu) || callerCpu < 0 ||
        caller["peakMemory_bytes"].toInteger(-1) + kernel["jobPeakMemory_bytes"].toInteger(-1) +
                native["peakMemory_bytes"].toInteger(-1) >
            budget["memory_bytes"].toInteger(-1))
        throw std::runtime_error("Actual caller-inclusive final memory/CPU scope is incomplete/over budget");
    const auto parentWall = parentUsage["cumulativeWall_s"].toDouble(0);
    const auto parentCalls = parentUsage["cumulativeSolverCalls"].toInteger(0);
    if (!runtime.parentRunId.isEmpty() &&
        (budget["cumulativeWall_s"].toDouble(-1) != parentWall || budget["cumulativeSolverCalls"].toInteger(-1) != parentCalls))
        throw std::runtime_error("Frozen child resets actual parent history");
    const auto calls = native["solverCalls"].toInteger(-1);
    if (calls < 0 || calls > 1 || calls > budget["solverCalls"].toInteger(-1))
        throw std::runtime_error("Actual native solver slot metric incomplete");
    return QJsonObject{{"cumulativeWall_s", parentWall + wall},
                       {"cumulativeSolverCalls", parentCalls + calls},
                       {"cumulativeCpu_s", parentUsage["cumulativeCpu_s"].toDouble(0) + native["cpu_s"].toDouble() + kernel["jobCpu_s"].toDouble() + callerCpu},
                       {"cumulativeOutput_bytes", parentUsage["cumulativeOutput_bytes"].toInteger(0) +
                                                      native["positiveOutput_bytes"].toInteger() + wal["positiveGrowth_bytes"].toInteger()},
                       {"callerCpuScope", "actual whole pre-existing caller process interval; diagnostic/UI overlap included once"},
                       {"callerMemoryScope", "actual whole caller lifetime PeakWorkingSet; conservative inclusion"}};
}

QString actionName(CfdJobAction action) {
    switch (action) {
    case CfdJobAction::Preflight:
        return QStringLiteral("preflight");
    case CfdJobAction::Start:
        return QStringLiteral("start");
    case CfdJobAction::Status:
        return QStringLiteral("status");
    case CfdJobAction::Cancel:
        return QStringLiteral("cancel");
    case CfdJobAction::Continue:
        return QStringLiteral("continue");
    }
    return {};
}

void parseReply(CfdJobReply& reply, const QByteArray* finalFrame = nullptr) {
    using Outcome = CfdJobReply::Outcome;
    try {
        const auto& bytes = finalFrame ? *finalFrame : reply.standardOutput;
        const auto strict = dynamic_io::parse(std::string_view(bytes.constData(), bytes.size()));
        if (strict.kind != dynamic_io::Json::Kind::Object)
            throw std::runtime_error("Expected one JSON object");
        reply.report = QJsonDocument::fromJson(bytes).object();
        const auto& report = reply.report;
        bool described = false;
        for (const auto* key : {"reason", "status", "execution"}) {
            if (report.contains(key)) {
                if (!report[key].isString() || report[key].toString().isEmpty())
                    throw std::runtime_error("Invalid report description");
                described = true;
            }
        }
        // Current configured cancel returns an identity-bound ACK, not cleanup.
        if (reply.action == CfdJobAction::Cancel && report.contains("accepted")) {
            if (!report["accepted"].isBool())
                throw std::runtime_error("Invalid cancel acknowledgment");
            described = true;
        }
        if (!described)
            throw std::runtime_error("Missing reason/status/execution");
        // Current preflight and error reports omit identity; bind them to the
        // invocation. When the service supplies identity, it must agree exactly.
        for (const auto& pair : {std::pair{"jobId", reply.selection.jobId},
                                 std::pair{"action", actionName(reply.action)}}) {
            if (report.contains(pair.first) && report[pair.first] != pair.second) {
                reply.outcome = Outcome::IdentityMismatch;
                reply.diagnostic = QStringLiteral("Service %1 differs from request").arg(pair.first);
                return;
            }
        }
        const bool child = reply.action == CfdJobAction::Continue && report.contains("parentRunId");
        const auto runKey = child ? "parentRunId" : "runId";
        if ((report.contains(runKey) && report[runKey] != reply.selection.runId) ||
            (!child && report.contains("generation") &&
             strict.at("generation").uint64() != static_cast<std::uint64_t>(reply.selection.generation))) {
            reply.outcome = Outcome::IdentityMismatch;
            reply.diagnostic = QStringLiteral("Service run/generation differs from request");
            return;
        }
        // Only documented CLI operation exits carry reports. Even exit zero is
        // just an observation; contractExit/execution/recording remain untouched.
        if (reply.exitCode != 0 && reply.exitCode != 2 && reply.exitCode != 3 && reply.exitCode != 4 && reply.exitCode != 5 &&
            reply.exitCode != 6 && reply.exitCode != 8 && reply.exitCode != 124) {
            reply.outcome = Outcome::ProcessFailure;
            reply.diagnostic = QStringLiteral("Unexpected CLI exit %1").arg(reply.exitCode);
            return;
        }
        reply.outcome = Outcome::Report;
    } catch (const std::exception& error) {
        reply.outcome = Outcome::MalformedProtocol;
        reply.diagnostic = QStringLiteral("Malformed CLI report: %1").arg(QString::fromUtf8(error.what()));
    }
}

// Independent of the consumer's lifetime. Delete only after the direct CLI has
// exited, so QProcess destruction never performs a GUI-thread synchronous wait.
class Operation final : public QObject {
  public:
    Operation(const CfdJobClientOptions& options, std::shared_ptr<CfdJobObserverState> observerState,
              RuntimeLaunch runtime, CfdJobReply reply,
              std::function<void(CfdJobReply)> started, std::function<void(CfdJobReply)> finished)
        : QObject(QCoreApplication::instance()), reply_(std::move(reply)),
          finished_(std::move(finished)), observerState_(std::move(observerState)), runtime_(std::move(runtime)),
          stdoutLimit_(options.stdoutLimitBytes), stderrLimit_(options.stderrLimitBytes) {
        setObjectName(QStringLiteral("cfd-cli-operation"));
        process_.setParent(this);
        process_.setObjectName(QStringLiteral("cfd-cli-process"));
        process_.setProgram(reply_.program);
        process_.setArguments(reply_.arguments);
        process_.setWorkingDirectory(reply_.workingDirectory);
        auto environment = options.environment;
        environment.insert(QStringLiteral("PYTHONDONTWRITEBYTECODE"), QStringLiteral("1"));
        process_.setProcessEnvironment(environment);
        original_ = std::make_shared<CfdJobObserverState::OriginalProcess>();
#ifdef Q_OS_WIN
        if (runtime_.requested) {
            if (!original_->configureJob(runtime_.memory, runtime_.cpuRate, runtime_.processes, original_->failure)) {
                reply_.outcome = CfdJobReply::Outcome::FailedToStart;
                reply_.diagnostic = original_->failure;
                QTimer::singleShot(0, this, [this] { finish(); });
                return;
            }
            process_.setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments* args) {
                args->flags |= CREATE_SUSPENDED;
            });
        }
#endif
        connect(&process_, &QProcess::started, this, [this, started = std::move(started)] {
            reply_.processId = process_.processId();
            reply_.originalProcessPinned = original_->pin(reply_.processId, reply_.program, original_->failure);
            if (runtime_.requested) {
#ifdef Q_OS_WIN
                const bool ready = reply_.originalProcessPinned && original_->assignAndResume(original_->failure);
#else
                const bool ready = false;
#endif
                if (!ready || hostMonotonic() >= runtime_.deadline) {
                    forced_ = true;
                    reply_.outcome = CfdJobReply::Outcome::ProcessFailure;
                    reply_.diagnostic = original_->failure;
                    process_.kill();
                } else {
                    const QJsonObject frame{{"action", "observer_bind"}, {"jobId", reply_.selection.jobId}, {"runId", reply_.selection.runId}, {"generation", reply_.selection.generation}, {"nonce", runtime_.nonce}, {"requestId", static_cast<qint64>(reply_.requestId)}, {"hostStarted_s", runtime_.started}, {"hostDeadline_s", runtime_.deadline}};
                    const auto raw = QJsonDocument(frame).toJson(QJsonDocument::Compact) + '\n';
                    if (raw.size() > 4096 || process_.write(raw) != raw.size()) {
                        forced_ = true;
                        reply_.outcome = CfdJobReply::Outcome::ProcessFailure;
                        reply_.diagnostic = QStringLiteral("Original observer bind could not be queued completely");
                        process_.kill();
                    } else {
                        original_->bound = true;
                    }
                }
            } else {
                process_.closeWriteChannel();
            }
            started(reply_);
        });
        connect(&process_, &QProcess::readyReadStandardOutput, this, [this] { drain(QProcess::StandardOutput); });
        connect(&process_, &QProcess::readyReadStandardError, this, [this] { drain(QProcess::StandardError); });
        connect(&process_, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
            if (error == QProcess::FailedToStart) {
                reply_.outcome = CfdJobReply::Outcome::FailedToStart;
                reply_.diagnostic = process_.errorString();
                finish();
            } else if (!forced_) {
                reply_.outcome = CfdJobReply::Outcome::ProcessFailure;
                reply_.diagnostic = process_.errorString();
                forced_ = true;
                process_.kill();
            }
        });
        connect(&process_, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
            drain(QProcess::StandardOutput);
            drain(QProcess::StandardError);
            reply_.exitCode = code;
            reply_.normalExit = status == QProcess::NormalExit;
            if (original_) {
                original_->forced = forced_ || !reply_.normalExit;
                reply_.originalExitObserved = reply_.originalProcessPinned &&
                                              original_->readFinal(code, original_->finalKernelData, original_->failure);
                reply_.originalExitObservation = original_->finalKernelData;
                if (reply_.action == CfdJobAction::Start || reply_.action == CfdJobAction::Continue)
                    observerState_->latestRuntime = original_;
            }
            if (!forced_ && reply_.normalExit) {
                parseReply(reply_, runtime_.requested ? &finalFrame_ : nullptr);
                if (runtime_.requested && reply_.outcome == CfdJobReply::Outcome::Report && reply_.report["event"] == "sealed_candidate") {
                    try {
                        original_->finalUsage = verifyObservedCandidate(runtime_, reply_, original_, observerState_);
                        original_->fullClosureVerified = true;
                        original_->runId = reply_.selection.runId;
                        original_->parentManifestSha256 = reply_.report["manifestSha256"].toString();
                        observerState_->lastVerified = original_;
                        reply_.report.insert("execution", "complete");
                        reply_.report.insert("recording", "sealed");
                        reply_.report.insert("executionVerified", true);
                        reply_.report.insert("contractExit", 0);
                        reply_.report.insert("finalUsage", original_->finalUsage);
                    } catch (const std::exception& failed) {
                        reply_.report.insert("execution", "unknown");
                        reply_.report.insert("executionVerified", false);
                        reply_.report.insert("contractExit", 8);
                        reply_.report.insert("reason", QString::fromUtf8(failed.what()));
                    }
                }
                // Original C exit is necessary, not the complete N/W/C/O proof.
                // JSON self-exit/verified flags cannot enter this native state.
                if (reply_.outcome == CfdJobReply::Outcome::Report &&
                    (reply_.report["execution"] == "complete" || reply_.report["executionVerified"].toBool()) &&
                    (!original_ || !original_->fullClosureVerified)) {
                    reply_.report.insert("reportedExecution", reply_.report.value("execution"));
                    reply_.report.insert("execution", QStringLiteral("unknown"));
                    reply_.report.insert("executionVerified", false);
                    reply_.report.insert("contractExit", 8);
                    reply_.report.insert("reason", QStringLiteral("Full original native/payload/publication/tail/caller closure has not been verified"));
                }
            }
            finish();
        });
        timer_.setSingleShot(true);
        connect(&timer_, &QTimer::timeout, this, [this] {
            if (!forced_) {
                forced_ = true;
                reply_.outcome = CfdJobReply::Outcome::Timeout;
                reply_.diagnostic = QStringLiteral("CLI observation deadline exceeded; run/cleanup unknown");
                // Only this QProcess, never WSL or a solver/process group. This
                // transport abort cannot establish service-side cleanup.
                process_.kill();
            }
        });
        const auto remaining = runtime_.requested ? (runtime_.deadline - hostMonotonic()) * 1000.0 : options.requestTimeoutMs;
        if (!std::isfinite(remaining) || remaining <= 0) {
            reply_.outcome = CfdJobReply::Outcome::Timeout;
            reply_.diagnostic = QStringLiteral("Original observation budget exhausted before spawn");
            QTimer::singleShot(0, this, [this] { finish(); });
            return;
        }
        timer_.start(static_cast<int>((std::min)(remaining, static_cast<double>(std::numeric_limits<int>::max()))));
        process_.start();
    }

  private:
    void drain(QProcess::ProcessChannel channel) {
        process_.setReadChannel(channel);
        auto& output = channel == QProcess::StandardOutput ? reply_.standardOutput : reply_.standardError;
        auto& count = channel == QProcess::StandardOutput ? reply_.stdoutBytes : reply_.stderrBytes;
        const auto limit = channel == QProcess::StandardOutput ? stdoutLimit_ : stderrLimit_;
        char buffer[4096];
        // Fixed chunks avoid an unbounded readAll copy; discard only after
        // recording a hard transport failure, never a successful truncated report.
        while (process_.bytesAvailable() > 0) {
            const auto size = process_.read(buffer, sizeof buffer);
            if (size <= 0)
                break;
            count += size;
            output.append(buffer, std::min<qsizetype>(size, limit - output.size()));
            if (runtime_.requested && channel == QProcess::StandardOutput && !forced_) {
                try {
                    consumeProtocol(QByteArray(buffer, size));
                } catch (const std::exception& error) {
                    forced_ = true;
                    reply_.outcome = CfdJobReply::Outcome::MalformedProtocol;
                    reply_.diagnostic = QString::fromUtf8(error.what());
                    process_.kill();
                }
            }
            if (count > limit && !forced_) {
                forced_ = true;
                reply_.outcome = CfdJobReply::Outcome::OutputLimit;
                reply_.diagnostic = QStringLiteral("CLI output limit exceeded; report incomplete, cleanup unknown");
                process_.kill();
            }
        }
    }
    void consumeProtocol(const QByteArray& raw) {
        protocolPending_.append(raw);
        if (protocolPending_.size() > stdoutLimit_)
            throw std::runtime_error("Original private protocol frame over bound");
        while (protocolPending_.contains('\n')) {
            const auto end = protocolPending_.indexOf('\n');
            const auto line = protocolPending_.left(end + 1);
            protocolPending_.remove(0, end + 1);
            const auto frame = strictObject(line);
            if (frame["event"] != "parent_observation_request") {
                if (!finalFrame_.isEmpty())
                    throw std::runtime_error("Multiple original terminal reports");
                finalFrame_ = line;
                continue;
            }
            if (frame["jobId"] != reply_.selection.jobId || frame["runId"] != reply_.selection.runId ||
                frame["generation"].toInteger(-1) != reply_.selection.generation || frame["nonce"] != runtime_.nonce ||
                frame["requestId"].toInteger(-1) != static_cast<qint64>(reply_.requestId) ||
                frame["challenge"].toString().isEmpty() || hostMonotonic() >= runtime_.deadline)
                throw std::runtime_error("Parent observation request is not this original operation");
            const auto parent = observerState_->lastVerified;
            QJsonObject kernel;
            QString reason = QStringLiteral("No retained live verified parent observation");
            bool available = parent && parent->fullClosureVerified && parent->bound && !parent->forced &&
                             parent->runId == frame["parentRunId"].toString() &&
                             parent->parentManifestSha256 == frame["parentManifestSha256"].toString();
            if (available)
                available = parent->readFinal(parent->finalKernelData["exitCodeUnsigned"].toInt(), kernel, reason);
            const auto caller = callerKernelUsage();
            const QJsonObject identity{{"pid", caller.value("pid")}, {"creationTime_100ns", caller.value("creationTime_100ns")}, {"imagePath", caller.value("imagePath")}};
            QJsonObject response{{"action", "parent_observation"}, {"jobId", frame.value("jobId")}, {"runId", frame.value("runId")}, {"generation", frame.value("generation")}, {"nonce", frame.value("nonce")}, {"requestId", frame.value("requestId")}, {"parentRunId", frame.value("parentRunId")}, {"parentManifestSha256", frame.value("parentManifestSha256")}, {"challenge", frame.value("challenge")}, {"available", available}, {"finalUsage", available ? parent->finalUsage : QJsonObject{}}, {"coordinatorExit", available ? kernel : QJsonObject{}}, {"observerIdentity", identity}, {"reason", available ? QStringLiteral("Actual retained original handle and private verified history") : reason}};
            const auto encoded = QJsonDocument(response).toJson(QJsonDocument::Compact) + '\n';
            if (encoded.size() > 4096 || process_.write(encoded) != encoded.size())
                throw std::runtime_error("Original parent observation reply could not be sent completely");
        }
    }
    void finish() {
        if (done_)
            return;
        done_ = true;
        timer_.stop();
        deleteLater();
        finished_(std::move(reply_));
    }
    CfdJobReply reply_;
    std::shared_ptr<CfdJobObserverState> observerState_;
    RuntimeLaunch runtime_;
    std::shared_ptr<CfdJobObserverState::OriginalProcess> original_;
    std::function<void(CfdJobReply)> finished_;
    qsizetype stdoutLimit_;
    qsizetype stderrLimit_;
    QProcess process_;
    QTimer timer_;
    QByteArray protocolPending_;
    QByteArray finalFrame_;
    bool forced_ = false;
    bool done_ = false;
};
} // namespace

CfdJobClient::CfdJobClient(CfdJobClientOptions options, QObject* parent)
    : QObject(parent), observerState_(std::make_shared<CfdJobObserverState>()), options_(std::move(options)) {
    if (!QCoreApplication::instance() || thread() != QCoreApplication::instance()->thread() ||
        !QDir::isAbsolutePath(options_.pythonExecutable) ||
        !QDir::isAbsolutePath(options_.serviceDirectory) || !QFileInfo(options_.serviceDirectory).isDir() ||
        options_.requestTimeoutMs <= 0 || options_.stdoutLimitBytes <= 0 || options_.stderrLimitBytes <= 0)
        throw std::invalid_argument("CFD client requires explicit absolute Python/cwd and positive transport bounds");
    qRegisterMetaType<CfdJobReply>();
}

CfdJobClient::~CfdJobClient() = default;

bool CfdJobClient::selectJob(CfdJobSelection selection, QString* error) {
    Q_ASSERT(thread() == QThread::currentThread());
    if (closing_ || !QDir::isAbsolutePath(selection.jobFile) || selection.jobId.isEmpty() ||
        selection.runId.isEmpty() || selection.generation < 0) {
        if (error)
            *error = QStringLiteral("Closed client or missing absolute job path/job/run/generation");
        return false;
    }
    selection_ = std::move(selection);
    ++selectionEpoch_;
    latestRequest_ = 0;
    return true;
}

quint64 CfdJobClient::request(CfdJobAction action, QString* error) {
    QJsonObject callerInitial;
    if (action == CfdJobAction::Start || action == CfdJobAction::Continue) {
        try {
            callerInitial = callerKernelUsage();
        } catch (const std::exception&) {
        }
    }
    const double originalStarted = hostMonotonic();
    Q_ASSERT(thread() == QThread::currentThread());
    if (closing_ || selectionEpoch_ == 0 || pending_ >= 2 || actionName(action).isEmpty()) {
        if (error)
            *error = QStringLiteral("Client closed, no job selected, invalid action, or two CLI requests still draining");
        return 0;
    }
    CfdJobReply reply;
    reply.requestId = ++nextRequest_;
    latestRequest_ = reply.requestId;
    reply.selection = selection_;
    reply.action = action;
    reply.program = options_.pythonExecutable;
    reply.arguments = {QStringLiteral("-B"), QStringLiteral("-m"), QStringLiteral("tools.cfd.job"),
                       actionName(action), QStringLiteral("--job"), selection_.jobFile};
    reply.workingDirectory = options_.serviceDirectory;
    RuntimeLaunch runtime;
    try {
        runtime = runtimeLaunch(reply.selection, options_, action, originalStarted);
        runtime.callerInitialCpu = callerInitial["cpu_s"].toDouble(std::numeric_limits<double>::quiet_NaN());
    } catch (const std::exception& failure) {
        if (error)
            *error = QString::fromUtf8(failure.what());
        return 0;
    }
    if (runtime.requested)
        reply.arguments = {QStringLiteral("-I"), QStringLiteral("-S"), QStringLiteral("-B"),
                           QDir(options_.serviceDirectory).absoluteFilePath("tools/cfd/job.py"), actionName(action),
                           QStringLiteral("--job"), selection_.jobFile};
    const quint64 id = reply.requestId;
    const quint64 epoch = selectionEpoch_;
    ++pending_;
    const QPointer<CfdJobClient> guard(this);
    new Operation(options_, observerState_, std::move(runtime), std::move(reply), [guard, epoch](CfdJobReply started) {
        if (guard) {
            started.stale = guard->closing_ || epoch != guard->selectionEpoch_ || started.requestId != guard->latestRequest_;
            emit guard->requestStarted(std::move(started));
        } }, [guard, epoch](CfdJobReply finished) {
        if (guard)
            guard->settle(std::move(finished), epoch); });
    return id;
}

void CfdJobClient::settle(CfdJobReply reply, quint64 epoch) {
    --pending_;
    reply.stale = closing_ || epoch != selectionEpoch_ || reply.requestId != latestRequest_;
    const QPointer<CfdJobClient> guard(this);
    emit requestSettled(reply);
    if (!guard)
        return;
    if (!reply.stale && !closing_ && epoch == selectionEpoch_ && reply.requestId == latestRequest_)
        emit replyReady(std::move(reply));
    if (guard && closing_ && pending_ == 0)
        notifyClosed();
}

void CfdJobClient::notifyClosed() {
    if (!closedEmitted_) {
        closedEmitted_ = true;
        emit closed();
    }
}

void CfdJobClient::close() {
    Q_ASSERT(thread() == QThread::currentThread());
    if (closing_)
        return;
    closing_ = true;
    if (pending_ == 0)
        QTimer::singleShot(0, this, [this] { notifyClosed(); });
}
} // namespace vehicle::desktop
