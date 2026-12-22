# Deployment Guide

ResolveFlow is deployed on:
- **Frontend:** Vercel (React app)
- **Backend:** Render (FastAPI)
- **Database:** Postgres (managed)

## Current URLs

- **Frontend:** https://resolveflow-web-officialbidishas-projects.vercel.app
- **API:** https://resolveflow-1h99.onrender.com/api
- **Health Check:** https://resolveflow-1h99.onrender.com/api/health

## Auto-Deploy on Push

The `.github/workflows/deploy.yml` workflow automatically:
1. Runs safety-gate evals on every push to main
2. Deploys frontend to Vercel (if evals pass)
3. Deploys backend to Render (if evals pass)

**Flow:**
```
Push to main
    ↓
Run eval.harness (13/13 safety gates)
    ↓
Deploy frontend + backend (if passing)
    ↓
Live at URLs above
```

## Setup Requirements

### GitHub Secrets (for CI/CD)

Set these in GitHub Settings → Secrets and variables → Actions:

**For Vercel:**
- `VERCEL_TOKEN` — Personal access token (get from Vercel dashboard)
- `VERCEL_ORG_ID` — Your Vercel org ID
- `VERCEL_PROJECT_ID` — Your Vercel project ID

**For Render:**
- `RENDER_SERVICE_ID` — Your Render service ID
- `RENDER_API_KEY` — Your Render API key

**For Evals:**
- `OPENAI_API_KEY` — Your OpenAI key (already set)
- `PINECONE_API_KEY` — Your Pinecone key (already set)

### Environment Variables

#### Vercel (Frontend)

```
VITE_API_URL=https://resolveflow-1h99.onrender.com
```

Set in Vercel Project Settings → Environment Variables

#### Render (Backend)

```
DATABASE_URL=postgresql://...    # Postgres connection string
OPENAI_API_KEY=sk-...            # OpenAI key
PINECONE_API_KEY=...             # Pinecone key
GITHUB_OAUTH_CLIENT_ID=...       # GitHub OAuth app ID
GITHUB_OAUTH_CLIENT_SECRET=...   # GitHub OAuth secret
FRONTEND_URL=https://resolveflow-web-officialbidishas-projects.vercel.app
TOKEN_ENCRYPTION_KEYS=...        # required; see "Token encryption key" below
```

Set in Render Dashboard → Environment

### Token encryption key

GitHub tokens in the `sessions` table are encrypted with
`TOKEN_ENCRYPTION_KEYS`. The API refuses to start if it is missing or
malformed.

Generate a key:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

**Order matters: set the variable in Render BEFORE deploying the code that
needs it.** A push to `main` deploys automatically, so set it before merging.
`render.yaml` declares it with `sync: false`, which Render does not prompt for
on an existing service: add it by hand under Environment. Keep a copy in a
password manager. If the key is lost, nobody's data is lost, but everyone has
to sign in again.

**First deploy of encryption.** Sessions stored in plaintext are deleted, so
every user signs in again once. While old and new instances overlap, a request
that reaches the other version can fail; signing in again after the deploy
fixes it. After the old instance is gone, this should return 0 (if not,
restart the service once, which repeats the cleanup):

```sql
SELECT count(*) FROM sessions WHERE NOT starts_with(github_token, 'fernet:');
```

Deleting a row does not scrub it from database backups or from disk pages not
yet vacuumed. Tokens that were stored in plaintext should be treated as
exposed to anyone who had database access: revoke them in the GitHub OAuth App
settings if that is a concern.

**Rotating the key.** Do it in two deploys so that instances running side by
side can always read each other's sessions:

1. Set `TOKEN_ENCRYPTION_KEYS=<old>,<new>` and deploy.
2. Set `TOKEN_ENCRYPTION_KEYS=<new>,<old>` and deploy. New sessions use the new key.
3. At least 30 days later (the session cookie lifetime), set
   `TOKEN_ENCRYPTION_KEYS=<new>` and deploy.

If a key has leaked, skip the steps: set only a new key, deploy, and run
`DELETE FROM sessions;`. Everyone signs in again. Revoke the GitHub tokens too
if the database may also have been read.

**Rolling back to a release without encryption.** The old code would send the
encrypted value to GitHub as if it were a token. After the rollback is live,
run `DELETE FROM sessions;` so users sign in again cleanly. Tokens stored from
then on are plaintext; re-deploying the encrypted release deletes them.

