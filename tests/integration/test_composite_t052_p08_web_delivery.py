"""Independent web-delivery admission before settings, QR or Telegram effects."""
import asyncio

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()

from admin_panel import config_delivery_web as delivery
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_t052_p07_p08_admin_origins import MODES, seed
from tests.integration.test_composite_t052_p05_extra_gateway_payment import (
    BUYER, _open_db, p05_templates,
)


@pytest.mark.parametrize("representation", ["dict", "sqlite"])
@pytest.mark.parametrize("mode", (*(m for m in MODES if m != "bank_foreign_product_composite"), "order_composite", "catalog_composite",
                                  "custom_catalog_composite", "no_order_allowed", "no_db_allowed",
                                  "getter_failure_legacy", "getter_failure_composite", "getter_and_db_failure"))
def test_web_delivery_admission(p05_templates, tmp_path, monkeypatch, caplog, mode, representation):
    db = _open_db(p05_templates, tmp_path, migrated=mode != "premigration_schema_allowed")
    try:
        selected_mode = "bank_reverse_order_composite" if mode == "getter_failure_composite" else mode if mode in MODES else (
            "custom_origin_order_composite" if mode == "custom_catalog_composite"
            else "premigration_schema_allowed"
        )
        oid, blocked = seed(db, selected_mode)
        with db._get_conn() as conn:
            if mode == "order_composite":
                conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (oid,))
                blocked = True
            elif mode == "catalog_composite":
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=(SELECT product_id FROM orders WHERE id=?)", (oid,))
                blocked = True
            elif mode == "custom_catalog_composite":
                conn.execute("UPDATE orders SET service_kind='legacy'")
                conn.execute("ALTER TABLE custom_config_products ADD COLUMN service_kind TEXT")
                conn.execute("UPDATE custom_config_products SET service_kind='composite'")
                blocked = True
        for name in ("get_order", "get_product", "get_config_by_id", "get_custom_config_by_id",
                     "get_custom_config_owned", "get_custom_config_product"):
            real = getattr(db, name)
            def read(*args, _real=real, **kwargs):
                row = _real(*args, **kwargs)
                return as_row(dict(row), representation) if row is not None else None
            monkeypatch.setattr(db, name, read)
        events = []
        def flags(database):
            events.append(("flags", database is db or database is None))
            return True, False
        def qr(link):
            events.append(("qr", link))
            return b"synthetic-qr"
        async def photo(*args, **kwargs):
            events.append(("photo", args))
            return True
        async def send(*args, **kwargs):
            events.append(("send", args))
            return True
        async def fetch(*args, **kwargs):
            events.append(("fetch", args))
            return []
        monkeypatch.setattr(delivery, "_delivery_flags", flags)
        monkeypatch.setattr(delivery, "build_qr_bytes", qr)
        monkeypatch.setattr(delivery, "tg_send_photo", photo)
        monkeypatch.setattr(delivery, "tg_send", send)
        monkeypatch.setattr(delivery, "fetch_individual_links", fetch)
        before = dump(db)
        original_conn = db._get_conn
        if mode.startswith("getter_"):
            def unreadable(ident):
                raise RuntimeError("p08 getter unavailable")
            monkeypatch.setattr(db, "get_product", unreadable)
            if mode == "getter_and_db_failure":
                selected = db.get_order(oid)
                monkeypatch.setattr(db, "get_order", lambda ident: selected)
                def unavailable_conn():
                    raise RuntimeError("p08 db unavailable")
                monkeypatch.setattr(db, "_get_conn", unavailable_conn)
        async def invoke():
            await delivery.deliver_config_to_user_web(
                BUYER, "p08-secret-product", ["https://sub.example.invalid/p08-secret-link"],
                final_price=1000, order_id=None if mode == "no_order_allowed" else oid,
                db=None if mode == "no_db_allowed" else db, bot_token="p08-synthetic-token",
            )
        if mode == "getter_and_db_failure":
            with pytest.raises(RuntimeError, match="^p08 db unavailable$"):
                asyncio.run(invoke())
            assert not events, "failed classification fallback reached delivery"
        elif blocked:
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                asyncio.run(invoke())
            assert events == [], "web delivery touched settings/QR/send/fetch before admission"
            assert "p08-secret" not in caplog.text
        else:
            asyncio.run(invoke())
            assert [e[0] for e in events] == ["flags", "qr", "photo", "send", "send"]
            assert events[1][1] == "https://sub.example.invalid/p08-secret-link"
            assert all(e[1][0:2] == ("p08-synthetic-token", BUYER) for e in events if e[0] in {"photo", "send"})
        monkeypatch.setattr(db, "_get_conn", original_conn)
        assert dump(db) == before
    finally:
        db.close()
