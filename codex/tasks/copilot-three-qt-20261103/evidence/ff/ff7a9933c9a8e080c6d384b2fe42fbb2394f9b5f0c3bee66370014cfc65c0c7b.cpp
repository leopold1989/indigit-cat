#include "strict_json.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace vehicle::dynamic_io {
namespace {
[[noreturn]] void bad(std::string_view why) {
    throw std::invalid_argument("dynamic JSON: " + std::string(why));
}
void utf8(std::string_view s) {
    for (std::size_t i = 0; i < s.size();) {
        auto c = static_cast<unsigned char>(s[i++]);
        if (c < 128)
            continue;
        unsigned n, v, minimum;
        if (c >= 0xc2 && c <= 0xdf) {
            n = 1;
            v = c & 31;
            minimum = 128;
        } else if (c >= 0xe0 && c <= 0xef) {
            n = 2;
            v = c & 15;
            minimum = 2048;
        } else if (c >= 0xf0 && c <= 0xf4) {
            n = 3;
            v = c & 7;
            minimum = 65536;
        } else
            bad("invalid UTF-8");
        if (s.size() - i < n)
            bad("short UTF-8");
        while (n--) {
            c = static_cast<unsigned char>(s[i++]);
            if ((c & 0xc0) != 0x80)
                bad("invalid UTF-8 continuation");
            v = (v << 6) | (c & 63);
        }
        if (v < minimum || v > 0x10ffff || (v >= 0xd800 && v <= 0xdfff))
            bad("invalid UTF-8 scalar");
    }
}
void appendCode(std::string& out, unsigned c) {
    if (c < 128)
        out += static_cast<char>(c);
    else if (c < 2048) {
        out += static_cast<char>(0xc0 | (c >> 6));
        out += static_cast<char>(0x80 | (c & 63));
    } else if (c < 65536) {
        out += static_cast<char>(0xe0 | (c >> 12));
        out += static_cast<char>(0x80 | ((c >> 6) & 63));
        out += static_cast<char>(0x80 | (c & 63));
    } else {
        out += static_cast<char>(0xf0 | (c >> 18));
        out += static_cast<char>(0x80 | ((c >> 12) & 63));
        out += static_cast<char>(0x80 | ((c >> 6) & 63));
        out += static_cast<char>(0x80 | (c & 63));
    }
}
class Reader {
    std::string_view s;
    std::size_t p = 0;
    void ws() {
        while (p < s.size() && std::string_view(" \t\r\n").find(s[p]) != std::string_view::npos)
            ++p;
    }
    bool eat(char c) {
        ws();
        if (p < s.size() && s[p] == c) {
            ++p;
            return true;
        }
        return false;
    }
    void need(char c) {
        if (!eat(c))
            bad("expected delimiter");
    }
    unsigned hex() {
        if (s.size() - p < 4)
            bad("short Unicode escape");
        unsigned v = 0;
        for (int i = 0; i < 4; ++i) {
            const char c = s[p++];
            auto at = std::string_view("0123456789abcdef").find(c);
            if (at == std::string_view::npos)
                at = std::string_view("0123456789ABCDEF").find(c);
            if (at == std::string_view::npos)
                bad("invalid Unicode escape");
            v = v * 16 + static_cast<unsigned>(at);
        }
        return v;
    }
    std::string string() {
        need('"');
        std::string out;
        while (p < s.size()) {
            char c = s[p++];
            if (c == '"')
                return out;
            if (static_cast<unsigned char>(c) < 32)
                bad("control character in string");
            if (c != '\\') {
                out += c;
                continue;
            }
            if (p == s.size())
                bad("short escape");
            c = s[p++];
            switch (c) {
            case '"':
            case '\\':
            case '/':
                out += c;
                break;
            case 'b':
                out += '\b';
                break;
            case 'f':
                out += '\f';
                break;
            case 'n':
                out += '\n';
                break;
            case 'r':
                out += '\r';
                break;
            case 't':
                out += '\t';
                break;
            case 'u': {
                unsigned v = hex();
                if (v >= 0xd800 && v <= 0xdbff) {
                    if (s.size() - p < 2 || s[p++] != '\\' || s[p++] != 'u')
                        bad("missing low surrogate");
                    unsigned low = hex();
                    if (low < 0xdc00 || low > 0xdfff)
                        bad("invalid low surrogate");
                    v = 65536 + ((v - 0xd800) << 10) + low - 0xdc00;
                } else if (v >= 0xdc00 && v <= 0xdfff)
                    bad("unpaired surrogate");
                appendCode(out, v);
                break;
            }
            default:
                bad("invalid escape");
            }
        }
        bad("unterminated string");
    }
    Json value(unsigned depth) {
        if (depth > 128)
            bad("nesting limit");
        ws();
        if (p == s.size())
            bad("missing value");
        if (s[p] == '"')
            return Json::string(string());
        Json j;
        if (eat('{')) {
            if (!eat('}')) {
                do {
                    auto k = string();
                    need(':');
                    auto v = value(depth + 1);
                    if (!j.object.emplace(k, std::move(v)).second)
                        bad("duplicate key: " + k);
                } while (eat(','));
                need('}');
            }
            return j;
        }
        if (eat('[')) {
            j.kind = Json::Kind::Array;
            if (!eat(']')) {
                do {
                    j.array.push_back(value(depth + 1));
                } while (eat(','));
                need(']');
            }
            return j;
        }
        for (auto token : {"true", "false", "null"}) {
            if (s.substr(p, std::char_traits<char>::length(token)) == token) {
                p += std::char_traits<char>::length(token);
                j.kind = token[0] == 'n' ? Json::Kind::Null : Json::Kind::Boolean;
                j.boolean = token[0] == 't';
                return j;
            }
        }
        auto start = p;
        if (s[p] == '-')
            ++p;
        auto digit = [&] { return p < s.size() && s[p] >= '0' && s[p] <= '9'; };
        if (!digit())
            bad("invalid number");
        if (s[p] == '0')
            ++p;
        else
            while (digit())
                ++p;
        if (p < s.size() && s[p] == '.') {
            ++p;
            if (!digit())
                bad("missing fraction");
            while (digit())
                ++p;
        }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-'))
                ++p;
            if (!digit())
                bad("missing exponent");
            while (digit())
                ++p;
        }
        j.kind = Json::Kind::Number;
        j.text = s.substr(start, p - start);
        return j;
    }

