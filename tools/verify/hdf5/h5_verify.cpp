// HDF5 write/read verification: numeric dataset + string units metadata.
// Build (MinGW project toolchain, from V: root):
//   g++ -std=c++20 -I tools/thirdparty/hdf5-install/include
//       -I tools/thirdparty/src/hdf5-hdf5_1.14.6/src
//       -L tools/thirdparty/hdf5-install/lib
//       h5_verify.cpp -o h5_verify.exe -lhdf5_hl -lhdf5 -lws2_32 -lpthread
#include <hdf5.h>
#include <cstdio>
#include <cstring>

int main() {
    char u_buffer[16] = {0};
    const char* fname = "build/verify/hdf5/h5verify.h5";
    const double data[8] = {1.0, 2.5, -3.0, 4.25, 0.125, 9.75, 6.0, -1.5};
    const char* units = "m/s";
    const hsize_t ulen = (hsize_t)strlen(units) + 1;

    // ---- write ----
    hid_t file = H5Fcreate(fname, H5F_ACC_TRUNC, H5P_DEFAULT, H5P_DEFAULT);
    if (file < 0) { fprintf(stderr, "H5Fcreate failed\n"); return 1; }
    hsize_t dims[1] = {8};
    hid_t space = H5Screate_simple(1, dims, NULL);
    hid_t dset = H5Dcreate2(file, "speed", H5T_NATIVE_DOUBLE, space,
                            H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
    H5Dwrite(dset, H5T_NATIVE_DOUBLE, H5S_ALL, H5S_ALL, H5P_DEFAULT, data);

    hid_t aspace = H5Screate(H5S_SCALAR);
    hid_t stype = H5Tcopy(H5T_C_S1);
    H5Tset_size(stype, ulen);
    hid_t attr = H5Acreate2(dset, "units", stype, aspace, H5P_DEFAULT, H5P_DEFAULT);
    H5Awrite(attr, stype, units);
    H5Aclose(attr);
    H5Tclose(stype);
    H5Sclose(aspace);
    H5Dclose(dset);
    H5Sclose(space);
    H5Fclose(file);

    // ---- read back ----
    file = H5Fopen(fname, H5F_ACC_RDONLY, H5P_DEFAULT);
    dset = H5Dopen2(file, "speed", H5P_DEFAULT);
    double got[8];
    H5Dread(dset, H5T_NATIVE_DOUBLE, H5S_ALL, H5S_ALL, H5P_DEFAULT, got);
    attr = H5Aopen(dset, "units", H5P_DEFAULT);
    stype = H5Tcopy(H5T_C_S1);
    H5Tset_size(stype, 16);
    H5Aread(attr, stype, u_buffer);
    H5Tclose(stype);
    H5Aclose(attr);
    H5Dclose(dset);
    H5Fclose(file);

    int ok = 1;
    for (int i = 0; i < 8; ++i)
        if (got[i] != data[i]) { ok = 0; fprintf(stderr, "mismatch at %d: %g != %g\n", i, got[i], data[i]); }
    if (strcmp(u_buffer, units) != 0) { ok = 0; fprintf(stderr, "units mismatch: [%s] != [%s]\n", u_buffer, units); }
    printf("read-back: units=[%s] data[0]=%g data[7]=%g\n", u_buffer, got[0], got[7]);
    printf(ok ? "HDF5 VERIFY PASS\n" : "HDF5 VERIFY FAIL\n");
    return ok ? 0 : 1;
}
