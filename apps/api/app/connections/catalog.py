"""The databases a connection can point at, with the fields of each one's dbt profile.

Field names are the keys dbt's adapter reads (checked against the adapters' credential classes). To add a
database: describe its fields here, give it an image whose entrypoint is `dbt` (docs/infrastructure/dbt-images.md
for adapters without an official one), and add a test in tests/test_adapters.py.
"""

from .model import Adapter, Field

PG_SSL_MODES = tuple((m, m) for m in ("disable", "allow", "prefer", "require", "verify-ca", "verify-full"))


def _pg_like(port: int, *, advanced: tuple[Field, ...] = ()) -> tuple[Field, ...]:
    return (
        Field("host", "Host", placeholder="db.example.com"),
        Field("port", "Port", "integer", default=port),
        Field("dbname", "Database"),
        Field("user", "User"),
        Field("password", "Password", "secret"),
        *advanced,
    )


POSTGRES = Adapter(
    "postgres",
    "PostgreSQL",
    "ghcr.io/dbt-labs/dbt-postgres:1.9.latest",
    _pg_like(
        5432,
        advanced=(
            Field(
                "sslmode",
                "SSL mode",
                required=False,
                choices=PG_SSL_MODES,
                advanced=True,
                help="require or stronger for a database on the internet; leave empty for the server's default",
            ),
            Field("connect_timeout", "Connect timeout (seconds)", "integer", required=False, advanced=True),
        ),
    ),
)

REDSHIFT = Adapter(
    "redshift",
    "Amazon Redshift",
    "ghcr.io/dbt-labs/dbt-redshift:1.9.latest",
    _pg_like(5439, advanced=(Field("sslmode", "SSL mode", required=False, choices=PG_SSL_MODES, advanced=True),)),
)

SNOWFLAKE = Adapter(
    "snowflake",
    "Snowflake",
    "ghcr.io/dbt-labs/dbt-snowflake:1.9.latest",
    (
        Field(
            "account",
            "Account",
            placeholder="xy12345.eu-west-1",
            help="The account identifier, without .snowflakecomputing.com",
        ),
        Field("user", "User"),
        Field(
            "auth_method",
            "Sign in with",
            default="password",
            in_profile=False,
            required=False,
            choices=(
                ("password", "Password"),
                ("keypair", "Key pair (for service users)"),
                ("oauth", "OAuth (refresh token)"),
                ("pat", "Programmatic access token"),
            ),
        ),
        Field("password", "Password", "secret", show_if=("auth_method", ("password",))),
        Field(
            "private_key",
            "Private key",
            "secret",
            show_if=("auth_method", ("keypair",)),
            multiline=True,
            format="base64",
            help="The .p8 or .pem file, pasted whole. It is stored encrypted as one line.",
        ),
        Field(
            "private_key_passphrase",
            "Key passphrase",
            "secret",
            required=False,
            show_if=("auth_method", ("keypair",)),
            help="Only if the key is encrypted",
        ),
        Field("oauth_client_id", "OAuth client ID", show_if=("auth_method", ("oauth",))),
        Field("oauth_client_secret", "OAuth client secret", "secret", show_if=("auth_method", ("oauth",))),
        Field(
            "token",
            "Token",
            "secret",
            show_if=("auth_method", ("oauth", "pat")),
            help="The OAuth refresh token, or the programmatic access token",
        ),
        Field("warehouse", "Warehouse"),
        Field("database", "Database"),
        Field("role", "Role", required=False, help="Empty uses the user's default role"),
        Field("query_tag", "Query tag", required=False, advanced=True, help="Shown in Snowflake's query history"),
        Field(
            "client_session_keep_alive",
            "Keep the session alive",
            "boolean",
            required=False,
            default=False,
            advanced=True,
            help="For models that run longer than four hours",
        ),
    ),
    auth_field="auth_method",
    auth_profile={"oauth": {"authenticator": "oauth"}, "pat": {"authenticator": "programmatic_access_token"}},
)

