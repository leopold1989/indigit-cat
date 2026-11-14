# 本轮命令（2026-11-14，本地 Mac）

工作目录：`/Users/wuray/.codex/worktrees/issue29-full-format/project`。
认领 main / 分支基点：`4c38647c05bea0599fcf2f4d652aea68a111d839`。
分支：`codex/issue-29-full-format`。

```sh
CMAKE=/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin/cmake
CTEST=/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin/ctest
FMT=/private/tmp/issue14-format-20261113/tool/clang_format/data/bin/clang-format
"$CMAKE" -S . -B build-format-macos -G Ninja -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=OFF -DCMAKE_MAKE_PROGRAM=/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin/ninja -DCMAKE_CXX_COMPILER=/usr/bin/clang++ -DCLANG_FORMAT_EXE="$FMT"
"$CMAKE" --build build-format-macos --target format-check
# 从上述诊断提取42个路径，与历史 after.log.gz 的36个路径核对。
# 对 inventory.json 中每个路径，以 git show HEAD:<path> 的原始字节为输入：
# subprocess.check_output([FMT, '--assume-filename='+absolute_path], input=original)
# 将输出再次输入相同命令。第二遍后再格式化必须字节相同。
"$CMAKE" --build build-format-macos --target format-check
"$CMAKE" --build build-format-macos --parallel 6
"$CMAKE" --build build-format-macos --parallel 6
"$CTEST" --test-dir build-format-macos -L '^fast$' --output-on-failure -j 6
git diff --check
```

日志映射：configure.log、before.log（预期退出1）、intermediate-after.log（首次格式过程在幂等性检查处停止后的退出1）、after.log（最终格式检查）、build.log（过程中首次构建）、final-build.log（所有格式写入结束后的构建）、fast-tests.log。日志末尾记录实际退出码；提交版长日志以 gzip 无损保存。

`wheel_contact.cpp` 第一遍重排 `WC_FIELD` 宏，第二遍只在 `fields {{` 增加空格；第三遍验证稳定。没有手工调整格式策略。第一次严格比较含注释 token 时发现格式器将 `// namespace` 补为 `// namespace prototype_session_test`，随后将注释差异单列；没有删除或修改测试断言。

42个文件逐一用以下命令，对 main 原始字节及最终字节分别从 stdin 输入：

```sh
/usr/bin/clang++ -std=c++20 -x c++ -Xclang -dump-raw-tokens -fsyntax-only -
```

比较规则：按 `Loc=<...>` 分隔原始词法记录；仅删除 `unknown` 且拼写全为空白的记录、位置和空白标记；逐项比较其余 token 的类别和完整拼写（包含字符串字面量）；注释另行逐条比较并记录差异。结果及 token SHA-256 在 token-comparison.json。原始词法比较不展开 include，不是全程序语义等价证明。宏 `WC_FIELD(n)` 的续行经人工对比：形参、字符串化 `#n`、成员地址及调用均保留。唯一位置敏感标识符是 tire_tests.cpp 的 `__FILE__`，该文件只改成员指针旁空格，文件路径/定位逻辑不变；没有 `__LINE__` 或 source_location。

PR32 六个重叠文件以 `git show d2b0f6756b6d33acea1811a467dd479b95e6be0a:<path>` 和最终字节比较；全部一致。详见 pr32-overlap.json。

本次无 Qt 构建；未执行7项 long、性能门、打包或科学验证。未修改 CMake、.clang-format、GitHub Actions、测试注册、测试断言/容差、Qt/C++ 参考实现或产品逻辑。
