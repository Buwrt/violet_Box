#!/usr/bin/env bash
# 把本次改动推到 https://github.com/Buwrt/violet_Box.git
#
# 凭据安全约定：
#   * token 只从交互式输入 / 环境变量读取，绝不写进 remote URL、.git/config、
#     任何文件、日志或本脚本；
#   * push 通过 GIT_CONFIG_* 环境变量临时注入 http.extraHeader，进程结束即消失；
#   * 全程不 set -x、不回显 token。
set -euo pipefail

REPO_URL="https://github.com/Buwrt/violet_Box.git"
BRANCH="main"
HERE="$(cd "$(dirname "$0")" && pwd)"

if [[ -z "${GITHUB_TOKEN:-}" ]]; then
  read -rsp "GitHub token（输入不回显，建议使用只授本仓库 Contents 的细粒度 PAT）: " GITHUB_TOKEN
  echo
  export GITHUB_TOKEN
fi

work="${VIOLET_WORKDIR:-$(mktemp -d)}"
echo "==> 工作目录：$work"
if [[ ! -d "$work/.git" ]]; then
  git clone --depth 1 "$REPO_URL" "$work"
fi
cd "$work"
git config user.name  "${GIT_AUTHOR_NAME:-violetbox-bot}"
git config user.email "${GIT_AUTHOR_EMAIL:-bot@users.noreply.github.com}"

# 先判断当前工作树是否已经是扩充版。推上去之后的仓库再跑本脚本会走短路，
# 不会重复 apply、也不会 cp 到自身（同路径 cp 会直接报错中断脚本）。
COUNT="$(python3 -c "import json;print(len(json.load(open('app/src/main/assets/module_repo.json',encoding='utf-8'))['modules']))" 2>/dev/null || echo 0)"
BUNDLE="$HERE/violet_box_expanded.bundle"
PATCH="$HERE/patches/0001-expand-module-catalog.patch"

if [[ "$COUNT" -ge 3896 ]]; then
  echo "==> 当前已是扩充版（$COUNT 条），跳过应用改动"
  PUSH_REF="$BRANCH"
elif [[ -f "$BUNDLE" ]]; then
  echo "==> 从 bundle 引入本地扩充 commit（父提交 5aa493c，与仓库 main 对齐）"
  git fetch "$BUNDLE" HEAD:refs/heads/expanded-catalog
  PUSH_REF="expanded-catalog:$BRANCH"
elif [[ -f "$PATCH" ]] && git apply --check "$PATCH" 2>/dev/null; then
  echo "==> 应用 patch"
  git apply "$PATCH"
  if [[ -n "$(git status --porcelain)" ]]; then
    git add -A
    git commit -m "catalog: 扩充模块清单 3821 -> 3896（zip +41 / lsp +31 / kpm +3）" \
               -m "逐条核验真实 release 产物，排除格机/破坏性项目；附扩充器与逐条报告"
  fi
  PUSH_REF="$BRANCH"
else
  echo "✗ 当前不是扩充版，也找不到 bundle / 可用 patch。" >&2
  echo "  请把交付包里的 violet_box_expanded.bundle 放到本脚本同目录再运行。" >&2
  exit 1
fi

echo "==> push 到 $BRANCH"
b64=$(printf 'x-access-token:%s' "$GITHUB_TOKEN" | base64 | tr -d '\n')
export GIT_CONFIG_COUNT=1
export GIT_CONFIG_KEY_0="http.extraHeader"
export GIT_CONFIG_VALUE_0="Authorization: Basic $b64"
git push origin "$PUSH_REF"
unset GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0 b64 GITHUB_TOKEN PUSH_REF

echo "==> 完成。origin 仍是 $REPO_URL（凭据未写入 remote）"
echo
echo "可选：编译并发布 APK"
echo "  ./build_apk.sh"
echo "  gh release create <tag> ./VioletBox-expanded-debug.apk --notes '扩充版模块清单'"
