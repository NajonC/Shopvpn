"""T052 P09: real Telegram receipt callers refuse owned purchase origins first."""
import asyncio
import pytest

from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_t052_identification_and_delivery_origin import (
    BUYER, OTHER, OWNER, _open_db, _seed_catalog, _seed_origin_renewal,
)
from tests.integration.test_composite_typed_order_receipt_delivery import _invoke_tg_receipt


ORIGINS = [
    ("custom", "forward", BUYER),
    ("config", "forward", BUYER),
    ("config", "reverse", BUYER),
    ("stock", "forward", BUYER),
    ("stock", "reverse", BUYER),
    ("config", "reverse", None),
    ("stock", "reverse", None),
]


def seed(db, *, kind, link, marker, origin_owner=BUYER, target_owner=BUYER):
    ids = _seed_catalog(db)
    return _seed_origin_renewal(
        db, ids, target_kind="custom" if kind == "custom" else "config",
        link_mode=link, marker_on=marker, origin_owner=origin_owner,
        target_owner=target_owner, order_target_kind=kind,
    )


def bind_selected_fallback(db, monkeypatch, oid):
    # Isolate the caller from the already accepted database selection safeguard.
    # The selected row and all of its associations still come from real SQLite.
    monkeypatch.setattr(db, "get_latest_pending_order_awaiting_receipt", lambda uid: db.get_order(oid))


@pytest.mark.parametrize("caller", ["receive_receipt", "reseller_request_receipt_catch"])
@pytest.mark.parametrize("kind,link,target_owner", ORIGINS)
@pytest.mark.parametrize("marker", ["origin_order", "origin_product"])
@pytest.mark.parametrize("media", ["photo", "document"])
def test_owned_origin_refuses_before_receipt_read_save_forward(
    tmp_path, monkeypatch, caplog, caller, kind, link, target_owner, marker, media,
):
    db = _open_db(tmp_path, migrated=True)
    try:
        oid, _, _ = seed(db, kind=kind, link=link, marker=marker, target_owner=target_owner)
        topup = db.create_topup(BUYER, 75_000)
        bind_selected_fallback(db, monkeypatch, oid)
        reads, writes = [], []
        for name in ("set_order_receipt", "set_topup_receipt", "set_reseller_request_receipt"):
            original = getattr(db, name)
            def observe(*a, _name=name, _original=original, **kw):
                writes.append(_name)
                return _original(*a, **kw)
            monkeypatch.setattr(db, name, observe)

        class File:
            @property
            def file_id(self):
                reads.append(media)
                return "SECRET-P09-RECEIPT-ID"

        async def scenario():
            handler, msg, state, bot, log = await _invoke_tg_receipt(db, caller, oid, user_id=BUYER)
            msg.photo = [File()] if media == "photo" else None
            msg.document = File() if media == "document" else None
            before, fsm, data = dump(db), await state.get_state(), await state.get_data()
            for _ in range(2):
                with pytest.raises(ValueError, match="^composite_unsupported$") as error:
                    await handler(msg, state, bot)
                assert reads == [], "receipt payload was read before composite origin admission"
                assert writes == [], "receipt save happened before composite origin admission"
                assert log.events == [] and dump(db) == before
                assert await state.get_state() == fsm and await state.get_data() == data
                assert db.get_topup(topup)["receipt_file_id"] is None
                assert "SECRET-" not in str(error.value) + caplog.text
        asyncio.run(scenario())
    finally:
        db.close()


CONTROLS = [
    ("custom", "forward", "origin_order", OTHER, False),
    ("config", "forward", "origin_product", OTHER, False),
    ("config", "reverse", "origin_order", OTHER, False),
    ("stock", "reverse", "origin_product", OTHER, False),
    ("config", "reverse", "none", BUYER, True),
    ("custom", "forward", "none", BUYER, True),
]


