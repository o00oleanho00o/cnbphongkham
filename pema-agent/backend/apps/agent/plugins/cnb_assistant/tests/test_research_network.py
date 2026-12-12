"""Public network boundaries; controlled HTTP transport/DNS, no real external requests."""

import asyncio
import unittest
from unittest.mock import AsyncMock

import httpx
from cnb_assistant.domain import CnbError
from cnb_assistant.research import outbound_policy, public_url

from agentcore.harness.tools.builtin.netguard import FetchError, _PinnedBackend, fetch, is_public


class ResearchNetwork(unittest.IsolatedAsyncioTestCase):
    async def test_non_public_and_credential_urls_are_rejected_without_network(self):
        for url in [
            "file:///tmp/a",
            "http://example.com/",
            "https://localhost/",
            "https://a.local/",
            "https://127.0.0.1/",
            "https://169.254.169.254/",
            "https://[::1]/",
            "https://[::ffff:127.0.0.1]/",
            "https://224.0.0.1/",
            "https://user:pass@example.com/",
            "https://@example.com/",
            "https://example.com:8443/",
            "https://example.com/?access_token=secret",
            "https://example.com/?Api_Key=secret",
        ]:
            with self.subTest(url=url), self.assertRaises(CnbError):
                public_url(url)
        self.assertEqual(public_url("https://example.com/path#fragment"), "https://example.com/path")
        for address in [
            "127.0.0.1",
            "10.0.0.1",
            "169.254.169.254",
            "::1",
            "::ffff:127.0.0.1",
            "224.0.0.1",
            "ff02::1",
        ]:
            self.assertFalse(is_public(address), address)

    async def test_dns_private_response_is_blocked_before_http(self):
        called = []

        async def resolver(host, port):
            return ["10.0.0.9"]

        async def handler(request):
            called.append(str(request.url))
            return httpx.Response(200, text="secret")

        with self.assertRaises(FetchError) as denied:
            await fetch(
                "https://public-name.example/",
                resolver=resolver,
                transport=httpx.MockTransport(handler),
                url_policy=outbound_policy,
            )
        self.assertEqual(denied.exception.kind, "blocked")
        self.assertEqual(called, [])

    async def test_redirect_downgrade_private_ip_and_credentials_are_checked(self):
        async def resolver(host, port):
            return ["93.184.216.34"]

        for location in [
            "http://public-name.example/",
            "https://127.0.0.1/",
            "https://user:pass@public-name.example/",
        ]:
            called = []

            async def handler(request):
                called.append(str(request.url))
                return httpx.Response(302, headers={"location": location})

            with self.subTest(location=location), self.assertRaises(FetchError) as denied:
                await fetch(
                    "https://public-name.example/",
                    resolver=resolver,
                    transport=httpx.MockTransport(handler),
                    url_policy=outbound_policy,
                )
            self.assertEqual(denied.exception.kind, "blocked")
            self.assertEqual(len(called), 1)

    async def test_redirect_never_forwards_cookies_or_authorization(self):
        requests = []

        async def resolver(host, port):
            return ["93.184.216.34"]

        async def handler(request):
            requests.append(request)
            if len(requests) == 1:
                return httpx.Response(
                    302,
                    headers={
                        "location": "https://public-name.example/final",
                        "set-cookie": "track=private; Path=/",
                    },
                )
            return httpx.Response(200, text="public text")

        result = await fetch(
            "https://public-name.example/",
            resolver=resolver,
            transport=httpx.MockTransport(handler),
            url_policy=outbound_policy,
        )
        self.assertEqual(result.data, b"public text")
        self.assertEqual(len(requests), 2)
        self.assertNotIn("cookie", requests[-1].headers)
        self.assertNotIn("authorization", requests[-1].headers)

    async def test_transport_connects_only_to_checked_pin_and_rejects_unchecked_hosts(self):
        inner = AsyncMock()
        inner.connect_tcp.return_value = "stream"
        backend = _PinnedBackend(inner)
        backend.pins["public-name.example"] = "93.184.216.34"
        self.assertEqual(await backend.connect_tcp("public-name.example", 443), "stream")
        self.assertEqual(inner.connect_tcp.await_args.args, ("93.184.216.34", 443))
        with self.assertRaises(Exception):
            await backend.connect_tcp("unchecked.example", 443)
        self.assertEqual(inner.connect_tcp.await_count, 1)

    async def test_body_size_compression_redirect_count_and_deadline_are_bounded(self):
        async def resolver(host, port):
            return ["93.184.216.34"]

        response = await fetch(
            "https://public-name.example/",
            max_bytes=16,
            resolver=resolver,
            transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"x" * 100)),
            url_policy=outbound_policy,
        )
        self.assertEqual(response.data, b"x" * 16)
        self.assertTrue(response.truncated)
        with self.assertRaises(FetchError):
            await fetch(
                "https://public-name.example/",
                resolver=resolver,
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(
                        200, headers={"content-encoding": "gzip"}, stream=httpx.ByteStream(b"compressed")
                    )
                ),
                url_policy=outbound_policy,
            )
        calls = []

        def redirect(request):
            calls.append(request)
            return httpx.Response(302, headers={"location": "https://public-name.example/again"})

        with self.assertRaises(FetchError) as denied:
            await fetch(
                "https://public-name.example/",
                max_redirects=1,
                resolver=resolver,
                transport=httpx.MockTransport(redirect),
                url_policy=outbound_policy,
            )
        self.assertEqual(denied.exception.kind, "redirects")
        self.assertEqual(len(calls), 2)

        async def slow(request):
            await asyncio.sleep(0.2)
            return httpx.Response(200, text="late")

        with self.assertRaises(FetchError) as denied:
            await fetch(
                "https://public-name.example/",
                timeout_s=0.02,
                resolver=resolver,
                transport=httpx.MockTransport(slow),
                url_policy=outbound_policy,
            )
        self.assertEqual(denied.exception.kind, "timeout")
