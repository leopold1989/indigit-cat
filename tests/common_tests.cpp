#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

namespace {
namespace fs = std::filesystem;
using namespace vehicle::common;
void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}
template <class F>
void rejects(F action) {
    try {
        action();
    } catch (const std::exception&) {
        return;
    }
    throw std::runtime_error("expected rejection");
}
void write(const fs::path& p, const std::string& text) {
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(p, std::ios::binary);
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    out.close();
}
void test(const std::string& name) {
    if (name == "hash") {
        require(sha256("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "empty SHA256");
        require(sha256("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "abc SHA256");
        require(sha256(std::string(1000000, 'a')) == "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0", "million-a SHA256");
        ScratchDirectory tmp;
        const auto file = tmp.file("hash.bin");
        const std::string bytes("a\0b\r\n", 5);
        write(file, bytes);
        require(sha256File(file) == sha256(bytes), "streaming hash preserves bytes");
        rejects([&] { (void)sha256File(tmp.path() / "missing"); });
    } else if (name == "bounds") {
        for (const auto size : {std::size_t{0}, std::size_t{8192}, std::size_t{16385}}) {
            std::istringstream exact(std::string(size, 'x'));
            require(readBounded(exact, size).size() == size, "inclusive byte boundary");
            std::istringstream over(std::string(size + 1, 'x'));
            rejects([&] { (void)readBounded(over, size); });
        }
        std::istringstream lines("1234\n5678");
        require(readBounded(lines, 9, 4) == "1234\n5678", "line boundary");
        std::istringstream lineOver(std::string(8193, 'x'));
        rejects([&] { (void)readBounded(lineOver, 10000, 8192); });
        std::istringstream broken("bytes");
        broken.setstate(std::ios::badbit);
        rejects([&] { (void)readBounded(broken, 100); });
    } else if (name == "files") {
        ScratchDirectory tmp;
        const auto file = tmp.file("bytes.bin");
        write(file, "1234");
        require(readFileBounded(file, 4) == "1234", "exact file limit");
        rejects([&] { (void)readFileBounded(file, 3); });
        rejects([&] { (void)readFileBounded(tmp.path(), 100); });
        rejects([&] { (void)readFileBounded(tmp.path() / "missing", 100); });
        const auto unicode = utf8Path("\xe4\xb8\xad\xe6\x96\x87.csv");
        require(utf8Path(pathUtf8(unicode)) == unicode, "UTF8 path roundtrip");
#ifdef _WIN32
        const auto extended = [](const fs::path& p) {
            return fs::path(L"\\\\?\\" + fs::absolute(p).native());
        };
        const auto extendedFile = extended(file);
        const std::string binary("a\0b\r\n\x1a\xff", 7);
        write(file, binary);
        require(readFileBounded(extendedFile, binary.size(), 4) == binary,
                "extended path preserves binary bytes at inclusive limits");
        rejects([&] { (void)readFileBounded(extendedFile, binary.size() - 1); });
        rejects([&] { (void)readFileBounded(extendedFile, binary.size(), 3); });
        write(file, "");
        require(readFileBounded(extendedFile, 0).empty(), "empty extended file at zero limit");
        write(file, std::string(8193, 'x'));
        require(readFileBounded(extendedFile, 8193, 8193).size() == 8193,
                "extended path crosses read buffer boundary");
        rejects([&] { (void)readFileBounded(extendedFile, 8192); });
        rejects([&] { (void)readFileBounded(extendedFile, 8193, 8192); });
        rejects([&] { (void)readFileBounded(extended(tmp.path()), 100); });
        rejects([&] { (void)readFileBounded(extended(tmp.path() / "missing"), 100); });
        const auto unicodeFile = tmp.file("\xe4\xb8\xad\xe6\x96\x87 bytes.bin");
        write(unicodeFile, binary);
        require(readFileBounded(unicodeFile, binary.size()) == binary, "ordinary Unicode file");
        require(readFileBounded(extended(unicodeFile), binary.size()) == binary, "extended Unicode file");
        const auto link = tmp.file("link.bin");
        if (CreateSymbolicLinkW(link.c_str(), file.c_str(), SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE))
            rejects([&] { (void)readFileBounded(extended(link), 10000); });
        else {
            const std::error_code error(static_cast<int>(GetLastError()), std::system_category());
            if (error.value() == ERROR_PRIVILEGE_NOT_HELD)
                std::cout << "reparse-file fixture NOT-RUN: Windows error " << error.value() << '\n';
            else
                throw fs::filesystem_error("create reparse-file fixture", file, link, error);
        }
        for (const auto* invalid : {L"\\\\?\\NUL", L"\\\\?\\GLOBALROOT\\Device\\Null",
                                    L"\\\\?\\pipe\\vehicle-common-tests", L"\\\\?\\C:",
                                    L"\\\\?\\UNC\\", L"\\\\?\\UNC\\server", L"\\\\.\\NUL"})
            rejects([&] { (void)readFileBounded(fs::path(invalid), 100); });
#endif
    } else if (name == "scratch") {
        fs::path directory;
        try {
            ScratchDirectory tmp;
            ScratchDirectory second;
            require(tmp.path() != second.path(), "distinct reservations");
            directory = tmp.path();
            write(tmp.file("owned.txt"), "owned");
            for (const auto bad : {"", "..", "../escape", "C:escape", "dir/file", "dir\\file"})
                rejects([&] { (void)tmp.file(bad); });
            rejects([&] { (void)tmp.file(std::string("a\0b", 3)); });
            throw std::runtime_error("unwind");
        } catch (const std::runtime_error& error) {
            require(std::string(error.what()) == "unwind", "unexpected scratch error");
        }
        require(!fs::exists(directory), "RAII cleanup on exception");
    } else if (name == "foreign_content") {
        fs::path directory;
        {
            ScratchDirectory tmp;
            directory = tmp.path();
            write(tmp.file("owned.txt"), "owned");
            write(directory / "foreign.txt", "do not delete");
        }
        require(!fs::exists(directory / "owned.txt"), "owned file removed");
        require(readFileBounded(directory / "foreign.txt", 20) == "do not delete", "unknown file preserved");
        // This test created these exact two paths, no recursive cleanup.
        fs::remove(directory / "foreign.txt");
        fs::remove(directory);
    } else {
        throw std::invalid_argument("unknown case");
    }
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        test(argv[1]);
        std::cout << argv[1] << " passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
