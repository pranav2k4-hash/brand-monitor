"""
Brand Mention Monitor v2 — Deep Analysis Edition
Run: python app.py → http://localhost:5000
"""

from flask import Flask, render_template, request, jsonify, send_file
import feedparser
from textblob import TextBlob
from datetime import datetime, timedelta
from collections import Counter
from fpdf import FPDF
import re, html, io, csv, json, math, random

app = Flask(__name__)

# ── Stop words for keyword extraction ─────────────────────────────────────────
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

# ── NLP Helpers ───────────────────────────────────────────────────────────────
def analyze_sentiment(text):
    blob = TextBlob(text or "")
    score = blob.sentiment.polarity
    subjectivity = round(blob.sentiment.subjectivity, 2)
    if score > 0.15:   label, emoji, color = "Positive", "🟢", "#4caf50"
    elif score < -0.15: label, emoji, color = "Negative", "🔴", "#f44336"
    else:               label, emoji, color = "Neutral",  "🟡", "#ff9800"
    return {"label": label, "score": round(score, 3),
            "emoji": emoji, "color": color, "subjectivity": subjectivity}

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
    scores = {}
    for emotion, keywords in emotions.items():
        scores[emotion] = sum(1 for kw in keywords if kw in text)
    top = max(scores, key=scores.get)
    return top if scores[top] > 0 else "Neutral"

def extract_keywords(mentions, top_n=20):
    all_text = " ".join(
        (m.get("title","") + " " + m.get("summary","")).lower()
        for m in mentions
    )
    words = re.findall(r'\b[a-z]{4,}\b', all_text)
    filtered = [w for w in words if w not in STOP_WORDS]
    return Counter(filtered).most_common(top_n)

def impact_score(mention):
    """Score a mention by significance (0–100)."""
    score = 50
    title = mention.get("title","").lower()
    summary = mention.get("summary","").lower()
    text = title + " " + summary
    # High impact signals
    high = ["record","landmark","historic","breakthrough","billion","crore","ipo",
            "acquisition","merger","lawsuit","ban","fraud","scam","crash","surge"]
    score += sum(5 for w in high if w in text)
    # Source boost
    source = mention.get("source","").lower()
    if "yahoo finance" in source: score += 10
    if "google news"   in source: score += 5
    # Sentiment extremity
    s = abs(mention.get("sentiment",{}).get("score", 0))
    score += int(s * 20)
    return min(100, score)

def crisis_detector(mentions):
    """Detect if negative mentions spiked (>40% negative = crisis)."""
    if not mentions: return False, 0
    neg = sum(1 for m in mentions if m.get("sentiment",{}).get("label") == "Negative")
    pct = neg / len(mentions) * 100
    return pct > 40, round(pct)

def share_of_voice(brand_count, comp_count):
    total = brand_count + comp_count
    if total == 0: return 50, 50
    return round(brand_count/total*100), round(comp_count/total*100)

def brand_health_score(stats):
    """Compute a 0–100 brand health score."""
    score = 50
    score += stats["avg_score"] * 40        # sentiment contribution
    score += (stats["pos_pct"] - stats["neg_pct"]) * 0.3
    score = max(0, min(100, score))
    return round(score)

