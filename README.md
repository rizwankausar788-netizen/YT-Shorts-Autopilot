# YT Shorts Autopilot — Simple Hinglish Guide 🚀

Ek single web app jo aapke poore **YouTube Shorts channel** ko automate karta hai:
- **Zero Coding** — kisi `.env`, `kaggle.json`, notebook ya config file ko haath lagane ki zaroorat nahi!
- **Free Kaggle GPU Engine** — auto clipping, `faster-whisper` transcription, 9:16 vertical editing, animated captions, hook overlay aur thumbnail.
- **Auto Upload + Google Drive Backup** — har ready Short pehle Drive Output folder me save hota hai aur phir YouTube Data API v3 se upload hota hai.
- **DEMO Mode Included** — bina kisi API key ke app turant khul jaata hai aur sample clips dikhata hai.

---

## 1. Direct Download (Ek App Ki Tarah)

### Option A: Direct App Download (ZIP — Sabse Aasan!)
1. **[Direct ZIP Download (v1.0.0)](https://github.com/rizwankausar788-netizen/YT-Shorts-Autopilot/archive/refs/tags/v1.0.0.zip)** par click karein (ya **[Releases Page](https://github.com/rizwankausar788-netizen/YT-Shorts-Autopilot/releases/latest)** se `Source code (zip)` download karein) aur Extract/Unzip karein.
2. Apne computer ke hisaab se double-click karein:
   - **Windows:** `Start-App.bat` *(Python 3.11+ & Node.js 18+ chahiye — pehli baar frontend build karke browser apne aap khol dega)*
   - **Mac:** `Start-App.command` *(pehli baar terminal se `chmod +x Start-App.command start.sh` chala sakte hain)*
   - **Linux:** `./start.sh`
3. Browser me apne aap khul jaayega: `http://localhost:8000`

### Option B: Docker Ke Saath (1 Command)
```bash
git clone https://github.com/rizwankausar788-netizen/YT-Shorts-Autopilot.git
cd YT-Shorts-Autopilot
docker compose up --build
```
Browser me kholein: `http://localhost:8000`

### Option C: Phone Me App Jaisa Install Karein (PWA)
Jab app live HTTPS URL (Render/Railway — dekhein [DEPLOY_GUIDE.md](./DEPLOY_GUIDE.md)) par chal jaaye:
- **Android (Chrome):** Menu (`⋮`) → **"Install app"** / **"Add to Home screen"**.
- **iPhone (Safari):** Share button → **"Add to Home Screen"**.
App bilkul real mobile app ki tarah full-screen icon ke saath khulega!

Pehli baar kholne par app aapse apna **Admin Username aur Password** banane ko bolega — seedha screen par type karke save karein!

---

## 2. Accounts Kaise Connect Karein? (100% App Ke Andar)

Login ke baad left menu / bottom bar se **Connect Accounts** kholein:

1. **Kaggle (Free GPU)**
   - Card me **"Open Kaggle Settings"** dabayein → phone verify karein → API Token banayein.
   - Username + Token paste karein **ya** seedha `kaggle.json` upload karein.
   - **Save** → **Test Connection** (green badge = done!).
2. **YouTube + Google Drive (Google OAuth)**
   - Card me dikhaya gaya exact **Redirect URI** copy karein (**Copy** button).
   - Google Cloud Console me **YouTube Data API v3** aur **Google Drive API** enable karein.
   - OAuth Consent Screen me app ko **Publish App → "In production"** zaroor karein *(warna Testing mode me login 7 din me expire ho jaata hai!)*.
   - Web Application OAuth client banakar Client ID aur Client Secret app me paste karein → **Save** → **Connect YouTube & Drive**.
   - Connect hone ke baad **Create Input/Output Folders** dabayein.
3. **Groq API Key (Viral Scoring + Title/Description)**
   - Free Groq Console se API key copy karke paste karein → **Save** → **Test & Load Models**.
4. **Gemini API Key (Optional Backup)**
   - Groq limit hit hone par backup ke liye optional Gemini key add kar sakte hain.

> **Security Guarantee:** Saari API keys server par **Fernet encryption** se save hoti hain. App kabhi full secret wapas nahi dikhata (sirf masked `••••abcd`), aur logs me bhi tokens auto-hide (`REDACTED`) rehte hain.

---

## 3. Roz Ka Run Kaise Set Karein?

1. **Source Queue** me jayein aur apni rights-confirmed video add karein:
   - Long YouTube URL(s) paste karein, **ya**
   - Google Drive **Input** folder se video chunein, **ya**
   - Video file direct upload karein.
2. **Daily Run / Schedule** page par jayein:
   - Start Time set karein (`Asia/Kolkata` IST).
   - Duration chunein: **1 Hour (60 min)** ya **2 Hours (120 min)**.
   - Max Shorts/day, caption style, clip length, language (`Hinglish` default) save karein.
   - **Save Schedule Settings** dabayein (phone band ho tab bhi server roz chalayega!).
3. **Settings** me apna **Upload Mode** choose karein:
   - **Private (Approve First)** *(Safe Default)* — aap Ready Clips me preview dekhkar **Approve** dabayenge tabhi upload hoga.
   - **Auto Public / Auto Unlisted / Scheduled Publish** — bina wait kiye automatic upload.

---

## 4. Zaroori Limits & Tips

- **Kaggle GPU Budget:** Free limit ~30 hrs/week hoti hai. App default me **14 hrs/week (840 min)** cap rakhta hai. Time khatam ho to finished clips safe rehte hain aur baki queue agle run me resume hoti hai.
- **YouTube Custom Thumbnails:** App hamesha video processing complete hone ke baad hi `thumbnails.set` call karta hai. Agar 403 warning aaye, to YouTube Studio me apna channel **phone-verify** karein.
- **YouTube Daily Upload Quota:** Default allowance **100 uploads/day** per Google Cloud project (Pacific Time raat 12 baje reset).
- **Cloud Hosting:** Apne phone se kahin se bhi chalane ke liye [DEPLOY_GUIDE.md](./DEPLOY_GUIDE.md) follow karein.
