#!/bin/sh

# prepare runs from the staged tree, not the previously installed configuration.
CONFIG_DIR="$(dirname "$0")/../etc/openwrt-mesh"
# shellcheck disable=SC1090,SC1091
. "$CONFIG_DIR/versions.env" || exit 1

# Required values from the staged dependency configuration.
NDPI_COMMIT="${NDPI_COMMIT:?missing NDPI_COMMIT in versions.env}"
AWG_KERNEL_REPO="${AWG_KERNEL_REPO:?missing AWG_KERNEL_REPO in versions.env}"
AWG_TOOLS_REPO="${AWG_TOOLS_REPO:?missing AWG_TOOLS_REPO in versions.env}"
NDPI_BRANCH="${NDPI_BRANCH:?missing NDPI_BRANCH in versions.env}"
NDPI_REPO="${NDPI_REPO:?missing NDPI_REPO in versions.env}"
CIDR_SQUASH_REPO="${CIDR_SQUASH_REPO:?missing CIDR_SQUASH_REPO in versions.env}"
CIDR_SQUASH_REF="${CIDR_SQUASH_REF:?missing CIDR_SQUASH_REF in versions.env}"

NDPI_SHORT_COMMIT="$(printf '%s' "$NDPI_COMMIT" | cut -c1-7)"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

kernel_config_has() {
    _setting="$1"
    _config="/boot/config-$(uname -r)"
    [ -r "$_config" ] || fail "missing kernel config: $_config"
    grep -Eq "^${_setting}=(y|m)$" "$_config"
}

ndpi_match_works() {
    _test_chain="AWG_NDPI_TEST_$$"
    /usr/sbin/iptables -w -N "$_test_chain" 2>/dev/null || return 1

    if /usr/sbin/iptables -w -A "$_test_chain" \
        -m ndpi --proto bittorrent -j RETURN >/dev/null 2>&1; then
        _ndpi_test_ok=1
    else
        _ndpi_test_ok=0
    fi

    /usr/sbin/iptables -w -F "$_test_chain" 2>/dev/null || true
    /usr/sbin/iptables -w -X "$_test_chain" 2>/dev/null || true
    [ "$_ndpi_test_ok" -eq 1 ]
}

ndpi_netfilter_ready() {
    modinfo xt_ndpi >/dev/null 2>&1 || return 1

    if ! grep -q '^xt_ndpi ' /proc/modules 2>/dev/null; then
        modprobe xt_ndpi >/dev/null 2>&1 || return 1
    fi

    _ndpi_help="$(/usr/sbin/iptables -m ndpi --help 2>&1)" || return 1
    printf '%s\n' "$_ndpi_help" | grep -Fq "$NDPI_SHORT_COMMIT" || return 1
    ndpi_match_works
}

awg_valid_release_tag() {
    printf '%s\n' "$1" \
        | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]{8}([.-][0-9]+)?$'
}

awg_release_family() {
    printf '%s\n' "$1" \
        | sed -n 's/^v\([0-9][0-9]*\)\.\([0-9][0-9]*\)\..*$/\1.\2/p'
}

latest_awg_release_tag() {
    _repo="$1"

    # Amnezia does not consistently create GitHub Release objects for every
    # published AWG version.  The versioned vX.Y.YYYYMMDD tags are the stable
    # release markers used by both upstream repositories, so resolve those
    # directly and never build a moving branch such as master.
    git ls-remote --refs --tags \
        "https://github.com/${_repo}.git" 'v*' 2>/dev/null \
        | awk -F/ '{print $3}' \
        | grep -E '^v[0-9]+\.[0-9]+\.[0-9]{8}([.-][0-9]+)?$' \
        | sort -V \
        | tail -n 1
}

installed_awg_tools_version() {
    command -v awg >/dev/null 2>&1 || return 1
    awg --version 2>/dev/null \
        | sed -n 's/^amneziawg-tools v\([^ ]*\).*$/\1/p'
}

awg_dkms_status() {
    _version="$1"
    dkms status \
        -m amneziawg \
        -v "$_version" \
        -k "$(uname -r)" 2>/dev/null || true
}

