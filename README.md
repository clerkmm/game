# Gamers Escrow Fees Calculator Bot
1. @BotFather: /newbot, copy the token.
2. Upload these files to a new GitHub repository.
3. Render: New > Web Service > that repo. Build `pip install -r requirements.txt`, start `python bot.py`, Free.
4. Environment variable BOT_TOKEN = your token. Deploy.

Fees are in the TIERS list at the top of bot.py.
Premium emoji need Telegram Premium on the bot owner's account; otherwise normal emoji are sent.

## Calculator
Send any calculation without a command: `40+30`, `(10+5)*3`, `200*10%`, `2^8`, `100/4`, `5x6`.
`/f 40+30` gives the fee for the result (70).
In groups, turn privacy off: @BotFather > /setprivacy > your bot > Disable, so the bot can see normal messages.
