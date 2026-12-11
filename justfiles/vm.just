# Virtual machines: KVM/QEMU/libvirt for testing this app in a clean OS.
# Linux host only, any distro -- vm-deps auto-detects pacman/apt/dnf.
# VM disks/ISOs are cached under .vm/ (gitignored); see scripts/vm.sh for the logic.
# vm-macos is Quickemu (plain QEMU, not libvirt) and a manual install, not part of vm-deps.
# WIN_ISO, MACOS_VERSION and the other knobs are environment variables read by scripts/vm.sh.

# Package names mirror packages.yaml's Dev_tools VM entries (cachyos/ubuntu/debian) -- keep in sync.
# swtpm is the emulated TPM 2.0 for vm-windows.
# Verify qemu/libvirt/virt-manager are installed and enable libvirtd
[group('vm')]
vm-deps:
    #!/usr/bin/env bash
    echo "{{ YELLOW }}=========> checking qemu/libvirt/virt-manager are installed {{ NC }}"
    if command -v pacman >/dev/null 2>&1; then
        pkgs="qemu-full libvirt virt-manager virt-viewer dnsmasq edk2-ovmf cloud-image-utils swtpm"
        check() { pacman -Qi "$1" >/dev/null 2>&1; }
    elif command -v apt-get >/dev/null 2>&1; then
        pkgs="qemu-system qemu-utils libvirt-daemon-system libvirt-clients virtinst virt-manager virt-viewer dnsmasq-base ovmf cloud-image-utils swtpm swtpm-tools"
        check() { dpkg -s "$1" >/dev/null 2>&1; }
    elif command -v dnf >/dev/null 2>&1; then
        pkgs="qemu-kvm libvirt virt-install virt-manager virt-viewer dnsmasq edk2-ovmf cloud-utils swtpm swtpm-tools"
        check() { rpm -q "$1" >/dev/null 2>&1; }
    else
        echo "Unsupported package manager (no pacman/apt/dnf found)."
        echo "Install qemu/kvm, libvirt, virt-manager, virt-viewer, dnsmasq, OVMF firmware, cloud-image-utils, and swtpm manually for your distro, then re-run 'just vm-deps'."
        exit 1
    fi
    missing=""
    for pkg in $pkgs; do check "$pkg" || missing="$missing $pkg"; done
    if [ -n "$missing" ]; then
        echo "Missing packages:$missing"
        echo "Install them from the app's Packages tab (Dev_tools category) if available for your distro, or manually otherwise, then re-run 'just vm-deps'."
        exit 1
    fi
    set -x
    sudo systemctl enable --now libvirtd.service || exit 1
    sudo usermod -aG libvirt,kvm "${USER:-$(id -un)}" 2>/dev/null || sudo usermod -aG libvirt "${USER:-$(id -un)}" || exit 1
    sudo virsh net-autostart default 2>/dev/null || true
    sudo virsh net-start default 2>/dev/null || true
    set +x
    echo "{{ GREEN }}Done. Log out and back in for the libvirt/kvm group membership to take effect.{{ NC }}"

# Create/start a CachyOS VM (manual ISO install, GUI console)
[group('vm')]
vm-cachyos:
    @./scripts/vm.sh cachyos

# Create/start an Ubuntu Server 26.04 VM (unattended autoinstall)
[group('vm')]
vm-ubuntu-server:
    @./scripts/vm.sh ubuntu-server-auto

# Create/start an Ubuntu Server 26.04 VM (manual ISO install, GUI console)
[group('vm')]
vm-ubuntu-server-manual:
    @./scripts/vm.sh ubuntu-server-manual

# Create/start an Ubuntu Desktop 26.04 VM (manual ISO install, GUI console)
[group('vm')]
vm-ubuntu:
    @./scripts/vm.sh ubuntu-desktop

# Create/start a Windows VM from YOUR ISO: WIN_ISO=/path/to.iso just vm-windows (UEFI+TPM, GUI console)
[group('vm')]
vm-windows:
    @./scripts/vm.sh windows

# Create/start a macOS guest via Quickemu (not libvirt, not in vm-list): MACOS_VERSION=sonoma just vm-macos (default tahoe = macos-latest)
[group('vm')]
vm-macos:
    @./scripts/vm.sh macos

# List this project's libvirt VMs and their state (the Quickemu macOS guest is not shown)
[group('vm')]
vm-list:
    @./scripts/vm.sh list

# Destroy and undefine all this project's VMs, wipe disks and the Quickemu macOS guest (keeps cached ISOs)
[group('vm')]
vm-clean:
    @./scripts/vm.sh clean

# Delete cached VM install ISOs (re-downloaded on next just vm-*)
[group('vm')]
vm-clean-isos:
    @./scripts/vm.sh clean-isos

# Allow VM internet access through ufw's virbr0 bridge (asks first)
[group('vm')]
vm-ufw-allow:
    @./scripts/vm.sh ufw-allow

# Undo vm-ufw-allow's ufw rules (asks first)
[group('vm')]
vm-ufw-revert:
    @./scripts/vm.sh ufw-revert
