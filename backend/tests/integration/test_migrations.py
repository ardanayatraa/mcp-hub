"""Migrations: populated round-trips keep FK children; the simplification upgrade keeps live tools."""

import json
from datetime import datetime, timedelta, timezone

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.config import get_settings
from app.ids import utcnow
from app.persistence import SCHEMA_REVISION
from app.persistence.models import AdminSession, AdminUser
from app.persistence.session import open_session
from app.security.passwords import hash_password
from app.services.backup import export_metadata
from sqlalchemy import DateTime, MetaData, create_engine, event, inspect, select, text
from sqlalchemy.engine import Engine
from tests.security.test_prd_regressions import published  # noqa: F401

LEGACY = "902b2fc08310"


def test_code_expects_the_alembic_head():
    assert ScriptDirectory.from_config(Config("alembic.ini")).get_current_head() == SCHEMA_REVISION


def test_embed_profiles_migration_keeps_customer_sessions_with_foreign_keys_enabled(tmp_path, monkeypatch):
    url = "sqlite+pysqlite:///" + (tmp_path / "embed-profiles.db").as_posix()
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, "d7f9a1c3e528")
    engine = create_engine(url)
    metadata = MetaData()
    metadata.reflect(engine)
    now = utcnow()
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        connection.execute(metadata.tables["applications"].insert().values(
            id="app", key="shop", name="Shop", environment="dev", status="active", created_at=now))
        connection.execute(metadata.tables["embed_widgets"].insert().values(
            id="customer", app_id="app", public_id="w_original_customer", enabled=True, allowed_origins=[],
            created_at=now, updated_at=now))
        connection.execute(metadata.tables["embed_links"].insert().values(
            id="member", widget_id="customer", session_hash="a" * 64, token_ciphertext="original-encrypted-token",
            created_at=now, expires_at=now + timedelta(days=1)))

    def foreign_keys_on(dbapi_connection, _record):
        import sqlite3
        if isinstance(dbapi_connection, sqlite3.Connection):
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

    event.listen(Engine, "connect", foreign_keys_on)
    try:
        for operation, revision in ((command.upgrade, "head"), (command.downgrade, "d7f9a1c3e528"), (command.upgrade, "head")):
            operation(config, revision)
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT public_id FROM embed_widgets WHERE id = 'customer'")) == "w_original_customer"
                assert connection.scalar(text("SELECT token_ciphertext FROM embed_links WHERE id = 'member'")) == "original-encrypted-token"
                assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        event.remove(Engine, "connect", foreign_keys_on)
        engine.dispose()


def test_two_embeds_migration_keeps_every_snippet_working(tmp_path, monkeypatch):
    url = "sqlite+pysqlite:///" + (tmp_path / "two-embeds.db").as_posix()
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, "b2d4f6a8c013")
    engine = create_engine(url)
    metadata = MetaData()
    metadata.reflect(engine)
    now = utcnow()
    tables = metadata.tables
    with engine.begin() as connection:
        for app_id, spec in (("public", {"public_chat": True, "admin_auth": {"me_path": "/me"}}),
                             ("signin", {"user_auth": {"host_token": True}})):
            connection.execute(tables["applications"].insert().values(
                id=app_id, key=app_id, name=app_id, environment="dev", status="active", created_at=now))
            connection.execute(tables["connectors"].insert().values(
                id=f"c-{app_id}", app_id=app_id, connector_type="custom_api", base_url="http://shop.test",
                manifest_path="", health_path="", auth_type="none", status="active", tls_verify=True,
                timeout_ms=1000, failure_count=0, custom_spec=spec, created_at=now, updated_at=now))
            for audience in ("customer", "admin"):
                connection.execute(tables["embed_widgets"].insert().values(
                    id=f"{app_id}-{audience}", app_id=app_id, audience=audience,
                    public_id=f"w_{app_id}_{audience}_snippet", enabled=True, allowed_origins=[],
                    instructions="Help the owner." if audience == "admin" else "", allow_actions=audience == "admin",
                    created_at=now, updated_at=now))
                connection.execute(tables["embed_links"].insert().values(
                    id=f"{app_id}-{audience}-link", widget_id=f"{app_id}-{audience}", session_hash=(app_id + audience) * 4,
                    token_ciphertext="encrypted", created_at=now, expires_at=now + timedelta(days=1)))
    command.upgrade(config, "head")
    try:
        with engine.connect() as connection:
            rows = {row.public_id: row for row in connection.execute(text(
                "SELECT public_id, app_id, audience, instructions, allow_actions FROM embed_widgets"))}
            roles = dict(connection.execute(text("SELECT id, role FROM embed_links")).all())
        # A public API's chat is the public embed; its admin snippet becomes the sign-in embed and its settings move.
        assert rows["w_public_customer_snippet"].audience == "public"
        assert rows["w_public_admin_snippet"].audience == "customer" and not rows["w_public_admin_snippet"].allow_actions
        moved = [row for row in rows.values() if row.app_id == "public" and row.audience == "admin"]
        assert len(moved) == 1 and moved[0].instructions == "Help the owner." and moved[0].allow_actions
        # An app with sign-in keeps its embed; the admin widget becomes its admin settings.
        assert rows["w_signin_customer_snippet"].audience == "customer"
        assert rows["w_signin_admin_snippet"].audience == "admin"
        assert roles == {"public-customer-link": "customer", "public-admin-link": "admin",
                         "signin-customer-link": "customer", "signin-admin-link": "admin"}
        command.downgrade(config, "b2d4f6a8c013")
        with engine.connect() as connection:
            audiences = connection.execute(text("SELECT app_id, audience FROM embed_widgets ORDER BY app_id, audience")).all()
        assert sorted(audiences) == [("public", "admin"), ("public", "customer"), ("signin", "admin"), ("signin", "customer")]
    finally:
        engine.dispose()