awg_dkms_registered() {
    _version="$1"
    dkms status -m amneziawg -v "$_version" 2>/dev/null \
        | grep -q "^amneziawg/${_version}"
}

awg_kernel_installed() {
    _version="$1"
    awg_dkms_status "$_version" | grep -q ': installed'
}

awg_kernel_release_ready() {
    _version="$1"
    awg_kernel_installed "$_version" || return 1

    _module_path="$(
        modinfo -k "$(uname -r)" -n amneziawg 2>/dev/null || true
    )"

    case "$_module_path" in
        */updates/dkms/amneziawg.ko | */updates/dkms/amneziawg.ko.*)
            return 0
            ;;
        *)
            return 1
            ;;
    esac
}

awg_tools_release_ready() {
    _version="$1"
    [ "$(installed_awg_tools_version || true)" = "$_version" ] \
        || return 1
    command -v awg-quick >/dev/null 2>&1
}

prepare_awg_dkms_source() {
    _tag="$1"
    _version="${_tag#v}"
    _dkms_source="/usr/src/amneziawg-${_version}"

    if [ -f "$_dkms_source/dkms.conf" ] \
        && grep -Fqx "PACKAGE_VERSION=\"${_version}\"" "$_dkms_source/dkms.conf"; then
        return 0
    fi

    [ ! -e "$AWG_KERNEL_SRC" ] || fail "source path already exists: $AWG_KERNEL_SRC"
    git clone \
        --depth 1 \
        --branch "$_tag" \
        "https://github.com/${AWG_KERNEL_REPO}.git" \
        "$AWG_KERNEL_SRC" \
        || fail "failed to clone AmneziaWG kernel $_tag"

    _checked_out_tag="$(
        git -C "$AWG_KERNEL_SRC" describe --tags --exact-match 2>/dev/null || true
    )"
    [ "$_checked_out_tag" = "$_tag" ] \
        || fail "AmneziaWG kernel checkout is not exact tag $_tag"

    grep -q '^WIREGUARD_VERSION = ' "$AWG_KERNEL_SRC/src/Makefile" \
        || fail "cannot locate WIREGUARD_VERSION in AmneziaWG kernel Makefile"
    grep -q '^PACKAGE_VERSION=' "$AWG_KERNEL_SRC/src/dkms.conf" \
        || fail "cannot locate PACKAGE_VERSION in AmneziaWG dkms.conf"

    # Upstream release packaging stamps the real release version into both
    # files before registering the source tree with DKMS.  Do the same here.
    sed -i \
        "s/^WIREGUARD_VERSION = .*/WIREGUARD_VERSION = ${_version}/" \
        "$AWG_KERNEL_SRC/src/Makefile"
    sed -i \
        "s/^PACKAGE_VERSION=.*/PACKAGE_VERSION=\"${_version}\"/" \
        "$AWG_KERNEL_SRC/src/dkms.conf"

    grep -Fqx "WIREGUARD_VERSION = ${_version}" "$AWG_KERNEL_SRC/src/Makefile" \
        || fail "failed to stamp AmneziaWG kernel version $_version"
    grep -Fqx "PACKAGE_VERSION=\"${_version}\"" "$AWG_KERNEL_SRC/src/dkms.conf" \
        || fail "failed to stamp AmneziaWG DKMS version $_version"

    [ ! -e "$_dkms_source" ] || fail "unrecognized DKMS source already exists: $_dkms_source"
    make \
        -C "$AWG_KERNEL_SRC/src" \
        DKMSDIR="$_dkms_source" \
        dkms-install \
        || fail "failed to install AmneziaWG $_tag sources into $_dkms_source"
}

