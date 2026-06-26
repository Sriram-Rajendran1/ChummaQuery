from sqlalchemy import create_engine, text
from langchain_community.utilities import SQLDatabase
from urllib.parse import quote_plus


def build_connection_string(db_type: str, **kwargs) -> str:
    if db_type == "PostgreSQL":
        password = quote_plus(kwargs['password'])  # fixes @ in password!
        return (
            f"postgresql://{kwargs['user']}:{password}"
            f"@{kwargs['host']}:{kwargs['port']}/{kwargs['database']}"
        )
    elif db_type == "MySQL":
        password = quote_plus(kwargs['password'])
        return (
            f"mysql+pymysql://{kwargs['user']}:{password}"
            f"@{kwargs['host']}:{kwargs['port']}/{kwargs['database']}"
        )
    elif db_type == "SQLite":
        return f"sqlite:///{kwargs['filepath']}"
    else:
        raise ValueError(f"Unsupported DB type: {db_type}")


def test_connection(connection_string: str) -> tuple[bool, str]:
    try:
        engine = create_engine(connection_string)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "✅ Connected successfully!"
    except Exception as e:
        return False, f"❌ Connection failed: {str(e)}"


def get_langchain_db(connection_string: str) -> SQLDatabase:
    return SQLDatabase.from_uri(connection_string)


def get_table_names(connection_string: str) -> list[str]:
    db = SQLDatabase.from_uri(connection_string)
    return db.get_usable_table_names()