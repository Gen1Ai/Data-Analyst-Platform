# Deployment

## Local dev
```
# backend
cd backend
pip install -r requirements.txt
cp .env.example .env      # set SECRET_KEY, optional ENCRYPTION_MASTER_KEY
uvicorn app.main:app --port 8000

# frontend
cd frontend
npm install
npm run dev               # port 3000, rewrites /api/* → backend
```

## Docker
```
docker compose -f infra/docker-compose.yml up --build
# Postgres on 5432, backend 8000, frontend 3000
```
Set `SECRET_KEY` and `ENCRYPTION_MASTER_KEY` in the environment before `up`.

## Cloud
- Backend: any Python host + managed Postgres. Set `DATABASE_URL` to
  `postgresql+psycopg://…` (add `psycopg[binary]`).
- Frontend: Vercel / static host with `NEXT_PUBLIC_API` pointing at the
  backend; or run `npm run build && npm start`.
- State: `storage/` (uploads, reports, checkpoints) must live on a
  persistent volume; scale one backend instance per volume until you move
  checkpoints to Postgres (`langgraph.checkpoint.postgres`) and files to S3.
