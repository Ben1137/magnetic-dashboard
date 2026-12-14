-- Run ONCE as the postgres superuser:
--   "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -f server\create_database.sql
-- Replace the passwords first (and copy the geomag_app password into config.ini).
CREATE ROLE geomag_admin LOGIN PASSWORD 'CHANGE_ME_ADMIN';
CREATE ROLE geomag_app   LOGIN PASSWORD 'CHANGE_ME_APP';
CREATE ROLE geomag_read  LOGIN PASSWORD 'CHANGE_ME_READ';
CREATE DATABASE geomag OWNER geomag_admin ENCODING 'UTF8' TEMPLATE template0;
\connect geomag
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS geomag AUTHORIZATION geomag_admin;
GRANT USAGE ON SCHEMA geomag TO geomag_app, geomag_read;
ALTER DEFAULT PRIVILEGES FOR ROLE geomag_admin IN SCHEMA geomag GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO geomag_app;
ALTER DEFAULT PRIVILEGES FOR ROLE geomag_admin IN SCHEMA geomag GRANT USAGE, SELECT ON SEQUENCES TO geomag_app;
ALTER DEFAULT PRIVILEGES FOR ROLE geomag_admin IN SCHEMA geomag GRANT SELECT ON TABLES TO geomag_read;
