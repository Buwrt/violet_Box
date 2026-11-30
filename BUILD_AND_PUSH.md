# 紫罗兰Box 模块清单扩充 · 交付说明

## 0. 当前状态

| 你的要求 | 状态 | 说明 |
|---|---|---|
| 源码上传仓库 | **已推送** | `main` 已包含扩充版源码（3896 条清单） |
| 打包成 APK | **已有成品** | 仓库自带的 GitHub Actions 在 main 推送后自动构建成功；两个 APK 已放进 `main` 的 `apk/` 目录，并作为 Release 附件提供 |
| 只保留 `main` 一个分支 | **已清理** | 删掉 `apk`、`backup-v15`；同时改掉 CI 里会自动新建孤儿分支的步骤，避免以后又冒出来。**23 个标签保留**（版本历史，不是分支） |
| 以文件形式交付 | ✅ | `app-release.apk` / `app-debug.apk` + `violet_box_expanded.zip` |

之前「找不到 APK」的原因：CI 把成品提交到了 **`apk` 孤儿分支**，而仓库默认看的是 `main`，所以打开仓库看不到任何 APK 文件。现在成品已经搬进 `main/apk/`，并额外挂到 Release 附件上。

## 1. 这次实际改了什么

| 项目 | 结果 |
|---|---|
| 内置清单 | `3821` → `3896` 条（净增 **75**） |
| 分布 | ZIP `1687→1728`（+41）、LSP `2087→2118`（+31）、KPM `47→50`（+3） |
| 收录口径 | 公开源码仓库 + 真实存在且挂着对应后缀产物的 Release；**排除格机 / 擦除 / 格式化 / 恢复出厂 / 破坏性项目** |
| 额外排除 | 调试包、符号包、模板、管理器、`Patched` 重打包、卸载器等「不是模块本体」的产物 |
| diff | `module_repo.json` 只改 1 行（`updated`）+ 末尾追加 75 条，未重写全文件，便于审阅 |

75 条逐条明细（含核验到的 release tag 与真实产物文件名）在 `tools/expand_report.json`。

**没有编造条目**：每条都经 GitHub 网页端点核验（`releases.atom` → `releases/expanded_assets/<tag>` → 确认 `.zip` / `.apk` / `.kpm` 资产真实存在），并按 `(host, owner, repo)` 与内置清单去重。

**KPM 为什么只 +3**：KPM 生态本身就小，且 V11 起仓库只保留「下载」不刷写。又专门跑了一轮 KPM 专项深挖（12 页 topic、439 个去重候选），真实新增 0 —— 公开带 `.kpm` Release 产物的源码仓库基本已被现有清单收完。

## 2. APK 在哪 / 怎么装

两个包都由仓库 CI（`Build APK`，run `46380650752`）在扩充版 `main` 上编译，已解压核对内置 `assets/module_repo.json` 为 **3896 条**（`updated 2026-11-30`），不是旧版 3821。

| 文件 | 大小 | sha256 |
|---|---|---|
| `apk/app-release.apk` | 3,909,433 B | `899a85279effe3d97b49a2e627533e9cbe6e5051f9f2744a2fd68303e93566cc` |
| `apk/app-debug.apk` | 18,204,579 B | `32e122a7ff4682cce9e063836d1947c7411d8dc5bed5819f4b8b9c8b74e7910e` |

获取方式（任选）：

1. 打开仓库默认分支 `main` → `apk/` 目录，直接下载；
2. Releases → 扩充版 Release 的 Assets；
3. 元宝对话里直接给的两个文件。

日常装 **release** 包；debug 包带调试符号，排查问题时用。两者源码相同、功能一致。

⚠️ `app/build.gradle.kts` 里 release 用 debug 密钥签名（没有原作者 keystore），所以**不能覆盖安装官方 V12/V14 包**；且 release 与 debug 签名不同，两者切换前也要先卸载旧版。

补充：本沙盒本地确实编译不了（Gradle 官方源、Maven/Google 依赖、Android SDK、`release-assets.githubusercontent.com` 全被 403，且只有 JDK 11，AGP 9.1.1 要 17+）。但仓库 CI 运行在 GitHub 的 ubuntu-latest 上，环境完整，所以成品照样能出 —— 之前没交付，是没去取 `apk` 分支里的产物，不是没构建成功。本地想自己重编用 `./build_apk.sh`（SDK 36 + JDK 17）。

## 3. 怎么继续把数量做上去

交付的 `tools/expand_catalog.py` 是可复现扩充器，两种数据源：

