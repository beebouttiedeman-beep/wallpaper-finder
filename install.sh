#!/usr/bin/env bash
set -euo pipefail

# 一键安装 wallpaper-finder 技能到本地 AI Agent 技能目录（macOS / Linux）
# 用法:
#   bash install.sh
#   bash install.sh --target claude
#   bash install.sh --target all --doctor

TARGET="agents"
RUN_DOCTOR=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      TARGET="${2:-agents}"
      shift 2
      ;;
    --doctor)
      RUN_DOCTOR=1
      shift
      ;;
    *)
      echo "未知参数: $1" >&2
      exit 1
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

install_to() {
  local dest="$1"
  echo "正在安装 wallpaper-finder 到: ${dest}"
  mkdir -p "${dest}/scripts" "${dest}/references"
  cp -f "${SCRIPT_DIR}/SKILL.md" "${dest}/SKILL.md"
  cp -f "${SCRIPT_DIR}/scripts/we_finder.py" "${dest}/scripts/we_finder.py"
  cp -f "${SCRIPT_DIR}/references/troubleshooting.md" "${dest}/references/troubleshooting.md"
}

INSTALLED_DIRS=()
if [[ "${TARGET}" == "agents" || "${TARGET}" == "all" ]]; then
  install_to "${HOME}/.agents/skills/wallpaper-finder"
  INSTALLED_DIRS+=("${HOME}/.agents/skills/wallpaper-finder")
fi
if [[ "${TARGET}" == "claude" || "${TARGET}" == "all" ]]; then
  install_to "${HOME}/.claude/skills/wallpaper-finder"
  INSTALLED_DIRS+=("${HOME}/.claude/skills/wallpaper-finder")
fi

if [[ ${#INSTALLED_DIRS[@]} -eq 0 ]]; then
  echo "无效的 --target 取值（可选: agents | claude | all）: ${TARGET}" >&2
  exit 1
fi

PY_BIN="$(command -v python3 || command -v python || true)"
if [[ -z "${PY_BIN}" ]]; then
  echo "警告: 未检测到 Python 3，请先安装 Python 3.10+ 与 Pillow。" >&2
  exit 0
fi

if "${PY_BIN}" -c "import PIL; print('Pillow OK:', PIL.__version__)" 2>/dev/null; then
  echo "安装完成！现在可以直接向 AI 发送壁纸截图并说“帮我找一下这张壁纸”。"
  if [[ "${RUN_DOCTOR}" -eq 1 ]]; then
    "${PY_BIN}" "${INSTALLED_DIRS[0]}/scripts/we_finder.py" doctor
  fi
else
  echo "提示: 未检测到 Pillow，请执行: ${PY_BIN} -m pip install Pillow"
fi