def generate_recommendations(brand, stats, keywords):
    """Generate consulting-style recommendations."""
    recs = []
    kws = [k for k,_ in keywords[:5]]

    if stats["neg_pct"] > 35:
        recs.append(f"🚨 <strong>Crisis Management:</strong> {brand} has {stats['neg_pct']}% negative coverage. Prioritize PR response and address key pain points immediately.")
    if stats["pos_pct"] > 60:
        recs.append(f"🚀 <strong>Amplify Positivity:</strong> Strong positive sentiment ({stats['pos_pct']}%) — leverage this momentum for marketing campaigns and brand partnerships.")
    if stats["neu_pct"] > 50:
        recs.append(f"📢 <strong>Increase Brand Voice:</strong> High neutral coverage ({stats['neu_pct']}%) suggests low brand differentiation. Create stronger narratives around key themes.")
    if kws:
        recs.append(f"🔑 <strong>Content Strategy:</strong> Focus content around trending topics: <em>{', '.join(kws)}</em> — these are driving brand conversations.")
    if stats["avg_score"] < 0:
        recs.append(f"⚠️ <strong>Reputation Repair:</strong> Negative sentiment score ({stats['avg_score']}) requires targeted reputation management. Consider influencer partnerships and positive storytelling.")
    if stats["total"] < 5:
        recs.append(f"📈 <strong>Visibility Gap:</strong> Low mention volume ({stats['total']} mentions) indicates limited media presence. Increase PR outreach and press release frequency.")

    if not recs:
        recs.append(f"✅ <strong>Maintain Momentum:</strong> {brand} shows healthy brand perception. Continue current communication strategy and monitor for emerging trends.")

    return recs

def executive_summary(brand, comp, b_stats, c_stats, b_health, c_health):
    """Generate a one-paragraph executive summary."""
    winner = brand if b_health >= (c_health or 0) else comp
    b_status = "strong" if b_health > 65 else "moderate" if b_health > 40 else "weak"

    summary = f"""<strong>{brand}</strong> currently demonstrates <strong>{b_status} brand health</strong> 
    with a score of <strong>{b_health}/100</strong>, driven by {b_stats['pos_pct']}% positive media sentiment 
    across {b_stats['total']} tracked mentions. """

    if comp and c_stats:
        gap = abs(b_health - c_health)
        if b_health > c_health:
            summary += f"""In comparison, <strong>{comp}</strong> trails with a health score of {c_health}/100, 
            giving {brand} a <strong>{gap}-point competitive advantage</strong> in brand perception. """
        elif c_health > b_health:
            summary += f"""However, <strong>{comp}</strong> leads with a health score of {c_health}/100, 
            putting {brand} <strong>{gap} points behind</strong> in the brand narrative battle. """
        else:
            summary += f"""<strong>{comp}</strong> is running neck-and-neck with an identical health score of {c_health}/100. """

    if b_stats["neg_pct"] > 30:
        summary += f"""Notable concern: {b_stats['neg_pct']}% of coverage carries negative sentiment, 
        suggesting reputational risks that require proactive management. """
    else:
        summary += f"""The relatively low negative sentiment ({b_stats['neg_pct']}%) suggests 
        stable brand perception with manageable reputational risk. """

    summary += f"""Overall narrative winner: <strong>{winner}</strong>. 
    Full analysis generated on {datetime.now().strftime('%d %B %Y at %I:%M %p')}."""

    return summary

# ── News Fetchers ─────────────────────────────────────────────────────────────
def fetch_google_news(brand):
    query = brand.replace(" ", "+")
    url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
    results = []
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries[:12]:
            title   = clean_text(entry.get("title",""), 130)
            summary = clean_text(entry.get("summary",""), 220)
            pub     = entry.get("published","")[:16]
            link    = entry.get("link","#")
            if not title: continue
            sent = analyze_sentiment(title + " " + summary)
            results.append({
                "source": "Google News", "title": title, "summary": summary,
                "url": link, "published": pub, "sentiment": sent,
                "emotion": detect_emotion(title + " " + summary),
            })
    except: pass
    return results

def fetch_bing_news(brand):
    query = brand.replace(" ", "+")
    url = f"https://www.bing.com/news/search?q={query}&format=RSS"
    results = []
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries[:10]:
            title   = clean_text(entry.get("title",""), 130)
            summary = clean_text(entry.get("summary",""), 220)
            pub     = entry.get("published","")[:16]
            link    = entry.get("link","#")
            if not title: continue
            sent = analyze_sentiment(title + " " + summary)
            results.append({
                "source": "Bing News", "title": title, "summary": summary,
                "url": link, "published": pub, "sentiment": sent,
                "emotion": detect_emotion(title + " " + summary),
            })
    except: pass
    return results

