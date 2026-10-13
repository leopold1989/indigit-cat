#pragma once

#include <cstdint>
#include <map>
#include <string>
#include <string_view>
#include <vector>

// Format adapter, not a domain dependency. Numbers retain their lexical type:
// uint64 values never round-trip through double.
namespace vehicle::dynamic_io {
struct Json {
    enum class Kind { Object,
                      Array,
                      String,
                      Number,
                      Boolean,
                      Null };
    Kind kind = Kind::Object;
    std::map<std::string, Json, std::less<>> object;
    std::vector<Json> array;
    std::string text;
    bool boolean = false;
    static Json string(std::string);
    static Json number(double);
    static Json integer(std::uint64_t);
    static Json flag(bool);
    static Json list(std::vector<Json>);
    const Json& at(std::string_view) const;
    std::string str() const;
    double real() const;
    std::uint64_t uint64() const;
    bool bit() const;
};
Json parse(std::string_view);
std::string compact(const Json&);
std::string exact(double);
void keys(const Json&, std::initializer_list<std::string_view> required,
          std::initializer_list<std::string_view> optional = {});
} // namespace vehicle::dynamic_io