BIGQUERY = Adapter(
    "bigquery",
    "Google BigQuery",
    "ghcr.io/dbt-labs/dbt-bigquery:1.9.latest",
    (
        Field("project", "Project ID", placeholder="my-gcp-project", help="The Google Cloud project with the datasets"),
        Field(
            "method",
            "Sign in with",
            default="service-account-json",
            required=False,
            choices=(
                ("service-account-json", "Service account key (JSON)"),
                ("oauth-secrets", "OAuth refresh token"),
                ("oauth", "The machine's own credentials (GCP VM, workload identity)"),
            ),
            help="The last one uses application default credentials: it works only where dbt runs on Google Cloud",
        ),
        Field(
            "keyfile_json",
            "Service account key (JSON)",
            "secret",
            show_if=("method", ("service-account-json",)),
            multiline=True,
            format="json",
            help="The JSON key of a service account with the BigQuery Data Editor and Job User roles, pasted whole",
        ),
        Field("refresh_token", "Refresh token", "secret", show_if=("method", ("oauth-secrets",))),
        Field("client_id", "OAuth client ID", show_if=("method", ("oauth-secrets",))),
        Field("client_secret", "OAuth client secret", "secret", show_if=("method", ("oauth-secrets",))),
        Field(
            "token_uri",
            "Token URI",
            required=False,
            default="https://oauth2.googleapis.com/token",
            show_if=("method", ("oauth-secrets",)),
            advanced=True,
        ),
        Field(
            "location",
            "Location",
            required=False,
            placeholder="EU",
            help="Where the datasets live (EU, US, europe-west1...). Empty: BigQuery picks it",
        ),
        Field(
            "priority",
            "Query priority",
            required=False,
            advanced=True,
            choices=(("interactive", "Interactive"), ("batch", "Batch (cheaper slots, may wait)")),
        ),
        Field(
            "execution_project",
            "Billing project",
            required=False,
            advanced=True,
            help="Bill query jobs to another project than the one holding the datasets",
        ),
        Field(
            "maximum_bytes_billed",
            "Cost limit per query (bytes)",
            "integer",
            required=False,
            advanced=True,
            help="A query that would scan more fails before it runs",
        ),
        Field("job_execution_timeout_seconds", "Query timeout (seconds)", "integer", required=False, advanced=True),
        Field("job_retries", "Retries", "integer", required=False, advanced=True),
    ),
    schema_field="dataset",
    schema_label="Dataset",
)

# dbt-sqlserver needs the Microsoft ODBC driver, so there is no official image: infrastructure/dbt-images/sqlserver.
SQLSERVER = Adapter(
    "sqlserver",
    "Microsoft SQL Server",
    "dbtui-dbt-sqlserver:1.12",
    (
        Field(
            "server",
            "Server",
            placeholder="myserver.database.windows.net",
            help="Also Azure SQL Database and managed instances",
        ),
        Field("port", "Port", "integer", default=1433),
        Field("database", "Database"),
        Field(
            "authentication",
            "Sign in with",
            default="sql",
            in_profile=True,
            choices=(
                ("sql", "SQL Server login"),
                ("ActiveDirectoryPassword", "Microsoft Entra ID: user and password"),
                ("ActiveDirectoryServicePrincipal", "Microsoft Entra ID: service principal"),
            ),
        ),
        Field("user", "User", show_if=("authentication", ("sql", "ActiveDirectoryPassword"))),
        Field("password", "Password", "secret", show_if=("authentication", ("sql", "ActiveDirectoryPassword"))),
        Field("tenant_id", "Tenant ID", show_if=("authentication", ("ActiveDirectoryServicePrincipal",))),
        Field("client_id", "Client ID", show_if=("authentication", ("ActiveDirectoryServicePrincipal",))),
        Field(
            "client_secret", "Client secret", "secret", show_if=("authentication", ("ActiveDirectoryServicePrincipal",))
        ),
        Field("encrypt", "Encrypt the connection", "boolean", default=True, required=False, advanced=True),
        Field(
            "trust_cert",
            "Trust the server certificate",
            "boolean",
            default=False,
            required=False,
            advanced=True,
            help="Yes only for a self-signed certificate (a test server); it switches off the certificate check",
        ),
        Field("login_timeout", "Login timeout (seconds)", "integer", required=False, advanced=True),
        Field("query_timeout", "Query timeout (seconds)", "integer", required=False, advanced=True),
    ),
    extra={"driver": "ODBC Driver 18 for SQL Server"},
)

# dbt-mysql is a community adapter (MySQL 8, tested up to dbt 1.7): infrastructure/dbt-images/mysql.
MYSQL = Adapter(
    "mysql",
    "MySQL",
    "dbtui-dbt-mysql:1.7",
    (
        Field("server", "Server", placeholder="db.example.com"),
        Field("port", "Port", "integer", default=3306),
        Field("username", "User"),
        Field("password", "Password", "secret"),
        Field("charset", "Character set", required=False, advanced=True, placeholder="utf8mb4"),
        Field("collation", "Collation", required=False, advanced=True),
    ),
    schema_label="Database",  # in MySQL a schema is a database
)

ADAPTERS: dict[str, Adapter] = {a.type: a for a in (POSTGRES, MYSQL, SQLSERVER, SNOWFLAKE, BIGQUERY, REDSHIFT)}


def get_adapter(adapter_type: str) -> Adapter:
    try:
        return ADAPTERS[adapter_type]
    except KeyError:
        raise ValueError(f"Unsupported adapter '{adapter_type}'. Supported: {', '.join(ADAPTERS)}") from None
