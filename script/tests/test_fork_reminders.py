import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fork_reminders as monitor


class Reminders(unittest.TestCase):
    def test_paths(self):
        def classify(files):
            return monitor.eligibility(dict(ahead_by=1, behind_by=0, files=files))

        for path in ('ci.yml', 'ci.yaml', '.env', '.env.local', '.github/actions/tool', 'a.env', 'run.sh', 'cmake/lib', 'utils/tool'):
            with self.subTest(path=path):
                self.assertIn('review', classify([dict(filename=path)]))
        for path in ('omnn/math/test/a.cpp', 'script/tests/x.cpp'):
            file = dict(filename=path, deletions=0, patch='+ok')
            self.assertEqual('Ready for PR', classify([file]))
            self.assertIn('review', classify([dict(file, deletions=1)]))
            self.assertIn('review', classify([dict(filename=path)]))
        self.assertIn('review', classify([dict(filename='file', previous_filename='a.sh')]))
        self.assertIn('review', classify([dict(filename='file', previous_filename='tests/x')]))
        self.assertEqual('Ready for PR', classify([dict(filename='src/tester.cpp')]))
        self.assertIn('review', classify([dict(filename='x')] * 300))

    def test_public_forks(self):
        with patch.object(monitor.subprocess, 'check_output', return_value=b''), \
                patch.object(monitor, 'api', return_value=dict(sha='base')), \
                patch.object(monitor, 'scan', return_value=[]) as scan, patch.dict(os.environ, BRANCH='', PUBLISH='0'), \
                patch.object(sys, 'stdin', io.StringIO('a/repo\nb/repo\n')):
            monitor.main()
            scan.assert_called_once_with('base', set(), ['a/repo', 'b/repo'], False, None)

    def test_single_branch(self):
        with patch.object(monitor, 'branches', return_value=[('one', 'a'), ('two', 'b')]), \
                patch.object(monitor, 'api', return_value=dict(ahead_by=0)) as api:
            monitor.scan('base', set(), ['a/repo'], branch='b')
            api.assert_called_once_with('ohhmm/openmind/compare/base...two?per_page=1')
            with self.assertRaises(SystemExit):
                monitor.scan('base', set(), ['a/repo'], branch='missing')

    def test_branch_sources(self):
        with patch.object(subprocess, 'check_output', return_value='sha\tfeature/x\n'):
            self.assertEqual([('sha', 'feature/x')], monitor.branches('a/repo'))
        with patch.object(subprocess, 'check_output', side_effect=subprocess.CalledProcessError(1, 'git')), \
                patch.object(monitor, 'items', return_value=[dict(name='feature/x', commit=dict(sha='sha'))]):
            self.assertEqual([('sha', 'feature/x')], monitor.branches('a/repo'))

    def test_single_publish_leaves_reminder_alone(self):
        with patch.dict(os.environ, BRANCH='feature/x', PUBLISH='1'), \
                patch.object(sys, 'stdin', io.StringIO('a/repo')), patch('builtins.print'), \
                patch.object(monitor, 'api', return_value=dict(sha='base')), \
                patch.object(subprocess, 'check_output', return_value=b''), \
                patch.object(monitor, 'scan', side_effect=[[], ['Manual review']]), \
                patch.object(monitor, 'update') as update:
            monitor.main()
            with self.assertRaises(SystemExit) as failure:
                monitor.main()
            self.assertEqual(1, failure.exception.code)
            update.assert_not_called()

    def test_environment(self):
        for env in (dict(FORK='a/repo'), dict(BRANCH='b'), dict(FORK='a/repo', BRANCH='b', PUBLISH='yes')):
            result = subprocess.run([monitor.DIR / 'upstream.sh'], capture_output=True,
                                    env=dict(dict(os.environ, FORK='', BRANCH='', PUBLISH='0'), **env))
            self.assertNotEqual(0, result.returncode)
            self.assertEqual(b'', result.stdout)
            self.assertTrue(result.stderr)

    def test_cursor(self):
        first, second = [1], [2]
        cursor = 'https://api.github.com/repositories/19935645/issues?after=abc%3D&per_page=100'
        pages = [io.BytesIO(json.dumps(data).encode()) for data in (first, second)]
        pages[0].headers = {'Link': f'<{cursor}>; rel="next", <https://api.github.com/last>; rel="last"'}
        pages[1].headers = {}
        with patch.object(monitor, 'urlopen', side_effect=pages) as request:
            self.assertEqual([1, 2], list(monitor.items('owner/repo/issues?state=all')))
            self.assertEqual(cursor, request.call_args.args[0].full_url)

    def test_foreign_cursor(self):
        page = io.BytesIO(b'[]')
        page.headers = {'Link': '<https://example.org/>; rel="next"'}
        with patch.object(monitor, 'urlopen', return_value=page) as request:
            with self.assertRaises(ValueError):
                list(monitor.items('owner/repo/issues'))
            request.assert_called_once()

    def test_branches(self):
        branches = [(b, b) for b in ('base', 'covered', 'old', 'new')]
        with patch.object(monitor, 'branches', return_value=branches), \
                patch.object(monitor, 'api', side_effect=[
                    dict(ahead_by=0), dict(ahead_by=1, behind_by=0, files=[dict(filename='file')])
                ]) as api:
            rows = monitor.scan('base', {'covered'}, ['a/repo', 'b/repo'])
            self.assertEqual(2, api.call_count)
            self.assertEqual(1, len(rows))
            for text in ('Ready for PR', 'a/repo', 'b/repo', 'base...new'):
                self.assertIn(text, rows[0])

    def test_publish(self):
        branches = [('new', 'network-exit-status')]
        diff = dict(ahead_by=1, behind_by=0, files=[dict(filename='AGENTS.md')],
                    commits=[dict(commit=dict(message='Network note\n\nBody'))])
        pr = dict(number=1, head=dict(sha='new'), base=dict(sha='base'))
        with patch('builtins.print'), patch.object(monitor, 'branches', return_value=branches), \
                patch.object(monitor, 'api', side_effect=[diff, [], dict(commit=dict(sha='new')), dict(sha='base'), pr]) as api:
            self.assertEqual([], monitor.scan('base', set(), ['SergMariaDB/openmind'], True))
            api.assert_called_with('ohhmm/openmind/pulls', method='POST', base='main',
                                   head='SergMariaDB:network-exit-status', title='Network note',
                                   body='Scanned fork revision new.')

    def test_skip(self):
        for diff in (dict(ahead_by=1, behind_by=1), dict(ahead_by=2, behind_by=0),
                     dict(ahead_by=1, behind_by=0, files=[dict(filename='ci.yml')])):
            with patch.object(monitor, 'branches', return_value=[('new', 'b')]), \
                    patch.object(monitor, 'api', return_value=diff) as api:
                self.assertIn('Manual review', monitor.scan('base', set(), ['SergMariaDB/openmind'], True)[0])
                api.assert_called_once()

    def test_pr_guards(self):
        args = ('a/repo', 'feature/x', 'new', 'base', 'Note')
        branch = dict(commit=dict(sha='new'))
        with patch.object(monitor, 'api', return_value=[dict(number=1)]) as api:
            self.assertIsNone(monitor.open_pr(*args))
            api.assert_called_once()
        for replies in ([[], dict(commit=dict(sha='changed'))], [[], branch, dict(sha='changed')]):
            with patch.object(monitor, 'api', side_effect=replies):
                self.assertIn('changed', monitor.open_pr(*args))
        for code in (403, 422, 500):
            error = monitor.HTTPError('url', code, 'failed', {}, None)
            with patch.object(monitor, 'api', side_effect=[[], branch, dict(sha='base'), error]):
                if code == 500:
                    with self.assertRaises(monitor.HTTPError):
                        monitor.open_pr(*args)
                else:
                    self.assertIn('Open manually', monitor.open_pr(*args))

    def test_unavailable_fork(self):
        error = monitor.HTTPError('url', 404, 'missing', {}, None)
        with patch.object(monitor, 'branches', side_effect=error):
            self.assertIn('404', monitor.scan('base', set(), ['a/repo'])[0])

    def test_issue_lifecycle(self):
        with patch.object(monitor, 'api') as api:
            monitor.update(None, [])
            api.assert_not_called()
            monitor.update(None, ['row'])
            body = api.call_args.kwargs['body']
            issue = dict(number=4, state='open', body=body)
            api.reset_mock()
            monitor.update(issue, ['row'])
            api.assert_not_called()
            monitor.update(issue, [])
            self.assertEqual('closed', api.call_args.kwargs['state'])
            monitor.update(dict(issue, state='closed'), ['row'])
            self.assertEqual('open', api.call_args.kwargs['state'])


if __name__ == '__main__':
    unittest.main()
