"""Synthetic privacy gate tests; no Zalo network or account credentials."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from zalo_connector.access import keeps_chat, should_respond
from zalo_connector.inbound import ZaloInbound, source_time, to_observed
from zalo_connector.models import AccountConfig, ChannelKind
from zalo_connector.personal.channel import ZaloPersonalChannel


class StrictAdmission(unittest.IsolatedAsyncioTestCase):
    def account(self, **changes):
        return AccountConfig(id='test',label='Synthetic',channel=ChannelKind.ZALO_PERSONAL,strict_admission=True,**changes)

    def test_unknown_dm_and_group_are_closed(self):
        account = self.account()
        for group in (False,True):
            self.assertFalse(keeps_chat(account,thread_id='unknown',is_group=group))
            self.assertFalse(should_respond(account,ZaloInbound('test','unknown',group,'unknown','Owner display name','m1','hi',mentions_me=True)).respond)

    def test_explicit_dm_list_is_separate_from_response_allowlist(self):
        account = self.account(listen_user_ids=['friend'])
        self.assertTrue(keeps_chat(account,thread_id='friend',is_group=False))
        self.assertFalse(keeps_chat(account,thread_id='another',is_group=False))

    def test_legacy_default_unchanged(self):
        account = AccountConfig(id='test',label='Legacy',channel=ChannelKind.ZALO_PERSONAL)
        self.assertTrue(keeps_chat(account,thread_id='any-dm',is_group=False))

    def test_absent_provider_timestamp_stays_absent(self):
        observed = to_observed('zalo-test',ZaloInbound('test','dm',False,'u','User','m','text'),answered=False)
        self.assertEqual(observed.metadata['source_at'],'')
        self.assertEqual(source_time({'ts':1760000000000}),'2025-10-09T08:53:20+00:00')

    async def test_personal_unknown_body_never_reaches_contacts_or_outbox(self):
        channel = SimpleNamespace(account=self.account(),_receive=AsyncMock(),_api=SimpleNamespace(own_id='bot'),
            listening=True,own_id='bot',_heard=AsyncMock(),_courtesy=AsyncMock(),_tell=AsyncMock())
        await ZaloPersonalChannel.handle(channel,{'threadId':'unapproved','type':1,'data':{'uidFrom':'u1','msgId':'m1','dName':'Owner','content':'secret unknown body'}})
        channel._heard.assert_not_awaited()
        channel._receive.assert_not_awaited()
        channel._tell.assert_not_awaited()
