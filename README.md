# akmod-bcachefs

Akmod packaging of the out-of-tree bcachefs module for Fedora Atomic
desktops and servers (uCore, Aurora, Bluefin, Bazzite, Silverblue). DKMS
cannot write `/var/lib/dkms` during an `rpm-ostree` install. This package
builds the same module with akmods instead.

The module source is the DKMS tree in
[koverstreet/bcachefs-tools](https://github.com/koverstreet/bcachefs-tools).
The spec follows that repository's release tags and currently builds the
upstream C-only module (`BCACHEFS_RUST=0`) for `v1.39.7`, with a header
guard for Linux `6.18.64+` kernels that backported `inode_state_read*()`.
It does not fetch a precompiled module.

## Rust transition status

Upstream `koverstreet/bcachefs-tools` `master` has removed the C-only
filesystem sources and requires Rust for releases after `v1.39.7`. It ships
a vendored kernel Rust stack (`fs/Makefile.rust.vendor`), so Fedora
`kernel-devel` does **not** need `CONFIG_RUST=y` or prebuilt `.rlib`/`.rmeta`
files — only `rust`, `rust-src`, `bindgen-cli`, and `clang-libs` at build time.

- On `v1.39.7`, the vendored Rust build already passes on Fedora 44 and 45
  `kernel-longterm-6.18` (`rust-canary`), but fails on mainline Linux `7.3`
  because `v1.39.7`'s vendored 7.1 `kernel-rust` still references `task_euid()`
  (fixed on upstream `master`).
- Because this package supports both Fedora mainline and longterm kernels,
  `v1.39.7` stays on `BCACHEFS_RUST=0` while `rust-canary` tracks readiness
  across Fedora 44 and 45 until the next upstream release (`> v1.39.7`).

## What GitHub does

Two workflows:

- **Test akmod** runs on every pull request, on `main`, and daily. It
  builds the akmod in Fedora 44 and Fedora 45 containers and compiles a
  binary module against both Fedora's `kernel-devel` (`mainline`) and
  `kernel-longterm-devel` from the newest `kwizart/kernel-longterm-X.Y`
  COPR (`longterm`, the kernel uCore's `lts` stream ships). Each build
  fails unless `modinfo` reports the expected version, vermagic, and
  `fs-bcachefs` alias.
  - An advisory **rust-canary** job runs on non-PR builds against the same
    matrix to verify upstream's vendored Rust stack.
  - A green `compile` matrix on `main` (push, daily, or manual) builds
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
