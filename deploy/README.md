# Deploy

Production runs on one VPS (2 vCPU, 4 GB RAM, Ubuntu 26.04). Caddy on the host terminates TLS
(Let's Encrypt) and proxies to the container
on `127.0.0.1:8000`. Nothing is stored on the server besides the releases themselves (ADR 0003).

| File | Where it runs | What it does |
|---|---|---|
| `bootstrap.sh` | VPS, once, as root | Key-only SSH for `ubuntu` and `deploy`, UFW 22/80/443, fail2ban, 2 GB swap, unattended upgrades, Docker with log rotation, Caddy |
| `Caddyfile` | VPS, `/etc/caddy/Caddyfile` | TLS, security headers, 2 MB body cap, access log |
| `compose.yaml` | VPS, `~deploy/codemusic/releases/<sha>/deploy/` | Read-only container, all capabilities dropped, 1.8 CPU, 3 GB memory, `/healthz` check; the `counter` volume at `/data` holds only the track total (ADR 0004) |
| `deploy.sh` | VPS, as `deploy` | Build `codemusic:<sha12>` from a tarball, switch, roll back if unhealthy, keep three releases |
| `release.sh` | Developer machine | `git archive` of a ref (default `origin/master`), upload, run `deploy.sh`, check `/healthz` |
| `measure-d3.sh` | VPS, as `deploy` | Response time and peak memory for 1, 2 and 3 concurrent renders |
| `ufw-cloudflare.sh` | VPS, as root, then weekly from cron | Opens 80/443 only to Cloudflare's published IP ranges, so the origin can't be reached around the proxy |

## Release

Deploy from `master`. From the repo root, with your key in the `deploy` user's `authorized_keys`:

```sh
export CODEMUSIC_HOST=deploy@<server ip> CODEMUSIC_URL=https://<host>
bash deploy/release.sh            # origin/master
bash deploy/release.sh <ref>      # anything else
```

Link previews need the site's absolute origin. Put `CODEMUSIC_PUBLIC_ORIGIN=https://<host>` in
`~deploy/codemusic/.env` once; `deploy.sh` keeps it there. Without it the page uses the request's origin.

Donate links (header and footer) point at `CODEMUSIC_DONATE_URL=https://ko-fi.com/<page>` in the same
`.env`. Only https URLs count; without it the links stay hidden.

The image is built on the VPS, so the build downloads the tree-sitter grammars there. After Compose
and the local `/healthz` check succeed, `deploy.sh` records the release's image tag and Compose path
together in `.env`. A failed switch restarts the previous pair and repeats both checks. For a manual
rollback, pass the commit recorded in `~deploy/codemusic/previous` to `release.sh`.

## New server

1. Add your public key to `ubuntu`, then `scp deploy/bootstrap.sh` and run `sudo bash bootstrap.sh`.
   Reboot if it prints `REBOOT_REQUIRED`.
2. Check the host names in `Caddyfile`, install it to `/etc/caddy/Caddyfile`,
   `sudo chown -R caddy:caddy /var/log/caddy` and `sudo systemctl reload caddy`.
3. Add `CODEMUSIC_PUBLIC_ORIGIN=https://<host>` to `~deploy/codemusic/.env`, then run `release.sh`
   with `CODEMUSIC_HOST=deploy@<ip>` and `CODEMUSIC_URL=https://<host>`.
4. Once Cloudflare proxies the domain with SSL/TLS set to Full (strict), install `ufw-cloudflare.sh` as
   `/usr/local/sbin/ufw-cloudflare.sh`, run it, and add `/etc/cron.weekly/ufw-cloudflare` (no dot in the
   name) that runs it and pipes the output to `logger -t ufw-cloudflare`. SSH stays open.
