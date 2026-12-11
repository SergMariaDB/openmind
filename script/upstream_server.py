"""Publish authenticated patches from isolated Git worktrees."""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import ssl
import subprocess
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from aiohttp import web

directory = ContextVar("directory", default=Path(os.getenv("WORKTREE", ".")))
limit = 16 * 1024 * 1024


def git(*args, data=None):
    return subprocess.check_output(["git", *args], cwd=directory.get(), input=data, timeout=180).decode().strip()


@contextmanager
def checkout():
    # Keep each submission isolated from the administrative checkout.
    path = Path(git("rev-parse", "--absolute-git-dir")) / ("submit-" + uuid.uuid4().hex)
    git("worktree", "add", "--detach", str(path), "origin/HEAD")
    previous = directory.set(path)
    try:
        git("pull", "--rebase", "--autostash", "origin", "HEAD")
        git("switch", "--detach", "upstream/HEAD")
        yield
    finally:
        directory.reset(previous)
        git("worktree", "remove", "--force", str(path))


repo = os.getenv("UPSTREAM_REPO", "ohhmm/openmind")
owner = os.getenv("FORK_OWNER")
pulls = f"repos/{repo}/pulls"
gh = str(Path(__file__).resolve().parents[1] / "gh.sh")


def api(endpoint, **fields):
    args = [gh, "api", "--hostname", "github.com", endpoint]
    if fields:
        return json.loads(subprocess.check_output(args + ["--input", "-"], input=json.dumps(fields).encode()))
    if "?" in endpoint:
        pages = json.loads(subprocess.check_output(args + ["--paginate", "--slurp"]))
        return [pr for page in pages for pr in page]
    return json.loads(subprocess.check_output(args))


def upstream(sha, title, body, branch):
    head = owner + "/" + repo.split("/")[1]
    def matches(side, name, ref):
        return side["ref"] == ref and (side["repo"] or {}).get("full_name") == name

    opened = api(pulls + "?state=open&base=main&per_page=100")
    pr = next((p for p in opened if matches(p["head"], head, branch)), None)
    if not pr:
        for other in opened:
            if other["title"] == title or other["head"]["sha"] == sha or matches(other["head"], repo, branch):
                raise ValueError("Check existing PR " + other["html_url"])
        pr = api(pulls, head=owner + ":" + branch, base="main", title=title, body=body)
    pr = api(pulls + "/" + str(pr["number"]))
    if not (pr["state"] == "open" and pr["commits"] == 1 and pr["head"]["sha"] == sha
            and matches(pr["head"], head, branch) and matches(pr["base"], repo, "main")):
        raise ValueError("Unexpected upstream PR revision")
    return pr["html_url"]


def publish(patch, branch):
    ref = "refs/heads/" + branch
    try:
        git("check-ref-format", ref)
    except subprocess.CalledProcessError as error:
        raise ValueError("Invalid branch name") from error
    try:
        login = api("user")["login"]
    except (OSError, subprocess.CalledProcessError) as error:
        raise ValueError("Check GitHub CLI login for " + owner + " on the server") from error
    if login.lower() != owner.lower():
        raise ValueError("Expected GitHub login for " + owner)
    existing = git("ls-remote", "origin", ref)
    git("fetch", "upstream")
    with checkout():
        return submit(patch, branch, ref, existing)


def submit(patch, branch, ref, existing):
    if patch.startswith(b"From "):
        git("am", "--no-3way", data=patch)
    else:
        git("apply", "--index", "--check", data=patch)
        git("apply", "--index", data=patch)
        paths = git("diff", "--cached", "--name-only").splitlines()
        git("commit", "-m", "Update " + ", ".join(paths)[:120])
    git("pull", "--rebase", "--autostash", "upstream", "HEAD")
    git("fetch", "upstream")
    git("merge-base", "--is-ancestor", "upstream/HEAD", "HEAD")
    if git("rev-list", "--count", "upstream/HEAD..HEAD") != "1":
        raise ValueError("Expected one commit")
    git("diff", "--check", "upstream/HEAD")
    print(git("diff", "--stat", "upstream/HEAD"), flush=True)
    if git("status", "--porcelain"):
        raise ValueError("Verification changed the checkout")
    if existing:
        sha = existing.split()[0]
        git("fetch", "origin", ref)
        if (git("rev-parse", sha + "^{tree}") != git("rev-parse", "HEAD^{tree}")
                or git("show", "-s", "--format=%P", sha) != git("rev-parse", "upstream/HEAD")):
            raise ValueError("Fork branch already contains different changes")
    else:
        git("push", "--force-with-lease=" + ref + ":", "origin", "HEAD:" + ref)
        sha = git("rev-parse", "HEAD")
    if git("ls-remote", "origin", ref).split()[0] != sha:
        raise ValueError("Remote verification failed")
    return upstream(sha, git("log", "-1", "--format=%s", sha), git("log", "-1", "--format=%b", sha), branch)


async def health(request):
    return web.Response(text="OK\n")


def application(credential, publisher):
    if not credential.startswith("Bearer ") or not credential[7:].strip():
        raise ValueError("Expected a bearer credential")
    lock = asyncio.Lock()

    async def receive(request):
        if not hmac.compare_digest(request.headers.get("Authorization", "").encode(), credential.encode()):
            raise web.HTTPUnauthorized(headers={"WWW-Authenticate": "Bearer"})
        if request.headers.get("Content-Encoding"):
            raise web.HTTPUnsupportedMediaType()
        if lock.locked():
            raise web.HTTPServiceUnavailable(headers={"Retry-After": "10"})
        async with lock:
            try:
                async with asyncio.timeout(60):
                    patch = await request.read()
            except TimeoutError as error:
                raise web.HTTPRequestTimeout() from error
            if not patch:
                raise web.HTTPBadRequest(text="Empty patch\n")
            branch = request.headers.get("X-Patch-Branch") or "patch-" + hashlib.sha256(patch).hexdigest()[:12]
            try:
                result = await asyncio.to_thread(publisher, patch, branch)
            except ValueError as error:
                raise web.HTTPUnprocessableEntity(text=str(error) + "\n") from error
            except Exception as error:
                logging.exception("Publication failed")
                raise web.HTTPInternalServerError(text="Publication failed. See server logs.\n") from error
            return web.Response(text=result + "\n")

    app = web.Application(client_max_size=limit)
    app.router.add_get("/health", health)
    app.router.add_post("/", receive)
    return app


async def serve():
    config = Path(os.environ["PATCH_CONFIG"])
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(config / "server.crt", config / "server.key")
    public = web.Application()
    public.router.add_get("/health", health)
    authorization = (config / "authorization").read_text().strip()
    secure = application(authorization.removeprefix("Authorization: "), publish)
    host = os.getenv("BIND_HOST", "0.0.0.0")
    runners = []
    try:
        for app, port, context in [(secure, os.getenv("HTTPS_PORT", "443"), tls),
                                   (public, os.getenv("PORT", "80"), None)]:
            runner = web.AppRunner(app, auto_decompress=False, max_line_size=8192)
            await runner.setup()
            runners.append(runner)
            await web.TCPSite(runner, host, int(port), ssl_context=context).start()
            logging.info("Listening on %s:%s", host, port)
        await asyncio.Event().wait()
    finally:
        for runner in runners:
            await runner.cleanup()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(serve())
