"""T052-P11: secret ordering, opaque authority, and repeat-safe dedicated completion."""
import asyncio
from types import SimpleNamespace

import pytest

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, find_handler
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, project, OWNER
from tests.integration.test_composite_dedicated_fulfillment import dedicated, prepared, dedicated_positive


@pytest.mark.parametrize('entry', ['token', 'owner'])
@pytest.mark.parametrize('marker', ['primary', 'request', 'secondary'])
def test_composite_refusal_precedes_untrusted_text(dedicated, monkeypatch, entry, marker):
    c = dedicated
    req = prepared(c, 'list' if marker == 'secondary' else 'single')
    if marker == 'request':
        with c.db._get_conn() as conn:
            conn.execute('ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT')
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?", (req['id'],))
    else:
        project(c, monkeypatch, 'composite')
    before = dump(c.db)
    log = TelegramLog()
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=OWNER, user_id=OWNER))
    class Input:
        from_user = FakeUser(OWNER)
        @property
        def text(self):
            raise AssertionError('composite admission read token/owner input before refusal')
        async def answer(self, text, **kw):
            await FakeMessage(log, OWNER).answer(text, **kw)
    async def run():
        await state.set_state('preserved')
        await state.update_data(resreq_request_id=req['id'], keep=7)
        handler = find_handler(c.router, 'message', 'reseller_request_bot_token' if entry == 'token' else 'reseller_request_owner_id')
        await handler(Input(), state)
        assert await state.get_state() == 'preserved'
        assert await state.get_data() == {'resreq_request_id': req['id'], 'keep': 7}
    asyncio.run(run())
    assert c.effects == [] and dump(c.db) == before and not c.path.parent.exists()
    assert len(log.events) == 1 and log.events[0].text == 'composite_unsupported'
    assert log.events[0].reply_markup is None


@pytest.mark.parametrize('entry', ['continue', 'externalok', 'externalno'])
def test_foreign_dedicated_callback_is_opaque(dedicated, monkeypatch, entry):
    c = dedicated
    req = prepared(c, external=entry.startswith('external'))
    project(c, monkeypatch, 'composite')
    before = dump(c.db)
    log = TelegramLog()
    actor = 6203
    msg = FakeMessage(log, actor, from_user=FakeUser(actor))
    names = {'continue': ('reseller_request_continue', 'resreq_continue:'),
             'externalok': ('reseller_request_owner_confirm_external', 'resreq_ownerx_ok:'),
             'externalno': ('reseller_request_owner_reject_external', 'resreq_ownerx_no:')}
    name, prefix = names[entry]
    call = FakeCallbackQuery(log, FakeUser(actor), prefix + str(req['id']), msg)
    async def run():
        handler = find_handler(c.router, 'callback_query', name)
        if entry == 'continue':
            state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=actor, user_id=actor))
            await state.update_data(keep=7)
            await handler(call, state)
            assert await state.get_data() == {'keep': 7}
        else:
            await handler(call, c.bot, SimpleNamespace())
    asyncio.run(run())
    assert dump(c.db) == before and not c.path.parent.exists() and c.effects == []
    assert len(log.events) == 1 and 'composite' not in log.events[0].text.lower()
    assert 'synthetic_dedicated_bot' not in str(log.events)


def test_dedicated_repeat_does_not_repeat_registration_or_credit(dedicated, monkeypatch):
    c = dedicated
    req = prepared(c)
    project(c, monkeypatch, 'legacy')
    asyncio.run(c.finalize(req, c.bot, SimpleNamespace()))
    dedicated_positive(c, req)
    before = dump(c.db)
    effects, messages = list(c.effects), list(c.messages)
    # Keep the real claim's refusal on a repeat; the original fixture insists on first success.
    monkeypatch.setattr(c.db, 'claim_reseller_request_finalization',
                        lambda rid: type(c.db).claim_reseller_request_finalization(c.db, rid))
    asyncio.run(c.finalize(req, c.bot, SimpleNamespace()))
    assert dump(c.db) == before and c.effects == effects and c.messages == messages


@pytest.mark.parametrize('entry', ['selfok', 'externalok', 'finalize'])
def test_composite_refusal_precedes_stored_token_read(dedicated, monkeypatch, entry):
    c = dedicated
    req = prepared(c, external=entry == 'externalok')
    project(c, monkeypatch, 'composite')
    class ProtectedRequest(dict):
        def __getitem__(self, key):
            if key in ('bot_token', 'bot_username'):
                raise AssertionError('composite admission read stored token before refusal')
            return super().__getitem__(key)
    protected = ProtectedRequest(req)
    real = c.db.get_reseller_request
    monkeypatch.setattr(c.db, 'get_reseller_request', lambda rid: protected if rid == req['id'] else real(rid))
    before = dump(c.db)
    log = TelegramLog()
    call = FakeCallbackQuery(log, FakeUser(OWNER), f"resreq_ownerx_ok:{req['id']}", FakeMessage(log, OWNER))
    async def run():
        if entry == 'finalize':
            await c.finalize(protected, c.bot, SimpleNamespace())
        elif entry == 'externalok':
            await find_handler(c.router, 'callback_query', 'reseller_request_owner_confirm_external')(call, c.bot, SimpleNamespace())
        else:
            state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=OWNER, user_id=OWNER))
            await state.update_data(resreq_request_id=req['id'], keep=7)
            await find_handler(c.router, 'callback_query', 'reseller_request_owner_id_confirmed')(call, state, c.bot, SimpleNamespace())
            assert await state.get_data() == {'resreq_request_id': req['id'], 'keep': 7}
    asyncio.run(run())
    assert dump(c.db) == before and c.effects == [] and not c.path.parent.exists()
    if entry == 'finalize':
        assert len(c.messages) == 1 and c.messages[0][:2] == (OWNER, 'composite_unsupported')
    else:
        assert len(log.events) == 1 and log.events[0].text == 'composite_unsupported'
