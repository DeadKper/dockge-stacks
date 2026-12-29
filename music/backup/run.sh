#!/bin/sh
# navidrome.db daily backup: consistent sqlite copy + dated snapshots, keep N.
# Scope (user decision): the DB only — users, stars, playlists, API keys live
# there; audio files are recreatable from fiesta downloads / re-scan.
apk add --no-cache sqlite >/dev/null
while :; do
    sqlite3 /data/navidrome.db '.backup /backups/navidrome.db' || {
        echo "backup: sqlite .backup failed" >&2
        sleep 3600
        continue
    }
    cp /backups/navidrome.db "/backups/navidrome.db.$(date +%Y%m%d)"
    # shellcheck disable=SC2012  # filenames are date-stamped, no spaces
    ls -1t /backups/navidrome.db.* | tail -n +$((BACKUP_KEEP + 1)) | xargs -r rm
    echo "backup: $(date -u +%FT%TZ) ok"
    sleep 86400
done
