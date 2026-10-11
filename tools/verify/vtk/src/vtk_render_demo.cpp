#include <vtkCylinderSource.h>
#include <vtkPNGWriter.h>
#include <vtkPolyDataMapper.h>
#include <vtkProperty.h>
#include <vtkRenderWindow.h>
#include <vtkRenderer.h>
#include <vtkSmartPointer.h>
#include <vtkNew.h>
#include <vtkWindowToImageFilter.h>
#include <vtkVersion.h>

#include <iostream>

int main() {
    vtkNew<vtkCylinderSource> cylinder;
    cylinder->SetResolution(24);

    vtkNew<vtkPolyDataMapper> mapper;
    mapper->SetInputConnection(cylinder->GetOutputPort());

    vtkNew<vtkActor> actor;
    actor->SetMapper(mapper);
    actor->GetProperty()->SetColor(0.20, 0.80, 0.80);

    vtkNew<vtkRenderer> renderer;
    renderer->AddActor(actor);
    renderer->SetBackground(0.28, 0.47, 0.63);

    vtkNew<vtkRenderWindow> renderWindow;
    renderWindow->AddRenderer(renderer);
    renderWindow->SetSize(400, 300);
    renderWindow->SetWindowName("vehicle-project VTK verify");

    renderWindow->SetOffScreenRendering(1);
    renderWindow->Render();
    int* sz = renderWindow->GetSize();
    std::cout << "VTK version: " << vtkVersion::GetVTKVersion() << "\n";
    std::cout << "render window size: " << sz[0] << " x " << sz[1] << "\n";

    vtkNew<vtkWindowToImageFilter> cap;
    cap->SetInput(renderWindow);
    cap->Update();
    vtkNew<vtkPNGWriter> png;
    png->SetFileName("vtk_render_demo.png");
    png->SetInputConnection(cap->GetOutputPort());
    png->Write();

    std::cout << "captured screenshot to vtk_render_demo.png\n";
    renderWindow->Finalize();
    return 0;
}


