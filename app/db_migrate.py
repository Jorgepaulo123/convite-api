from sqlalchemy import inspect, text

from app.database import engine


def ensure_guest_checkin_column() -> None:
    """Adiciona checked_in_at em bases já existentes (Postgres/SQLite)."""
    insp = inspect(engine)
    if "guests" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("guests")}
    if "checked_in_at" in cols:
        return
    dialect = engine.dialect.name
    if dialect == "sqlite":
        ddl = "ALTER TABLE guests ADD COLUMN checked_in_at DATETIME"
    else:
        ddl = "ALTER TABLE guests ADD COLUMN checked_in_at TIMESTAMPTZ"
    with engine.begin() as conn:
        conn.execute(text(ddl))


def ensure_drink_image_column() -> None:
    insp = inspect(engine)
    if "drinks" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("drinks")}
    if "image_path" in cols:
        return
    dialect = engine.dialect.name
    ddl = (
        "ALTER TABLE drinks ADD COLUMN image_path VARCHAR(500)"
        if dialect != "sqlite"
        else "ALTER TABLE drinks ADD COLUMN image_path VARCHAR(500)"
    )
    with engine.begin() as conn:
        conn.execute(text(ddl))


def ensure_drink_category_column() -> None:
    insp = inspect(engine)
    if "drinks" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("drinks")}
    if "category" in cols:
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE drinks ADD COLUMN category VARCHAR(20) DEFAULT 'CERVEJA'"))
        conn.execute(text("UPDATE drinks SET category = 'CERVEJA' WHERE category IS NULL"))


def ensure_drink_order_guest_table_column() -> None:
    insp = inspect(engine)
    if "drink_orders" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("drink_orders")}
    if "guest_table" in cols:
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE drink_orders ADD COLUMN guest_table VARCHAR(80)"))


def ensure_nullable_guest_ids() -> None:
    """Pedidos/felicitações abertas (Irlanda) gravam guest_id NULL."""
    insp = inspect(engine)
    dialect = engine.dialect.name
    tables = {
        "drink_orders": "guest_id",
        "felicitacoes": "guest_id",
    }
    for table, col in tables.items():
        if table not in insp.get_table_names():
            continue
        info = next((c for c in insp.get_columns(table) if c["name"] == col), None)
        if not info or info.get("nullable", True):
            continue
        with engine.begin() as conn:
            if dialect == "postgresql":
                conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {col} DROP NOT NULL"))
            elif dialect == "sqlite":
                # SQLite antigo: CREATE TABLE já veio NOT NULL — recreate não é seguro aqui.
                # Novas instalações usam o modelo nullable=True.
                pass


def ensure_guest_party_size_column() -> None:
    insp = inspect(engine)
    if "guests" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("guests")}
    if "party_size" in cols:
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE guests ADD COLUMN party_size INTEGER DEFAULT 1"))
        conn.execute(text("UPDATE guests SET party_size = 1 WHERE party_size IS NULL"))


def ensure_invitation_owner_column() -> None:
    insp = inspect(engine)
    if "invitation_events" not in insp.get_table_names():
        return
    columns = {column["name"] for column in insp.get_columns("invitation_events")}
    with engine.begin() as conn:
        if "owner_id" not in columns:
            conn.execute(text("ALTER TABLE invitation_events ADD COLUMN owner_id INTEGER"))
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_invitation_events_owner_id "
                "ON invitation_events (owner_id)"
            )
        )