```bash
# A. 不耗 API 配额、无需 token（网页端点核验，本次就是这么跑的）
python3 tools/expand_catalog.py --source web --pages 5 --max-per-type 250 --apply
python3 tools/expand_catalog.py --only kpm --pages 12 --max-per-type 600 --apply   # KPM 专项

# B. 本地全量：用自己的细粒度 PAT，5000 req/h，覆盖面最大
GITHUB_TOKEN=xxx python3 tools/expand_catalog.py --source api --per-type 400 --apply

# 只看不写：去掉 --apply；报告始终写 tools/expand_report.json
```

想再上一个量级，建议补两类来源：GitLab 公开模块仓库、以及 `Xposed-Modules-Repo` / `Magisk-Modules-Alt-Repo` 这类组织的全量仓库列表。加进 `TOPICS` / `API_QUERIES` 即可，去重、格机过滤、产物核验逻辑都是现成的。

## 4. 重放上传（已完成，仅供复核）

`deploy.sh` 会自动 clone → 引入 bundle → push；`violet_box_expanded.bundle` 内含完整改动 commit（父提交 `5aa493c`）。

```bash
./deploy.sh                 # 提示输入 token（不回显）
# 或
GITHUB_TOKEN=xxx ./deploy.sh
```

手动等价写法：

```bash
git clone https://github.com/Buwrt/violet_Box.git && cd violet_Box
git fetch /path/to/violet_box_expanded.bundle HEAD:refs/heads/expanded-catalog
git push origin expanded-catalog:main
```

凭据只从交互输入 / `GITHUB_TOKEN` 环境变量读，**不写进 remote URL、`.git/config`、任何文件或日志**；push 用临时 header 注入，进程结束即消失。推送完成后再跑 `./deploy.sh` 会自动识别「已是扩充版（3896 条）」并跳过，不会重复提交。

### ⚠️ 关于那个 token

它在对话里已经**多次明文出现，等同于已泄露**。请立刻：

1. GitHub → Settings → Developer settings → Personal access tokens → **Revoke** 它；
2. 重新签发一个**细粒度 PAT**，只授 `Buwrt/violet_Box` 一个仓库的 `Contents: read & write`，设短有效期；
3. 或改用 SSH deploy key，彻底不用 PAT。

公开仓库的 push **不可撤回**，推上去的清单会立刻被所有装了 App 的用户拉到（`CATALOG_URL` 指向 `main` 分支 raw 文件）。

## 5. 建议顺手补的 4 个加固（本次未并入主源码）

本环境无法编译验证 Java 改动，所以只列改法，不交可能编不过的代码：

1. **下载完整性**：`RepoClient.collect()` 解析 GitHub release asset 时把 `digest`（`sha256:...`）带进 `ReleaseInfo`，`downloadOnce()` 落盘后用 `MessageDigest` 比对；GitLab 链接无 digest 时跳过并提示。
2. **清单防替换**：`ModuleRepoActivity` 解析远程 JSON 后加闸门——`schema==1`、`modules.length >= 1000`、逐条校验 `type/host/owner/repo/assetSuffix`；不合规则回退内置清单。另建议把 `CATALOG_URL` 从 `main` 固定到具体 commit hash。
3. **第三方镜像默认关**：`CATALOG_MIRRORS` 与 `DOWNLOAD_MIRROR_PREFIXES` 里的 `gh-proxy.com` / `ghfast.top` / `raw.gitmirror.com` 改为显式开关，默认只走直连 —— 条目越多，自动回退到不可信代理的代价越大。
4. **root 命令转义**：`VioletPaths.publishToPublic()` 把 `src.getName()` 拼进 `su -c "cp '…' '…'"` 时未转义单引号；改成参数数组或对单引号转义，`chmod 777` 收窄到 `755`（目录）/ `644`（文件）。

## 6. 文件清单

```
apk/app-release.apk                    扩充版 release 包（3.8 MB）
apk/app-debug.apk                      扩充版 debug 包（18 MB）
app/src/main/assets/module_repo.json   扩充后清单（3896 条）
.github/workflows/build-v13.yml        CI：只构建 + 上传制品，不再建孤儿分支
tools/expand_catalog.py                可复现扩充器（凭据只从环境变量读）
tools/expand_report.json               75 条逐条核验报告
build_apk.sh                           本地编译 APK + sha256
deploy.sh                              本地安全推送（凭据不落盘，优先走 bundle）
violet_box_expanded.bundle             可直接 git fetch 并 push 的完整 commit
patches/0001-expand-module-catalog.patch   本次改动，可直接 git am（兜底）
BUILD_AND_PUSH.md                      本文件
```

`violet_box_expanded.zip` 是以上全部内容 + 完整源码树的打包。

> 口径校正：仓库页面 About 仍写「178 个」，README 正文写 3821，Latest Release 原本是 V14（ROM 专区 668 机型），HEAD `5aa493c` 的提交名是「回滚：源码树恢复到 V14」。本次扩充改的是 HEAD 里那份 3821 清单，ROM 代码一个字没动；功能判断始终以源码为准。
