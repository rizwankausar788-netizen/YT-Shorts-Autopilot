# Deployment Guide (Non-Technical — Bina Code Edit Kiye)

Agar aap chahte hain ki **YT Shorts Autopilot** 24x7 chale (chahe aapka phone ya laptop band ho), to isse ek saste/free Docker hosting server par deploy karein.

---

## Option 1: Render.com (Sabse Aasan Click-by-Click)

1. Is GitHub repo ko apne GitHub account me rakhein.
2. [render.com](https://render.com) par free account banayein aur **New → Web Service** click karein.
3. Apna `YT-Shorts-Autopilot` GitHub repo select karein.
4. Settings:
   - **Runtime:** `Docker`
   - **Instance Type:** Starter / Free (512 MB+ RAM recommended; Starter plan me Disk milta hai)
5. **Disk (Zaroori — taaki data aur encrypted keys restart par safe rahein):**
   - **Add Disk** → Name: `autopilot-data`, Mount Path: `/data`, Size: `5 GB` (ya zyada).
6. **Environment Variables (Dashboard me sirf ek baar copy-paste — code edit nahi karna!):**
   - `DATA_DIR` = `/data`
   - `PUBLIC_BASE_URL` = aapka Render URL (e.g. `https://yt-shorts-autopilot.onrender.com`, deploy ke baad milega — isse exact Google OAuth Redirect URI sahi banega)
   - `MASTER_ENCRYPTION_KEY` = optional ek random strong passphrase (taaki encrypted secrets hamesha safe rahein)
   - *(Optional)* `DATABASE_URL` = agar PostgreSQL use karna ho (Render Postgres URL paste karein)
7. **Create Web Service** dabayein → deploy complete hone par apna URL kholein!
8. First-time screen par Admin password banayein aur **Connect Accounts** me saari API keys app ke andar se connect karein.

---

## Option 2: Railway.app

1. [railway.app](https://railway.app) par **New Project → Deploy from GitHub Repo** choose karein.
2. Railway automatically `Dockerfile` detect kar lega.
3. Service Settings → **Volumes → Add Volume** → Mount Path: `/data`.
4. **Variables** tab me copy-paste karein:
   - `DATA_DIR` = `/data`
   - `PUBLIC_BASE_URL` = aapka Railway HTTPS domain (e.g. `https://your-app.up.railway.app`)
5. Deploy hone par domain kholein, Admin setup karein, aur **Connect Accounts** se sab connect karein.

---

## Option 3: Koi Bhi Sasta VPS (Ubuntu — Hostinger / DigitalOcean / Hetzner)

VPS me login karke sirf ye 3 commands chalayein:
```bash
git clone <your-repo-url>
cd YT-Shorts-Autopilot
docker compose up -d --build
```
App `http://<VPS-IP>:8000` par live ho jaayega! Production HTTPS domain ke liye **Caddy** ya **Cloudflare Tunnel** lagayein aur uska HTTPS URL Google OAuth Redirect URI me copy-paste kar dein.

---

## Important Note (Google OAuth on Live Server)
Jab app live HTTPS URL par chal jaaye:
1. App ke **Connect Accounts → YouTube + Google Drive** card me naya exact **Redirect URI** dikhega (e.g. `https://your-app.onrender.com/api/connections/google/callback`).
2. **Copy** button dabakar Google Cloud Console ke OAuth Client me add karein.
3. Phir app me **Connect YouTube & Drive** dabakar login complete karein.