def test_provider_protocol_upgrade_keeps_existing_keys_and_downgrade_disables_unsupported_protocol(admin, tmp_path, monkeypatch):
    from tests.integration.test_model_providers import add_provider

    add_provider(admin)
    with open_session() as db:
        records = export_metadata(db)["tables"]["model_providers"]
    url = "sqlite+pysqlite:///" + (tmp_path / "provider-protocol.db").as_posix()
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, "c6e8a0b2d417")
    engine = create_engine(url)
    metadata = MetaData()
    metadata.reflect(engine)
    table = metadata.tables["model_providers"]
    with engine.begin() as connection:
        for record in records:
            values = {key: value for key, value in record.items() if key in table.columns}
            for column in table.columns:
                if isinstance(column.type, DateTime) and isinstance(values.get(column.name), str):
                    values[column.name] = datetime.fromisoformat(values[column.name])
            connection.execute(table.insert().values(**values))
    command.upgrade(config, "head")
    with engine.begin() as connection:
        row = connection.execute(text("SELECT protocol, api_key_ciphertext, enabled FROM model_providers WHERE key = 'acme'")).one()
        assert row.protocol == "openai" and row.api_key_ciphertext == records[0]["api_key_ciphertext"] and row.enabled
        connection.execute(text("UPDATE model_providers SET protocol = 'anthropic' WHERE key = 'acme'"))
    command.downgrade(config, "c6e8a0b2d417")
    with engine.connect() as connection:
        row = connection.execute(text("SELECT api_key_ciphertext, enabled FROM model_providers WHERE key = 'acme'")).one()
        assert row.api_key_ciphertext == records[0]["api_key_ciphertext"] and not row.enabled
        assert "protocol" not in {column["name"] for column in inspect(connection).get_columns("model_providers")}
    engine.dispose()


def test_profile_migration_preserves_keys_and_enrollment_credentials_with_foreign_keys_on(admin, tmp_path, monkeypatch):
    from tests import helpers
    from tests.helpers import api

    helpers.dns(monkeypatch)
    api(admin, "POST", "/connector-enrollments", {"name": "Your App", "app_key": "your_app", "environment": "dev",
        "base_url": "https://app.example.com"}, expect=201)
    with open_session() as db:
        exported = export_metadata(db)
        admins = [{c.name: getattr(row, c.name) for c in AdminUser.__table__.columns} for row in db.scalars(select(AdminUser))]
    url = "sqlite+pysqlite:///" + (tmp_path / "profiles.db").as_posix()
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, "c8d4f2a9e103")
    engine = create_engine(url)
    metadata = MetaData()
    metadata.reflect(engine)
    originals = {"admin_users": admins, **exported["tables"]}
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        for name, rows in originals.items():
            if name not in metadata.tables:
                continue
            table = metadata.tables[name]
            for row in rows:
                values = {key: value for key, value in row.items() if key in table.columns}
                for column in table.columns:
                    if isinstance(column.type, DateTime) and isinstance(values.get(column.name), str):
                        values[column.name] = datetime.fromisoformat(values[column.name])
                connection.execute(table.insert().values(**values))
        expected = {name: connection.execute(text(f"SELECT * FROM {name}")).all()
                    for name in ("service_identities", "connector_enrollments", "connector_secrets")}

    def foreign_keys_on(dbapi_connection, _record):
        import sqlite3
        if isinstance(dbapi_connection, sqlite3.Connection):
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

    # The Alembic connection must also have FK enforcement enabled to reproduce
    # parent-table recreation deleting enrollment children.
    event.listen(Engine, "connect", foreign_keys_on)
    try:
        for operation, revision in [(command.upgrade, "head"), (command.downgrade, "c8d4f2a9e103"), (command.upgrade, "head")]:
            operation(config, revision)
            with engine.connect() as connection:
                for name, rows in expected.items():
                    columns = ", ".join(column.name for column in metadata.tables[name].columns)
                    assert connection.execute(text(f"SELECT {columns} FROM {name}")).all() == rows
                assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
    finally:
        event.remove(Engine, "connect", foreign_keys_on)
        engine.dispose()


