from alembic import context


def migrate(**options):
    context.configure(**options)
    with context.begin_transaction():
        context.run_migrations()


if (connection := context.config.attributes.get("connection")) is not None:
    migrate(connection=connection, target_metadata=context.config.attributes["metadata"], compare_type=True)
else:
    from backend.app.config import Settings
    from backend.app.db import SCHEMA_LOCK_SQL, Base, make_engine

    settings = Settings()
    if context.is_offline_mode():
        migrate(url=settings.database_url, target_metadata=Base.metadata, literal_binds=True)
    else:
        engine = make_engine(settings.database_url)
        try:
            with engine.begin() as connection:
                if connection.dialect.name == "postgresql":
                    connection.exec_driver_sql(SCHEMA_LOCK_SQL)
                migrate(connection=connection, target_metadata=Base.metadata, compare_type=True)
        finally:
            engine.dispose()
