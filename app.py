"""
BrandLens — Brand Intelligence Platform
Run: python app.py → http://localhost:5000
"""

from flask import Flask, render_template, request, jsonify, send_file
import requests
from bs4 import BeautifulSoup
import nltk
import re, html, io, csv
from datetime import datetime
from collections import Counter
from fpdf import FPDF

for pkg in ['punkt','punkt_tab','averaged_perceptron_tagger','averaged_perceptron_tagger_eng']:
    try: nltk.download(pkg, quiet=True)
    except: pass

from textblob import TextBlob

app = Flask(__name__)

STOP_WORDS = {
    "the","a","an","and","or","but","in","on","at","to","for","of","with","is","are","was","were",
    "be","been","being","have","has","had","do","does","did","will","would","could","should","may",
    "might","shall","can","this","that","these","those","it","its","as","by","from","up","about",
    "into","out","over","then","when","where","how","all","both","each","more","most","other",
    "some","no","not","only","same","so","than","too","very","just","also","said","says","new",
    "one","two","year","years","day","days","week","month","news","india","indian","company",
    "companies","market","markets","share","shares","stock","per","cent","percent","rs","inr",
    "crore","lakh","billion","million","reuters","bloomberg","report",
}

HEADERS = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

def clean_text(text, max_len=220):
    text = re.sub(r"<[^>]+>", "", text or "")
    text = html.unescape(text).strip()
    return text[:max_len] + "…" if len(text) > max_len else text

def analyze_sentiment(text):
    try:
        blob  = TextBlob(text or "")
        score = blob.sentiment.polarity
        subj  = round(blob.sentiment.subjectivity, 2)
    except:
        score, subj = 0.0, 0.0
    if score > 0.15:    label, emoji = "Positive", "🟢"
    elif score < -0.15: label, emoji = "Negative", "🔴"
    else:               label, emoji = "Neutral",  "🟡"
    return {"label":label,"score":round(score,3),"emoji":emoji,"subjectivity":subj}

def detect_emotion(text):
    t = text.lower()
    emos = {
        "Trust":    ["reliable","trusted","confidence","safe","secure","proven","leading"],
        "Fear":     ["risk","crisis","concern","warning","danger","threat","fail","loss"],
        "Anger":    ["outrage","angry","furious","unacceptable","terrible","worst","hate"],
        "Surprise": ["unexpected","shocking","sudden","surprising","unprecedented","record"],
        "Joy":      ["excellent","amazing","great","fantastic","wonderful","best","success"],
        "Sadness":  ["disappointing","sad","unfortunate","regret","decline","fall","drop"],
    }
    scores = {e:sum(1 for kw in kws if kw in t) for e,kws in emos.items()}
    top = max(scores, key=scores.get)
    return top if scores[top] > 0 else "Neutral"

def extract_keywords(mentions, top_n=20):
    text    = " ".join((m.get("title","")+" "+m.get("summary","")).lower() for m in mentions)
    words   = re.findall(r'\b[a-z]{4,}\b', text)
    filtered= [w for w in words if w not in STOP_WORDS]
    return Counter(filtered).most_common(top_n)

def impact_score(m):
    score = 50
    text  = (m.get("title","")+" "+m.get("summary","")).lower()
    high  = ["record","landmark","historic","breakthrough","billion","crore","ipo",
             "acquisition","merger","lawsuit","ban","fraud","scam","crash","surge"]
    score += sum(5 for w in high if w in text)
    if "yahoo" in m.get("source","").lower(): score += 10
    score += int(abs(m.get("sentiment",{}).get("score",0))*20)
    return min(100, score)

def crisis_detector(mentions):
    if not mentions: return False, 0
    neg = sum(1 for m in mentions if m.get("sentiment",{}).get("label")=="Negative")
    pct = neg/len(mentions)*100
    return pct>40, round(pct)

def share_of_voice(b, c):
    t = b+c
    if t==0: return 50,50
    return round(b/t*100), round(c/t*100)

def brand_health_score(stats):
    s = 50 + stats["avg_score"]*40 + (stats["pos_pct"]-stats["neg_pct"])*0.3
    return round(max(0,min(100,s)))

