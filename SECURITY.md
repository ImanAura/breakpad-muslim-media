# Security policy

Please do not report security problems in public issues.

Report them privately through GitHub: open the **Security** tab of this repository and choose
**Report a vulnerability**. You will get an answer as soon as possible, and credit if you want it.

## Good to know

- Breakpad has no accounts and stores nothing about visitors on the server; saved stories and settings stay in
  each visitor's browser.
- API keys belong only in `backend/.env`, which is never committed (see `.gitignore`). Keys are sent in request
  headers, never in URLs, and are scrubbed from logs and stored error messages.
- The server only fetches public internet addresses: links that point at your own computer or home network
  (127.0.0.1, 192.168.x.x and the like) are refused on every redirect.
