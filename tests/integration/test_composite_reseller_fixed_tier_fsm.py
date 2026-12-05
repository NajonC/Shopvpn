"""T050-CG-P03: real migrated/pre-migration SQLite FSM tests for fixed-tier/model reseller request callers."""

from __future__ import annotations

import asyncio
import inspect
from pathlib import Path

import pytest

from tests._harness.legacy_bot import (
    FakeCallbackQuery,
    FakeMessage,
    FakeUser,
    RecordingBot,
    TelegramEvent,
    TelegramLog,
    find_handler,
    make_state,
    use_synthetic_bot_settings,
)

use_synthetic_bot_settings()

import database
import handlers_user
from composite import migrations
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 2001
COMP_NAME = "SECRET-P3-FSM-COMP"


class _CallbackWithMarkup(FakeCallbackQuery):
    """Fake callback recording reply_markup and carrying bot for _resreq_notify/_resreq_finalize."""

    def __init__(
        self,
        log: TelegramLog,
        from_user: FakeUser,
        data: str,
        message: FakeMessage,
        bot: RecordingBot,
    ) -> None:
        super().__init__(log, from_user, data, message)
        self.bot = bot

    async def answer(
        self, text=None, show_alert=None, reply_markup=None, **kwargs
    ) -> bool:
        self.log.record(
            TelegramEvent(
                "callback_answer",
                None,
                None,
                text,
                reply_markup=reply_markup,
                show_alert=bool(show_alert),
            )
        )
        return True