def fetch_yahoo_finance(brand):
    query = brand.replace(" ", "+")
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={query}&region=IN&lang=en-IN"
    results = []
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries[:8]:
            title   = clean_text(entry.get("title",""), 130)
            summary = clean_text(entry.get("summary",""), 220)
            pub     = entry.get("published","")[:16]
            link    = entry.get("link","#")
            if not title: continue
            sent = analyze_sentiment(title + " " + summary)
            results.append({
                "source": "Yahoo Finance", "title": title, "summary": summary,
                "url": link, "published": pub, "sentiment": sent,
                "emotion": detect_emotion(title + " " + summary),
            })
    except: pass
    return results

def fetch_all_mentions(brand):
    all_mentions = []
    all_mentions += fetch_google_news(brand)
    all_mentions += fetch_bing_news(brand)
    all_mentions += fetch_yahoo_finance(brand)
    # Deduplicate
    seen, unique = set(), []
    for m in all_mentions:
        key = m["title"][:60].lower()
        if key not in seen:
            seen.add(key)
            m["impact_score"] = impact_score(m)
            unique.append(m)
    # Sort by impact
    unique.sort(key=lambda x: x["impact_score"], reverse=True)
    return unique

def clean_text(text, max_len=220):
    text = re.sub(r"<[^>]+>", "", text or "")
    text = html.unescape(text).strip()
    return text[:max_len] + "…" if len(text) > max_len else text

# ── Stats Builder ─────────────────────────────────────────────────────────────
def compute_stats(mentions):
    if not mentions:
        return {
            "total":0,"positive":0,"negative":0,"neutral":0,
            "pos_pct":0,"neg_pct":0,"neu_pct":0,"avg_score":0,
            "health":"N/A","subjectivity":0,
        }
    pos  = sum(1 for m in mentions if m["sentiment"]["label"] == "Positive")
    neg  = sum(1 for m in mentions if m["sentiment"]["label"] == "Negative")
    neu  = sum(1 for m in mentions if m["sentiment"]["label"] == "Neutral")
    tot  = len(mentions)
    avg  = sum(m["sentiment"]["score"] for m in mentions) / tot
    subj = sum(m["sentiment"]["subjectivity"] for m in mentions) / tot
    health_label = (
        "Excellent 🌟" if avg > 0.3 else
        "Strong 💪"    if avg > 0.15 else
        "Good 👍"      if avg > 0.05 else
        "Mixed 😐"     if avg > -0.05 else
        "Weak 😟"      if avg > -0.2 else
        "Poor 🚨"
    )
    return {
        "total": tot, "positive": pos, "negative": neg, "neutral": neu,
        "pos_pct": round(pos/tot*100), "neg_pct": round(neg/tot*100),
        "neu_pct": round(neu/tot*100), "avg_score": round(avg, 3),
        "health": health_label, "subjectivity": round(subj, 2),
    }

def source_breakdown(mentions):
    counts = Counter(m["source"] for m in mentions)
    return dict(counts)

def emotion_breakdown(mentions):
    counts = Counter(m.get("emotion","Neutral") for m in mentions)
    return dict(counts)

