import React from "react";
import { AlertTriangle, CheckCircle2, HelpCircle, ShieldCheck } from "lucide-react";

const FAQS = [
  {
    q: "1. Kya mujhe koi code, .env ya Kaggle notebook edit karni padegi?",
    a: "Bilkul nahi! Har API key aur account connection 'Connect Accounts' page ke andar se button dabakar hota hai. Saara secret server par Fernet encryption se safe rehta hai.",
  },
  {
    q: "2. Google OAuth 'In production' kyun zaroori hai?",
    a: "Agar Google Cloud OAuth Consent Screen 'Testing' mode me rahe, to Google login token lagbhag 7 din baad expire ho jaata hai aur auto-upload ruk jaayega. 'Publish App' dabakar 'In production' karne se login lambey samay tak chalta rehta hai.",
  },
  {
    q: "3. Custom thumbnail upload nahi hua — warning kyun aa rahi hai?",
    a: "YouTube sirf phone-verified channels ko custom thumbnail lagane deta hai. YouTube Studio > Settings > Channel > Feature eligibility me jaakar Intermediate features (phone verify) on karein. App hamesha video processing complete hone ke baad hi thumbnails.set call karta hai.",
  },
  {
    q: "4. Kaggle free GPU limit kaise safe rehti hai?",
    a: "Kaggle lagbhag 30 GPU-hours/week (1800 min) free deta hai. Aapka app default me 14 hrs/week (840 min) ka hard cap lagata hai (1–2 ghante roz). Agar time khatam ho jaaye to bane hue clips safe rehte hain aur baki queue agle run me resume ho jaati hai.",
  },
  {
    q: "5. Kaggle Internet/GPU error aaye to kya check karein?",
    a: "Kaggle account me phone verification hona zaroori hai. Dhyan rakhein ki kuch accounts par Kaggle platform policy ke kaaran API-pushed kernels me internet restrictions ho sakti hain — agar aisa ho to Logs me clear Hinglish reason dikhega.",
  },
  {
    q: "6. YouTube daily upload quota kitna hota hai?",
    a: "Google Cloud project par default YouTube Data API v3 allowance 100 videos.insert uploads/day hota hai (Pacific Time raat 12 baje reset). Limit hit hone par app baki clips pause karke safe rakhta hai.",
  },
];

export const HelpPage: React.FC = () => {
  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl sm:text-2xl font-extrabold text-white">Help — Simple Hinglish Guide</h2>
        <p className="text-sm text-slate-400">Step-by-step troubleshooting aur channel automation guide.</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="card-glass rounded-2xl p-4 space-y-2">
          <h3 className="text-sm font-bold text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" /> Quick Start Checklist (5 min)
          </h3>
          <ol className="list-decimal list-inside text-xs text-slate-300 space-y-1.5 leading-relaxed">
            <li><strong>Connect Accounts</strong> me Kaggle token / kaggle.json save aur Test karein.</li>
            <li>Google Cloud project me YouTube Data API v3 + Drive API on karke OAuth connect karein.</li>
            <li><strong>Create Input/Output Folders</strong> button dabakar Drive backup setup karein.</li>
            <li>Groq API key save karke Test dabayein (viral hooks + titles ke liye).</li>
            <li><strong>Source Queue</strong> me apni rights-confirmed video add karein.</li>
            <li><strong>Daily Run</strong> me time (IST) + 1 ya 2 hour limit set karke chhod dein!</li>
          </ol>
        </div>

        <div className="card-glass rounded-2xl p-4 space-y-2 border-amber-500/30">
          <h3 className="text-sm font-bold text-amber-300 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4" /> Zaroori Safety Warnings
          </h3>
          <ul className="list-disc list-inside text-xs text-slate-300 space-y-1.5 leading-relaxed">
            <li>Kisi bhi chat ya screenshot me apni API key share na karein.</li>
            <li>Sirf wahi videos clip karein jinka aapke paas copyright/permission hai.</li>
            <li>Shuru me <strong>Private (Approve First)</strong> mode rakhein; jab bharosa ho tab Auto Public on karein.</li>
            <li>Google OAuth app ko <strong>In production</strong> zaroor publish karein.</li>
          </ul>
        </div>
      </div>

      <div className="space-y-3">
        {FAQS.map((f, i) => (
          <div key={i} className="card-glass rounded-2xl p-4 space-y-1.5">
            <h4 className="text-sm font-bold text-white flex items-start gap-2">
              <HelpCircle className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
              {f.q}
            </h4>
            <p className="text-xs text-slate-300 leading-relaxed pl-6">{f.a}</p>
          </div>
        ))}
      </div>

      <div className="p-4 rounded-2xl bg-indigo-500/10 border border-indigo-500/25 flex items-start gap-3 text-xs text-indigo-200">
        <ShieldCheck className="w-5 h-5 text-indigo-400 shrink-0 mt-0.5" />
        <span>
          <strong>Official APIs Only:</strong> Ye app sirf official Kaggle API, Google Drive API aur YouTube Data API v3 use karta hai — koi browser bot, scraping ya unofficial auto-login nahi hai.
        </span>
      </div>
    </div>
  );
};
