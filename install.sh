#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/zfchial/anicli-id.git"
REPO_TAR_URL="https://github.com/zfchial/anicli-id/archive/refs/heads/main.tar.gz"
INSTALL_DIR="${ANICLI_INSTALL_DIR:-$HOME/.local/share/anicli-id}"
BIN_DIR="$HOME/.local/bin"

echo "==> anicli-id installer (Linux & macOS)"
echo

OS="$(uname -s)"

# Ensure Homebrew is in PATH on macOS if installed
if [ "$OS" = "Darwin" ]; then
  if [ -x /opt/homebrew/bin/brew ]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
  elif [ -x /usr/local/bin/brew ]; then
    eval "$(/usr/local/bin/brew shellenv)"
  fi
fi

run_sudo() {
  if [ "$(id -u)" -eq 0 ]; then
    "$@"
  elif command -v sudo >/dev/null 2>&1; then
    sudo "$@"
  else
    echo "[ERROR] Butuh akses root/sudo untuk menjalankan: $*"
    return 1
  fi
}

install_system_deps() {
  local need_python=0 need_git=0 need_mpv=0
  command -v python3 >/dev/null 2>&1 || need_python=1
  command -v git >/dev/null 2>&1 || need_git=1
  command -v mpv >/dev/null 2>&1 || need_mpv=1

  # Also check python3-venv on Debian/Ubuntu
  local need_venv=0
  if [ "$need_python" -eq 0 ]; then
    python3 -m venv --help >/dev/null 2>&1 || need_venv=1
  else
    need_venv=1
  fi

  if [ "$need_python" -eq 0 ] && [ "$need_venv" -eq 0 ] && [ "$need_git" -eq 0 ] && [ "$need_mpv" -eq 0 ]; then
    echo "[1/4] Dependencies (python3, venv, git, mpv) sudah tersedia."
    return 0
  fi

  echo "[1/4] Memasang dependencies yang belum ada..."

  if [ "$OS" = "Darwin" ]; then
    if ! command -v brew >/dev/null 2>&1; then
      echo "[ERROR] Homebrew belum terpasang di macOS."
      echo "        Pasang Homebrew dulu: /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
      echo "        Lalu jalankan ulang script ini."
      exit 1
    fi
    local pkgs=()
    [ "$need_python" -eq 1 ] && pkgs+=(python@3.12)
    [ "$need_git" -eq 1 ] && pkgs+=(git)
    [ "$need_mpv" -eq 1 ] && pkgs+=(mpv)
    if [ "${#pkgs[@]}" -gt 0 ]; then
      brew install "${pkgs[@]}"
    fi
  elif command -v apt-get >/dev/null 2>&1; then
    local pkgs=()
    [ "$need_python" -eq 1 ] && pkgs+=(python3)
    [ "$need_venv" -eq 1 ] && pkgs+=(python3-venv)
    [ "$need_git" -eq 1 ] && pkgs+=(git)
    [ "$need_mpv" -eq 1 ] && pkgs+=(mpv)
    if [ "${#pkgs[@]}" -gt 0 ]; then
      run_sudo apt-get update -qq
      run_sudo apt-get install -y "${pkgs[@]}"
    fi
  elif command -v pacman >/dev/null 2>&1; then
    local pkgs=()
    [ "$need_python" -eq 1 ] && pkgs+=(python)
    [ "$need_git" -eq 1 ] && pkgs+=(git)
    [ "$need_mpv" -eq 1 ] && pkgs+=(mpv)
    if [ "${#pkgs[@]}" -gt 0 ]; then
      run_sudo pacman -Sy --noconfirm --needed "${pkgs[@]}"
    fi
  elif command -v dnf >/dev/null 2>&1; then
    local pkgs=()
    [ "$need_python" -eq 1 ] && pkgs+=(python3)
    [ "$need_git" -eq 1 ] && pkgs+=(git)
    [ "$need_mpv" -eq 1 ] && pkgs+=(mpv)
    if [ "${#pkgs[@]}" -gt 0 ]; then
      run_sudo dnf install -y "${pkgs[@]}"
    fi
  elif command -v zypper >/dev/null 2>&1; then
    local pkgs=()
    [ "$need_python" -eq 1 ] && pkgs+=(python3)
    [ "$need_git" -eq 1 ] && pkgs+=(git)
    [ "$need_mpv" -eq 1 ] && pkgs+=(mpv)
    if [ "${#pkgs[@]}" -gt 0 ]; then
      run_sudo zypper --non-interactive install "${pkgs[@]}"
    fi
  elif command -v apk >/dev/null 2>&1; then
    local pkgs=()
    [ "$need_python" -eq 1 ] && pkgs+=(python3 py3-pip)
    [ "$need_git" -eq 1 ] && pkgs+=(git)
    [ "$need_mpv" -eq 1 ] && pkgs+=(mpv)
    if [ "${#pkgs[@]}" -gt 0 ]; then
      run_sudo apk add --no-cache "${pkgs[@]}"
    fi
  else
    echo "[WARN] Package manager tidak dikenali. Pastikan python3 (3.9+), git, dan mpv sudah terpasang."
  fi
}

