"""Create the read-only Postgres login that Power BI uses: it can read the marts and audit schemas, nothing else.

Run once against Neon, as the owner login that also runs dbt:
    dotenv -f .env.neon run python -m scripts.create_powerbi_reader
"""

# os reads the new login's password from the POWERBI_PASSWORD environment variable.
import os

# sql builds SQL text safely: Identifier quotes names, Literal quotes values such as the password.
from psycopg import sql

# connect() opens a connection from the POSTGRES_* environment variables (the owner login).
from etl.load import connect

# Name of the read-only login that Power BI signs in with.
READER = "powerbi_reader"
# Schemas Power BI may read: marts holds the star schema, audit holds the dbt run log ("data as of").
SCHEMAS = ["marts", "audit"]


# Build the statements that create the login and give it read-only access to SCHEMAS.
def reader_statements(password: str) -> list[sql.Composed]:
    """Return the CREATE ROLE and GRANT statements for the read-only login."""
    # The login name, quoted as an SQL identifier.
    role = sql.Identifier(READER)
    # The schema names as a comma-separated list of quoted identifiers, for example "marts", "audit".
    schemas = sql.SQL(", ").join(sql.Identifier(name) for name in SCHEMAS)
    # The statements, in the order they must run.
    return [
        # A login role (can sign in) with the given password; it owns nothing and has no other rights.
        sql.SQL("create role {} login password {}").format(role, sql.Literal(password)),
        # USAGE lets the login see the tables inside the schemas (it still needs SELECT on each table).
        sql.SQL("grant usage on schema {} to {}").format(schemas, role),
        # SELECT on the tables that exist now.
        sql.SQL("grant select on all tables in schema {} to {}").format(schemas, role),
        # SELECT on tables created later by this owner login: dbt drops and recreates the tables on every run,
        # so without this the grant above would be lost after the next daily build.
        sql.SQL("alter default privileges in schema {} grant select on tables to {}").format(schemas, role),
    ]


# Run the statements in one transaction, so a failure leaves nothing half-created.
def main() -> None:
    """Create the read-only login on the database named by the POSTGRES_* variables."""
    # The password comes from the environment (.env.neon), never from the code.
    password = os.environ["POWERBI_PASSWORD"]
    # "with" commits the transaction when the block ends without an error and closes the connection.
    with connect() as conn:
        # Run every statement on the same connection (same transaction).
        for statement in reader_statements(password):
            # execute sends one statement to the server.
            conn.execute(statement)
    # Confirm on the console; the password is never printed.
    print(f"Created login {READER} with read access to: {', '.join(SCHEMAS)}")


# Run main() only when the file is executed as a script, not when it is imported.
if __name__ == "__main__":
    main()
