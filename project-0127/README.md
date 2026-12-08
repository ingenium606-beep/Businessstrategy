# Project-0127 · Agent 1 → Agent 2 server

Agent 1 gathers live data for any search term · Agent 2 analyses it against your requirement.
The page (Agent1_Agent2_Active_V2.html) stays on your PC and talks to this server.

## Run online (Vercel)
Vercel → Add New → Project → import **Businessstrategy** → branch **project-0127-v1**
→ Root Directory **project-0127** → Framework Preset **Other** → Deploy.
Paste the Vercel link into the "Server" box at the top of the HTML page and press Save server.

Endpoints: `/api/ping` · `/api/agent1?q=TERM` · `POST /api/agent2`

## Run on a PC instead (optional)
`python project0127_server.py` → http://127.0.0.1:8127

Every source shows ✅ Data gathered or ❌ Cannot be accessed — nothing is invented.
Note: on Vercel, Google Trends is off and listing history is not kept between runs.
