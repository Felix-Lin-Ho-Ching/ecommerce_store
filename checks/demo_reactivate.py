"""Set a fresh password for one operator-approved account in an offline demo restore."""

import argparse
from contextlib import closing
from getpass import getpass, GetPassWarning
import os
from pathlib import Path
import secrets
import sqlite3
import warnings

from auth import password_hash
from checks.demo_restore import PUBLIC


def reactivate(database, email, password):
    if os.getenv('DEMO_MODE', '1') != '1':
        raise ValueError('Reactivation is available only in demo mode.')
    database = database.resolve()
    if database.is_relative_to(PUBLIC.resolve()) or not database.is_file():
        raise ValueError('Select a private, restored demo database.')
    email = email.strip().lower()
    if not email.endswith('.test') or '@' not in email:
        raise ValueError('Use a fictional demo address ending in .test.')
    if not 15 <= len(password) <= 128 or password != password.strip():
        raise ValueError('Use 15 to 128 characters without leading or trailing whitespace.')

    with closing(sqlite3.connect(database.as_uri() + '?mode=rw', uri=True)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if ('restored' not in {row[1] for row in db.execute('PRAGMA table_info(instance_mode)')} or
                db.execute('SELECT mode,restored FROM instance_mode WHERE id=1').fetchone() != ('demo', 1)):
            raise ValueError('Select a restored demo database.')
        row = db.execute("""SELECT id FROM users WHERE email=? AND salt IS NULL AND hash IS NULL
                            AND role IN ('admin','driver','customer')""", (email,)).fetchone()
        if not row:
            raise ValueError('Select a locked demo account.')
        salt = secrets.token_hex(16)
        db.execute('DELETE FROM sessions WHERE user_id=?', row)
        db.execute('DELETE FROM signup_invites WHERE email=?', (email,))
        db.execute('UPDATE users SET salt=?,hash=? WHERE id=?', (salt, password_hash(password, salt), row[0]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    args = parser.parse_args()
    if os.getenv('DEMO_MODE', '1') != '1':
        parser.error('Reactivation is available only in demo mode.')
    try:
        # Never accept credentials on the command line or fall back to echoed input.
        with warnings.catch_warnings():
            warnings.simplefilter('error', GetPassWarning)
            email = getpass('Approved fictional email: ')
            password = getpass('New unique demo password: ')
            if password != getpass('Repeat password: '):
                raise ValueError('Passwords do not match.')
        reactivate(args.database, email, password)
    except ValueError as exc:
        parser.error(str(exc))
    except (GetPassWarning, EOFError, OSError, RuntimeError, sqlite3.Error):
        parser.error('Reactivation failed. Check the private terminal and restored database.')
    print('Demo account reactivated. Sign in with the new password.')


if __name__ == '__main__':
    main()
