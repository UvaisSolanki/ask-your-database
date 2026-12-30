-- The only role the app ever uses. It is the real protection: assume every query is hostile.
\getenv reader_password READER_PASSWORD
\c chinook

CREATE ROLE reader LOGIN PASSWORD :'reader_password'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 10;

-- Postgres gives these to everyone (PUBLIC) by default.
REVOKE ALL ON DATABASE chinook, postgres, template1 FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE chinook TO reader;
GRANT USAGE ON SCHEMA public TO reader;

-- Large objects can be created by any role, without permission on any table.
DO $$
DECLARE f regprocedure;
BEGIN
  FOR f IN SELECT oid::regprocedure FROM pg_proc
           WHERE pronamespace = 'pg_catalog'::regnamespace AND (proname LIKE 'lo\_%' OR proname IN ('loread', 'lowrite'))
  LOOP
    EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', f);
  END LOOP;
END $$;

GRANT SELECT ON album, artist, genre, invoice_line, media_type, playlist, playlist_track, track TO reader;
-- Contact details and birth dates are left out, so these tables are granted column by column.
GRANT SELECT (customer_id, first_name, last_name, company, city, state, country, support_rep_id)
  ON customer TO reader;
GRANT SELECT (employee_id, first_name, last_name, title, reports_to, hire_date, city, state, country)
  ON employee TO reader;
GRANT SELECT (invoice_id, customer_id, invoice_date, billing_city, billing_state, billing_country, total)
  ON invoice TO reader;

-- Defaults for each connection. A session could change the first two, so the app also sets them
-- per transaction and the checker refuses SET. The last one can only be changed by a superuser.
ALTER ROLE reader SET default_transaction_read_only = on;
ALTER ROLE reader SET statement_timeout = '3s';
ALTER ROLE reader SET temp_file_limit = '100MB';
