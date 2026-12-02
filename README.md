# TuxTrip backend

Install `requirements.txt` with Python 3.12. Run production with:

```sh
gunicorn --bind 0.0.0.0:8080 --workers 1 --threads 4 app:app
```

Dependencies are pinned to stable releases, including Flask 3.1,
SQLAlchemy 2.1 and Gunicorn 27. The deployment tests cover login, health checks,
map requests and preservation of existing administrator credentials.

Required environment:

- `JWT_SECRET_KEY`: a random signing secret shared across restarts.
- `ADMIN_PASSWORD`: required when creating the initial administrator. Never logged.

Optional environment:

- `ADMIN_USERNAME`: initial administrator name, default `admin`. Existing accounts
  are not reset at startup; change passwords through the user administration API.
- `DATABASE_URL`: SQLAlchemy URL; defaults to SQLite beside `app.py`. OpenShift
  uses `sqlite:////data/tuxtrip.db` on persistent storage, one replica and Recreate
  rollouts. Back up this database before upgrades; startup only creates missing
  tables and does not migrate existing schemas.
- `NOMINATIM_URL`: search endpoint, default `http://localhost:8080/search`.
- `OSRM_BASE_URL`: routing service, default `http://localhost:5001`.

Map requests time out after 15 seconds. `/api/health/live` checks the process;
`/api/health/ready` also checks the database, not the map services.

## User administration in the container

Open the backend pod's **Terminal** in the OKD console and run:

```sh
tuxtrip user set-password
```

The command prompts twice without echoing the password and updates the
configured administrator (`ADMIN_USERNAME`, default `admin`). To reset another
existing user, run `tuxtrip user set-password USERNAME`. Use `tuxtrip --help`
to list commands. The database must be writable and the user must already
exist. This does not change the bootstrap Secret or invalidate existing JWTs;
tokens continue to work until they expire.

Run focused deployment tests with `python -m unittest -v test_deployment`.
Container images and OKD manifests live in the parent TuxTrip repository.

`POST /api/trips` accepts `is_return_trip: true` to save the outbound and
return trips in one transaction. The return uses the same date, swapped
locations and the existing automatic distance calculation. If either insert
fails, neither trip is committed.