def _table_columns(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {
            row["name"]
            for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }


def _open_main_db(tmp_path: Path, *, migrated: bool) -> database.Database:
    db_path = tmp_path / "main.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    if migrated:
        db.close()
        pre_upgrade = tmp_path / "pre_upgrade"
        pre_upgrade.mkdir()
        migrations.migrate(
            migrations.AuthorizedPaths(
                main=db_path,
                tenants=(),
                fsm=(),
                pre_upgrade_dir=pre_upgrade,
                base_dir=tmp_path,
            ),
            expected_release="001-composite-subscriptions-p3-fsm",
        )
        db = database.Database(str(db_path))
        assert "service_kind" in _table_columns(db, "products")
    else:
        with db._get_conn() as conn:
            tables = [
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            ]
        assert tables
        for table in tables:
            assert "service_kind" not in _table_columns(db, table)
    db.add_or_update_user(BUYER, "buyer2001", "Buyer")
    assert type(db).get_product is database.Database.get_product
    assert type(db).get_all_products is database.Database.get_all_products
    assert (
        type(db).get_reseller_fixed_products
        is database.Database.get_reseller_fixed_products
    )
    return db


def _mark_product_composite(db: database.Database, product_id: int) -> None:
    with db._get_conn() as conn:
        cur = conn.execute(
            "UPDATE products SET service_kind='composite' WHERE id=?",
            (product_id,),
        )
        assert cur.rowcount == 1


def _resreq_callers(db: database.Database):
    router = handlers_user.create_user_router(db, is_main_bot=True)
    after_basics = inspect.getclosurevars(
        find_handler(router, "message", "reseller_request_volume")
    ).nonlocals["_resreq_after_basics"]
    step_supply_model = inspect.getclosurevars(
        find_handler(router, "callback_query", "reseller_request_miniapp")
    ).nonlocals["_resreq_step_supply_model"]
    supply_model_cb = find_handler(
        router, "callback_query", "reseller_request_supply_model"
    )
    return {
        "after_basics_tier": after_basics,
        "step_supply_model_single": step_supply_model,
        "supply_model_callback": supply_model_cb,
    }


def _fixed_caller_spec(caller: str):
    if caller == "after_basics_tier":
        return (
            "preserved",
            {
                "resreq_tier": "gold",
                "resreq_volume": 0,
                "resreq_text": "Synthetic tier",
                "keep": 7,
            },
        )
    if caller == "step_supply_model_single":
        return (
            "preserved",
            {
                "resreq_axes": {
                    "reseller_axis_supply_volume_enabled": False,
                    "reseller_axis_supply_fixed_product_enabled": True,
                },
                "resreq_volume": 100,
                "resreq_text": "Synthetic single",
                "resreq_bot_choice": "none",
                "keep": 7,
            },
        )
    if caller == "supply_model_callback":
        return (
            "ResellerRequestFlow:waiting_supply_model",
            {
                "resreq_volume": 100,
                "resreq_text": "Synthetic cb",
                "resreq_bot_choice": "none",
                "keep": 7,
            },
        )
    raise ValueError(f"unknown caller: {caller}")


def _build_event(
    caller: str,
    log: TelegramLog,
    bot: RecordingBot,
    *,
    callback_data: str = "resreq_supply:fixed_product",
):
    msg = FakeMessage(log, BUYER, from_user=FakeUser(BUYER))
    msg.bot = bot
    if caller == "supply_model_callback":
        return _CallbackWithMarkup(log, msg.from_user, callback_data, msg, bot)
    return msg


def _inline_callbacks(log: TelegramLog) -> list[str]:
    return [
        btn.callback_data
        for ev in log.events
        if ev.reply_markup and hasattr(ev.reply_markup, "inline_keyboard")
        for row in ev.reply_markup.inline_keyboard
        for btn in row
        if btn.callback_data is not None
    ]


def _inline_button_texts(log: TelegramLog) -> list[str]:
    return [
        btn.text
        for ev in log.events
        if ev.reply_markup and hasattr(ev.reply_markup, "inline_keyboard")
        for row in ev.reply_markup.inline_keyboard
        for btn in row
        if btn.text is not None
    ]


@pytest.mark.parametrize(
    "caller",
    ["after_basics_tier", "step_supply_model_single", "supply_model_callback"],
)
@pytest.mark.parametrize(
    "catalog_mode",
    ["all_auto_composite", "setting_only_composite"],
)
def test_fixed_tier_or_model_all_composite_refused_before_fsm_transition(
    tmp_path, caplog, caller, catalog_mode
):
    db = _open_main_db(tmp_path, migrated=True)
    try:
        cat = db.add_category("Supply Cat")
        if catalog_mode == "setting_only_composite":
            db.add_product(
                cat,
                "Legacy Supply",
                70000,
                duration_days=30,
                is_auto_provision=True,
                auto_provision_volume_gb=10,
            )
        comp_pid = db.add_product(
            cat,
            COMP_NAME,
            90000,
            duration_days=30,
            is_auto_provision=True,
            auto_provision_volume_gb=20,
        )
        _mark_product_composite(db, comp_pid)
        if catalog_mode == "setting_only_composite":
            db.set_setting("reseller_fixed_product_ids", str(comp_pid))

        callers = _resreq_callers(db)
        fn = callers[caller]
        initial_state, initial_data = _fixed_caller_spec(caller)
        before = dump(db)

        async def _run():
            log = TelegramLog()
            bot = RecordingBot(log)
            event = _build_event(caller, log, bot)
            state = make_state(BUYER)
            await state.set_state(initial_state)
            await state.update_data(**initial_data)

            with caplog.at_level("WARNING"):
                with pytest.raises(ValueError, match="^composite_unsupported$"):
                    await fn(event, state)

            assert await state.get_state() == initial_state
            assert await state.get_data() == initial_data
            assert log.events == []

        asyncio.run(_run())
        assert dump(db) == before
        assert db.list_reseller_requests() == []
        assert COMP_NAME not in caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "caller",
    ["after_basics_tier", "step_supply_model_single", "supply_model_callback"],
)
def test_fixed_tier_or_model_mixed_menu_filters_composite_and_preserves_legacy(
    tmp_path, caplog, caller
):
    db = _open_main_db(tmp_path, migrated=True)
    try:
        cat = db.add_category("Mixed Supply Cat")
        comp_pid = db.add_product(
            cat,
            COMP_NAME,
            90000,
            duration_days=30,
            is_auto_provision=True,
            auto_provision_volume_gb=20,
        )
        _mark_product_composite(db, comp_pid)
        leg_pid = db.add_product(
            cat,
            "Legacy Supply",
            70000,
            duration_days=30,
            is_auto_provision=True,
            auto_provision_volume_gb=10,
        )
        assert db.get_product(leg_pid)["service_kind"] == "legacy"

        callers = _resreq_callers(db)
        fn = callers[caller]
        initial_state, initial_data = _fixed_caller_spec(caller)
        before = dump(db)

        async def _run():
            log = TelegramLog()
            bot = RecordingBot(log)
            event = _build_event(caller, log, bot)
            state = make_state(BUYER)
            await state.set_state(initial_state)
            await state.update_data(**initial_data)

            with caplog.at_level("WARNING"):
                await fn(event, state)

            return log, await state.get_state(), await state.get_data()

        log, end_state, end_data = asyncio.run(_run())
        buttons = _inline_callbacks(log)
        text = "\n".join(ev.text or "" for ev in log.events)
        btn_texts = "\n".join(_inline_button_texts(log))

        assert str(end_state).endswith(":waiting_supply_product")
        assert end_data["resreq_supply_model"] == "fixed_product"
        if caller == "after_basics_tier":
            assert end_data["resreq_bot_choice"] == "dedicated"
            assert end_data["resreq_wants_web_panel"] == 1
            assert end_data["resreq_wants_miniapp"] == 1
        assert f"resreq_supplyprod:{leg_pid}" in buttons
        assert f"resreq_supplyprod:{comp_pid}" not in buttons, (
            "p3 fixed-tier/model mixed menu exposed composite supply button"
        )
        assert COMP_NAME not in text
        assert COMP_NAME not in btn_texts
        assert COMP_NAME not in caplog.text
        assert dump(db) == before
        assert db.list_reseller_requests() == []
    finally:
        db.close()


