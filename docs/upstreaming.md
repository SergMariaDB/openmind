# HTTP upstreaming

The publisher accepts authenticated HTTPS submissions from trusted contributors. It can publish code and workflows under the fork owner's identity. Give the bearer credential only to people trusted with that access.

## Client

Place the server's `url`, `server.crt` and `authorization` files in `~/.config/openmind/upstream` using a trusted channel. Keep that directory private (mode 700) and the authorization file at mode 600. Keep the TLS private key on the server.

```sh
git diff | ./http-am-client.sh
git diff --cached --binary | ./http-am-client.sh feature-name
./http-am-client.sh feature-name HEAD
```

The client prints the verified upstream PR URL. A submission contains one diff or one mail patch up to 16 MiB. The default branch name comes from the patch digest. An identical retry can reuse a matching branch and PR. A different tree requires a fresh branch. Use `PATCH_CONFIG` for another profile and `PATCH_URL` for another HTTPS endpoint.

## Linux service

Run the following as the publisher account from a trusted checkout. Use Python 3.12+, Git, OpenSSL, curl and systemd. The checkout at `~/openmind` should have the writable fork as `origin` and the public upstream as `upstream`, each with a remote HEAD pointing at main. Configure the Git author and GitHub noreply address for that account.

```sh
set -e
umask 077
app=$HOME/.local/lib/openmind
config=$HOME/.config/openmind/upstream
mkdir -p "$app/script" "$config"
install -m 755 HTTP-upstreaming-server.sh gh.sh "$app/"
install -m 644 script/upstream_server.py "$app/script/"
python3.12 -m venv "$app/venv"
"$app/venv/bin/python" -m pip install 'aiohttp>=3.14.5,<4'
"$app/gh.sh" auth login --hostname github.com --git-protocol ssh --skip-ssh-key
"$app/gh.sh" api user --jq .login > "$config/owner"
test -s "$config/authorization" || echo "Authorization: Bearer $(openssl rand -hex 32)" > "$config/authorization"
```

Install the TLS certificate chain as `server.crt` and its matching private key as `server.key` in the configuration directory. Put the corresponding HTTPS URL in `url`. For a private certificate, distribute its updated trust file to clients on renewal.

```sh
sudo install -m 644 openmind-upstream@.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now "openmind-upstream@$USER.service"
curl -fsS http://127.0.0.1/health
```

Port 80 serves only health checks. HTTPS on 443 serves health checks and accepts raw patch bodies at `POST /` with the authorization header and optional `X-Patch-Branch`. Health indicates listener availability. Publication also requires Git access and GitHub API login. Each request uses a linked worktree. The publisher validates Git changes and leaves execution of submitted code to CI.