install_system_deps

# Verify Python 3.9+
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 tidak ditemukan."
  exit 1
fi
if ! python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)"; then
  echo "[ERROR] Butuh Python 3.9 atau lebih baru. Versi saat ini: $(python3 --version)"
  exit 1
fi

update_via_tarball() {
  local tmp_dir
  tmp_dir="$(mktemp -d)"
  curl -fsSL "$REPO_TAR_URL" -o "$tmp_dir/anicli-id.tar.gz"
  tar -xzf "$tmp_dir/anicli-id.tar.gz" -C "$tmp_dir"
  mkdir -p "$INSTALL_DIR"
  cp -R "$tmp_dir/anicli-id-main/." "$INSTALL_DIR/"
  rm -rf "$tmp_dir"
}

echo "[2/4] Mengunduh / memperbarui source ke $INSTALL_DIR..."
mkdir -p "$(dirname "$INSTALL_DIR")"
if [ -d "$INSTALL_DIR/.git" ] && command -v git >/dev/null 2>&1; then
  echo "      Instalasi lama ditemukan — memperbarui ke versi terbaru..."
  if ! (git -C "$INSTALL_DIR" fetch origin main --depth 1 && git -C "$INSTALL_DIR" reset --hard origin/main); then
    echo "      Git update gagal, fallback ke arsip GitHub..."
    update_via_tarball
  fi
elif [ -f "$INSTALL_DIR/pyproject.toml" ]; then
  echo "      Instalasi lama ditemukan — memperbarui source..."
  update_via_tarball
elif command -v git >/dev/null 2>&1; then
  rm -rf "$INSTALL_DIR"
  git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
else
  update_via_tarball
fi

echo "[3/4] Menyiapkan / memperbarui virtual environment & paket Python..."
VENV_DIR="$INSTALL_DIR/.venv"
if [ ! -x "$VENV_DIR/bin/python" ]; then
  python3 -m venv "$VENV_DIR"
fi
"$VENV_DIR/bin/python" -m pip install --upgrade pip --quiet
"$VENV_DIR/bin/python" -m pip install --upgrade -e "$INSTALL_DIR" --quiet
"$VENV_DIR/bin/python" -m pip install --upgrade yt-dlp --quiet || true

echo "[4/4] Membuat command anicli-id di $BIN_DIR..."
mkdir -p "$BIN_DIR"
ln -sf "$VENV_DIR/bin/anicli-id" "$BIN_DIR/anicli-id"

# Ensure ~/.local/bin is in PATH
path_updated=0
case ":${PATH}:" in
  *":$BIN_DIR:"*) ;;
  *)
    shell_rc=""
    if [ -n "${ZSH_VERSION:-}" ] || [ "${SHELL:-}" = "/bin/zsh" ] || [ "$OS" = "Darwin" ]; then
      shell_rc="$HOME/.zshrc"
    elif [ -f "$HOME/.bashrc" ]; then
      shell_rc="$HOME/.bashrc"
    else
      shell_rc="$HOME/.profile"
    fi
    if [ -n "$shell_rc" ] && ! grep -q '\.local/bin' "$shell_rc" 2>/dev/null; then
      printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$shell_rc"
      path_updated=1
    fi
    ;;
esac

echo
"$BIN_DIR/anicli-id" --version
echo "Selesai! Jalankan perintah: anicli-id"
echo "Tips: Untuk update di masa depan, cukup jalankan 'anicli-id --update' atau jalankan ulang script ini."
if [ "$path_updated" -eq 1 ]; then
  echo "Catatan: Buka ulang terminal (atau jalankan: export PATH=\"\$HOME/.local/bin:\$PATH\") agar perintah 'anicli-id' langsung dikenali."
fi