def generate_recommendations(brand, stats, keywords):
    recs, kws = [], [k for k,_ in keywords[:5]]
    if stats["neg_pct"]>35: recs.append(f"🚨 <strong>Crisis Management:</strong> {brand} has {stats['neg_pct']}% negative coverage. Prioritize PR response immediately.")
    if stats["pos_pct"]>60: recs.append(f"🚀 <strong>Amplify Positivity:</strong> Strong positive sentiment ({stats['pos_pct']}%) — leverage for marketing campaigns.")
    if stats["neu_pct"]>50: recs.append(f"📢 <strong>Increase Brand Voice:</strong> High neutral coverage ({stats['neu_pct']}%) — create stronger brand narratives.")
    if kws: recs.append(f"🔑 <strong>Content Strategy:</strong> Focus on trending topics: <em>{', '.join(kws)}</em>.")
    if stats["avg_score"]<0: recs.append(f"⚠️ <strong>Reputation Repair:</strong> Negative score ({stats['avg_score']}) requires targeted reputation management.")
    if stats["total"]<5: recs.append(f"📈 <strong>Visibility Gap:</strong> Low mention volume ({stats['total']}) — increase PR outreach.")
    if not recs: recs.append(f"✅ <strong>Maintain Momentum:</strong> {brand} shows healthy brand perception. Continue current strategy.")
    return recs

def executive_summary(brand, comp, bs, cs, bh, ch):
    status = "strong" if bh>65 else "moderate" if bh>40 else "weak"
    winner = brand if bh>=(ch or 0) else comp
    s  = f"<strong>{brand}</strong> demonstrates <strong>{status} brand health</strong> with a score of <strong>{bh}/100</strong>, driven by {bs['pos_pct']}% positive sentiment across {bs['total']} mentions. "
    if comp and cs:
        gap = abs(bh-(ch or 0))
        if bh>(ch or 0): s += f"<strong>{comp}</strong> trails with {ch}/100, giving {brand} a <strong>{gap}-point advantage</strong>. "
        elif (ch or 0)>bh: s += f"<strong>{comp}</strong> leads with {ch}/100, putting {brand} <strong>{gap} points behind</strong>. "
        else: s += f"<strong>{comp}</strong> is running neck-and-neck at {ch}/100. "
    s += ("Notable concern: "+str(bs['neg_pct'])+"% negative sentiment requires proactive management. " if bs['neg_pct']>30 else "Low negative sentiment suggests stable brand perception. ")
    s += f"Overall narrative winner: <strong>{winner}</strong>. Generated on {datetime.now().strftime('%d %B %Y at %I:%M %p')}."
    return s

def parse_rss(url, source, limit=12):
    results = []
    try:
        r    = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(r.content, "lxml-xml")
        for item in soup.find_all("item")[:limit]:
            title   = clean_text(item.find("title").get_text() if item.find("title") else "", 130)
            desc    = item.find("description") or item.find("summary")
            summary = clean_text(desc.get_text() if desc else "", 220)
            link    = item.find("link")
            url_val = link.get_text() if link else "#"
            pub     = item.find("pubDate") or item.find("published")
            pub_str = pub.get_text()[:16] if pub else ""
            if not title: continue
            sent = analyze_sentiment(title+" "+summary)
            results.append({"source":source,"title":title,"summary":summary,"url":url_val,
                             "published":pub_str,"sentiment":sent,"emotion":detect_emotion(title+" "+summary)})
    except: pass
    return results

