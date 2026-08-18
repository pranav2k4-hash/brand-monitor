"""
Brand Mention Monitor v2 — Deep Analysis Edition
No feedparser dependency — uses requests + BeautifulSoup for RSS
"""

from flask import Flask, render_template, request, jsonify, send_file
import requests
from bs4 import BeautifulSoup
import nltk
import re, html, io, csv
from datetime import datetime
from collections import Counter
from fpdf import FPDF

# Download NLTK data on startup
for pkg in ['punkt', 'punkt_tab', 'averaged_perceptron_tagger', 'averaged_perceptron_tagger_eng']:
    try:
        nltk.download(pkg, quiet=True)
    except Exception:
        pass

from textblob import TextBlob

app = Flask(__name__)

# ── Stop words ────────────────────────────────────────────────────────────────
STOP_WORDS = {
    "the","a","an","and","or","but","in","on","at","to","for","of","with",
    "is","are","was","were","be","been","being","have","has","had","do","does",
    "did","will","would","could","should","may","might","shall","can","need",
    "this","that","these","those","it","its","as","by","from","up","about",
    "into","through","during","before","after","above","below","between",
    "out","off","over","under","again","further","then","once","here","there",
    "when","where","why","how","all","both","each","few","more","most","other",
    "some","such","no","nor","not","only","own","same","so","than","too","very",
    "just","also","said","says","new","one","two","three","year","years","day",
    "days","week","month","report","news","reuters","bloomberg","india","indian",
    "company","companies","market","markets","share","shares","stock","stocks",
    "per","cent","percent","rs","inr","crore","lakh","billion","million",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

# ── RSS Parser (no feedparser) ────────────────────────────────────────────────
def parse_rss(url, source, limit=12):
    results = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(r.content, "lxml-xml")
        items = soup.find_all("item")[:limit]
        for item in items:
            title   = clean_text(item.find("title").get_text() if item.find("title") else "", 130)
            desc    = item.find("description") or item.find("summary")
            summary = clean_text(desc.get_text() if desc else "", 220)
            link    = item.find("link")
            url_val = link.get_text() if link else "#"
            pub     = item.find("pubDate") or item.find("published")
            pub_str = pub.get_text()[:16] if pub else ""
            if not title:
                continue
            sent = analyze_sentiment(title + " " + summary)
            results.append({
                "source":    source,
                "title":     title,
                "summary":   summary,
                "url":       url_val,
                "published": pub_str,
                "sentiment": sent,
                "emotion":   detect_emotion(title + " " + summary),
            })
    except Exception:
        pass
    return results

# ── NLP ───────────────────────────────────────────────────────────────────────
def clean_text(text, max_len=220):
    text = re.sub(r"<[^>]+>", "", text or "")
    text = html.unescape(text).strip()
    return text[:max_len] + "…" if len(text) > max_len else text

def analyze_sentiment(text):
    try:
        blob  = TextBlob(text or "")
        score = blob.sentiment.polarity
        subj  = round(blob.sentiment.subjectivity, 2)
    except Exception:
        score, subj = 0.0, 0.0
    if score > 0.15:    label, emoji = "Positive", "🟢"
    elif score < -0.15: label, emoji = "Negative", "🔴"
    else:               label, emoji = "Neutral",  "🟡"
    return {"label": label, "score": round(score, 3), "emoji": emoji, "subjectivity": subj}

def detect_emotion(text):
    text = text.lower()
    emotions = {
        "Trust":    ["reliable","trusted","confidence","safe","secure","proven","leading"],
        "Fear":     ["risk","crisis","concern","warning","danger","threat","fail","loss"],
        "Anger":    ["outrage","angry","furious","unacceptable","terrible","worst","hate"],
        "Surprise": ["unexpected","shocking","sudden","surprising","unprecedented","record"],
        "Joy":      ["excellent","amazing","great","fantastic","wonderful","best","success"],
        "Sadness":  ["disappointing","sad","unfortunate","regret","decline","fall","drop"],
    }
    scores = {e: sum(1 for kw in kws if kw in text) for e, kws in emotions.items()}
    top = max(scores, key=scores.get)
    return top if scores[top] > 0 else "Neutral"

def extract_keywords(mentions, top_n=20):
    all_text = " ".join((m.get("title","") + " " + m.get("summary","")).lower() for m in mentions)
    words    = re.findall(r'\b[a-z]{4,}\b', all_text)
    filtered = [w for w in words if w not in STOP_WORDS]
    return Counter(filtered).most_common(top_n)

def impact_score(mention):
    score = 50
    text  = (mention.get("title","") + " " + mention.get("summary","")).lower()
    high  = ["record","landmark","historic","breakthrough","billion","crore","ipo",
             "acquisition","merger","lawsuit","ban","fraud","scam","crash","surge"]
    score += sum(5 for w in high if w in text)
    if "yahoo" in mention.get("source","").lower(): score += 10
    score += int(abs(mention.get("sentiment",{}).get("score",0)) * 20)
    return min(100, score)

def crisis_detector(mentions):
    if not mentions: return False, 0
    neg = sum(1 for m in mentions if m.get("sentiment",{}).get("label") == "Negative")
    pct = neg / len(mentions) * 100
    return pct > 40, round(pct)

def share_of_voice(b, c):
    total = b + c
    if total == 0: return 50, 50
    return round(b/total*100), round(c/total*100)

def brand_health_score(stats):
    score = 50 + stats["avg_score"] * 40 + (stats["pos_pct"] - stats["neg_pct"]) * 0.3
    return round(max(0, min(100, score)))

def generate_recommendations(brand, stats, keywords):
    recs = []
    kws  = [k for k,_ in keywords[:5]]
    if stats["neg_pct"] > 35:
        recs.append(f"🚨 <strong>Crisis Management:</strong> {brand} has {stats['neg_pct']}% negative coverage. Prioritize PR response immediately.")
    if stats["pos_pct"] > 60:
        recs.append(f"🚀 <strong>Amplify Positivity:</strong> Strong positive sentiment ({stats['pos_pct']}%) — leverage for marketing campaigns.")
    if stats["neu_pct"] > 50:
        recs.append(f"📢 <strong>Increase Brand Voice:</strong> High neutral coverage ({stats['neu_pct']}%) — create stronger brand narratives.")
    if kws:
        recs.append(f"🔑 <strong>Content Strategy:</strong> Focus on trending topics: <em>{', '.join(kws)}</em>.")
    if stats["avg_score"] < 0:
        recs.append(f"⚠️ <strong>Reputation Repair:</strong> Negative score ({stats['avg_score']}) requires targeted reputation management.")
    if stats["total"] < 5:
        recs.append(f"📈 <strong>Visibility Gap:</strong> Low mention volume ({stats['total']}) — increase PR outreach.")
    if not recs:
        recs.append(f"✅ <strong>Maintain Momentum:</strong> {brand} shows healthy brand perception. Continue current strategy.")
    return recs

def executive_summary(brand, comp, b_stats, c_stats, b_health, c_health):
    winner   = brand if b_health >= (c_health or 0) else comp
    b_status = "strong" if b_health > 65 else "moderate" if b_health > 40 else "weak"
    s = (f"<strong>{brand}</strong> demonstrates <strong>{b_status} brand health</strong> "
         f"with a score of <strong>{b_health}/100</strong>, driven by {b_stats['pos_pct']}% "
         f"positive sentiment across {b_stats['total']} mentions. ")
    if comp and c_stats:
        gap = abs(b_health - (c_health or 0))
        if b_health > (c_health or 0):
            s += f"<strong>{comp}</strong> trails with {c_health}/100, giving {brand} a <strong>{gap}-point advantage</strong>. "
        elif (c_health or 0) > b_health:
            s += f"<strong>{comp}</strong> leads with {c_health}/100, putting {brand} <strong>{gap} points behind</strong>. "
        else:
            s += f"<strong>{comp}</strong> is running neck-and-neck at {c_health}/100. "
    s += (f"{'Notable concern: ' + str(b_stats['neg_pct']) + '% negative sentiment requires proactive management. ' if b_stats['neg_pct'] > 30 else 'Low negative sentiment suggests stable brand perception. '}"
          f"Overall narrative winner: <strong>{winner}</strong>. "
          f"Generated on {datetime.now().strftime('%d %B %Y at %I:%M %p')}.")
    return s

# ── Fetchers ──────────────────────────────────────────────────────────────────
def fetch_all_mentions(brand):
    q = requests.utils.quote(brand)
    mentions = []
    mentions += parse_rss(f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en", "Google News")
    mentions += parse_rss(f"https://www.bing.com/news/search?q={q}&format=RSS", "Bing News")
    mentions += parse_rss(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={q}&region=IN&lang=en-IN", "Yahoo Finance")
    # Deduplicate
    seen, unique = set(), []
    for m in mentions:
        key = m["title"][:60].lower()
        if key not in seen:
            seen.add(key)
            m["impact_score"] = impact_score(m)
            unique.append(m)
    unique.sort(key=lambda x: x["impact_score"], reverse=True)
    return unique

# ── Stats ─────────────────────────────────────────────────────────────────────
def compute_stats(mentions):
    if not mentions:
        return {"total":0,"positive":0,"negative":0,"neutral":0,
                "pos_pct":0,"neg_pct":0,"neu_pct":0,"avg_score":0,
                "health":"N/A","subjectivity":0}
    pos  = sum(1 for m in mentions if m["sentiment"]["label"] == "Positive")
    neg  = sum(1 for m in mentions if m["sentiment"]["label"] == "Negative")
    neu  = sum(1 for m in mentions if m["sentiment"]["label"] == "Neutral")
    tot  = len(mentions)
    avg  = sum(m["sentiment"]["score"] for m in mentions) / tot
    subj = sum(m["sentiment"]["subjectivity"] for m in mentions) / tot
    health_label = (
        "Excellent 🌟" if avg > 0.3 else "Strong 💪" if avg > 0.15 else
        "Good 👍" if avg > 0.05 else "Mixed 😐" if avg > -0.05 else
        "Weak 😟" if avg > -0.2 else "Poor 🚨"
    )
    return {"total":tot,"positive":pos,"negative":neg,"neutral":neu,
            "pos_pct":round(pos/tot*100),"neg_pct":round(neg/tot*100),
            "neu_pct":round(neu/tot*100),"avg_score":round(avg,3),
            "health":health_label,"subjectivity":round(subj,2)}

def build_audit(brand, competitor, mentions, comp_mentions):
    b_stats  = compute_stats(mentions)
    c_stats  = compute_stats(comp_mentions) if competitor else None
    b_health = brand_health_score(b_stats)
    c_health = brand_health_score(c_stats) if c_stats else None
    b_kws    = extract_keywords(mentions)
    c_kws    = extract_keywords(comp_mentions) if competitor else []
    b_crisis, _ = crisis_detector(mentions)
    c_crisis, _ = crisis_detector(comp_mentions) if competitor else (False, 0)
    b_sov, c_sov = share_of_voice(b_stats["total"], c_stats["total"] if c_stats else 0)
    return {
        "brand": brand, "competitor": competitor,
        "generated_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "brand_stats": b_stats, "comp_stats": c_stats,
        "brand_health": b_health, "comp_health": c_health,
        "brand_keywords": b_kws, "comp_keywords": c_kws,
        "brand_sources":  dict(Counter(m["source"] for m in mentions)),
        "comp_sources":   dict(Counter(m["source"] for m in comp_mentions)),
        "brand_emotions": dict(Counter(m.get("emotion","Neutral") for m in mentions)),
        "comp_emotions":  dict(Counter(m.get("emotion","Neutral") for m in comp_mentions)),
        "brand_crisis": b_crisis, "comp_crisis": c_crisis,
        "brand_sov": b_sov, "comp_sov": c_sov,
        "brand_recs": generate_recommendations(brand, b_stats, b_kws),
        "comp_recs":  generate_recommendations(competitor, c_stats, c_kws) if competitor and c_stats else [],
        "exec_summary": executive_summary(brand, competitor, b_stats, c_stats or {}, b_health, c_health),
    }

# ── PDF ───────────────────────────────────────────────────────────────────────
def generate_pdf(audit, mentions, comp_mentions):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_fill_color(26, 35, 126)
    pdf.rect(0, 0, 210, 40, 'F')
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_xy(10, 8)
    pdf.cell(0, 10, "Brand Intelligence Audit Report", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_xy(10, 20)
    pdf.cell(0, 8, f"Brand: {audit['brand']}" + (f"  vs  {audit['competitor']}" if audit['competitor'] else ""), ln=True)
    pdf.set_xy(10, 30)
    pdf.cell(0, 8, f"Generated: {audit['generated_at']}", ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(14)

    def section(title):
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_fill_color(232, 237, 255)
        pdf.set_text_color(26, 35, 126)
        pdf.cell(0, 8, f"  {title}", ln=True, fill=True)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(2)

    def body(text):
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 6, re.sub(r"<[^>]+>", "", str(text)))
        pdf.ln(1)

    section("Executive Summary")
    body(audit["exec_summary"])
    pdf.ln(3)

    section("Brand Health Scores")
    bs = audit["brand_stats"]
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(95, 7, f"{audit['brand']} — Health: {audit['brand_health']}/100", border=1, align="C")
    if audit["competitor"]:
        pdf.cell(95, 7, f"{audit['competitor']} — Health: {audit['comp_health']}/100", border=1, align="C")
    pdf.ln(8)

    section("Sentiment Breakdown")
    headers = ["Metric", audit["brand"]] + ([audit["competitor"]] if audit["competitor"] else [])
    cw = 190 // len(headers)
    pdf.set_font("Helvetica", "B", 9)
    for h in headers: pdf.cell(cw, 7, h, border=1, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    cs = audit.get("comp_stats") or {}
    rows = [
        ("Total Mentions", bs["total"], cs.get("total","-")),
        ("Positive", f"{bs['positive']} ({bs['pos_pct']}%)", f"{cs.get('positive','-')} ({cs.get('pos_pct','-')}%)"),
        ("Negative", f"{bs['negative']} ({bs['neg_pct']}%)", f"{cs.get('negative','-')} ({cs.get('neg_pct','-')}%)"),
        ("Avg Score", bs["avg_score"], cs.get("avg_score","-")),
        ("Share of Voice", f"{audit['brand_sov']}%", f"{audit['comp_sov']}%"),
    ]
    for row in rows:
        for cell in row[:len(headers)]: pdf.cell(cw, 6, str(cell), border=1)
        pdf.ln()
    pdf.ln(4)

    section(f"Top Keywords — {audit['brand']}")
    body(", ".join(f"{k}({v})" for k,v in audit["brand_keywords"][:12]) or "None")
    if audit["competitor"] and audit["comp_keywords"]:
        section(f"Top Keywords — {audit['competitor']}")
        body(", ".join(f"{k}({v})" for k,v in audit["comp_keywords"][:12]))

    section(f"Recommendations — {audit['brand']}")
    for r in audit["brand_recs"]: body(f"* {re.sub(r'<[^>]+>', '', r)}")
    if audit["competitor"] and audit["comp_recs"]:
        section(f"Recommendations — {audit['competitor']}")
        for r in audit["comp_recs"]: body(f"* {re.sub(r'<[^>]+>', '', r)}")

    section("Top Mentions by Impact")
    for m in (mentions + comp_mentions)[:10]:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(26, 35, 126)
        pdf.multi_cell(0, 5, m["title"][:100])
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(80, 80, 80)
        pdf.cell(0, 5, f"{m['source']} | {m['sentiment']['label']} | Impact: {m['impact_score']}/100", ln=True)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(1)

    pdf.set_y(-18)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(150, 150, 150)
    pdf.cell(0, 5, f"Brand Monitor v2 · Pranav Krishnan · TAPMI · {audit['generated_at']}", align="C")
    return pdf.output()

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/analyze", methods=["POST"])
def analyze():
    data       = request.get_json()
    brand      = data.get("brand","").strip()
    competitor = data.get("competitor","").strip()
    if not brand:
        return jsonify({"error": "Brand name is required"}), 400
    mentions      = fetch_all_mentions(brand)
    comp_mentions = fetch_all_mentions(competitor) if competitor else []
    audit         = build_audit(brand, competitor, mentions, comp_mentions)
    return jsonify({"audit": audit, "mentions": mentions, "comp_mentions": comp_mentions})

@app.route("/export/csv", methods=["POST"])
def export_csv():
    data     = request.get_json()
    mentions = data.get("mentions", [])
    brand    = data.get("brand", "brand")
    out = io.StringIO()
    w   = csv.writer(out)
    w.writerow(["Source","Title","Summary","Sentiment","Score","Emotion","Impact","Published","URL"])
    for m in mentions:
        w.writerow([m.get("source",""), m.get("title",""), m.get("summary",""),
                    m.get("sentiment",{}).get("label",""), m.get("sentiment",{}).get("score",""),
                    m.get("emotion",""), m.get("impact_score",""), m.get("published",""), m.get("url","")])
    out.seek(0)
    fname = f"{brand.replace(' ','_')}_audit_{datetime.now().strftime('%Y%m%d')}.csv"
    return send_file(io.BytesIO(out.getvalue().encode()), mimetype="text/csv",
                     as_attachment=True, download_name=fname)

@app.route("/export/pdf", methods=["POST"])
def export_pdf():
    data          = request.get_json()
    audit         = data.get("audit", {})
    mentions      = data.get("mentions", [])
    comp_mentions = data.get("comp_mentions", [])
    pdf_bytes     = generate_pdf(audit, mentions, comp_mentions)
    fname = f"{audit.get('brand','brand').replace(' ','_')}_audit.pdf"
    return send_file(io.BytesIO(bytes(pdf_bytes)), mimetype="application/pdf",
                     as_attachment=True, download_name=fname)

if __name__ == "__main__":
    print("\n🚀 Brand Monitor v2 → http://localhost:5000\n")
    app.run(debug=True, port=5000)
