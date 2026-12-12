"""Restore a synthetic SQLite snapshot to a new, private demo database."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from auth import token


PUBLIC = Path(__file__).resolve().parents[1] / 'public'


def require_new_destination(destination):
    for suffix in ('', '-wal', '-shm', '-journal'):
        path = Path(str(destination) + suffix)
        if path.exists() or path.is_symlink():
            raise ValueError('Choose a new destination database without SQLite sidecar files.')


def revoke_snapshot_credentials(db):
    # A snapshot cannot tell us which passwords, accounts or links were revoked later.
    # Keep user IDs for order ownership, but disable every sign-in, including demo staff.
    if db.execute("SELECT 1 FROM sqlite_schema WHERE type='trigger'").fetchone():
        raise ValueError('Select a standard demo snapshot without custom triggers.')
    if 'restored' not in {row[1] for row in db.execute('PRAGMA table_info(instance_mode)')}:
        db.execute('ALTER TABLE instance_mode ADD COLUMN restored INTEGER NOT NULL DEFAULT 0')
    db.execute('UPDATE instance_mode SET restored=1 WHERE id=1')
    db.execute('DELETE FROM sessions')
    db.execute('DELETE FROM signup_invites')
    db.execute('UPDATE users SET salt=NULL, hash=NULL')
    db.create_function('fresh_tracking', 0, token)
    db.execute('UPDATE orders SET tracking=fresh_tracking() WHERE tracking IS NOT NULL')
    if db.execute('''SELECT 1 WHERE EXISTS (SELECT 1 FROM users WHERE hash IS NOT NULL OR salt IS NOT NULL)
                     OR EXISTS (SELECT 1 FROM sessions) OR EXISTS (SELECT 1 FROM signup_invites)''').fetchone():
        raise ValueError('Snapshot credentials could not be cleared.')


def restore(snapshot, destination):
    if os.getenv('DEMO_MODE', '1') != '1':
        raise ValueError('Restoration is available only in demo mode.')
    if destination.is_symlink():
        raise ValueError('Choose a new destination database.')
    snapshot = snapshot.resolve()
    destination = destination.resolve()
    if any(path.is_relative_to(PUBLIC.resolve()) for path in (snapshot, destination)):
        raise ValueError('Keep the snapshot and restore outside the public directory.')
    require_new_destination(destination)
    for suffix in ('-wal', '-shm', '-journal'):
        sidecar = Path(str(snapshot) + suffix)
        if sidecar.exists() or sidecar.is_symlink():
            raise ValueError('Select a closed, standalone backup without SQLite sidecar files.')

    with TemporaryDirectory(prefix='foamfield-restore-', dir=destination.parent) as directory:
        staging = Path(directory) / 'restore.sqlite3'
        # Only accept a completed backup. Avoid creating WAL/SHM files beside the source.
        with (
            closing(sqlite3.connect(snapshot.as_uri() + '?mode=ro&immutable=1', uri=True)) as source,
            closing(sqlite3.connect(staging)) as copy,
        ):
            source.execute('BEGIN')
            marked = source.execute("SELECT 1 FROM sqlite_schema WHERE name='instance_mode' AND type='table'").fetchone()
            if not marked or source.execute('SELECT mode FROM instance_mode WHERE id=1').fetchone() != ('demo',):
                raise ValueError('Select a snapshot marked as demo.')
            source.backup(copy)
            if copy.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError('Snapshot integrity check failed.')
            copy.execute('PRAGMA journal_mode=DELETE')
            copy.execute('PRAGMA secure_delete=ON')
            with copy:
                copy.execute('BEGIN IMMEDIATE')
                revoke_snapshot_credentials(copy)
            # Rebuild the file so free pages copied from the snapshot are not published.
            copy.execute('VACUUM')
            if copy.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError('Restored database integrity check failed.')
        # Publish the completed file in one operation and refuse to overwrite another database.
        os.chmod(staging, 0o600)
        require_new_destination(destination)
        os.link(staging, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('destination', type=Path, help='A new filename inside an existing private directory')
    args = parser.parse_args()
    try:
        restore(args.snapshot, args.destination)
    except ValueError as exc:
        parser.error(str(exc))
    except (OSError, RuntimeError, sqlite3.Error):
        parser.error('Restore failed. Check snapshot integrity, destination permissions and hard-link support.')
    print('Demo restored. All accounts locked, sessions and invitations cleared, tracking links rotated.')


if __name__ == '__main__':
    main()