@pytest.mark.parametrize(
    "caller",
    ["after_basics_tier", "step_supply_model_single", "supply_model_callback"],
)
def test_fixed_tier_or_model_genuine_empty_catalog_fallback_preserved(
    tmp_path, caller
):
    db = _open_main_db(tmp_path, migrated=True)
    try:
        cat = db.add_category("Empty Fixed Cat")
        inactive_comp = db.add_product(
            cat,
            "SECRET-P3-INACTIVE-COMP",
            80000,
            duration_days=30,
            is_auto_provision=True,
            auto_provision_volume_gb=10,
        )
        db.toggle_product(inactive_comp)
        assert db.get_product(inactive_comp)["is_active"] == 0
        _mark_product_composite(db, inactive_comp)

        non_auto_comp = db.add_product(
            cat,
            "SECRET-P3-NONAUTO-COMP",
            90000,
            duration_days=30,
            is_auto_provision=False,
        )
        _mark_product_composite(db, non_auto_comp)
        assert db.get_reseller_fixed_products() == []

        callers = _resreq_callers(db)
        fn = callers[caller]
        initial_state, initial_data = _fixed_caller_spec(caller)

        async def _run():
            log = TelegramLog()
            bot = RecordingBot(log)
            event = _build_event(caller, log, bot)
            state = make_state(BUYER)
            await state.set_state(initial_state)
            await state.update_data(**initial_data)
            await fn(event, state)
            return log, await state.get_state(), await state.get_data()

        log, end_state, end_data = asyncio.run(_run())
        assert end_state is None
        assert end_data == {}
        text = "\n".join(e.text or "" for e in log.events)
        assert "SECRET-P3-INACTIVE-COMP" not in text
        assert "SECRET-P3-NONAUTO-COMP" not in text

        if caller == "after_basics_tier":
            assert any(
                "فعلاً محصولی برای خرید عمده تعریف نشده است" in (e.text or "")
                for e in log.events
            )
            assert db.list_reseller_requests() == []
        else:
            assert any(
                "به «اعتبار حجمی» تغییر یافت" in (e.text or "") for e in log.events
            )
            reqs = db.list_reseller_requests()
            assert len(reqs) == 1
            req = reqs[0]
            assert (
                req["user_id"],
                req["supply_model"],
                req["supply_product_id"],
                req["volume_gb"],
                req["status"],
            ) == (BUYER, "volume_credit", None, 100, "pending_review")
            assert (
                len(
                    [
                        e
                        for e in log.events
                        if e.kind == "send_message" and e.chat_id == OWNER
                    ]
                )
                == 1
            )
    finally:
        db.close()


