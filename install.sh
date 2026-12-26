#!/usr/bin/env bash
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m'

hr() {
  printf "${DIM}%s${NC}\n" "────────────────────────────────────────────────────────────"
}

banner() {
  clear 2>/dev/null || true
  printf "\n"
  printf "${CYAN}${BOLD}"
  cat <<'EOF'
   ██╗  ██╗███████╗███╗   ██╗ ██████╗ ███╗   ██╗
   ╚██╗██╔╝██╔════╝████╗  ██║██╔═══██╗████╗  ██║
    ╚███╔╝ █████╗  ██╔██╗ ██║██║   ██║██╔██╗ ██║
    ██╔██╗ ██╔══╝  ██║╚██╗██║██║   ██║██║╚██╗██║
   ██╔╝ ██╗███████╗██║ ╚████║╚██████╔╝██║ ╚████║
   ╚═╝  ╚═╝╚══════╝╚═╝  ╚═══╝ ╚═════╝ ╚═╝  ╚═══╝
EOF
  printf "${NC}"
  printf "${MAGENTA}          Small Model · Xenon 安装程序${NC}\n"
  printf "${DIM}          轻量级 Mock 模型服务 · 多协议 · Web 控制台${NC}\n"
  printf "\n"
  hr
}

step() {
  printf "\n${BLUE}${BOLD}▶ %s${NC}\n" "$1"
}

ok() {
  printf "${GREEN}  ✔ %s${NC}\n" "$1"
}

warn() {
  printf "${YELLOW}  ! %s${NC}\n" "$1"
}

err() {
  printf "${RED}  ✘ %s${NC}\n" "$1"
}

ask() {
  printf "${CYAN}  ➜ %s${NC} " "$1"
}

INSTALL_ROOT="$HOME/.local"
PROJECT_DIR="$INSTALL_ROOT/projects/small-model"
BIN_DIR="$INSTALL_ROOT/bin"
XENON_BIN="$BIN_DIR/xenon"
VENV_DIR="$PROJECT_DIR/.venv"

banner

printf "${BOLD}即将安装 Xenon 到：${NC}\n"
printf "  项目目录：${CYAN}%s${NC}\n" "$PROJECT_DIR"
printf "  可执行文件：${CYAN}%s${NC}\n" "$XENON_BIN"
printf "\n"

step "第 1 步 / 共 6 步：选择安装源"
printf "  ${GREEN}1)${NC} Gitee 镜像（国内推荐）\n"
printf "  ${GREEN}2)${NC} GitHub 源站\n"
printf "\n"
ask "请输入 1 或 2（默认 1）："
read -r SOURCE_CHOICE
SOURCE_CHOICE="${SOURCE_CHOICE:-1}"

if [ "$SOURCE_CHOICE" = "2" ]; then
  REPO_URL="https://github.com/xiaofangii2/small-model.git"
  SOURCE_NAME="GitHub 源站"
else
  REPO_URL="https://gitee.com/xiaofangii2/small-model.git"
  SOURCE_NAME="Gitee 镜像"
fi

ok "已选择：$SOURCE_NAME"
printf "  仓库地址：${DIM}%s${NC}\n" "$REPO_URL"

step "第 2 步 / 共 6 步：确认安装"
printf "  将执行：\n"
printf "    · 克隆仓库到 ${CYAN}%s${NC}\n" "$PROJECT_DIR"
printf "    · 创建虚拟环境并安装 Flask / pywebview\n"
printf "    · 安装 GUI 系统依赖（GTK/WebKit2）\n"
printf "    · 安装 ${CYAN}xenon${NC} 到 ${CYAN}%s${NC}\n" "$BIN_DIR"
printf "    · 将 ${CYAN}%s${NC} 加入 PATH\n" "$BIN_DIR"
printf "\n"
ask "确认安装？[y/N]："
read -r CONFIRM
case "$CONFIRM" in
  y|Y|yes|YES) ;;
  *) err "已取消安装"; exit 0 ;;
esac

step "第 3 步 / 共 6 步：克隆仓库"
mkdir -p "$INSTALL_ROOT/projects" "$BIN_DIR"

if [ -d "$PROJECT_DIR" ]; then
  warn "目录已存在：$PROJECT_DIR"
  ask "是否删除后重新克隆？[y/N]："
  read -r RECLONE
  case "$RECLONE" in
    y|Y|yes|YES)
      rm -rf "$PROJECT_DIR"
      ;;
    *)
      warn "保留现有目录，跳过克隆"
      ;;
  esac
fi

