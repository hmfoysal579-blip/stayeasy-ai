# Frontend Deployment - Step 11.4

## Status: BLOCKED - awaiting Step 11.3 (Backend Deployment)

The frontend cannot be deployed until the backend has a permanent URL.

## Prerequisites

1. Local production build verified - OK
2. Backend deployed to permanent HTTPS URL - BLOCKED (Step 11.3)
3. Backend CORS configured - BLOCKED
4. Hosting provider authorization - BLOCKED

## Recommended: Cloudflare Pages

Step 1: Deploy backend first (Step 11.3), get URL like https://stayeasy-api.up.railway.app
Step 2: In backend .env: CORS_ORIGINS=["https://stayeasy.pages.dev"]
Step 3: cd frontend; copy .env.production.example .env.production; set VITE_API_BASE_URL=<backend-url>; npm run build
Step 4: Cloudflare Dashboard > Workers & Pages > Create > Pages > Upload assets > upload frontend/dist/
Step 5: Update backend CORS with real frontend URL, restart backend
Step 6: Open frontend URL, verify login + API calls hit backend (not localhost)

## Security

- Never commit .env.production (gitignored)
- Never put secrets in VITE_* vars (they go into browser bundle)
