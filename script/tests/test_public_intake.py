import asyncio
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import AioHTTPTestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import upstream_server as server


class Intake(AioHTTPTestCase):
    async def get_application(self):
        return server.public_application(asyncio.Lock())

    async def test_guards(self):
        for name in ('Authorization', 'X-Patch-Expected', 'X-Patch-Branch', 'Content-Encoding'):
            reply = await self.client.post('/branches', data=b'diff', headers={name: 'unused'})
            self.assertIn(reply.status, (400, 415))
        reply = await self.client.post('/branches', data=b'')
        self.assertEqual(reply.status, 400)
        reply = await self.client.post('/branches', data=b'diff')
        self.assertEqual(reply.status, 429)

    async def test_limits(self):
        for data in (b"GIT binary patch", b"\x00", b"\xff"):
            with self.assertRaises(ValueError):
                server.intake(data)
        reply = await self.client.post('/branches', data=io.BytesIO(b'x' * (1024 * 1024 + 1)))
        self.assertEqual(reply.status, 413)

    async def test_submit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root).strip()
            git('init', '-q', '-b', 'main')
            git('config', 'user.name', 'Test')
            git('config', 'user.email', 'test@example.org')
            path = root / 'example.txt'
            path.write_text('before\n')
            git('add', 'example.txt')
            git('commit', '-qm', 'Initial')
            for remote in ('origin', 'upstream'):
                git('remote', 'add', remote, str(root))
                git('fetch', '-q', remote)
                git('remote', 'set-head', remote, 'main')
            path.write_text('after\n')
            diff = git('diff') + b'\n'
            with patch.object(server, 'directory', server.ContextVar('dir', default=root)):
                client = Path(os.environ['SUBMIT_SH']) if os.getenv('SUBMIT_SH') else None
                if client:
                    proc = await asyncio.create_subprocess_exec(str(client), cwd=root,
                        env=dict(os.environ, UPSTREAM_SERVER=str(self.server.make_url('/')), PATCH_CONFIG='/unused'),
                        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
                    out, _ = await proc.communicate(diff)
                    self.assertEqual(proc.returncode, 0)
                    key = out.decode().strip().split('/')[-1]
                else:
                    res = await self.client.post('/branches', data=diff)
                    self.assertEqual(res.status, 202)
                    key = (await res.text()).strip()
                self.assertEqual(key, await asyncio.to_thread(server.intake, diff))
                review = await self.client.get('/branches/' + key)
                self.assertEqual(await review.read(), diff)
                self.assertEqual(git('rev-list', '--count', 'main..incoming/' + key), b'1')
                self.assertEqual(git('diff') + b'\n', diff)
                self.assertFalse(git('branch', '-r', '--list', 'origin/incoming/*'))


if __name__ == '__main__':
    import unittest
    unittest.main()