def fetch_all(brand):
    q = requests.utils.quote(brand)
    all_m = []
    all_m += parse_rss(f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en","Google News")
    all_m += parse_rss(f"https://www.bing.com/news/search?q={q}&format=RSS","Bing News")
    all_m += parse_rss(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={q}&region=IN&lang=en-IN","Yahoo Finance")
    seen, unique = set(), []
    for m in all_m:
        k = m["title"][:60].lower()
        if k not in seen:
            seen.add(k); m["impact_score"]=impact_score(m); unique.append(m)
    unique.sort(key=lambda x:x["impact_score"],reverse=True)
    return unique

def compute_stats(mentions):
    if not mentions:
        return {"total":0,"positive":0,"negative":0,"neutral":0,"pos_pct":0,"neg_pct":0,"neu_pct":0,"avg_score":0,"health":"N/A","subjectivity":0}
    pos=sum(1 for m in mentions if m["sentiment"]["label"]=="Positive")
    neg=sum(1 for m in mentions if m["sentiment"]["label"]=="Negative")
    neu=sum(1 for m in mentions if m["sentiment"]["label"]=="Neutral")
    tot=len(mentions)
    avg=sum(m["sentiment"]["score"] for m in mentions)/tot
    subj=sum(m["sentiment"]["subjectivity"] for m in mentions)/tot
    hl=("Excellent 🌟" if avg>.3 else "Strong 💪" if avg>.15 else "Good 👍" if avg>.05 else "Mixed 😐" if avg>-.05 else "Weak 😟" if avg>-.2 else "Poor 🚨")
    return {"total":tot,"positive":pos,"negative":neg,"neutral":neu,"pos_pct":round(pos/tot*100),
            "neg_pct":round(neg/tot*100),"neu_pct":round(neu/tot*100),"avg_score":round(avg,3),"health":hl,"subjectivity":round(subj,2)}

def build_audit(brand, comp, mentions, comp_mentions):
    bs=compute_stats(mentions); cs=compute_stats(comp_mentions) if comp else None
    bh=brand_health_score(bs);  ch=brand_health_score(cs) if cs else None
    bkw=extract_keywords(mentions); ckw=extract_keywords(comp_mentions) if comp else []
    bc,_=crisis_detector(mentions); cc,_=crisis_detector(comp_mentions) if comp else (False,0)
    bsov,csov=share_of_voice(bs["total"],cs["total"] if cs else 0)
    return {
        "brand":brand,"competitor":comp,"generated_at":datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "brand_stats":bs,"comp_stats":cs,"brand_health":bh,"comp_health":ch,
        "brand_keywords":bkw,"comp_keywords":ckw,
        "brand_sources":dict(Counter(m["source"] for m in mentions)),
        "comp_sources":dict(Counter(m["source"] for m in comp_mentions)),
        "brand_emotions":dict(Counter(m.get("emotion","Neutral") for m in mentions)),
        "comp_emotions":dict(Counter(m.get("emotion","Neutral") for m in comp_mentions)),
        "brand_crisis":bc,"comp_crisis":cc,"brand_sov":bsov,"comp_sov":csov,
        "brand_recs":generate_recommendations(brand,bs,bkw),
        "comp_recs":generate_recommendations(comp,cs,ckw) if comp and cs else [],
        "exec_summary":executive_summary(brand,comp,bs,cs or {},bh,ch),
    }

def generate_pdf(audit, mentions, comp_mentions):
    pdf=FPDF(); pdf.set_auto_page_break(auto=True,margin=15); pdf.add_page()
    pdf.set_fill_color(26,26,46); pdf.rect(0,0,210,38,'F')
    pdf.set_text_color(255,255,255); pdf.set_font("Helvetica","B",18)
    pdf.set_xy(10,8); pdf.cell(0,10,"BrandLens — Brand Intelligence Audit",ln=True)
    pdf.set_font("Helvetica","",10); pdf.set_xy(10,20)
    pdf.cell(0,7,f"Brand: {audit['brand']}"+(f"  vs  {audit['competitor']}" if audit['competitor'] else ""),ln=True)
    pdf.set_xy(10,29); pdf.cell(0,7,f"Generated: {audit['generated_at']}",ln=True)
    pdf.set_text_color(0,0,0); pdf.ln(12)
    def sec(t):
        pdf.set_font("Helvetica","B",11); pdf.set_fill_color(240,240,248); pdf.set_text_color(26,26,46)
        pdf.cell(0,8,f"  {t}",ln=True,fill=True); pdf.set_text_color(0,0,0); pdf.ln(2)
    def body(t):
        pdf.set_font("Helvetica","",10); pdf.multi_cell(0,6,re.sub(r"<[^>]+>","",str(t))); pdf.ln(1)
    sec("Executive Summary"); body(audit["exec_summary"]); pdf.ln(3)
    sec("Brand Health"); bs=audit["brand_stats"]
    pdf.set_font("Helvetica","B",10)
    pdf.cell(95,7,f"{audit['brand']} — {audit['brand_health']}/100",border=1,align="C")
    if audit["competitor"]: pdf.cell(95,7,f"{audit['competitor']} — {audit['comp_health']}/100",border=1,align="C")
    pdf.ln(8)
    sec("Sentiment"); cs=audit.get("comp_stats") or {}
    hdrs=["Metric",audit["brand"]]+(([audit["competitor"]]) if audit["competitor"] else [])
    cw=190//len(hdrs)
    pdf.set_font("Helvetica","B",9)
    for h in hdrs: pdf.cell(cw,7,h,border=1,align="C")
    pdf.ln(); pdf.set_font("Helvetica","",9)
    rows=[("Total",bs["total"],cs.get("total","-")),("Positive",f"{bs['positive']} ({bs['pos_pct']}%)",f"{cs.get('positive','-')} ({cs.get('pos_pct','-')}%)"),
          ("Negative",f"{bs['negative']} ({bs['neg_pct']}%)",f"{cs.get('negative','-')} ({cs.get('neg_pct','-')}%)"),
          ("Avg Score",bs["avg_score"],cs.get("avg_score","-")),("Health",f"{audit['brand_health']}/100",f"{audit['comp_health']}/100" if audit['comp_health'] else "-")]
    for row in rows:
        for cell in row[:len(hdrs)]: pdf.cell(cw,6,str(cell),border=1)
        pdf.ln()
    pdf.ln(4)
    sec(f"Keywords — {audit['brand']}"); body(", ".join(f"{k}({v})" for k,v in audit["brand_keywords"][:12]) or "None")
    if audit["competitor"] and audit["comp_keywords"]:
        sec(f"Keywords — {audit['competitor']}"); body(", ".join(f"{k}({v})" for k,v in audit["comp_keywords"][:12]))
    sec("Recommendations")
    for r in audit["brand_recs"]: body(f"• {r}")
    if audit["competitor"] and audit["comp_recs"]:
        body(f"\n{audit['competitor']}:")
        for r in audit["comp_recs"]: body(f"• {r}")
    sec("Top Mentions")
    for m in (mentions+comp_mentions)[:10]:
        pdf.set_font("Helvetica","B",9); pdf.set_text_color(26,26,46)
        pdf.multi_cell(0,5,m["title"][:100])
        pdf.set_font("Helvetica","",8); pdf.set_text_color(80,80,80)
        pdf.cell(0,5,f"{m['source']} | {m['sentiment']['label']} | Impact: {m['impact_score']}/100",ln=True)
        pdf.set_text_color(0,0,0); pdf.ln(1)
    pdf.set_y(-18); pdf.set_font("Helvetica","I",8); pdf.set_text_color(150,150,150)
    pdf.cell(0,5,f"BrandLens · Pranav Krishnan · TAPMI Manipal · {audit['generated_at']}",align="C")
    return pdf.output()

@app.route("/")
def index(): return render_template("index.html")

@app.route("/analyze",methods=["POST"])
def analyze():
    data=request.get_json(); brand=data.get("brand","").strip(); comp=data.get("competitor","").strip()
    if not brand: return jsonify({"error":"Brand name required"}),400
    mentions=fetch_all(brand); comp_mentions=fetch_all(comp) if comp else []
    audit=build_audit(brand,comp,mentions,comp_mentions)
    return jsonify({"audit":audit,"mentions":mentions,"comp_mentions":comp_mentions})

@app.route("/export/csv",methods=["POST"])
def export_csv():
    data=request.get_json(); mentions=data.get("mentions",[]); brand=data.get("brand","brand")
    out=io.StringIO(); w=csv.writer(out)
    w.writerow(["Source","Title","Summary","Sentiment","Score","Emotion","Impact","Published","URL"])
    for m in mentions:
        w.writerow([m.get("source",""),m.get("title",""),m.get("summary",""),
                    m.get("sentiment",{}).get("label",""),m.get("sentiment",{}).get("score",""),
                    m.get("emotion",""),m.get("impact_score",""),m.get("published",""),m.get("url","")])
    out.seek(0)
    return send_file(io.BytesIO(out.getvalue().encode()),mimetype="text/csv",as_attachment=True,
                     download_name=f"{brand.replace(' ','_')}_audit_{datetime.now().strftime('%Y%m%d')}.csv")

@app.route("/export/pdf",methods=["POST"])
def export_pdf():
    data=request.get_json(); audit=data.get("audit",{}); mentions=data.get("mentions",[]); comp_mentions=data.get("comp_mentions",[])
    pdf_bytes=generate_pdf(audit,mentions,comp_mentions)
    return send_file(io.BytesIO(bytes(pdf_bytes)),mimetype="application/pdf",as_attachment=True,
                     download_name=f"{audit.get('brand','brand').replace(' ','_')}_brandlens.pdf")

if __name__=="__main__":
    print("\n🚀 BrandLens → http://localhost:5000\n")
    app.run(debug=True,port=5000)
