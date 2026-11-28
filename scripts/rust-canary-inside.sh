#!/usr/bin/env bash
# Run inside a Fedora container. Tests building the bcachefs kernel module with
# Rust enabled via upstream's vendored kernel Rust stack (Makefile.rust.vendor),
# which does not require CONFIG_RUST or .rlib/.rmeta artifacts in kernel-devel.
set -euo pipefail
cd /work

flavor=${KERNEL_FLAVOR:-mainline}
case $flavor in
  mainline)
    devel=kernel-devel
    ;;
  longterm)
    devel=kernel-longterm-devel
    dnf install -y --setopt=install_weak_deps=False dnf-plugins-core jq
    chroot="fedora-$(rpm -E %fedora)-$(uname -m)"
    project=$(curl -fsSL --retry 3 \
      "https://copr.fedorainfracloud.org/api_3/project/list?ownername=kwizart&limit=1000" \
      | jq -r --arg chroot "$chroot" '.items[]
          | select((.name | test("^kernel-longterm-[0-9]+\\.[0-9]+$")) and (.chroot_repos | has($chroot)))
          | .name' \
      | sort -V | tail -1)
    [[ -n $project ]] || { echo "No kwizart/kernel-longterm-X.Y COPR for ${chroot}" >&2; exit 1; }
    echo "Using kwizart/${project}"
    dnf copr enable -y "kwizart/${project}"
    ;;
  *)
    echo "unknown KERNEL_FLAVOR ${flavor}" >&2
    exit 2
    ;;
esac

dnf install -y --setopt=install_weak_deps=False \
  "$devel" gcc make elfutils-libelf-devel openssl-devel zstd curl xz findutils \
  binutils kmod rust rust-src bindgen-cli clang-libs

kdir=$(find /usr/src/kernels -mindepth 1 -maxdepth 1 | sort -V | tail -1)
echo "Kernel tree: ${kdir}"
grep -E '^CONFIG_(RUST|RUSTC_VERSION_TEXT|FINEIBT|RANDSTRUCT|CFI)' "$kdir/.config" || echo "No matching CONFIG_* flags"
echo "rustc: $(rustc --version)"
echo "bindgen: $(bindgen --version)"
echo "rustc_cfg present: $([[ -r "$kdir/include/generated/rustc_cfg" ]] && echo yes || echo no)"
echo "generate_rust_target.rs present: $([[ -r "$kdir/scripts/generate_rust_target.rs" ]] && echo yes || echo no)"
artifacts=$(find "$kdir" \( -name '*.rmeta' -o -name '*.rlib' \) | wc -l)
echo "Kernel Rust artifacts (.rlib/.rmeta) in ${devel}: ${artifacts}"

ver=$(awk '/^Version:/{print $2; exit}' packaging/bcachefs-kmod.spec)
work=$(mktemp -d)
curl -fL --retry 3 -A 'akmod-bcachefs' -o "$work/tools.tar.zst" \
  "https://evilpiepirate.org/bcachefs-tools/bcachefs-tools-${ver}.tar.zst"
tar -C "$work" --zstd -xf "$work/tools.tar.zst"
cd "$work/bcachefs-tools-${ver}"

printf '#!/bin/sh\nexit 1\n' > fs/scripts/fetch-module.sh
chmod 0755 fs/scripts/fetch-module.sh
make install_dkms VERSION="v${ver}" DKMSDIR="$PWD/module"
if [[ -f module/src/fs/bcachefs/vfs/fs.h ]] && \
   grep -q 'inode_state_read(' "$kdir/include/linux/fs.h" 2>/dev/null; then
  sed -i 's/#if LINUX_VERSION_CODE < KERNEL_VERSION(6,19,0)/#if 0/' \
    module/src/fs/bcachefs/vfs/fs.h
fi
make -j"${JOBS:-2}" -C "$kdir" M="$PWD/module" BCACHEFS_RUST=1 BCACHEFS_RUST_VENDOR=1 modules

ko=$(find "$PWD/module" -name 'bcachefs.ko' | head -1)
[[ -n $ko ]] || { echo "Rust build produced no bcachefs.ko" >&2; exit 1; }
modinfo "$ko"
rust_syms=$(nm "$ko" | grep -c '_RNv' || true)
echo "Rust v0 mangled symbols in bcachefs.ko: ${rust_syms}"
if [[ $rust_syms -eq 0 ]]; then
  echo "bcachefs.ko contains no Rust symbols; build silently fell back to C-only" >&2
  exit 1
fi
echo "Rust canary passed for ${ver} on Fedora $(rpm -E %fedora) ${flavor} (${kdir##*/})"