# ── Main Audit ────────────────────────────────────────────────────────────────
def build_audit(brand, competitor, mentions, comp_mentions):
    b_stats   = compute_stats(mentions)
    c_stats   = compute_stats(comp_mentions) if competitor else None
    b_health  = brand_health_score(b_stats)
    c_health  = brand_health_score(c_stats) if c_stats else None
    b_kws     = extract_keywords(mentions)
    c_kws     = extract_keywords(comp_mentions) if competitor else []
    b_crisis, b_neg_pct  = crisis_detector(mentions)
    c_crisis, c_neg_pct  = crisis_detector(comp_mentions) if competitor else (False, 0)
    b_sov, c_sov = share_of_voice(b_stats["total"], c_stats["total"] if c_stats else 0)

    return {
        "brand":           brand,
        "competitor":      competitor,
        "generated_at":    datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "brand_stats":     b_stats,
        "comp_stats":      c_stats,
        "brand_health":    b_health,
        "comp_health":     c_health,
        "brand_keywords":  b_kws,
        "comp_keywords":   c_kws,
        "brand_sources":   source_breakdown(mentions),
        "comp_sources":    source_breakdown(comp_mentions),
        "brand_emotions":  emotion_breakdown(mentions),
        "comp_emotions":   emotion_breakdown(comp_mentions),
        "brand_crisis":    b_crisis,
        "comp_crisis":     c_crisis,
        "brand_sov":       b_sov,
        "comp_sov":        c_sov,
        "brand_recs":      generate_recommendations(brand, b_stats, b_kws),
        "comp_recs":       generate_recommendations(competitor, c_stats, c_kws) if competitor and c_stats else [],
        "exec_summary":    executive_summary(brand, competitor, b_stats, c_stats or {}, b_health, c_health),
        "top_positive":    [m for m in mentions if m["sentiment"]["label"]=="Positive"][:4],
        "top_negative":    [m for m in mentions if m["sentiment"]["label"]=="Negative"][:4],
        "top_impact":      mentions[:5],
    }

