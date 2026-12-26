# akmod-bcachefs

Akmod packaging of the out-of-tree bcachefs module for Fedora Atomic
desktops and servers (uCore, Aurora, Bluefin, Bazzite, Silverblue). DKMS
cannot write `/var/lib/dkms` during an `rpm-ostree` install. This package
builds the same module with akmods instead.

The module source is the DKMS tree in
[koverstreet/bcachefs-tools](https://github.com/koverstreet/bcachefs-tools).
The spec follows that repository's release tags and does not fetch a
precompiled module.

bcachefs is written in Rust since `v1.40`. The build needs `cargo`, `rust`
(1.89 or newer), `rust-src` and `clang-devel`, which `akmod-bcachefs`
requires. The kernel does not need `CONFIG_RUST=y`: upstream ships its own
copy of the kernel's Rust support for kernels whose own it can't use. The
crates come from the vendored release tarball, so nothing is downloaded
during a build.

## What GitHub does

Two workflows:

- **Test akmod** runs on every pull request, on `main`, and daily. It
  builds the akmod in Fedora 44 and Fedora 45 containers and compiles a
  binary module against both Fedora's `kernel-devel` (`mainline`) and
  `kernel-longterm-devel` from the newest `kwizart/kernel-longterm-X.Y`
  COPR (`longterm`, the kernel uCore's `lts` stream ships). Each build
  fails unless `modinfo` reports the expected version, vermagic, and
  `fs-bcachefs` alias.
  - The `tools` job builds upstream's `bcachefs-tools` at the same version
    on Fedora 44 and 45.
  - Branches named `port/**` are tested too, but never published.
  - A green `compile` and `tools` matrix on `main` (push, daily, or manual) builds
    upstream's own `bcachefs-tools.spec` and vendored tarball at the same
    version (`scripts/tools-srpm.sh`) and submits both SRPMs to COPR,
    waiting for the COPR build so failures are visible.
- **Update from bcachefs-tools** runs every day. It reads the newest
  `vX.Y.Z` tag, confirms the matching tarball on `evilpiepirate.org`,
  bumps the spec, and compile-tests it across Fedora 44 and 45 (`mainline`
  and `longterm`). A passing test is pushed to `main` (published by the
  next daily **Test akmod** run); a failing test opens a pull request and
  leaves `main` alone.

### COPR publishing configuration

Publishing requires the `COPR_CONFIG` repository secret (the full contents
of `~/.config/copr`, including `login` and `token`). COPR API tokens expire
every 180 days; renew at <https://copr.fedorainfracloud.org/api> and update
`COPR_CONFIG` before expiry.

Optional repository variables:

- `COPR_PROJECT` (default: `akmod-bcachefs-test`)
- `COPR_CHROOTS` (default: `fedora-44-x86_64 fedora-45-x86_64`) — synced on
  every publish via `copr-cli modify`
- `COPR_DELETE_AFTER_DAYS` (default: empty / permanent)

To list the project publicly on COPR once ready:

```bash
copr-cli modify akmod-bcachefs-test --unlisted-on-hp off
```

## Install on Fedora Atomic

The published COPR is `sebvett/akmod-bcachefs-test`:

```bash
sudo dnf copr enable sebvett/akmod-bcachefs-test
sudo rpm-ostree install akmod-bcachefs bcachefs-kmod-common
systemctl reboot
```

On `rpm-ostree`, the akmod's `%post` runs `akmods-ostree-post`, which builds
the module for every kernel in the new deployment and aborts the transaction
if a build fails. That needs the matching `kernel-devel` in the deployment
(Bazzite ships it; on uCore `lts`, prefer a multi-stage container build such
as [ucore-hci-bcachefs](https://github.com/sebvett/ucore-hci-bcachefs)).

`bcachefs-kmod-common` conflicts with `dkms-bcachefs`, so the DKMS package
is not layered alongside the akmod. Install `bcachefs-tools` from the same
COPR so userspace tools match the module version. After reboot:

```bash
modinfo -F version bcachefs
modinfo -F vermagic bcachefs
sudo modprobe bcachefs
```

## Local compile test

Requires `podman` or `docker`:

```bash
./scripts/ci-build.sh
# Or override Fedora release / kernel flavor:
FEDORA_VERSION=45 KERNEL_FLAVOR=longterm ./scripts/ci-build.sh
```

RPMs land in `artifacts/rpms/`.
