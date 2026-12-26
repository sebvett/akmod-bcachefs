%global buildforkernels akmod
%global debug_package %{nil}

# Upstream dkms.conf.in sets BUILD_EXCLUSIVE_KERNEL_MIN=6.16.
%global min_kver 6.16

Name:           bcachefs-kmod
Version:        1.40.2
Release:        1%{?dist}
Summary:        Bcachefs filesystem kernel module
License:        GPL-2.0-only
URL:            https://github.com/koverstreet/bcachefs-tools

# The vendored release tarball: bcachefs is written in Rust since 1.40, and
# this one carries the crates, so neither COPR nor akmods needs the network.
Source0:        https://evilpiepirate.org/bcachefs-tools/bcachefs-tools-vendored-%{version}.tar.zst

BuildRequires:  gcc
BuildRequires:  make
BuildRequires:  zstd
BuildRequires:  elfutils-libelf-devel
BuildRequires:  openssl-devel
BuildRequires:  kmodtool
# rust-src is for bcachefs's own copy of the kernel's Rust support, used on
# kernels whose own can't be. clang-devel has the libclang that bindgen loads.
BuildRequires:  cargo
BuildRequires:  rust >= 1.89
BuildRequires:  rust-src
BuildRequires:  clang-devel

# Packages required when akmods compiles this module on the target system.
%global AkmodsBuildRequires gcc, make, elfutils-libelf-devel, openssl-devel, zstd, cargo, rust >= 1.89, rust-src, clang-devel
%{expand:%(kmodtool --target %{_target_cpu} --repo rpmfusion --kmodname bcachefs %{?buildforkernels:--%{buildforkernels}} %{?kernels:--for-kernels "%{?kernels}"} 2>/dev/null)}

%description
Out-of-tree bcachefs filesystem module, packaged as an akmod.

bcachefs left the mainline kernel in 6.18. DKMS cannot write
/var/lib/dkms during an rpm-ostree install, so immutable Fedora
systems build this module with akmods instead. The module is built from
the packaged Rust sources; it does not download a prebuilt module.

%package common
Summary:        Common files for the bcachefs kernel module
BuildArch:      noarch
# Fedora and the ngompa COPR can pull dkms-bcachefs in beside bcachefs-tools.
# That package's %%post fails on rpm-ostree because it cannot write the DKMS tree.
Conflicts:      dkms-bcachefs

%description common
License and dependency anchor for the bcachefs akmod. Install this
together with akmod-bcachefs. Userspace bcachefs-tools is separate.

%files common
%license COPYING

%prep
%{?kmodtool_check}
%setup -q -n bcachefs-tools-%{version}

# install_dkms copies this helper into the module tree. A failing stub
# keeps the build on the packaged sources instead of fetching a prebuilt .ko.
printf '#!/bin/sh\nexit 1\n' > fs/scripts/fetch-module.sh
chmod 0755 fs/scripts/fetch-module.sh

# install_dkms runs cargo; keep its home out of the build user's.
export CARGO_HOME="$PWD/.cargo-home"
make install_dkms VERSION=v%{version} DKMSDIR="$PWD/module"
for kernel_version in %{?kernel_versions}; do
    cp -a module "_kmod_build_${kernel_version%%___*}"
done

%build
# The distribution's userspace flags are not for a kernel module.
unset CFLAGS CXXFLAGS FFLAGS FCFLAGS VALAFLAGS LDFLAGS RUSTFLAGS
for kernel_version in %{?kernel_versions}; do
    # Through the module's own Makefile, as DKMS does: it exports build.vars,
    # which has the module's version.
    make %{?_smp_mflags} -C "$PWD/_kmod_build_${kernel_version%%___*}" \
        KDIR="${kernel_version##*___}"
done

%install
for kernel_version in %{?kernel_versions}; do
    install -D -m 0755 "_kmod_build_${kernel_version%%___*}/src/fs/bcachefs/bcachefs.ko" \
        "%{buildroot}%{kmodinstdir_prefix}/${kernel_version%%___*}/%{kmodinstdir_postfix}/bcachefs.ko"
done
%{?akmod_install}

%changelog
* Sat Dec 26 2026 sebvett <sebvett@users.noreply.github.com> - 1.40.2-1
- Update to bcachefs-tools 1.40.2
- Build the Rust module; upstream no longer has a C one
- Drop the inode_state_read() compat fix for the C sources

* Sat Nov 28 2026 Sebastian Vetterlein <sebvetterlein@outlook.com> - 1.39.7-2
- Skip < 6.19 inode_state_read() compat shims when backported by 6.18.64+ kernels

* Sun Oct 18 2026 Sebastian Vetterlein <sebvetterlein@outlook.com> - 1.39.7-1
- Package the out-of-tree DKMS module as an akmod for Fedora Atomic desktops
