# 5-minute quick start: Docker / headless

Run minibt desk as a local browser app or headless HTTP service without
installing Python on the host. The container is **offline-by-default** and
does not connect to any broker or market-data gateway unless you explicitly
configure one.

## 1. Build and start with Docker Compose

From the `minibt/` directory:

```bash
docker compose up --build -d
```

Open <http://localhost:8765/> for the browser workspace. The bundled synthetic
samples (`sample_btc_daily`, `sample_eth_daily`, `sample_spy_daily`, and the
futures samples) are available immediately.

Persistent data (settings, layouts, local sim ledger) is stored in the
`minibt-data` volume mounted at `/data`.

## 2. Or run with plain Docker

```bash
docker build -t minibt-desk .
docker run --rm -p 8765:8765 -v minibt-data:/data minibt-desk
```

Health check:

```bash
curl http://localhost:8765/healthz
```

## 3. Headless API / automation mode

The same image starts the headless HTTP service. For remote or scripted access,
issue a token (API/WebSocket calls require it) and pass it to clients:

```bash
docker run --rm -p 8765:8765 -v minibt-data:/data minibt-desk \
  python -m minibt.desk.headless --host 0.0.0.0 --port 8765 \
  --offline --no-trading --token-name docker --token-scope read
```

Or set `MINIBT_DESK_TOKEN_NAME` / `MINIBT_DESK_TOKEN_SCOPE` for the compose
service. Keep the service bound to localhost or behind your own authenticated
reverse proxy; never expose an unauthenticated trading endpoint to the public
internet.

## 4. Security boundary

- The browser UI is served on the container port; `/api/*` and `/ws` require a
  token from the ops/API token page or `--token-name`.
- This image is read-only by default (`--no-trading`); live trading requires
  explicit configuration and confirmation and is not enabled by this quickstart.
- No credentials or market-data subscriptions are bundled. You are responsible
  for the terms of any data source you connect.

## Notes

- The image uses Python 3.12 slim and package dependencies only; desktop Qt is
  not required in the browser/headless container.
- For local Qt desktop usage, see the main README install section instead.
- Docker image publishing (Docker Hub / GHCR) is intentionally left to the
  release process; the files here are ready for local builds and CI checks.
