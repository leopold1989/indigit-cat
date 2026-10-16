#pragma once
#include "vehicle/paired_experiment.hpp"
#include <QWidget>
#include <memory>

class QCloseEvent;
// Independent top-level native window. Original single-car session is never
// passed in: only a value copy of its frozen application request crosses here.
class PairedWindow : public QWidget {
  public:
    explicit PairedWindow(vehicle::app::RunRequest frozenSource, QWidget* parent = nullptr);
    ~PairedWindow() override;
    // Bounded native lifecycle/camera/record/export smoke; no synthetic states.
    void smoke(const QString& newDirectory);

  protected:
    void closeEvent(QCloseEvent*) override;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};
