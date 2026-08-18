# 📡 Brand Mention Monitor

A real-time brand intelligence web app that scans **Google News, Bing News and Yahoo Finance**
for brand mentions, runs **sentiment analysis**, and lets you compare against a competitor —
all from a clean dashboard.

---

## ✨ Features
- 🔍 Track any brand — switch instantly from the UI
- 🆚 Competitor comparison with side-by-side charts
- 🟢🔴🟡 Sentiment analysis (Positive / Negative / Neutral)
- 📊 Visual charts — donut chart + bar comparison
- ⬇️ Download full audit as CSV
- ⚡ Quick preset buttons (Zomato vs Swiggy, Apple vs Samsung, etc.)

---

## 🚀 Run Locally (Fastest)

### 1. Install dependencies
```bash
pip install flask feedparser textblob gunicorn
```

### 2. Run the app
```bash
python app.py
```

### 3. Open in browser
```
http://localhost:5000
```

---

## 🌐 Deploy to Render (Free — Recommended over Netlify for Flask)

> ⚠️ **Netlify is for static sites** — since this app uses Python/Flask on the backend,
> **Render.com** is the best free alternative. It's just as easy!

### Steps:
1. Push your code to **GitHub**:
   ```bash
   git init
   git add .
   git commit -m "Brand Monitor Bot"
   git remote add origin https://github.com/YOUR_USERNAME/brand-monitor.git
   git push -u origin main
   ```

2. Go to **[render.com](https://render.com)** → Sign up free with GitHub

3. Click **"New +"** → **"Web Service"**

4. Connect your GitHub repo → Select it

5. Fill in:
   - **Name:** `brand-monitor`
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`

6. Click **"Create Web Service"**

7. Wait ~2 minutes → Your app is live at:
   ```
   https://brand-monitor.onrender.com
   ```

**That's it!** Share this URL in your resume/portfolio. 🎉

---

## 📁 File Structure
```
brand_monitor/
├── app.py              ← Flask backend
├── templates/
│   └── index.html      ← Frontend dashboard
├── requirements.txt    ← Python dependencies
├── Procfile            ← For deployment
└── README.md           ← This file
```

---

## 💼 Resume Description

> **Brand Mention Monitor — Full Stack Automation Project**
> Built a real-time brand intelligence web app that aggregates mentions from Google News,
> Bing News and Yahoo Finance. Integrated NLP-based sentiment analysis (TextBlob) to
> classify brand perception as positive/neutral/negative. Features competitor benchmarking,
> interactive charts and CSV audit export. Deployed on cloud (Render).
> *Stack: Python, Flask, TextBlob, RSS Feeds, Chart.js, HTML/CSS*

---

## 🛠️ Troubleshooting

| Issue | Fix |
|---|---|
| `ModuleNotFoundError` | Run `pip install flask feedparser textblob` |
| No mentions showing | The brand name may be too niche — try a popular brand first |
| Port already in use | Change port in `app.py`: `app.run(port=5001)` |
| Render deploy failing | Check `requirements.txt` has all packages |

---

*Built by Pranav Krishnan · TAPMI, Manipal*