def test_activated_email_code_admins_move_to_password_sign_in(tmp_path, monkeypatch):
    url = "sqlite+pysqlite:///" + (tmp_path / "peer-login.db").as_posix()
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, "e8a1b7c4d930")
    engine = create_engine(url)
    with engine.begin() as connection:
        for user_id, email, token_hash in (("activated", "peer@example.com", None),
                                           ("pending", "old-temp@example.com", "a" * 64)):
            connection.execute(text("INSERT INTO admin_users (id, email, password_hash, role, auth_method, "
                                    "activation_token_hash, activation_expires_at, mfa_enabled, is_active, created_at) "
                                    "VALUES (:id, :email, :password_hash, 'hub_admin', 'email_otp', :token_hash, "
                                    ":expires_at, false, true, :created_at)"),
                               {"id": user_id, "email": email,
                                "password_hash": hash_password("Passw0rd-1234"), "token_hash": token_hash,
                                "expires_at": (utcnow() + timedelta(hours=24)).isoformat() if token_hash else None,
                                "created_at": utcnow().isoformat()})
    command.upgrade(config, "head")
    with engine.begin() as connection:
        rows = {row.id: row.auth_method for row in connection.execute(text("SELECT id, auth_method FROM admin_users"))}
        assert rows == {"activated": "password", "pending": "email_otp"}
        assert connection.scalar(text("SELECT activation_issued_at FROM admin_users WHERE id = 'pending'")) is not None
        connection.execute(text("UPDATE admin_users SET email = NULL WHERE id = 'pending'"))
    command.downgrade(config, "e8a1b7c4d930")
    with engine.connect() as connection:
        rows = {row.id: row for row in connection.execute(text("SELECT id, email, auth_method FROM admin_users"))}
        assert rows["activated"].auth_method == "email_otp"
        assert rows["pending"].email == "pending-pending@activation.invalid"
    engine.dispose()


def test_existing_super_admins_get_one_root_and_peer_roles(tmp_path, monkeypatch):
    url = "sqlite+pysqlite:///" + (tmp_path / "roles.db").as_posix()
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, "a9d4c2e7f615")
    engine = create_engine(url)
    with engine.begin() as connection:
        for user_id, created_at in (("first", "2026-01-01 00:00:00"), ("second", "2026-02-01 00:00:00")):
            connection.execute(text(
                "INSERT INTO admin_users (id, email, password_hash, role, mfa_enabled, is_active, created_at) "
                "VALUES (:id, :email, 'hash', 'super_admin', false, true, :created_at)"
            ), {"id": user_id, "email": f"{user_id}@localhost", "created_at": created_at})
    command.upgrade(config, "head")
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT id, role, is_root, auth_method FROM admin_users ORDER BY created_at")).all()
        assert rows == [("first", "super_admin", 1, "totp"), ("second", "hub_admin", 0, "totp")]
    engine.dispose()