## Manual Deployment

### Deploy Frontend (Vercel)

```bash
# One-time setup
npm install -g vercel

# Deploy
vercel --prod

# Or use the Vercel dashboard to trigger deploys
```

### Deploy Backend (Render)

```bash
# The render.yaml config handles everything
# Push to main → Render auto-deploys

# Manual trigger via Render dashboard:
# 1. Go to https://dashboard.render.com
# 2. Select your service
# 3. Click "Manual Deploy" → "Deploy latest commit"
```

## Monitoring Deployments

### Check Vercel Deployment

```bash
vercel logs --prod
# Or view in Vercel dashboard
```

### Check Render Deployment

```bash
# View logs in Render dashboard
# Or check health:
curl https://resolveflow-1h99.onrender.com/api/health
```

### Check Database

```bash
# Connect to Postgres
psql $DATABASE_URL

# Verify new tables exist (from feedback system)
\dt feedback
SELECT COUNT(*) FROM feedback;
```

## Rollback

If a deployment breaks production:

### Vercel

1. Go to Vercel dashboard → Deployments
2. Find the last working deployment
3. Click "Rollback" → Confirm

### Render

1. Go to Render dashboard → your service → Events
2. Find the last successful deploy
3. Click the deployment ID → "Redeploy"

## Pre-Deployment Checklist

Before pushing to main:

- [ ] Run local evals: `python -m eval.harness`
- [ ] Run capability evals: `python -m eval.capability_harness`
- [ ] Test frontend locally: `cd frontend && npm run dev`
- [ ] Test backend locally: `uv run uvicorn app.main:app --reload`
- [ ] Check for uncommitted changes: `git status`
- [ ] Pull latest: `git pull origin main`

## Performance & Scaling

### Render Free Tier

Current setup runs on Render's free tier with:
- **Limits:** 0.5 GB RAM, auto-stops after 15 min inactivity
- **Cold starts:** ~30s on first request after inactivity
- **Workaround:** The `keep-warm.yml` workflow pings the API every 15 min

### Scaling Up

To move to production capacity:

1. **Upgrade Render Plan**
   - Go to Settings → Instance Type
   - Choose Starter ($7/month) or higher

2. **Database**
   - Currently Postgres (managed)
   - Upgrade to dedicated instance if needed

3. **Frontend Caching**
   - Vercel has CDN by default
   - Enable aggressive caching in `vercel.json` for faster loads

## Database Migrations

When schema changes land (like the new `feedback` table):

1. **Local:** Migrations run on `app.setup()`
2. **Prod:** Migrations run on Render startup

To force a migration in production:

```bash
# Connect to production Postgres
psql $DATABASE_URL

# Run SQL manually if needed
CREATE TABLE IF NOT EXISTS feedback (
  id SERIAL PRIMARY KEY,
  ...
);
```

## Troubleshooting

### "Deploy failed" in GitHub Actions

```bash
# Check what failed
git log --oneline -5
# Was it eval failures or deploy failure?

# Run evals locally
python -m eval.harness

# If evals fail, fix the code before pushing again
```

### Frontend showing "API unreachable"

```bash
# Check if backend is up
curl https://resolveflow-1h99.onrender.com/api/health

# If backend is down:
# 1. Check Render dashboard for errors
# 2. Verify DATABASE_URL is set in Render
# 3. Check Postgres connection
```

### Slow cold starts

Backend is on free tier and gets cold-stopped after 15 min idle.

```bash
# The keep-warm workflow prevents this
# Check that .github/workflows/keep-warm.yml is running:
# Go to GitHub → Actions → "Keep Render warm"

# If still slow, upgrade to paid Render plan
```

## Cost

**Current estimated monthly cost:**
- Vercel: $0 (free tier, up to 100 deployments/month)
- Render: $0 (free tier with cold-start penalty)
- Postgres: $0-50 (managed, depends on data size and connections)
- OpenAI: ~$5-10 (based on usage)
- Pinecone: $0 (free tier up to 1M vectors)

**To reduce costs:**
- Keep using free tiers
- Use scheduled evals instead of per-commit
- Batch inference jobs during off-peak hours

To scale up to production, budget ~$50-100/month total.