if [ ! -d "$PROJECT_DIR" ]; then
  printf "  ${DIM}正在克隆 %s ...${NC}\n" "$REPO_URL"
  if git clone "$REPO_URL" "$PROJECT_DIR"; then
    ok "克隆成功"
  else
    err "克隆失败，请检查网络或仓库地址"
    exit 1
  fi
else
  ok "使用现有目录"
fi

step "第 4 步 / 共 6 步：安装依赖"
printf "  检测系统环境...\n"

IS_TERMUX=0
IS_DEBIAN=0
IS_MAC=0
if [ -n "$PREFIX" ] && [ -d "/data/data/com.termux" ]; then
  IS_TERMUX=1
elif command -v apt-get >/dev/null 2>&1; then
  IS_DEBIAN=1
elif command -v brew >/dev/null 2>&1; then
  IS_MAC=1
fi

if [ "$IS_TERMUX" = "1" ]; then
  ok "检测到 Termux"
  pkg update -y || true
  pkg install -y python git
  pkg install -y python-pip || true
  pkg install -y python-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 2>/dev/null || true
elif [ "$IS_DEBIAN" = "1" ]; then
  ok "检测到 Debian/Ubuntu"
  if command -v sudo >/dev/null 2>&1; then SUDO="sudo"; else SUDO=""; fi
  $SUDO apt-get update -y || true
  $SUDO apt-get install -y python3 python3-venv python3-pip git \
    python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 \
    libcairo2-dev libgirepository1.0-dev pkg-config || true
  if ! dpkg -s gir1.2-webkit2-4.1 >/dev/null 2>&1; then
    $SUDO apt-get install -y gir1.2-webkit2-4.0 || true
  fi
elif [ "$IS_MAC" = "1" ]; then
  ok "检测到 macOS"
  brew install python git || true
else
  warn "未识别的系统，尝试仅安装 Python 依赖"
fi

printf "  创建虚拟环境...\n"
cd "$PROJECT_DIR"
if [ ! -d "$VENV_DIR" ]; then
  python3 -m venv "$VENV_DIR" --system-site-packages
fi
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
python -m pip install --upgrade pip
python -m pip install flask pywebview

if [ -f "$PROJECT_DIR/requirements.txt" ]; then
  python -m pip install -r "$PROJECT_DIR/requirements.txt"
fi

ok "Python 依赖安装完成"
printf "  虚拟环境：${DIM}%s${NC}\n" "$VENV_DIR"

step "第 5 步 / 共 6 步：配置 PATH"
SHELL_RC="$HOME/.profile"
if [ -n "$SHELL" ]; then
  if [[ "$SHELL" == *zsh ]]; then
    SHELL_RC="$HOME/.zshrc"
  elif [[ "$SHELL" == *bash ]]; then
    SHELL_RC="$HOME/.bashrc"
  fi
fi

PATH_LINE="export PATH=\"$BIN_DIR:\$PATH\""
if [ -f "$SHELL_RC" ] && grep -Fq "$BIN_DIR" "$SHELL_RC"; then
  ok "PATH 已包含 $BIN_DIR"
else
  printf "\n# Xenon\n%s\n" "$PATH_LINE" >> "$SHELL_RC"
  ok "已写入 $SHELL_RC"
fi

export PATH="$BIN_DIR:$PATH"

step "第 6 步 / 共 6 步：安装 xenon 命令"
SRC_XENON="$PROJECT_DIR/xenon"

if [ ! -f "$SRC_XENON" ]; then
  err "仓库中未找到 xenon 文件：$SRC_XENON"
  exit 1
fi

cp "$SRC_XENON" "$XENON_BIN"
chmod +x "$XENON_BIN"
ok "已移动 xenon 到 $XENON_BIN"

printf "\n"
hr
printf "${GREEN}${BOLD}  安装完成！${NC}\n"
printf "\n"
printf "  使用方式：\n"
printf "    ${CYAN}xenon start${NC}          启动服务\n"
printf "    ${CYAN}xenon start -web${NC}     Web 控制台\n"
printf "    ${CYAN}xenon start -gui${NC}     桌面窗口\n"
printf "    ${CYAN}xenon stop${NC}           停止服务\n"
printf "    ${CYAN}xenon -help${NC}          查看帮助\n"
printf "\n"
printf "  ${YELLOW}提示：请重新打开终端或执行 source %s 使 PATH 生效${NC}\n" "$SHELL_RC"
printf "  ${YELLOW}提示：xenon 已自动使用 $VENV_DIR 里的 Python${NC}\n"
printf "\n"
hr
printf "\n"