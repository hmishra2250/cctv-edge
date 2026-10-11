#!/usr/bin/env bash
# Install the host-side queue worker as a restartable per-user service.
set -euo pipefail

root="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
unit="$unit_dir/cctv-edge-backfill.service"
evidence_unit="$unit_dir/cctv-edge-evidence.service"
evidence_timer="$unit_dir/cctv-edge-evidence.timer"
evidence_path="$unit_dir/cctv-edge-evidence.path"
mkdir -p "$root/data/backfill" "$root/data/backfill/evidence-requests" "$unit_dir"
if ! chmod 0777 "$root/data/backfill" 2>/dev/null; then
  docker run --rm --entrypoint sh -v "$root/data/backfill:/queue" \
    ghcr.io/blakeblackshear/frigate:0.17.2 -c 'chmod 0777 /queue'
fi
if ! chmod 0777 "$root/data/backfill/evidence-requests" 2>/dev/null; then
  docker run --rm --entrypoint sh -v "$root/data/backfill/evidence-requests:/requests" \
    ghcr.io/blakeblackshear/frigate:0.17.2 -c 'chmod 0777 /requests'
fi

cat > "$unit" <<EOF
[Unit]
Description=CCTV Edge archive backfill worker
After=docker.service network-online.target

[Service]
Type=simple
WorkingDirectory=$root
ExecStart=/usr/bin/python3 $root/scripts/backfill-worker.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
EOF

cat > "$evidence_unit" <<EOF
[Unit]
Description=CCTV Edge browser-compatible HD event evidence exporter
After=docker.service network-online.target

[Service]
Type=oneshot
WorkingDirectory=$root
ExecStart=/usr/bin/python3 $root/scripts/export-live-evidence.py --limit 8
Nice=10
IOSchedulingClass=idle
EOF

cat > "$evidence_timer" <<EOF
[Unit]
Description=Create playable HD evidence for new CCTV detections

[Timer]
OnBootSec=2min
OnUnitInactiveSec=2min
Persistent=true

[Install]
WantedBy=timers.target
EOF

cat > "$evidence_path" <<EOF
[Unit]
Description=Prioritize selected CCTV events for playable evidence

[Path]
DirectoryNotEmpty=$root/data/backfill/evidence-requests
Unit=cctv-edge-evidence.service

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now cctv-edge-backfill.service
systemctl --user enable --now cctv-edge-evidence.timer
systemctl --user enable --now cctv-edge-evidence.path
systemctl --user --no-pager --full status cctv-edge-backfill.service
systemctl --user --no-pager --full status cctv-edge-evidence.timer
systemctl --user --no-pager --full status cctv-edge-evidence.path
