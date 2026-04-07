#!/usr/bin/env bash
# One-shot: mount jetsonsd (sda) at /mnt/bws-ssd and add fstab. Run: sudo ./scripts/mount-bws-ssd.sh
set -euo pipefail

UUID="41f3aaba-94a9-4f0d-9794-1dbcc5a86a41"
MNT="/mnt/bws-ssd"
FSTAB_LINE="UUID=${UUID}  ${MNT}  ext4  defaults,nofail  0  2"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo: sudo $0" >&2
  exit 1
fi

mkdir -p "$MNT"

# Unmount this filesystem wherever it is (e.g. /media/arnis/jetsonsd)
if findmnt -rn -S "UUID=${UUID}" &>/dev/null; then
  if ! umount "UUID=${UUID}"; then
    echo "umount failed (disk busy?). Close files and apps using the drive, then re-run." >&2
    umount -l "UUID=${UUID}" || true
  fi
fi

if ! grep -qF "${UUID}" /etc/fstab; then
  echo "$FSTAB_LINE" >> /etc/fstab
  echo "Appended fstab entry for ${MNT}"
else
  echo "fstab already references this UUID; skipping append"
fi

mount -a

echo "---"
df -h "$MNT"
echo "---"
ls -la "$MNT" | head -30

chown -R arnis:arnis "$MNT"
chmod -R 755 "$MNT"

echo "Done: ${MNT} is mounted and fstab updated."