@pytest.mark.parametrize(
    "control",
    [
        "after_basics_vip_volume_with_all_composite_fixed",
        "step_supply_model_single_volume_with_all_composite_fixed",
        "step_supply_model_both_options_with_all_composite_fixed",
        "supply_model_callback_volume_with_all_composite_fixed",
        "premigration_after_basics_fixed",
        "premigration_step_supply_model_fixed",
        "premigration_supply_model_callback_fixed",
    ],
)
def test_nonfixed_and_premigration_resreq_controls(tmp_path, control):
    migrated = not control.startswith("premigration_")
    db = _open_main_db(tmp_path, migrated=migrated)
    try:
        cat = db.add_category("Control Cat")
        if migrated:
            comp_pid = db.add_product(
                cat,
                COMP_NAME,
                90000,
                duration_days=30,
                is_auto_provision=True,
                auto_provision_volume_gb=20,
            )
            _mark_product_composite(db, comp_pid)
            leg_pid = None
        else:
            leg_pid = db.add_product(
                cat,
                "Legacy Supply",
                70000,
                duration_days=30,
                is_auto_provision=True,
                auto_provision_volume_gb=10,
            )

        callers = _resreq_callers(db)
        before = dump(db)

        if control == "after_basics_vip_volume_with_all_composite_fixed":
            caller = "after_basics_tier"
            initial_state = "preserved"
            initial_data = {
                "resreq_tier": "vip",
                "resreq_volume": 250,
                "resreq_text": "VIP req",
                "keep": 7,
            }
            cb_data = ""
        elif control == "step_supply_model_single_volume_with_all_composite_fixed":
            caller = "step_supply_model_single"
            initial_state = "preserved"
            initial_data = {
                "resreq_axes": {
                    "reseller_axis_supply_volume_enabled": True,
                    "reseller_axis_supply_fixed_product_enabled": False,
                },
                "resreq_volume": 100,
                "resreq_text": "Single vol",
                "resreq_bot_choice": "none",
            }
            cb_data = ""
        elif control == "step_supply_model_both_options_with_all_composite_fixed":
            caller = "step_supply_model_single"
            initial_state = "preserved"
            initial_data = {
                "resreq_axes": {
                    "reseller_axis_supply_volume_enabled": True,
                    "reseller_axis_supply_fixed_product_enabled": True,
                },
                "resreq_volume": 100,
                "resreq_text": "Both",
                "resreq_bot_choice": "none",
            }
            cb_data = ""
        elif control == "supply_model_callback_volume_with_all_composite_fixed":
            caller = "supply_model_callback"
            initial_state = "ResellerRequestFlow:waiting_supply_model"
            initial_data = {
                "resreq_volume": 100,
                "resreq_text": "CB vol",
                "resreq_bot_choice": "none",
            }
            cb_data = "resreq_supply:volume_credit"
        else:
            caller = {
                "premigration_after_basics_fixed": "after_basics_tier",
                "premigration_step_supply_model_fixed": "step_supply_model_single",
                "premigration_supply_model_callback_fixed": "supply_model_callback",
            }[control]
            initial_state, initial_data = _fixed_caller_spec(caller)
            cb_data = "resreq_supply:fixed_product"

        fn = callers[caller]

        async def _run():
            log = TelegramLog()
            bot = RecordingBot(log)
            event = _build_event(caller, log, bot, callback_data=cb_data)
            state = make_state(BUYER)
            await state.set_state(initial_state)
            await state.update_data(**initial_data)
            await fn(event, state)
            return log, await state.get_state(), await state.get_data()

        log, end_state, end_data = asyncio.run(_run())
        buttons = _inline_callbacks(log)

        if control in (
            "after_basics_vip_volume_with_all_composite_fixed",
            "step_supply_model_single_volume_with_all_composite_fixed",
            "supply_model_callback_volume_with_all_composite_fixed",
        ):
            reqs = db.list_reseller_requests()
            assert len(reqs) == 1
            req = reqs[0]
            expected_tier = (
                "vip"
                if control == "after_basics_vip_volume_with_all_composite_fixed"
                else None
            )
            expected_vol = (
                250
                if control == "after_basics_vip_volume_with_all_composite_fixed"
                else 100
            )
            assert (
                req["user_id"],
                req["supply_model"],
                req["tier_code"],
                req["volume_gb"],
                req["status"],
            ) == (BUYER, "volume_credit", expected_tier, expected_vol, "pending_review")
            assert (
                len(
                    [
                        e
                        for e in log.events
                        if e.kind == "send_message" and e.chat_id == OWNER
                    ]
                )
                == 1
            )
            assert end_state is None
            assert end_data == {}
        elif control == "step_supply_model_both_options_with_all_composite_fixed":
            assert str(end_state).endswith(":waiting_supply_model")
            assert "resreq_supply:volume_credit" in buttons
            assert "resreq_supply:fixed_product" in buttons
            assert db.list_reseller_requests() == []
            assert dump(db) == before
        else:
            assert str(end_state).endswith(":waiting_supply_product")
            assert end_data["resreq_supply_model"] == "fixed_product"
            assert f"resreq_supplyprod:{leg_pid}" in buttons
            assert db.list_reseller_requests() == []
            assert dump(db) == before
    finally:
        db.close()
