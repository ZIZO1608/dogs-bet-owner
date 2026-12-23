# Dogs Bet Owner Panel

Web panel for the owner and cashiers.

## Roles

- **Owner** — bots, users, ShamCash secrets, and prices.
- **Cashier** — dollar rate, deposit/withdraw limits, and withdraw fee only.

## Login

- **Owner**: username `owner`. Password = `OWNER_PASSWORD`. If you don't set it, a random one is
  generated on first start and saved in `/app/data/owner_password.txt` (also printed in the logs).
- **Cashiers**: each bot gets its own cashier. The password is shown **once** after creating the bot;
  only a hash is stored (`/app/data/cashiers.json`).
- Optional shared cashier `cashier`: only exists if you set `CASHIER_PASSWORD`.
- 5 wrong logins from one IP → locked for 15 minutes.
- `SECRET_KEY` signs the login cookie. If unset it is generated once into `/app/data/secret_key.txt`.
- Cookies are HTTPS-only. For local testing over plain http set `COOKIE_SECURE=0`.

Settings (limits, fee, rate, ShamCash secrets) are saved in `/app/data/settings.json` and survive restarts.

## Support messages

Messages players send from the bot's "الدعم" button appear on the bot's page, and the dashboard shows a notice
until they are answered. The owner's reply is sent to the player on Telegram.

## Tests

`pip install -r requirements.txt pytest httpx && python -m pytest -q`

## Coolify

- Domain: `wolf.ahmad-zaven.io`
- Port: `8000`
- Env: `SECRET_KEY`, `OWNER_PASSWORD` (recommended), optional `CASHIER_PASSWORD`, `SYRIAN_RATE_API_KEY`
- Mount a persistent volume at `/app/data` — everything lives there.
