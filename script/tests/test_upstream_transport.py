import asyncio
import io
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock

from aiohttp.test_utils import AioHTTPTestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import upstream_server


class Transport(AioHTTPTestCase):
    async def get_application(self):
        self.publish = Mock(return_value='https://github.com/ohhmm/openmind/pull/42')
        self.headers = {'Authorization': 'Bearer test'}
        return upstream_server.application('Bearer test', self.publish)

    async def test_health(self):
        self.assertEqual((await self.client.get('/health')).status, 200)
        self.publish.assert_not_called()

    async def test_authentication(self):
        for headers in ({}, {'Authorization': 'Bearer wrong'}):
            reply = await self.client.post('/', headers=headers, data=b'patch')
            self.assertEqual(reply.status, 401)
        self.publish.assert_not_called()

    async def test_recovery(self):
        self.publish.side_effect = [ValueError('Rejected'), self.publish.return_value]
        for status in (422, 200):
            reply = await self.client.post('/', headers=self.headers, data=b'patch')
            self.assertEqual(reply.status, status)
        self.assertEqual((await reply.text()).strip(), self.publish.return_value)
        self.assertEqual(self.publish.call_count, 2)

    async def test_busy_and_health(self):
        started = threading.Event()
        release = threading.Event()

        def wait_for_release(*args):
            started.set()
            release.wait(10)
            return self.publish.return_value

        self.publish.side_effect = wait_for_release
        active = asyncio.create_task(self.client.post('/', headers=self.headers, data=b'first'))
        try:
            self.assertTrue(await asyncio.to_thread(started.wait, 5))
            self.assertEqual((await self.client.get('/health')).status, 200)
            response = await self.client.post('/', headers=self.headers, data=b'second')
            self.assertEqual(response.status, 503)
        finally:
            release.set()
            self.assertEqual((await active).status, 200)

    async def test_limit(self):
        for size, status in [(upstream_server.limit, 200), (upstream_server.limit + 1, 413)]:
            data = io.BytesIO(b'x' * size)
            response = await self.client.post('/', headers=self.headers, data=data)
            self.assertEqual(response.status, status)
        self.publish.assert_called_once()

    async def test_input(self):
        reply = await self.client.post('/', headers=self.headers, data=b'')
        self.assertEqual(reply.status, 400)
        self.publish.assert_not_called()
        reply = await self.client.post('/', headers=dict(self.headers, **{'X-Patch-Branch': 'sh/example'}), data=b'patch\n')
        self.assertEqual(reply.status, 200)
        self.publish.assert_called_once_with(b'patch\n', 'sh/example')


if __name__ == '__main__':
    unittest.main()
