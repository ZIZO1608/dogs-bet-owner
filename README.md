# Dogs Bet Owner Panel

Web panel for the owner and cashiers.

## Roles

- **Owner** — bots, users, ShamCash secrets, dollar rate side, limits and withdraw fee.
- **Cashier** — records manual deposits and sees the current rate and limits. Cannot change them.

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

## Telegram alerts for the owner

On the ShamCash page, save your Telegram ID (send any message to @userinfobot to see it). Open your bot and press Start
first, because a bot can't write to someone who never opened it. Saving sends a test message. After that every new
deposit, withdrawal and support message is sent to you by the bot it happened in.

## The bot

- `app/runner.py` - money rules and the conversation steps. `app/texts.py` - every message the bot sends.
- Messages are Telegram HTML. Anything a person typed must go through `texts.esc()`.
- The player's current step is saved in `/app/data/states.json`, so a deploy doesn't lose it. Steps older than 7 days
  are dropped. Deleting the file only means players start their current step again.
- Approving a deposit adds to the balance inside the bot. With "ربط الشحن والسحب" on (bot page, Agent API), the
  money then goes to the player's platform account.

## Money to and from the platform

Off by default. Needs an agent login used **only** by this bot (a second login signs the bot out), a USD wallet, and
permission for `registerPlayer`, `getPlayersForCurrentAgent`, `getPlayerBalanceById`, `depositToPlayer`,
`withdrawFromPlayer` and `getAgentAllWallets`. "اختبار الاتصال" signs in and reads the agent's wallet without moving money.

The platform can't tell us whether an earlier transfer went through, so each one is sent once:

- **sent** - the platform confirmed.
- **failed** - certainly not sent. The money stays in the player's bot balance; the owner can send it again.
- **unclear** - no clear answer, or the server restarted meanwhile. The owner checks the player on the platform and
  chooses "وصل" or "لم يصل". Never resend by hand before checking.

Withdrawals work the other way round. The player picks a platform account (or the bot balance), confirms, and the bot
takes the amount from the platform first. Only then does the owner get a normal withdrawal request to pay. If the owner
rejects that request, the money goes to the player's **bot** balance, not back to the platform. For an unclear one the
owner checks the platform and chooses "خرج المبلغ" or "لم يخرج". Don't pay before checking.

## Managing a bot

At the bottom of each bot's page the owner can rename it, replace its token, restart it, give its cashier a new
password (this signs the cashier out everywhere) and delete it. Deleted bots are kept in `/app/data/deleted_bots.json`.

ShamCash secrets and API key on the ShamCash page are used by every bot that has none of its own.

Times are Syria time (`Asia/Damascus`). Set `PANEL_TZ` to change that.

## Client guide

`user-guide/` holds the Arabic guide for the owner and cashiers. Text: `guide.ar.json`. Screenshots come from a demo panel with
made-up data (`demo.py`); `build.sh` captures them again and builds the PDF with the client-user-guide skill.

## Guided tour

The "شرح اللوحة" button explains the panel step by step, with text and voice. Text: `app/templates/_tours.html`, one set for the
owner and one for the cashier. Steps point at elements marked `data-tour="name"`. After changing a page, run `user-guide/check-tour.sh`.

## Tests

`pip install -r requirements.txt pytest httpx && python -m pytest -q`

## Coolify

- Domain: `wolf.ahmad-zaven.io`
- Port: `8000`
- Env: `SECRET_KEY`, `OWNER_PASSWORD` (recommended), optional `CASHIER_PASSWORD`, `SYRIAN_RATE_API_KEY`
- Mount a persistent volume at `/app/data` — everything lives there.
