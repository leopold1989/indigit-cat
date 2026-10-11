#include <iostream>
#include <Eigen/Dense>
int main() {
    Eigen::Matrix3d A; A << 1,2,3, 4,5,6, 7,8,10;
    Eigen::Vector3d b(3,3,4);
    Eigen::Vector3d x = A.colPivHouseholderQr().solve(b);
    double residual = (A*x - b).norm();
    std::cout << "solution x = " << x.transpose() << "\n";
    std::cout << "residual = " << residual << "\n";
    Eigen::SelfAdjointEigenSolver<Eigen::Matrix3d> es(A);
    std::cout << "eigenvalues = " << es.eigenvalues().transpose() << "\n";
    return residual < 1e-12 ? 0 : 1;
}