# ── PDF Generator ─────────────────────────────────────────────────────────────
def generate_pdf(audit, mentions, comp_mentions):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header
    pdf.set_fill_color(26, 35, 126)
    pdf.rect(0, 0, 210, 40, 'F')
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_xy(10, 8)
    pdf.cell(0, 10, "Brand Intelligence Audit Report", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_xy(10, 20)
    pdf.cell(0, 8, f"Brand: {audit['brand']}" +
             (f"  |  Competitor: {audit['competitor']}" if audit['competitor'] else ""), ln=True)
    pdf.set_xy(10, 30)
    pdf.cell(0, 8, f"Generated: {audit['generated_at']}", ln=True)

    pdf.set_text_color(0, 0, 0)
    pdf.ln(15)

    def section_title(title):
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_fill_color(232, 237, 255)
        pdf.set_text_color(26, 35, 126)
        pdf.cell(0, 9, f"  {title}", ln=True, fill=True)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(3)

    def body(text, bold=False):
        pdf.set_font("Helvetica", "B" if bold else "", 10)
        # Strip HTML tags for PDF
        clean = re.sub(r"<[^>]+>", "", text)
        pdf.multi_cell(0, 6, clean)
        pdf.ln(1)

    # Executive Summary
    section_title("Executive Summary")
    body(re.sub(r"<[^>]+>", "", audit["exec_summary"]))
    pdf.ln(4)

    # Brand Health Scores
    section_title("Brand Health Scores")
    bs = audit["brand_stats"]
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(95, 7, f"{audit['brand']}", border=1, align="C")
    if audit["competitor"]:
        pdf.cell(95, 7, f"{audit['competitor']}", border=1, align="C", ln=True)
    else:
        pdf.ln()
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(95, 7, f"Health Score: {audit['brand_health']}/100", border=1, align="C")
    if audit["competitor"] and audit["comp_health"]:
        pdf.cell(95, 7, f"Health Score: {audit['comp_health']}/100", border=1, align="C", ln=True)
    else:
        pdf.ln()
    pdf.cell(95, 7, f"Sentiment: {bs['avg_score']} | {bs['health']}", border=1, align="C")
    if audit["comp_stats"]:
        cs = audit["comp_stats"]
        pdf.cell(95, 7, f"Sentiment: {cs['avg_score']} | {cs['health']}", border=1, align="C", ln=True)
    else:
        pdf.ln()
    pdf.ln(5)

    # Sentiment Breakdown
    section_title("Sentiment Breakdown")
    headers = ["Metric", audit["brand"]]
    if audit["competitor"]: headers.append(audit["competitor"])
    col_w = 190 // len(headers)
    pdf.set_font("Helvetica", "B", 9)
    for h in headers:
        pdf.cell(col_w, 7, h, border=1, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    rows = [
        ["Total Mentions", str(bs["total"])],
        ["Positive", f"{bs['positive']} ({bs['pos_pct']}%)"],
        ["Negative", f"{bs['negative']} ({bs['neg_pct']}%)"],
        ["Neutral",  f"{bs['neutral']} ({bs['neu_pct']}%)"],
        ["Avg Score", str(bs["avg_score"])],
        ["Share of Voice", f"{audit['brand_sov']}%"],
    ]
    cs = audit.get("comp_stats")
    comp_rows = [
        str(cs["total"]) if cs else "-",
        f"{cs['positive']} ({cs['pos_pct']}%)" if cs else "-",
        f"{cs['negative']} ({cs['neg_pct']}%)" if cs else "-",
        f"{cs['neutral']} ({cs['neu_pct']}%)" if cs else "-",
        str(cs["avg_score"]) if cs else "-",
        f"{audit['comp_sov']}%" if audit["competitor"] else "-",
    ]
    for i, row in enumerate(rows):
        for cell in row:
            pdf.cell(col_w, 6, cell, border=1)
        if audit["competitor"]:
            pdf.cell(col_w, 6, comp_rows[i], border=1)
        pdf.ln()
    pdf.ln(5)

    # Top Keywords
    section_title(f"Top Keywords — {audit['brand']}")
    kws = ", ".join(f"{k} ({v})" for k,v in audit["brand_keywords"][:10])
    body(kws or "No keywords extracted")
    if audit["competitor"] and audit["comp_keywords"]:
        section_title(f"Top Keywords — {audit['competitor']}")
        ckws = ", ".join(f"{k} ({v})" for k,v in audit["comp_keywords"][:10])
        body(ckws)
    pdf.ln(3)

    # Recommendations
    section_title(f"Recommendations — {audit['brand']}")
    for rec in audit["brand_recs"]:
        body(f"• {rec}")
    if audit["competitor"] and audit["comp_recs"]:
        section_title(f"Recommendations — {audit['competitor']}")
        for rec in audit["comp_recs"]:
            body(f"• {rec}")
    pdf.ln(3)

    # Top Mentions
    section_title("Top Impact Mentions")
    for m in mentions[:8]:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(26, 35, 126)
        pdf.multi_cell(0, 5, m["title"])
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(80, 80, 80)
        pdf.cell(0, 5, f"{m['source']} | {m['sentiment']['label']} ({m['sentiment']['score']}) | Impact: {m['impact_score']}/100", ln=True)
        if m.get("summary"):
            pdf.set_text_color(100, 100, 100)
            pdf.multi_cell(0, 5, m["summary"][:150])
        pdf.set_text_color(0,0,0)
        pdf.ln(2)

    # Footer
    pdf.set_y(-20)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(150, 150, 150)
    pdf.cell(0, 5, f"Brand Monitor · Pranav Krishnan · TAPMI Manipal · {audit['generated_at']}", align="C")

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

    return jsonify({
        "audit":         audit,
        "mentions":      mentions,
        "comp_mentions": comp_mentions,
    })

@app.route("/export/csv", methods=["POST"])
def export_csv():
    data     = request.get_json()
    mentions = data.get("mentions", [])
    brand    = data.get("brand", "brand")
    out = io.StringIO()
    w   = csv.writer(out)
    w.writerow(["Source","Title","Summary","Sentiment","Score","Emotion","Impact Score","Published","URL"])
    for m in mentions:
        w.writerow([
            m.get("source",""), m.get("title",""), m.get("summary",""),
            m.get("sentiment",{}).get("label",""), m.get("sentiment",{}).get("score",""),
            m.get("emotion",""), m.get("impact_score",""), m.get("published",""), m.get("url",""),
        ])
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
    fname = f"{audit.get('brand','brand').replace(' ','_')}_audit_{datetime.now().strftime('%Y%m%d')}.pdf"
    return send_file(io.BytesIO(bytes(pdf_bytes)), mimetype="application/pdf",
                     as_attachment=True, download_name=fname)

if __name__ == "__main__":
    print("\n🚀 Brand Monitor v2 running at: http://localhost:5000\n")
    app.run(debug=True, port=5000)