  public:
    explicit Reader(std::string_view text) : s(text) {}
    Json run() {
        auto j = value(0);
        ws();
        if (p != s.size())
            bad("trailing content");
        return j;
    }
};
std::string quote(std::string_view s) {
    utf8(s);
    constexpr char h[] = "0123456789abcdef";
    std::string out = "\"";
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') {
            out += '\\';
            out += static_cast<char>(c);
        } else if (c < 32) {
            out += "\\u00";
            out += h[c >> 4];
            out += h[c & 15];
        } else
            out += static_cast<char>(c);
    }
    return out + '"';
}
} // namespace
Json Json::string(std::string s) {
    Json j;
    j.kind = Kind::String;
    j.text = std::move(s);
    return j;
}
Json Json::number(double d) {
    Json j;
    j.kind = Kind::Number;
    j.text = exact(d);
    return j;
}
Json Json::integer(std::uint64_t n) {
    Json j;
    j.kind = Kind::Number;
    j.text = std::to_string(n);
    return j;
}
Json Json::flag(bool b) {
    Json j;
    j.kind = Kind::Boolean;
    j.boolean = b;
    return j;
}
Json Json::list(std::vector<Json> a) {
    Json j;
    j.kind = Kind::Array;
    j.array = std::move(a);
    return j;
}
const Json& Json::at(std::string_view k) const {
    if (kind != Kind::Object)
        bad("expected object");
    auto it = object.find(k);
    if (it == object.end())
        bad("missing field: " + std::string(k));
    return it->second;
}
std::string Json::str() const {
    if (kind != Kind::String)
        bad("expected string");
    return text;
}
double Json::real() const {
    if (kind != Kind::Number)
        bad("expected finite number");
    double d;
    auto r = std::from_chars(text.data(), text.data() + text.size(), d, std::chars_format::general);
    if (r.ec != std::errc{} || r.ptr != text.data() + text.size() || !std::isfinite(d))
        bad("nonfinite/unrepresentable number");
    return d;
}
std::uint64_t Json::uint64() const {
    if (kind != Kind::Number || text.empty() || text.find_first_not_of("0123456789") != std::string::npos)
        bad("expected uint64 decimal integer");
    std::uint64_t n;
    auto r = std::from_chars(text.data(), text.data() + text.size(), n);
    if (r.ec != std::errc{} || r.ptr != text.data() + text.size())
        bad("uint64 overflow");
    return n;
}
bool Json::bit() const {
    if (kind != Kind::Boolean)
        bad("expected boolean");
    return boolean;
}
Json parse(std::string_view s) {
    utf8(s);
    if (s.starts_with("\xef\xbb\xbf"))
        bad("BOM forbidden");
    return Reader(s).run();
}
std::string exact(double d) {
    if (!std::isfinite(d))
        bad("nonfinite number");
    if (d == 0)
        return std::signbit(d) ? "-0.0" : "0";
    char buf[64];
    auto r = std::to_chars(buf, buf + sizeof buf, d, std::chars_format::general, std::numeric_limits<double>::max_digits10);
    if (r.ec != std::errc{})
        bad("number formatting failed");
    return {buf, r.ptr};
}
std::string compact(const Json& j) {
    switch (j.kind) {
    case Json::Kind::String:
        return quote(j.text);
    case Json::Kind::Number:
        return j.text;
    case Json::Kind::Boolean:
        return j.boolean ? "true" : "false";
    case Json::Kind::Null:
        return "null";
    case Json::Kind::Array: {
        std::string s = "[";
        for (const auto& v : j.array) {
            if (s.size() > 1)
                s += ',';
            s += compact(v);
        }
        return s + ']';
    }
    case Json::Kind::Object: {
        std::string s = "{";
        for (const auto& [k, v] : j.object) {
            if (s.size() > 1)
                s += ',';
            s += quote(k) + ':' + compact(v);
        }
        return s + '}';
    }
    }
    bad("invalid JSON kind");
}
void keys(const Json& j, std::initializer_list<std::string_view> required,
          std::initializer_list<std::string_view> optional) {
    if (j.kind != Json::Kind::Object)
        bad("expected object");
    for (auto k : required)
        (void)j.at(k);
    for (const auto& [k, v] : j.object) {
        (void)v;
        if (std::find(required.begin(), required.end(), k) == required.end() &&
            std::find(optional.begin(), optional.end(), k) == optional.end())
            bad("unknown field: " + k);
    }
}
} // namespace vehicle::dynamic_io
