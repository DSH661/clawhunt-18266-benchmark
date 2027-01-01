#!/usr/bin/env python
"""Create the Nest database if it does not exist (psycopg 3, trust auth)."""
import os
import sys

import psycopg
from psycopg import sql


def main():
    name = os.environ.get("NEST_DB_NAME", "nest")
    host = os.environ.get("NEST_DB_HOST", "127.0.0.1")
    port = int(os.environ.get("NEST_DB_PORT", "54330"))
    user = os.environ.get("NEST_DB_USER", "postgres")
    password = os.environ.get("NEST_DB_PASSWORD", "")
    kwargs = dict(host=host, port=port, user=user, password=password, dbname="postgres", autocommit=True, connect_timeout=10)
    with psycopg.connect(**kwargs) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
            if cur.fetchone() is None:
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
                print("created database", name)
            else:
                print("database exists", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
