# SmartDocs frontend

React client for SmartDocs. The current screen reports API and database reachability. It does not sign anyone in and it does not upload invoices.

## Local commands

```powershell
npm install
npm run typecheck
npm run lint
npm run format:check
npm run dev
```

`npm run dev` proxies `/api` to `http://localhost:8000`, or to `VITE_API_PROXY_TARGET` when that variable is set.
