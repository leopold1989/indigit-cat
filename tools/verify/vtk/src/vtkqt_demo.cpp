#include <vtkCylinderSource.h>
#include <vtkPolyDataMapper.h>
#include <vtkRenderWindow.h>
#include <vtkRenderer.h>
#include <vtkSmartPointer.h>
#include <vtkNew.h>
#include <vtkActor.h>
#include <QVTKRenderWidget.h>

#include <QApplication>
#include <QWidget>
#include <QHBoxLayout>
#include <QTimer>
#include <QPixmap>
#include <QScreen>
#include <iostream>

int main(int argc, char** argv) {
    QApplication app(argc, argv);

    QWidget window;
    window.setWindowTitle("Qt6 + VTK minimal integration");
    window.resize(420, 320);
    auto* layout = new QHBoxLayout(&window);

    auto* vtkWidget = new QVTKRenderWidget(&window);
    layout->addWidget(vtkWidget);

    auto cyl = vtkSmartPointer<vtkCylinderSource>::New();
    cyl->SetResolution(24);
    auto mapper = vtkSmartPointer<vtkPolyDataMapper>::New();
    mapper->SetInputConnection(cyl->GetOutputPort());
    auto actor = vtkSmartPointer<vtkActor>::New();
    actor->SetMapper(mapper);
    auto ren = vtkSmartPointer<vtkRenderer>::New();
    ren->AddActor(actor);
    ren->SetBackground(0.15, 0.35, 0.55);
    auto rw = vtkSmartPointer<vtkRenderWindow>::New();
    vtkWidget->setRenderWindow(rw);
    rw->AddRenderer(ren);

    window.show();
    QTimer::singleShot(1500, [&app] { app.quit(); });
    app.exec();

    QPixmap shot = window.grab();
    shot.save("vtkqt_demo.png");
    std::cout << "window grabbed: " << shot.width() << "x" << shot.height()
              << " -> vtkqt_demo.png\n";
    std::cout << "qt+vtk integration OK\n";
    return 0;
}