install_awg_kernel_release() {
    _tag="$1"
    _version="${_tag#v}"
    _kernel="$(uname -r)"

    if awg_kernel_release_ready "$_version"; then
        echo "OK: AmneziaWG kernel $_tag already installed for $_kernel; skipping build"
        return 0
    fi

    echo "Installing AmneziaWG kernel release $_tag for $_kernel..."
    prepare_awg_dkms_source "$_tag"

    if ! awg_dkms_registered "$_version"; then
        dkms add -m amneziawg -v "$_version" \
            || fail "dkms add failed for AmneziaWG $_tag"
    fi

    if ! awg_dkms_status "$_version" | grep -Eq ': (built|installed)'; then
        dkms build -m amneziawg -v "$_version" -k "$_kernel" \
            || fail "dkms build failed for AmneziaWG $_tag on $_kernel"
    fi

    dkms install \
        -m amneziawg \
        -v "$_version" \
        -k "$_kernel" \
        || fail "dkms install failed for AmneziaWG $_tag on $_kernel"

    depmod -a || fail "depmod failed after AmneziaWG DKMS install"

    awg_kernel_release_ready "$_version" \
        || fail "AmneziaWG $_tag is not selected from DKMS for $_kernel"

    if grep -q '^amneziawg ' /proc/modules 2>/dev/null; then
        _loaded_version="$(
            cat /sys/module/amneziawg/version 2>/dev/null || true
        )"
        echo "NOTICE: AmneziaWG $_tag installed; loaded module reports" \
            "${_loaded_version:-unknown}; reboot activates the new build"
    else
        modprobe amneziawg \
            || fail "failed to load AmneziaWG kernel module $_tag"
        [ -d /sys/module/amneziawg ] \
            || fail "AmneziaWG module did not load after modprobe"
    fi

    echo "OK: installed AmneziaWG kernel $_tag"
}

install_awg_tools_release() {
    _tag="$1"
    _version="${_tag#v}"
    _installed_version="$(installed_awg_tools_version || true)"

    if awg_tools_release_ready "$_version"; then
        echo "OK: amneziawg-tools $_tag already installed; skipping build"
        return 0
    fi

    echo "Installing amneziawg-tools release $_tag (current=${_installed_version:-none})..."

    [ ! -e "$AWG_TOOLS_SRC" ] || fail "source path already exists: $AWG_TOOLS_SRC"
    git clone \
        --depth 1 \
        --branch "$_tag" \
        "https://github.com/${AWG_TOOLS_REPO}.git" \
        "$AWG_TOOLS_SRC" \
        || fail "failed to clone amneziawg-tools $_tag"

    _checked_out_tag="$(
        git -C "$AWG_TOOLS_SRC" describe --tags --exact-match 2>/dev/null || true
    )"
    [ "$_checked_out_tag" = "$_tag" ] \
        || fail "amneziawg-tools checkout is not exact tag $_tag"

    make -C "$AWG_TOOLS_SRC/src" -j"$(nproc)" \
        || fail "failed to build amneziawg-tools $_tag"

    make \
        -C "$AWG_TOOLS_SRC/src" \
        BINDIR=/usr/bin \
        MANDIR=/usr/share/man \
        RUNSTATEDIR=/run \
        WITH_BASHCOMPLETION=yes \
        WITH_WGQUICK=yes \
        WITH_SYSTEMDUNITS=yes \
        install \
        || fail "failed to install amneziawg-tools $_tag"

    _installed_version="$(installed_awg_tools_version || true)"
    [ "$_installed_version" = "$_version" ] \
        || fail "installed amneziawg-tools version=$_installed_version, expected=$_version"

    command -v awg-quick >/dev/null 2>&1 \
        || fail "awg-quick was not installed"

    echo "OK: installed amneziawg-tools $_tag"
}

