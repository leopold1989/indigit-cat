# Source Han Sans SC / 思源黑体

Bundled unmodified, full language-specific variable TrueType font (not a project-generated subset).

- Upstream: [Adobe Source Han Sans](https://github.com/adobe-fonts/source-han-sans)
- Release: [2.005R](https://github.com/adobe-fonts/source-han-sans/releases/tag/2.005R)
- Pinned commit: `6c709ca72d3d7c46ab42ebecc1a26e7d69595a37`
- Original path: `Variable/TTF/SourceHanSansSC-VF.ttf`
- [Original font download](https://raw.githubusercontent.com/adobe-fonts/source-han-sans/6c709ca72d3d7c46ab42ebecc1a26e7d69595a37/Variable/TTF/SourceHanSansSC-VF.ttf)
- Size: 36,035,552 bytes (below GitHub's per-file limit)
- Font SHA-256: `68f866374d8ff04d2103c5b2907f1cab2dbec91ac0fb6ad0b801c6db0c1faa80`
- License: SIL Open Font License 1.1; copyright and Reserved Font Name notice preserved verbatim in [LICENSE.txt](LICENSE.txt).
- [Original license download](https://raw.githubusercontent.com/adobe-fonts/source-han-sans/6c709ca72d3d7c46ab42ebecc1a26e7d69595a37/LICENSE.txt)
- License SHA-256: `fcac737e761ec63dbfbdce11030a1780161920d80315edba9c8beff1c2bac5a2`

The application embeds the font at `:/fonts/SourceHanSansSC-VF.ttf` and registers it through Qt `QFontDatabase::addApplicationFont` at startup. No system installation, font download, conversion, subsetting, or font build tool is required at build/runtime. Qt reads the family from the loaded font; the normal body size is 11 pt. Weights distinguish emphasis. This choice carries no medical eye-protection claim.

Every distributed application package must include this README and the complete LICENSE.txt as user-readable files, for example under `share/licenses/indigit-cat/SourceHanSans/`. Embedding a font does not remove this license obligation. Keep the font under OFL; the font license does not change the application's own license.

To reproduce acquisition with existing PowerShell, use `Invoke-WebRequest -UseBasicParsing <pinned-download-URL> -OutFile <destination>` for each of the two upstream files, then `Get-FileHash -Algorithm SHA256 <destination>`. Match the exact hashes above before replacing the bundled originals. The font must not be regenerated or silently replaced by another version.
