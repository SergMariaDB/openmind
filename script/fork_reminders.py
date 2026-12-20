"""Read fork names from stdin and report upstream PR candidates as Markdown."""
import json
import os
import re
import subprocess
import sys
from html import escape
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

DIR = Path(__file__).resolve().parents[1]
API = 'https://api.github.com/repos/'
ROOT = 'ohhmm/openmind'
TITLE = 'Fork contributions awaiting review'


def request(url, method='GET', **fields):
    if not url.startswith('https://api.github.com/'):
        raise ValueError('Expected GitHub API URL')
    headers = {'Accept': 'application/vnd.github+json'}
    if token := os.getenv('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + token
    data = json.dumps(fields).encode() if fields else None
    request = Request(url, data, headers, method=method)
    with urlopen(request, timeout=30) as response:
        return json.load(response), response.headers.get('Link', '')


def api(path, **kwargs):
    return request(API + path, **kwargs)[0]


def items(path):
    sep = '&' if '?' in path else '?'
    url = f'{API}{path}{sep}per_page=100'
    while url:
        batch, links = request(url)
        yield from batch
        link = re.search(r'<([^>]+)>;\s*rel="next"', links)
        url = link.group(1) if link else None


def branches(fork):
    try:
        refs = subprocess.check_output([DIR / 'branches.sh'], text=True, stderr=subprocess.PIPE,
                                       env=dict(os.environ, FORK=fork, PATTERN=''))
    except subprocess.CalledProcessError:
        # REST distinguishes inaccessible forks from transient Git failures.
        return [(b['commit']['sha'], b['name']) for b in items(fork + '/branches')]
    return [tuple(line.split('\t', 1)) for line in refs.splitlines()]


def eligibility(diff):
    return subprocess.check_output([DIR / 'eligible.sh'], input=json.dumps(diff), text=True,
                                   env=dict(os.environ, COMPARE='')).strip()


def open_pr(fork, branch, sha, base, title):
    owner, repo = fork.split('/')
    head = f'{owner}:{branch}'
    query = urlencode(dict(head=head, state='open'))
    if api(f'{ROOT}/pulls?{query}'):
        return None
    if (api(f'{fork}/branches/{quote(branch, safe="")}')['commit']['sha'] != sha
            or api(ROOT + '/commits/main')['sha'] != base):
        return 'Branch changed during review'
    try:
        pr = api(ROOT + '/pulls', method='POST', base='main', head=head,
                 title=title[:200], body=f'Scanned fork revision {sha}.')
    except HTTPError as error:
        if error.code not in (403, 422):
            raise
        url = f'https://github.com/{ROOT}/compare/main...{owner}:{repo}:{quote(branch)}'
        return f'[Open manually]({url}) (HTTP {error.code})'
    print(f"| {fork} | [{sha[:10]}](https://github.com/{ROOT}/pull/{pr['number']}) | PR opened |")
    if pr['head']['sha'] != sha or pr['base']['sha'] != base:
        return f"Review changed revision in PR #{pr['number']}"
    return None


def scan(base, covered, forks, publish=False, branch=None):
    rows = []
    sources = {}
    for fork in forks:
        if not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', fork):
            raise SystemExit(f'Expected owner/repo, got {fork!r}')
        try:
            refs = branches(fork)
        except HTTPError as error:
            if branch or error.code not in (404, 451):
                raise
            rows.append(f'| {fork} | — | Branch listing unavailable (HTTP {error.code}) |')
            continue
        if branch and not any(name == branch for _, name in refs):
            raise SystemExit(f'Unknown branch {fork}:{branch}')
        for sha, name in refs:
            if branch and name != branch:
                continue
            if sha in covered or sha == base:
                continue
            sources.setdefault(sha, []).append((fork, name))

    for sha, heads in sources.items():
        url = f'{ROOT}/compare/{base}...{sha}'
        try:
            diff = api(f'{url}?per_page=1')
        except HTTPError as error:
            if error.code not in (404, 409, 422):
                raise
            status = f'Manual review (comparison unavailable, HTTP {error.code})'
        else:
            status = eligibility(diff)
            if not status:
                continue
            if publish and status == 'Ready for PR':
                title = diff['commits'][0]['commit']['message'].partition('\n')[0] or f'Fork revision {sha[:10]}'
                status = open_pr(*heads[0], sha, base, title)
                if status is None:
                    continue
        names = '<br>'.join(f'{fork} <code>{escape(name).replace("|", "&#124;").replace("`", "&#96;")}</code>'
                            for fork, name in sorted(heads))
        rows.append(f'| {names} | [{sha[:10]}](https://github.com/{url}) | {status} |')
    return sorted(rows)


def update(issue, rows):
    body = 'Public fork revisions without an upstream PR. File rules are a first-pass review.\n\n'
    if rows:
        body += '| Fork and branch | Compare | Status |\n|---|---|---|\n' + '\n'.join(rows)
    else:
        body += 'All discovered revisions accounted for.'
    if len(body) > 65536:
        raise ValueError('Reminder exceeds the GitHub issue size limit')
    state = 'open' if rows else 'closed'
    if issue:
        if issue['body'] != body or issue['state'] != state:
            api(f"{ROOT}/issues/{issue['number']}", method='PATCH', state=state, body=body)
    elif rows:
        api(ROOT + '/issues', method='POST', title=TITLE, body=body)


def main():
    branch = os.getenv('BRANCH') or None
    publish = os.getenv('PUBLISH', '0')
    if publish not in ('0', '1'):
        raise SystemExit('Expected PUBLISH=0 or PUBLISH=1')
    publish = publish == '1'
    forks = sys.stdin.read().splitlines()
    base = api(ROOT + '/commits/main')['sha']
    refs = subprocess.check_output(['git', 'ls-remote', f'https://github.com/{ROOT}.git', 'refs/pull/*/head'])
    covered = {line.split()[0].decode() for line in refs.splitlines()}
    rows = scan(base, covered, forks, publish, branch)
    for row in rows:
        print(row)
    if publish and branch and rows:
        raise SystemExit(1)
    if publish and not branch:
        issues = items(ROOT + '/issues?state=all&creator=github-actions%5Bbot%5D')
        issue = next((i for i in issues if i['title'] == TITLE and 'pull_request' not in i), None)
        update(issue, rows)


if __name__ == '__main__':
    main()