install_amneziawg() {
    # Do not replace tools or a kernel module used by another VPN.
    if command -v awg >/dev/null 2>&1 || command -v awg-quick >/dev/null 2>&1 \
        || modinfo amneziawg >/dev/null 2>&1 || [ -d /sys/module/amneziawg ]; then
        if ! command -v awg >/dev/null 2>&1 \
            || ! command -v awg-quick >/dev/null 2>&1 \
            || ! modprobe amneziawg || ! awg --version; then
            fail "existing AmneziaWG installation is incomplete; repair manually"
        fi
        echo "OK: reusing installed AmneziaWG; no upgrade"
        return 0
    fi
    echo "Detecting latest AmneziaWG releases..."

    _tools_tag="$(latest_awg_release_tag "$AWG_TOOLS_REPO" || true)"
    [ -n "$_tools_tag" ] \
        || fail "failed to determine latest amneziawg-tools release tag"

    _kernel_tag="$(latest_awg_release_tag "$AWG_KERNEL_REPO" || true)"
    [ -n "$_kernel_tag" ] \
        || fail "failed to determine latest AmneziaWG kernel release tag"

    awg_valid_release_tag "$_tools_tag" \
        || fail "invalid amneziawg-tools release tag: $_tools_tag"
    awg_valid_release_tag "$_kernel_tag" \
        || fail "invalid AmneziaWG kernel release tag: $_kernel_tag"

    _tools_family="$(awg_release_family "$_tools_tag")"
    _kernel_family="$(awg_release_family "$_kernel_tag")"
    [ -n "$_tools_family" ] \
        || fail "cannot parse amneziawg-tools release: $_tools_tag"
    [ -n "$_kernel_family" ] \
        || fail "cannot parse AmneziaWG kernel release: $_kernel_tag"

    echo "AmneziaWG releases:"
    echo "  kernel: $_kernel_tag"
    echo "  tools:  $_tools_tag"

    if [ "$_kernel_family" != "$_tools_family" ]; then
        fail "AmneziaWG release family mismatch: kernel=$_kernel_tag tools=$_tools_tag"
    fi

    echo "OK: compatible AmneziaWG release family $_kernel_family"

    # Install only on hosts without an existing AWG installation.
    install_awg_kernel_release "$_kernel_tag"
    install_awg_tools_release "$_tools_tag"
}

install_ndpi_netfilter() {
    if ndpi_netfilter_ready; then
        echo "OK: xt_ndpi commit=$NDPI_SHORT_COMMIT already installed; skipping build"
        return 0
    fi

    if modinfo xt_ndpi >/dev/null 2>&1 || [ -d /sys/module/xt_ndpi ]; then
        fail "existing xt_ndpi is incompatible; refusing to replace a shared module"
    fi

    kernel_config_has CONFIG_NF_CONNTRACK \
        || fail "kernel must have CONFIG_NF_CONNTRACK"
    kernel_config_has CONFIG_NF_CONNTRACK_LABELS \
        || fail "kernel must have CONFIG_NF_CONNTRACK_LABELS"
    kernel_config_has CONFIG_NETFILTER_XT_MATCH_CONNLABEL \
        || fail "kernel must have CONFIG_NETFILTER_XT_MATCH_CONNLABEL"

    _kernel_major="$(uname -r | cut -d. -f1)"
    _kernel_minor="$(uname -r | cut -d. -f2 | sed 's/[^0-9].*$//')"
    if [ "${_kernel_major:-0}" -gt 5 ] || {
        [ "${_kernel_major:-0}" -eq 5 ] \
            && [ "${_kernel_minor:-0}" -ge 18 ]
    }; then
        grep -q '^CONFIG_LIVEPATCH=y$' "/boot/config-$(uname -r)" \
            || fail "kernel >= 5.18 needs CONFIG_LIVEPATCH=y for unpatched xt_ndpi"
    fi

    [ ! -e "$NDPI_SRC" ] || fail "source path already exists: $NDPI_SRC"
    git clone --filter=blob:none --branch "$NDPI_BRANCH" "$NDPI_REPO" "$NDPI_SRC" \
        || fail "failed to clone nDPI"
    (
        cd "$NDPI_SRC" || exit 1
        git checkout --detach "$NDPI_COMMIT" || exit 1
        ./autogen.sh || exit 1
        ./configure || exit 1
        make -C ndpi-netfilter -j"$(nproc)" || exit 1
        make -C ndpi-netfilter modules_install || exit 1
        make -C ndpi-netfilter install || exit 1
    ) || fail "failed to build/install ndpi-netfilter"

    depmod -a || fail "depmod failed after xt_ndpi install"

    # Load the new module without rebooting the host.
    if ! grep -q '^xt_ndpi ' /proc/modules 2>/dev/null; then
        modprobe xt_ndpi || fail "failed to load xt_ndpi"
    fi

    /usr/sbin/iptables -m ndpi --help >/dev/null 2>&1 \
        || fail "iptables cannot load the ndpi match extension"
    ndpi_match_works \
        || fail "current iptables backend cannot install xt_ndpi rules"

    echo "OK: installed xt_ndpi commit=$NDPI_COMMIT (DHT cache disabled)"
}