@pytest.mark.parametrize("caller", ["receive_receipt", "reseller_request_receipt_catch"])
@pytest.mark.parametrize("kind,link,marker,origin_owner,premigration", CONTROLS)
def test_foreign_origin_and_premigration_receipts_still_save_and_forward(
    tmp_path, monkeypatch, caller, kind, link, marker, origin_owner, premigration,
):
    db = _open_db(tmp_path, migrated=not premigration)
    try:
        oid, _, _ = seed(db, kind=kind, link=link, marker=marker, origin_owner=origin_owner)
        bind_selected_fallback(db, monkeypatch, oid)
        async def scenario():
            handler, msg, state, bot, log = await _invoke_tg_receipt(db, caller, oid, user_id=BUYER)
            await handler(msg, state, bot)
            order = db.get_order(oid)
            assert order["receipt_file_id"] == "synthetic-photo-id" and order["receipt_type"] == "photo"
            assert order["admin_chat_id"] == OWNER and order["admin_message_id"] is not None
            assert sum(e.kind == "send_photo" and e.chat_id == OWNER for e in log.events) == 1
            if caller == "receive_receipt":
                assert await state.get_state() is None and await state.get_data() == {}
        asyncio.run(scenario())
    finally:
        db.close()


@pytest.mark.parametrize("representation", ["dict", "sqlite", "native_override"])
def test_composite_referral_gift_does_not_commit_claim_before_delivery(shop, monkeypatch, representation):
    """A crash after the database call must leave composite gift eligibility intact."""
    from tests.characterization.test_buy_start import BUYER as buyer, REFERRER as referrer, stock_product
    from tests.integration.test_composite_legacy_guards import as_row

    db = shop.db
    pid = stock_product(shop, links=2)
    if representation == "native_override":
        with db._get_conn() as conn:
            conn.execute("ALTER TABLE products ADD COLUMN service_kind TEXT")
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (pid,))
    original = db.get_product
    selected_kind = ["composite"]
    def product(key):
        row = original(key)
        if row is None:
            return None
        marker = "legacy" if representation == "native_override" else selected_kind[0]
        return as_row(dict(row, **({"service_kind": marker} if key == pid else {})),
                      "sqlite" if representation == "native_override" else representation)
    monkeypatch.setattr(db, "get_product", product)
    for key, value in {
        "referral_invite_bonus_enabled": "1", "referral_invite_bonus_amount": "5000",
        "referral_free_config_enabled": "1", "referral_free_config_threshold": "1",
        "referral_free_config_product_id": str(pid),
    }.items():
        db.set_setting(key, value)
    db.set_referred_by(buyer, referrer)
    result = db.apply_referral_invite_rewards(buyer, referrer)
    assert result == {"invite_bonus": 5000, "free_config_product_id": pid}
    assert db.get_wallet_credit(referrer) == 5000
    assert db.get_user(buyer)["referral_invite_bonus_given"] == 1
    assert db.get_user(referrer)["referral_free_config_given"] == 0, "composite gift claim committed before caller could refuse"
    assert db.get_user(buyer)["referral_first_purchase_rewarded"] == 0

    # Later ordinary eligibility survives; an earned legacy gift is retained.
    selected_kind[0] = "legacy"
    if representation == "native_override":
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?", (pid,))
    newcomer = 5199
    db.add_or_update_user(newcomer, "newcomer", "Newcomer")
    db.set_referred_by(newcomer, referrer)
    result = db.apply_referral_invite_rewards(newcomer, referrer)
    assert result == {"invite_bonus": 5000, "free_config_product_id": pid}
    assert db.get_wallet_credit(referrer) == 10000
    assert db.get_user(referrer)["referral_free_config_given"] == 1
    selected_kind[0] = "composite"
    last = 5200
    db.add_or_update_user(last, "last", "Last")
    db.set_referred_by(last, referrer)
    assert db.apply_referral_invite_rewards(last, referrer) == {"invite_bonus": 5000, "free_config_product_id": None}
    assert db.get_user(referrer)["referral_free_config_given"] == 1


from tests.characterization.test_buy_start import shop
