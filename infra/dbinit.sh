#!/bin/sh
set -eu
# Run by the job-kyykka-dbinit container (see main.bicep). Creates a login role per environment,
# gives it its own database and keeps the other environments out. Safe to run again.
for env in staging prod; do
  if [ "$env" = staging ]; then password="$STAGING_DB_PASSWORD"; else password="$PROD_DB_PASSWORD"; fi
  psql -v ON_ERROR_STOP=1 -v role="kyykka_$env" -v db="kyykka_$env" -v password="$password" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', :'role')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'role') \gexec
ALTER ROLE :"role" LOGIN PASSWORD :'password';
-- Changing the owner requires the admin to be able to SET ROLE to the new owner (PostgreSQL 16+).
GRANT :"role" TO CURRENT_USER WITH INHERIT FALSE, SET TRUE;
ALTER DATABASE :"db" OWNER TO :"role";
-- The owner holds the database privileges now, so only the owner can revoke them.
SET ROLE :"role";
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
-- The admin keeps access for maintenance; handing over the schema below also needs CREATE.
GRANT CONNECT, CREATE ON DATABASE :"db" TO SESSION_USER;
RESET ROLE;
-- On Azure the public schema of a new database belongs to the admin, not to the database owner
-- (as in plain PostgreSQL 15+), so the app could not create its tables.
\connect :db
ALTER SCHEMA public OWNER TO :"role";
SQL
done
echo "Database roles ready."