install_cidr_squash() {
    if command -v cidr-squash >/dev/null 2>&1; then
        echo "OK: reusing installed cidr-squash"
        return 0
    fi
    echo "Installing cidr-squash from ${CIDR_SQUASH_REPO} ref=${CIDR_SQUASH_REF}..."

    [ ! -e "$CIDR_SQUASH_SRC" ] || fail "source path already exists: $CIDR_SQUASH_SRC"
    git clone \
        --depth 1 \
        --branch "$CIDR_SQUASH_REF" \
        "$CIDR_SQUASH_REPO" \
        "$CIDR_SQUASH_SRC" \
        || fail "failed to clone cidr-squash ref=$CIDR_SQUASH_REF"

    cmake \
        -S "$CIDR_SQUASH_SRC" \
        -B "$CIDR_SQUASH_SRC/build/release" \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/usr/local \
        || fail "failed to configure cidr-squash"
    cmake --build "$CIDR_SQUASH_SRC/build/release" -j"$(nproc)" \
        || fail "failed to build cidr-squash"
    cmake --install "$CIDR_SQUASH_SRC/build/release" \
        || fail "failed to install cidr-squash"

    command -v cidr-squash >/dev/null 2>&1 \
        || fail "cidr-squash was not installed into PATH"
    echo "OK: installed cidr-squash"
}

prepare() {
    build_root=$(mktemp -d /var/tmp/owmb-build.XXXXXX) || fail "cannot create build directory"
    trap 'rm -rf "$build_root"' EXIT
    NDPI_SRC="$build_root/ndpi"
    AWG_KERNEL_SRC="$build_root/awg-kernel"
    AWG_TOOLS_SRC="$build_root/awg-tools"
    CIDR_SQUASH_SRC="$build_root/cidr-squash"
    export DEBIAN_FRONTEND=noninteractive
    export NEEDRESTART_MODE=l

    # Only request missing dependencies; never run a general upgrade.
    [ -r "$CONFIG_DIR/packages.txt" ] || fail "missing package list"
    set --
    while IFS= read -r package; do
        [ -n "$package" ] || continue
        if ! dpkg-query -W -f='${Status}' "$package" 2>/dev/null \
            | grep -Fxq 'install ok installed'; then
            set -- "$@" "$package"
        fi
    done <"$CONFIG_DIR/packages.txt"
    package="linux-headers-$(uname -r)"
    if ! dpkg-query -W -f='${Status}' "$package" 2>/dev/null \
        | grep -Fxq 'install ok installed'; then
        set -- "$@" "$package"
    fi
    if [ "$#" -gt 0 ]; then
        apt-get update || fail "apt-get update failed"
        # apt may still install/upgrade required dependencies and run package hooks.
        apt-get install -y --no-upgrade "$@" || fail "apt-get install failed"
    fi

    install_ndpi_netfilter
    install_amneziawg
    install_cidr_squash
}

check_dependencies() {
    for binary in awg awg-quick babeld ipset iptables ip6tables iptables-restore \
        ip6tables-restore curl cidr-squash gzip flock jq; do
        command -v "$binary" >/dev/null 2>&1 || fail "missing $binary; run deploy_servers.py"
    done
    modprobe -n amneziawg >/dev/null 2>&1 || fail "missing AWG module; run deploy_servers.py"
    awg --version >/dev/null 2>&1 || fail "AWG tools are not working"
    modprobe -n xt_ndpi >/dev/null 2>&1 || fail "missing xt_ndpi module; run deploy_servers.py"
    ndpi_help=$(iptables -m ndpi --help 2>&1) || fail "missing iptables nDPI match"
    printf '%s\n' "$ndpi_help" | grep -Fq "$NDPI_SHORT_COMMIT" \
        || fail "incompatible xt_ndpi extension; inspect installed version"
}

case "${1:-}" in
    prepare)
        prepare
        check_dependencies
        ;;
    check) check_dependencies ;;
    verify)
        check_dependencies
        modprobe amneziawg || fail "cannot load AWG module"
        ndpi_netfilter_ready || fail "installed xt_ndpi is not usable by iptables"
        ;;
    *) fail "internal script; use deploy_servers.py" ;;
esac
