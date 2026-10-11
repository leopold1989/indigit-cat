cmake_minimum_required(VERSION 3.25)
project(vtk_verify LANGUAGES CXX)

# Standalone MSVC verification project for the VTK display route.
# Requires an MSVC build of VTK and a matching MSVC Qt (see tools/build-msvc.ps1).
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(VTK REQUIRED COMPONENTS CommonCore CommonColor FiltersSources
                               RenderingCore RenderingOpenGL2 InteractionStyle
                               IOImage NO_MODULE)
find_package(VTK REQUIRED COMPONENTS GUISupportQt NO_MODULE)
find_package(Qt6 REQUIRED COMPONENTS Widgets)

# Plain VTK window demo (historical evidence; the standalone wgl path has a
# known GL-function-init issue on this machine, kept for reference).
add_executable(vtk_render_demo src/vtk_render_demo.cpp)
target_link_libraries(vtk_render_demo PRIVATE ${VTK_LIBRARIES})
vtk_module_autoinit(TARGETS vtk_render_demo MODULES ${VTK_LIBRARIES})

# Minimal Qt + VTK integration demo (real window + screenshot).
add_executable(vtkqt_demo src/vtkqt_demo.cpp)
target_link_libraries(vtkqt_demo PRIVATE ${VTK_LIBRARIES} Qt6::Widgets)
vtk_module_autoinit(TARGETS vtkqt_demo MODULES ${VTK_LIBRARIES})

# Frame-budget / thread-safety benchmark for the M0 display decision.
add_executable(vtkqt_snapshot_bench src/vtkqt_snapshot_bench.cpp)
target_link_libraries(vtkqt_snapshot_bench PRIVATE ${VTK_LIBRARIES} Qt6::Widgets)
vtk_module_autoinit(TARGETS vtkqt_snapshot_bench MODULES ${VTK_LIBRARIES})

find_package(Threads REQUIRED)
target_link_libraries(vtkqt_snapshot_bench PRIVATE Threads::Threads)
