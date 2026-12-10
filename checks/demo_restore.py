"""Restore a synthetic SQLite snapshot to a new, private demo database."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


PUBLIC = Path(__file__).resolve().parents[1] / 'public'


def require_new_destination(destination):
    for suffix in ('', '-wal', '-shm', '-journal'):
        path = Path(str(destination) + suffix)
        if path.exists() or path.is_symlink():
            raise ValueError('Choose a new destination database without SQLite sidecar files.')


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

    with TemporaryDirectory(prefix='foamfield-restore-', dir=destination.parent) as directory:
        staging = Path(directory) / 'restore.sqlite3'
        with (
            closing(sqlite3.connect(snapshot.as_uri() + '?mode=ro', uri=True)) as source,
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
                copy.execute('DELETE FROM sessions')
                copy.execute('DELETE FROM signup_invites')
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
    print('Isolated demo restore completed. Prior sessions and invitations were cleared.')


if __name__ == '__main__':
    main()