def test_populated_upgrade_downgrade_preserves_fk_children(published, tmp_path, monkeypatch):  # noqa: F811
    with open_session() as db:
        document = export_metadata(db)
        admins = [{c.name: getattr(row, c.name) for c in AdminUser.__table__.columns} for row in db.scalars(select(AdminUser))]
        sessions = [{c.name: getattr(row, c.name) for c in AdminSession.__table__.columns} for row in db.scalars(select(AdminSession))]
    url = "sqlite+pysqlite:///" + (tmp_path / "migration.db").as_posix()
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, "3b9903ce10ea")
    engine = create_engine(url)
    metadata = MetaData()
    metadata.reflect(engine)
    originals = {"admin_users": admins, "admin_sessions": sessions, **document["tables"]}
    counts = {}
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        for name, rows in originals.items():
            if name not in metadata.tables:
                continue
            table = metadata.tables[name]
            for row in rows:
                values = {key: value for key, value in row.items() if key in table.columns}
                for column in table.columns:
                    if column.type.__class__.__name__ == "DATETIME" and isinstance(values.get(column.name), str):
                        values[column.name] = datetime.fromisoformat(values[column.name])
                connection.execute(table.insert().values(**values))
            counts[name] = len(rows)
    for destination, operation in [("head", command.upgrade), ("3b9903ce10ea", command.downgrade), ("head", command.upgrade)]:
        operation(config, destination)
        with engine.connect() as connection:
            for name, expected in counts.items():
                assert connection.scalar(text(f"SELECT COUNT(*) FROM {name}")) == expected, (destination, name)
            assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
    engine.dispose()


def test_simplification_upgrade_keeps_published_tools_and_is_reversible(tmp_path, monkeypatch):
    url = "sqlite+pysqlite:///" + (tmp_path / "legacy.db").as_posix()
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, LEGACY)
    engine = create_engine(url)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")
    schema = json.dumps({"type": "object", "additionalProperties": False, "properties": {}})
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO applications VALUES ('app', 'legacy', 'Legacy', 'dev', 'active', NULL, :now)"), {"now": now})
        connection.execute(text("INSERT INTO connectors VALUES ('con', 'app', 'http_contract', 'https://legacy.test', '/m', '/h', "
                                "'api_key', 'active', 1, 5000, 0, NULL, :now, :now)"), {"now": now})
        for tool_id, status in (("live", "published"), ("checked", "validated")):
            connection.execute(text("INSERT INTO rest_tool_mappings (id, connector_id, method, path_template, timeout_ms, "
                                    "max_payload_bytes, query_params, pagination, safe_query, requires_user_context, tenant_field, "
                                    "audit_level) VALUES (:id, 'con', 'GET', '/items', 5000, 1024, '[]', '{}', 0, 1, 'tenant_id', 'standard')"),
                               {"id": "map_" + tool_id})
            connection.execute(text("INSERT INTO tool_definitions VALUES (:id, :key, :name, '1.0.0', 'con', :map, 'items', 'Items', "
                                    ":schema, '{}', '{\"allow_fields\": []}', 'read_only', :status, NULL, 'hash', 1, 'owner', :now)"),
                               {"id": tool_id, "key": f"legacy.items.{tool_id}", "name": f"legacy__items__{tool_id}",
                                "map": "map_" + tool_id, "schema": schema, "status": status, "now": now})
        connection.execute(text("INSERT INTO mcp_server_profiles VALUES ('prof', 'default', '/mcp', '{}', 'active', :now)"), {"now": now})
        connection.execute(text("INSERT INTO mcp_profile_tools VALUES ('link', 'prof', 'live', 1, 1)"))
        connection.execute(text("INSERT INTO skill_definitions VALUES ('skill', 'process_dataset', '1.0.0', 'published', 'x', 'd', '{}')"))

    command.upgrade(config, "head")
    tables = set(inspect(engine).get_table_names())
    assert not tables & {"mcp_server_profiles", "mcp_profile_tools", "skill_definitions", "approval_requests", "processing_jobs"}
    with engine.connect() as connection:
        rows = dict(connection.execute(text("SELECT id, status FROM tool_definitions")).all())
        assert rows == {"live": "published", "checked": "draft"}
        assert connection.scalar(text("SELECT template FROM tool_definitions WHERE id = 'live'")) == "read"
        # X-API-Key connectors now authenticate with the same secret as a bearer token.
        assert connection.scalar(text("SELECT auth_type FROM connectors WHERE id = 'con'")) == "bearer"

    command.downgrade(config, LEGACY)
    with engine.connect() as connection:
        linked = connection.execute(text("SELECT tool_id FROM mcp_profile_tools")).scalars().all()
        assert linked == ["live"]
        assert connection.scalar(text("SELECT key FROM mcp_server_profiles")) == "default"
        assert connection.scalar(text("SELECT COUNT(*) FROM tool_definitions")) == 2
    engine.dispose()
