"""Copy a stopped local catalog into Supabase. Default is a read-only dry run."""
import argparse
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from app.supabase_backend import SupabaseFiles, SupabaseRepository


def migrate(database, apply=False):
    path = Path(database).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        # Read one snapshot, including mock conversations, before any cloud write.
        connection.execute('BEGIN')
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        snapshot = {table: [dict(row) for row in connection.execute(f'SELECT * FROM {table}')]
                    for table in ('users', 'jobs', 'mock_sessions') if table in tables}
    def source_path(location):
        source = Path(location)
        return source if source.is_absolute() else path.parent / source

    rows = snapshot.get('jobs', [])
    sessions = snapshot.get('mock_sessions', [])
    profiles = snapshot.get('users', [])
    # Fail before uploading anything when a record cannot be copied safely.
    for profile in profiles:
        version = profile.get('avatar_version')
        if version and (not re.fullmatch(r'[0-9a-f]{32}', version)
                        or not (path.parent / 'generated' / f'avatar-{version}.png').is_file()):
            raise ValueError('A profile picture is missing or invalid. Local data was preserved.')
    for row in rows:
        if row.get('owner_id') and not source_path(row['image_path']).is_file():
            raise ValueError(f"Missing original for job {row['job_id']}. Local data was preserved.")
        if row.get('owner_id') and row['status'] == 'completed' and not (path.parent / 'generated' / f"{row['job_id']}.png").is_file():
            raise ValueError(f"Missing result for job {row['job_id']}. Local data was preserved.")
    for session in sessions:
        if session.get('owner_id') and session.get('image_path') and not source_path(session['image_path']).is_file():
            raise ValueError(f"Missing photo for session {session['session_id']}.")
    print(f'Found {len(profiles)} profiles, {len(rows)} jobs, and {len(sessions)} mock sessions.')
    missing_anonymous = sum(not row.get('owner_id') and not source_path(row['image_path']).is_file() for row in rows)
    if missing_anonymous:
        print(f'{missing_anonymous} anonymous historical jobs have missing originals; only their records can be copied.')
    if not apply:
        print('Dry run complete. Stop the backend, back up its database/files, then run with --apply to copy.')
        return
    repository = SupabaseRepository()
    repository.initialize()
    files = SupabaseFiles()
    api = repository.api
    for row in profiles:
        profile = dict(row)
        if 'name_confirmed' in profile:
            profile['name_confirmed'] = bool(profile['name_confirmed'])
        version = profile.get('avatar_version')
        if version:
            if api.rows('users', {'select': 'uid', 'uid': f"eq.{profile['uid']}", 'limit': '1'}):
                continue
            picture = path.parent / 'generated' / f'avatar-{version}.png'
            location = files.location(profile['uid'], f'avatar-{version}', 'avatar.png')
            files.write(location, picture.read_bytes())
        api.insert('users', profile, conflict='uid', ignore=True)
    for row in rows:
        if repository.get_job(row['job_id']) is not None:
            continue  # Preserve live cloud updates on reruns.
        job = dict(row)
        job.setdefault('owner_id', None)
        job.setdefault('preferences_json', '{}')
        job.setdefault('filename', 'Jewelry photo')
        job.setdefault('created_at', '')
        job['image_path'] = files.location(job['owner_id'], job['job_id'], 'source.png')
        original = source_path(row['image_path'])
        if original.is_file():
            job['image_path'] = files.save_source(job['owner_id'], job['job_id'], original.read_bytes())
        if job['status'] in ('received', 'queued', 'processing'):
            job['status'] = 'failed'  # Never imply the old in-memory queue was migrated.
        if job['status'] in ('completed', 'mock_completed'):
            mock = job['status'] == 'mock_completed'
            output = path.parent / 'generated' / f"{job['job_id']}.{'txt' if mock else 'png'}"
            if output.exists():
                files.save_output(job['owner_id'], job['job_id'], output.read_bytes(), mock=mock)
        api.insert('jobs', job, conflict='job_id', ignore=True)
    for row in sessions:
        if api.rows('mock_sessions', {'select': 'session_id', 'session_id': f"eq.{row['session_id']}", 'limit': '1'}):
            continue
        session = dict(row)
        session.setdefault('owner_id', None)
        if session.get('image_path'):
            original = source_path(session['image_path'])
            session['image_path'] = files.location(session['owner_id'], session['session_id'], 'source.png')
            if original.is_file():
                session['image_path'] = files.save_source(session['owner_id'], session['session_id'], original.read_bytes())
        api.insert('mock_sessions', session, conflict='session_id', ignore=True)
    print('Copy complete. Existing cloud records and local files were preserved. Enable DATA_BACKEND=supabase and restart.')


if __name__ == '__main__':
    load_dotenv(Path(__file__).resolve().parents[1] / '.env')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default='jobs.db')
    parser.add_argument('--apply', action='store_true')
    arguments = parser.parse_args()
    try:
        migrate(arguments.database, arguments.apply)
    except Exception as error:
        # Exception text is safe for known local validation errors only.
        if isinstance(error, (ValueError, FileNotFoundError)):
            parser.exit(1, f'{error}\n')
        parser.exit(1, 'Migration stopped. Verify cloud setup and connectivity, then rerun. Local files were preserved.\n')
