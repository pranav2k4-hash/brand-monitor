"""
BrandLens v3 — Complete Brand Intelligence Platform
All frameworks: PESTLE, Porter's 5 Forces, BCG, STORM, 4C's x2,
Identity Prism, Brand Architecture, So What Engine, Early Warning
"""

from flask import Flask, render_template, request, jsonify, send_file
import requests
from bs4 import BeautifulSoup
import nltk, re, html, io, csv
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
    "crore","lakh","billion","million","reuters","bloomberg","report","says","said","according",
}

HEADERS = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
NEWSAPI_KEY  = "622feb2b6aa24c94ba2100aefc0fd763"
GNEWS_KEY    = "1e282e6a87bdf23c05c598d092a66478"
CURRENTS_KEY = "iQ--4pg8cob-Tj36VQHWA33eqI_-2W4sdeeM1TBh5IzY7PSj"
THENEWS_KEY  = "tTFElJGhT6bQLqI31bT31cmz5a2MqoK54s49eYXq"

# ── PESTLE Keywords ───────────────────────────────────────────────────────────
PESTLE_KEYWORDS = {
    "Political":     ["government","policy","regulation","ban","tax","minister","election","cci",
                      "sebi","court","parliament","political","trade","tariff","subsidy","vote",
                      "regulatory","compliance","authority","ministry","opposition","ruling"],
    "Economic":      ["revenue","ebitda","profit","loss","growth","inflation","interest","gdp",
                      "funding","ipo","valuation","market share","quarterly","annual","earnings",
                      "investment","capital","debt","cash","cost","price","margin","fiscal",
                      "economic","recession","expansion","budget","financial","revenue"],
    "Social":        ["customer","consumer","trend","sentiment","behaviour","demand","viral",
                      "protest","review","satisfaction","social","culture","demographic","lifestyle",
                      "community","feedback","user","people","public","opinion","awareness","brand"],
    "Technological": ["ai","app","platform","innovation","tech","digital","automation","algorithm",
                      "data","patent","software","cloud","machine learning","technology","startup",
                      "product","feature","launch","upgrade","system","infrastructure","cybersecurity"],
    "Legal":         ["lawsuit","litigation","compliance","sebi","rbi","court","penalty","fine",
                      "regulation","dispute","fraud","legal","settlement","judgment","arbitration",
                      "intellectual property","copyright","contract","liability","breach","criminal"],
    "Environmental": ["sustainability","esg","carbon","green","climate","emission","waste",
                      "packaging","renewable","environment","pollution","conservation","biodiversity",
                      "net zero","circular","recycling","footprint","solar","clean energy","eco"],
}

# ── Porter's 5 Forces Keywords ────────────────────────────────────────────────
PORTER_KEYWORDS = {
    "Competitive Rivalry":      ["competition","competitor","rival","market share","price war",
                                  "aggressive","battle","dominant","leading","versus","vs","fight"],
    "Threat of New Entrants":   ["startup","new player","entry","launch","expand","new brand",
                                  "disrupt","emerging","venture","funded","backed","new entrant"],
    "Bargaining Power Buyers":  ["customer","consumer","demand","preference","switching","loyalty",
                                  "satisfaction","complaint","churn","retention","user","buyer"],
    "Bargaining Power Suppliers":["supplier","vendor","partner","raw material","supply chain",
                                   "procurement","sourcing","exclusive","dependency","logistics"],
    "Threat of Substitutes":    ["alternative","substitute","replace","different","option","instead",
                                  "switch","pivot","new way","disruption","traditional"],
}

# ── NLP Core ──────────────────────────────────────────────────────────────────
def clean_text(text, max_len=220):
    text = re.sub(r"<[^>]+>", "", text or "")
    text = html.unescape(text).strip()
    return text[:max_len] + "…" if len(text) > max_len else text

def analyze_sentiment(text):
    try:
        blob = TextBlob(text or "")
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
             "acquisition","merger","lawsuit","ban","fraud","scam","crash","surge","crisis"]
    score += sum(5 for w in high if w in text)
    if "yahoo" in m.get("source","").lower(): score += 10
    score += int(abs(m.get("sentiment",{}).get("score",0))*20)
    return min(100, score)

def crisis_detector(mentions):
    if not mentions: return False, 0
    neg = sum(1 for m in mentions if m.get("sentiment",{}).get("label")=="Negative")
    pct = neg/len(mentions)*100
    return pct > 40, round(pct)

def share_of_voice(b, c):
    t = b+c
    if t==0: return 50,50
    return round(b/t*100), round(c/t*100)

def brand_health_score(stats):
    s = 50 + stats["avg_score"]*40 + (stats["pos_pct"]-stats["neg_pct"])*0.3
    return round(max(0,min(100,s)))

# ── PESTLE Analysis ───────────────────────────────────────────────────────────
def compute_pestle(mentions):
    all_text = " ".join((m.get("title","")+" "+m.get("summary","")).lower() for m in mentions)
    results  = {}
    for factor, keywords in PESTLE_KEYWORDS.items():
        hits     = [(kw, m) for kw in keywords for m in mentions
                    if kw in (m.get("title","")+" "+m.get("summary","")).lower()]
        count    = len(hits)
        # Find example mentions
        examples = []
        seen     = set()
        for kw, m in hits[:20]:
            t = m.get("title","")
            if t not in seen:
                seen.add(t)
                sent = m.get("sentiment",{}).get("label","Neutral")
                examples.append({"title":t[:80],"sentiment":sent,"keyword":kw,"url":m.get("url","#")})
            if len(examples) >= 3: break
        # Score 0-100 based on mention volume + negativity
        neg_hits = sum(1 for _,m in hits if m.get("sentiment",{}).get("label")=="Negative")
        raw_score = min(100, count * 8 + neg_hits * 5)
        risk_level = "HIGH" if raw_score > 65 else "MEDIUM" if raw_score > 35 else "LOW"
        risk_color = "#c62828" if risk_level=="HIGH" else "#f9a825" if risk_level=="MEDIUM" else "#2e7d32"
        results[factor] = {
            "score":      raw_score,
            "count":      count,
            "risk":       risk_level,
            "color":      risk_color,
            "examples":   examples,
            "neg_count":  neg_hits,
        }
    return results

# ── Porter's 5 Forces ─────────────────────────────────────────────────────────
def compute_porter(mentions, brand):
    all_text = " ".join((m.get("title","")+" "+m.get("summary","")).lower() for m in mentions)
    results  = {}
    for force, keywords in PORTER_KEYWORDS.items():
        count    = sum(1 for kw in keywords if kw in all_text)
        examples = []
        seen     = set()
        for m in mentions:
            text = (m.get("title","")+" "+m.get("summary","")).lower()
            if any(kw in text for kw in keywords):
                t = m.get("title","")
                if t not in seen:
                    seen.add(t)
                    examples.append({"title":t[:80],"url":m.get("url","#"),"sentiment":m.get("sentiment",{}).get("label","Neutral")})
                if len(examples) >= 2: break
        raw_score  = min(100, count * 10 + 30)
        intensity  = "High" if raw_score > 65 else "Medium" if raw_score > 40 else "Low"
        int_color  = "#c62828" if intensity=="High" else "#f9a825" if intensity=="Medium" else "#2e7d32"
        results[force] = {"score":raw_score,"intensity":intensity,"color":int_color,"examples":examples}
    return results

# ── BCG Matrix ────────────────────────────────────────────────────────────────
def compute_bcg(brand, comp, b_stats, c_stats, b_mentions, c_mentions):
    # X-axis = relative market share (SOV proxy), Y-axis = growth (mention volume)
    b_sov, c_sov = share_of_voice(b_stats["total"], c_stats["total"] if c_stats else 0)
    b_growth = min(100, b_stats["total"] * 5)
    c_growth = min(100, c_stats["total"] * 5) if c_stats else 0

    def classify(sov, growth):
        if sov > 50 and growth > 50: return "Star ⭐", "#c9a84c"
        if sov > 50 and growth <= 50: return "Cash Cow 🐄", "#2e7d32"
        if sov <= 50 and growth > 50: return "Question Mark ❓", "#1565c0"
        return "Dog 🐕", "#c62828"

    b_class, b_color = classify(b_sov, b_growth)
    c_class, c_color = classify(c_sov, c_growth) if c_stats else ("N/A","#8892a4")

    return {
        "brand":      {"name":brand, "sov":b_sov, "growth":b_growth, "class":b_class, "color":b_color},
        "competitor": {"name":comp,  "sov":c_sov, "growth":c_growth, "class":c_class, "color":c_color} if comp else None,
    }

# ── STORM Analysis ────────────────────────────────────────────────────────────
def compute_storm(brand, comp, mentions, b_stats, b_health, pestle, porter):
    pos_m = [m for m in mentions if m.get("sentiment",{}).get("label")=="Positive"]
    neg_m = [m for m in mentions if m.get("sentiment",{}).get("label")=="Negative"]
    top_pos = pos_m[0].get("title","No positive mentions") if pos_m else "No positive mentions found"
    top_neg = neg_m[0].get("title","No negative mentions") if neg_m else "No negative concerns found"
    high_risk_pestle = [f for f,d in pestle.items() if d["risk"]=="HIGH"]
    high_porter = [f for f,d in porter.items() if d["intensity"]=="High"]
    kws = extract_keywords(mentions, 5)
    kw_str = ", ".join(k for k,_ in kws)

    perspectives = {
        "Practitioner": {
            "icon": "🔧",
            "position": f"{brand}'s day-to-day brand reality is shaped by {b_stats['total']} media touchpoints — {b_stats['pos_pct']}% positive. On the ground, {'strong delivery and execution' if b_stats['pos_pct']>50 else 'operational gaps and execution issues'} are driving perception.",
            "evidence": f"Top positive signal: '{top_pos[:80]}'. Practitioners see this as {'validation' if b_stats['pos_pct']>50 else 'a red flag requiring immediate action'}.",
            "unique": f"What academics miss: the brand's {'momentum is real and building' if b_health>60 else 'reputation gap requires ground-level fixes before any marketing spend'}.",
        },
        "Academic": {
            "icon": "🎓",
            "position": f"Peer-reviewed brand theory suggests a health score of {b_health}/100 places {brand} in the {'upper quartile of brand equity' if b_health>65 else 'middle tier requiring strategic repositioning'}.",
            "evidence": f"Sentiment polarity of {b_stats['avg_score']} is {'above the 0.1 threshold associated with positive brand equity compounding' if b_stats['avg_score']>0.1 else 'below the threshold — consistent with brands experiencing erosion in Keller\\'s CBBE model'}.",
            "unique": f"The subjectivity score of {b_stats.get('subjectivity',0.5)} suggests coverage is {'opinion-driven — brand story is being shaped by influencers, not facts' if b_stats.get('subjectivity',0)>0.5 else 'fact-driven — brand narrative is anchored in hard evidence'}.",
        },
        "Skeptic": {
            "icon": "🤨",
            "position": f"The mainstream view on {brand} is {'too optimistic' if b_stats['pos_pct']>50 else 'correct — the negatives are real and likely understated'}. {b_stats['neg_pct']}% negative coverage is {'a leading indicator of problems not yet priced into brand equity' if b_stats['neg_pct']>25 else 'suspiciously low — possible coverage bias toward positive stories'}.",
            "evidence": f"Top concern: '{top_neg[:80]}'. Skeptics argue this is {'symptomatic of deeper structural issues' if b_stats['neg_pct']>30 else 'being dismissed too quickly by brand managers'}.",
            "unique": f"The evidence proponents ignore: {b_stats['neutral']} neutral mentions ({b_stats['neu_pct']}%) represent {'missed conversion opportunities' if b_stats['neu_pct']>40 else 'a stable base that could swing negative with one bad news cycle'}.",
        },
        "Economist": {
            "icon": "💰",
            "position": f"Following the money: {brand}'s media coverage is concentrated in {list(pestle.keys())[0] if pestle else 'Economic'} factors. {'High economic coverage suggests investor attention and capital flow narrative' if pestle.get('Economic',{}).get('count',0)>3 else 'Low economic coverage means the brand story is not yet a financial market story'}.",
            "evidence": f"PESTLE Economic risk score: {pestle.get('Economic',{}).get('score',0)}/100. {'This level of economic media attention historically precedes valuation re-rating events.' if pestle.get('Economic',{}).get('score',0)>50 else 'Low economic media presence suggests the brand is not yet a capital markets story.'}",
            "unique": f"Who profits from the current narrative: {'Positive coverage benefits institutional holders and management ESOP programs' if b_stats['pos_pct']>50 else 'Negative coverage benefits short-sellers and competing brands seeking to capture market share'}.",
        },
        "Historian": {
            "icon": "📜",
            "position": f"Brands with {b_stats['pos_pct']}% positive coverage and a health score of {b_health}/100 historically {'sustain their trajectory for 12-18 months before a correction' if b_health>65 else 'require 2-3 major positive catalysts to reverse perception within 6-9 months'}.",
            "evidence": f"Historical parallel: {'Brands in this sentiment range (e.g., Flipkart 2018, Swiggy 2022) typically experienced a 20-30% brand equity uplift following operational improvements.' if b_stats['avg_score']>0 else 'Brands with similar negative trajectories (e.g., Nokia 2011, Jet Airways 2018) failed to recover without fundamental business model changes.'}",
            "unique": f"What history says about {', '.join(high_risk_pestle) if high_risk_pestle else 'current'} risks: these factors have historically been {'short-term noise' if len(high_risk_pestle)<2 else 'structural headwinds that required CEO-level intervention to resolve'}.",
        },
    }

    contradiction_map = {
        "conflicts": [
            f"Practitioner vs Skeptic: Practitioner sees {'operational strength' if b_stats['pos_pct']>50 else 'execution gaps'} while Skeptic argues {'positive coverage masks structural weakness' if b_stats['pos_pct']>50 else 'problems are deeper than reported'}.",
            f"Academic vs Economist: Academic framework scores health at {b_health}/100 but Economist notes {'capital markets are not yet reflecting this in coverage volume' if pestle.get('Economic',{}).get('count',0)<5 else 'economic coverage is already ahead of brand equity metrics'}.",
            f"Historian vs Practitioner: Historical patterns suggest a {'correction is due' if b_health>70 else 'recovery is possible'} but Practitioner data shows {'no early warning signals' if b_stats['neg_pct']<30 else 'multiple operational red flags already emerging'}.",
        ],
        "strongest": "Academic (evidence-backed sentiment scoring with established CBBE framework)",
        "weakest":   "Historian (limited data points — brand monitoring only covers recent mentions)",
        "key_question": f"Is {brand}'s {'positive' if b_stats['pos_pct']>50 else 'negative'} sentiment a leading or lagging indicator of business performance?",
        "consensus": f"All five perspectives agree: {brand} has {'meaningful media presence and brand salience' if b_stats['total']>5 else 'low media visibility that limits brand intelligence confidence'}. Key topic: {kw_str}.",
        "blind_spot": f"None of the perspectives addressed: {'long-term brand loyalty metrics beyond sentiment' if b_stats['avg_score']>0 else 'the path to sentiment recovery and what operational trigger would cause it'}.",
    }

    briefing = {
        "one_para": f"{brand} currently operates with a brand health score of {b_health}/100, driven by {b_stats['pos_pct']}% positive media sentiment across {b_stats['total']} tracked mentions. {'The brand narrative is net positive but faces ' + str(len(high_risk_pestle)) + ' high-risk PESTLE factors (' + ', '.join(high_risk_pestle[:2]) + ') that require proactive management.' if high_risk_pestle else 'The brand narrative is stable with no high-risk PESTLE factors currently active.'} {'Competitive rivalry is the dominant Porter force, suggesting market positioning must be actively defended.' if 'Competitive Rivalry' in high_porter else 'Competitive pressure is moderate, providing a window for brand investment.'} Immediate priority: {'defend positive momentum and amplify top-performing narratives' if b_health>60 else 'address negative coverage concentrations and rebuild credibility with targeted PR'}.",
        "findings": [
            {"finding": f"Brand health is {b_stats['health']} at {b_health}/100", "support": "Practitioner, Academic", "challenge": "Skeptic"},
            {"finding": f"{b_stats['pos_pct']}% positive coverage — {'above' if b_stats['pos_pct']>50 else 'below'} majority threshold", "support": "Practitioner, Historian", "challenge": "Skeptic, Economist"},
            {"finding": f"PESTLE risk concentration in {', '.join(high_risk_pestle[:2]) if high_risk_pestle else 'no high-risk areas'}", "support": "Economist, Historian", "challenge": "Practitioner"},
            {"finding": f"Porter's highest intensity: {max(porter.items(), key=lambda x:x[1]['score'])[0] if porter else 'N/A'}", "support": "Academic, Economist", "challenge": "Historian"},
            {"finding": f"Key brand topics: {kw_str}", "support": "All perspectives", "challenge": "None"},
        ],
        "hidden_connection": f"The intersection of {'high' if pestle.get('Social',{}).get('score',0)>50 else 'moderate'} Social PESTLE risk and {'high' if b_stats['neg_pct']>30 else 'low'} negative sentiment creates a compounding effect: negative social coverage amplifies {'faster than positive coverage in digital media, creating asymmetric reputation risk' if b_stats['neg_pct']>25 else 'slowly, suggesting the brand has strong reputation buffers in place'}.",
        "actionable": f"{'Invest in PR amplification of top positive themes: ' + top_pos[:60] if b_stats['pos_pct']>50 else 'Immediately address the dominant negative narrative: ' + top_neg[:60]}. {'Reduce exposure to high PESTLE risk areas: ' + ', '.join(high_risk_pestle[:2]) + ' through proactive communication.' if high_risk_pestle else 'Maintain current communication cadence — no high-risk PESTLE factors require immediate response.'}",
        "frontier_question": f"If {brand} could resolve one thing that would change everything: {'Can it convert its ' + str(b_stats['neutral']) + ' neutral mentions into positive advocates before competitors do?' if b_stats['neu_pct']>30 else 'Can it sustain positive momentum through the identified PESTLE risk factors without a crisis event?'}",
    }

    confidence_scores = [
        {"finding": f["finding"], "score": 8 if "All" in f["support"] else 7 if "Academic" in f["support"] else 6, "reason": f"Supported by {f['support']}"}
        for f in briefing["findings"]
    ]

    verdict = {
        "overall_grade": "B+" if b_health>65 else "B" if b_health>50 else "B-" if b_health>40 else "C+",
        "grade_reason":  f"Strong data foundation but {'limited historical depth — more data points would strengthen confidence' if b_stats['total']<10 else 'sufficient coverage for high-confidence conclusions'}.",
        "bias_check":    "Practitioner perspective may be overrepresented — news media tends to amplify operational events over strategic narratives.",
        "missing_perspective": "Consumer Voice perspective — direct customer reviews and social media sentiment would add ground-truth validation to the news-based analysis.",
        "conviction":    "HIGH" if b_health>70 else "MEDIUM-HIGH" if b_health>55 else "MEDIUM" if b_health>40 else "MEDIUM-LOW",
        "bull_case":     f"If {brand}'s positive sentiment sustains above {b_stats['pos_pct']}%, brand equity could appreciate 20-30% in 12 months.",
        "base_case":     f"Neutral trajectory — health score stabilises at {b_health}/100 with gradual improvement if PESTLE risks are managed.",
        "bear_case":     f"If {', '.join(high_risk_pestle[:1]) if high_risk_pestle else 'competitive'} risk materialises, brand health could drop 15-20 points requiring significant PR investment.",
    }

    return {"perspectives":perspectives,"contradiction_map":contradiction_map,"briefing":briefing,"confidence":confidence_scores,"verdict":verdict}

# ── So What Engine ────────────────────────────────────────────────────────────
def compute_so_what(brand, comp, b_stats, b_health, pestle, porter, bcg, mentions):
    pos_m = [m for m in mentions if m.get("sentiment",{}).get("label")=="Positive"]
    neg_m = [m for m in mentions if m.get("sentiment",{}).get("label")=="Negative"]
    high_risk = [f for f,d in pestle.items() if d["risk"]=="HIGH"]
    top_kws   = extract_keywords(mentions, 3)

    decisions = []

    # Decision 1 — Immediate action
    if b_stats["neg_pct"] > 35:
        decisions.append({
            "priority": "🚨 URGENT",
            "decision": f"Launch crisis communication strategy for {brand}",
            "why":      f"{b_stats['neg_pct']}% negative coverage exceeds the 35% crisis threshold",
            "what":     f"Issue a public statement addressing: '{neg_m[0].get('title','top concerns')[:70]}' within 48 hours",
            "if_not":   "Brand health score will likely drop 10-15 points within 2 weeks as negative narratives compound",
            "color":    "#c62828"
        })
    elif b_stats["pos_pct"] > 60:
        decisions.append({
            "priority": "🚀 OPPORTUNITY",
            "decision": f"Amplify {brand}'s positive momentum NOW",
            "why":      f"{b_stats['pos_pct']}% positive coverage creates a rare window for brand investment",
            "what":     f"Double down on the '{top_kws[0][0] if top_kws else 'brand'}' narrative — it's driving positive coverage. Launch a campaign anchored on: '{pos_m[0].get('title','')[:60]}' theme",
            "if_not":   "Positive momentum is perishable — without amplification it decays within 30-45 days",
            "color":    "#2e7d32"
        })
    else:
        decisions.append({
            "priority": "⚠️ STRATEGIC",
            "decision": f"Reposition {brand}'s narrative before competitors fill the vacuum",
            "why":      f"Balanced sentiment ({b_stats['pos_pct']}% pos, {b_stats['neg_pct']}% neg) signals no clear brand story",
            "what":     f"Define and own one narrative pillar. Suggested: '{top_kws[0][0] if top_kws else 'brand value'}' — already appearing in {top_kws[0][1] if top_kws else 0} mentions",
            "if_not":   "Competitors will define your brand for you. Neutral coverage is the most dangerous — it means nobody cares",
            "color":    "#f9a825"
        })

    # Decision 2 — PESTLE
    if high_risk:
        decisions.append({
            "priority": "⚖️ RISK MANAGEMENT",
            "decision": f"Address {high_risk[0]} risk before it becomes a brand crisis",
            "why":      f"PESTLE {high_risk[0]} scored {pestle[high_risk[0]]['score']}/100 — HIGH risk with {pestle[high_risk[0]]['count']} active mentions",
            "what":     f"Assign a dedicated response team for {high_risk[0].lower()} issues. Prepare holding statements for: '{pestle[high_risk[0]]['examples'][0]['title'][:60] if pestle[high_risk[0]]['examples'] else 'identified risk areas'}'",
            "if_not":   f"Unmanaged {high_risk[0].lower()} risk historically escalates 3x in media coverage within 2-4 weeks",
            "color":    "#c62828"
        })

    # Decision 3 — Competitive
    if comp:
        decisions.append({
            "priority": "🆚 COMPETITIVE",
            "decision": f"{'Attack' if b_health > 55 else 'Defend'} against {comp} on the narrative battlefield",
            "why":      f"{brand} {'leads' if b_health>55 else 'trails'} {comp} in brand health — {'now is the time to consolidate' if b_health>55 else 'immediate action needed to prevent further erosion'}",
            "what":     f"{'Own the ' + (top_kws[0][0] if top_kws else 'key') + ' conversation — publish thought leadership that positions ' + brand + ' as the authority' if b_health>55 else 'Counter ' + comp + ' narrative by addressing the gaps they are exploiting in your coverage'}",
            "if_not":   f"{'Ceding narrative leadership to ' + comp + ' now will cost 3x more to recover later' if b_health>55 else comp + ' will widen the brand health gap to an unbridgeable level'}",
            "color":    "#1565c0"
        })

    # Decision 4 — BCG based
    bcg_class = bcg["brand"]["class"]
    decisions.append({
        "priority": "📊 PORTFOLIO",
        "decision": f"Manage {brand} as a '{bcg_class}' brand",
        "why":      f"BCG positioning: {bcg['brand']['sov']}% share of voice, {bcg['brand']['growth']}% growth momentum",
        "what":     ("Invest aggressively — Stars require feed-the-winner resource allocation" if "Star" in bcg_class
                     else "Extract value while defending position — Cash Cows fund portfolio growth" if "Cow" in bcg_class
                     else "Make a decisive bet or exit — Question Marks cannot remain undecided" if "Question" in bcg_class
                     else "Restructure or divest brand investment — Dogs drain resources"),
        "if_not":   ("Failing to invest in a Star means handing market leadership to competitors" if "Star" in bcg_class
                     else "Underinvesting in a Cash Cow causes premature decline" if "Cow" in bcg_class
                     else "Indecision on Question Marks is the most expensive strategy" if "Question" in bcg_class
                     else "Continuing to invest in a Dog position destroys shareholder value"),
        "color":    bcg["brand"]["color"]
    })

    return decisions

# ── Early Warning System ──────────────────────────────────────────────────────
def compute_early_warning(mentions, brand):
    warnings = []
    neg_m    = [m for m in mentions if m.get("sentiment",{}).get("label")=="Negative"]
    pos_m    = [m for m in mentions if m.get("sentiment",{}).get("label")=="Positive"]
    high_imp = [m for m in mentions if m.get("impact_score",0)>=70]

    if len(neg_m)/max(len(mentions),1) > 0.4:
        warnings.append({"level":"🚨 CRITICAL","title":"Negative Sentiment Crisis","desc":f"{round(len(neg_m)/len(mentions)*100)}% of coverage is negative — crisis threshold exceeded","action":"Immediate PR response required"})

    if high_imp:
        warnings.append({"level":"⚡ HIGH","title":f"High Impact Mention Detected","desc":f"'{high_imp[0].get('title','')[:70]}' scored {high_imp[0].get('impact_score',0)}/100 impact","action":"Monitor for amplification — may trigger media cascade"})

    if len(mentions) < 5:
        warnings.append({"level":"⚠️ MEDIUM","title":"Low Brand Visibility","desc":f"Only {len(mentions)} mentions found — brand has limited media presence","action":"Increase PR outreach and content publishing frequency"})

    if len(pos_m)/max(len(mentions),1) > 0.7:
        warnings.append({"level":"✅ POSITIVE","title":"Positive Momentum Spike","desc":f"{round(len(pos_m)/len(mentions)*100)}% positive coverage — rare opportunity window","action":"Amplify immediately — positive momentum decays without reinforcement"})

    pestle_temp = compute_pestle(mentions)
    high_pestle = [f for f,d in pestle_temp.items() if d["risk"]=="HIGH"]
    if high_pestle:
        warnings.append({"level":"⚠️ MEDIUM","title":f"PESTLE Risk: {', '.join(high_pestle)}","desc":f"High-risk signals detected in {len(high_pestle)} PESTLE categories","action":"Prepare holding statements and monitor for escalation"})

    if not warnings:
        warnings.append({"level":"✅ STABLE","title":"No Active Warnings","desc":f"{brand} brand signals are within normal parameters","action":"Continue monitoring — next check recommended in 24 hours"})

    return warnings

# ── Stats ─────────────────────────────────────────────────────────────────────
def compute_stats(mentions):
    if not mentions:
        return {"total":0,"positive":0,"negative":0,"neutral":0,"pos_pct":0,"neg_pct":0,"neu_pct":0,"avg_score":0,"health":"N/A","subjectivity":0}
    pos  = sum(1 for m in mentions if m["sentiment"]["label"]=="Positive")
    neg  = sum(1 for m in mentions if m["sentiment"]["label"]=="Negative")
    neu  = sum(1 for m in mentions if m["sentiment"]["label"]=="Neutral")
    tot  = len(mentions)
    avg  = sum(m["sentiment"]["score"] for m in mentions)/tot
    subj = sum(m["sentiment"]["subjectivity"] for m in mentions)/tot
    hl   = ("Excellent 🌟" if avg>.3 else "Strong 💪" if avg>.15 else "Good 👍" if avg>.05
            else "Mixed 😐" if avg>-.05 else "Weak 😟" if avg>-.2 else "Poor 🚨")
    return {"total":tot,"positive":pos,"negative":neg,"neutral":neu,
            "pos_pct":round(pos/tot*100),"neg_pct":round(neg/tot*100),
            "neu_pct":round(neu/tot*100),"avg_score":round(avg,3),"health":hl,"subjectivity":round(subj,2)}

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
    s += f"Overall narrative winner: <strong>{winner}</strong>. Generated {datetime.now().strftime('%d %B %Y, %I:%M %p')}."
    return s

# ── RSS Fetcher ───────────────────────────────────────────────────────────────
def parse_rss(url, source, limit=10):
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

def fetch_newsapi(brand):
    """Fetch from NewsAPI — 70+ global sources including Bloomberg, CNN, TechCrunch etc."""
    results = []
    try:
        url = "https://newsapi.org/v2/everything"
        params = {
            "q":          brand,
            "language":   "en",
            "sortBy":     "publishedAt",
            "pageSize":   30,
            "apiKey":     NEWSAPI_KEY,
        }
        r    = requests.get(url, params=params, headers=HEADERS, timeout=10)
        data = r.json()
        if data.get("status") != "ok":
            return []
        for article in data.get("articles", []):
            title   = clean_text(article.get("title",""), 130)
            summary = clean_text(article.get("description","") or article.get("content",""), 220)
            source  = article.get("source",{}).get("name","NewsAPI")
            url_val = article.get("url","#")
            pub     = article.get("publishedAt","")[:10]
            if not title or title == "[Removed]": continue
            sent = analyze_sentiment(title+" "+summary)
            results.append({
                "source":    f"NewsAPI — {source}",
                "title":     title,
                "summary":   summary,
                "url":       url_val,
                "published": pub,
                "sentiment": sent,
                "emotion":   detect_emotion(title+" "+summary),
            })
    except Exception as e:
        pass
    return results

def fetch_gnews(brand):
    """Fetch from GNews API — Google News aggregator, 100 req/day free."""
    results = []
    try:
        url = "https://gnews.io/api/v4/search"
        params = {
            "q":       brand,
            "lang":    "en",
            "max":     20,
            "apikey":  GNEWS_KEY,
        }
        r    = requests.get(url, params=params, headers=HEADERS, timeout=10)
        data = r.json()
        for article in data.get("articles", []):
            title   = clean_text(article.get("title",""), 130)
            summary = clean_text(article.get("description",""), 220)
            source  = article.get("source",{}).get("name","GNews")
            url_val = article.get("url","#")
            pub     = article.get("publishedAt","")[:10]
            if not title: continue
            sent = analyze_sentiment(title+" "+summary)
            results.append({
                "source":    f"GNews — {source}",
                "title":     title,
                "summary":   summary,
                "url":       url_val,
                "published": pub,
                "sentiment": sent,
                "emotion":   detect_emotion(title+" "+summary),
            })
    except:
        pass
    return results

def fetch_currents(brand):
    """Fetch from Currents API — 4000+ sources, 600 req/day free."""
    results = []
    try:
        url = "https://api.currentsapi.services/v1/search"
        params = {
            "keywords": brand,
            "language": "en",
            "apiKey":   CURRENTS_KEY,
        }
        r    = requests.get(url, params=params, headers=HEADERS, timeout=10)
        data = r.json()
        for article in data.get("news", [])[:20]:
            title   = clean_text(article.get("title",""), 130)
            summary = clean_text(article.get("description",""), 220)
            url_val = article.get("url","#")
            pub     = article.get("published","")[:10]
            if not title: continue
            sent = analyze_sentiment(title+" "+summary)
            results.append({
                "source":    "Currents API",
                "title":     title,
                "summary":   summary,
                "url":       url_val,
                "published": pub,
                "sentiment": sent,
                "emotion":   detect_emotion(title+" "+summary),
            })
    except:
        pass
    return results

def fetch_thenewsapi(brand):
    """Fetch from TheNewsAPI — global news, 100 req/day free."""
    results = []
    try:
        url = "https://api.thenewsapi.com/v1/news/all"
        params = {
            "search":   brand,
            "language": "en",
            "limit":    20,
            "api_token": THENEWS_KEY,
        }
        r    = requests.get(url, params=params, headers=HEADERS, timeout=10)
        data = r.json()
        for article in data.get("data", []):
            title   = clean_text(article.get("title",""), 130)
            summary = clean_text(article.get("description",""), 220)
            source  = article.get("source","TheNewsAPI")
            url_val = article.get("url","#")
            pub     = article.get("published_at","")[:10]
            if not title: continue
            sent = analyze_sentiment(title+" "+summary)
            results.append({
                "source":    f"TheNewsAPI — {source}",
                "title":     title,
                "summary":   summary,
                "url":       url_val,
                "published": pub,
                "sentiment": sent,
                "emotion":   detect_emotion(title+" "+summary),
            })
    except:
        pass
    return results

def fetch_all(brand):
    q  = requests.utils.quote(brand)
    qs = brand.replace(" ", "+")
    all_m = []

    # ── Tier 1A: Search-based feeds ──────────────────────────────────────────
    all_m += parse_rss(f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en",  "Google News")
    all_m += parse_rss(f"https://www.bing.com/news/search?q={q}&format=RSS",                    "Bing News")
    all_m += parse_rss(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={q}&region=IN&lang=en-IN", "Yahoo Finance")

    # ── Tier 1B: Indian Business & Finance ───────────────────────────────────
    all_m += parse_rss(f"https://economictimes.indiatimes.com/rssfeedstopstories.cms",           "Economic Times",    6)
    all_m += parse_rss(f"https://www.business-standard.com/rss/home_page_top_stories.rss",       "Business Standard", 6)
    all_m += parse_rss(f"https://www.livemint.com/rss/RSS.xml",                                  "LiveMint",          6)
    all_m += parse_rss(f"https://www.moneycontrol.com/rss/latestnews.xml",                       "MoneyControl",      6)
    all_m += parse_rss(f"https://www.thehindu.com/business/?service=rss",                        "The Hindu Business",6)
    all_m += parse_rss(f"https://feeds.feedburner.com/ndtvnews-business",                        "NDTV Business",     6)

    # ── Tier 1C: Global News Wires ───────────────────────────────────────────
    all_m += parse_rss(f"https://feeds.reuters.com/reuters/businessNews",                        "Reuters Business",  6)
    all_m += parse_rss(f"http://feeds.bbci.co.uk/news/business/rss.xml",                        "BBC Business",      6)
    all_m += parse_rss(f"https://www.aljazeera.com/xml/rss/all.xml",                             "Al Jazeera",        6)

    # ── Tier 1D: Global Finance & Strategy ───────────────────────────────────
    all_m += parse_rss(f"https://www.forbes.com/business/feed/",                                 "Forbes",            6)
    all_m += parse_rss(f"https://feeds.hbr.org/harvardbusiness",                                 "HBR",               6)
    all_m += parse_rss(f"https://www.ft.com/?format=rss",                                        "Financial Times",   6)

    # ── Tier 2: News APIs (auto-fallback if limit hit) ───────────────────────
    all_m += fetch_newsapi(brand)
    all_m += fetch_gnews(brand)
    all_m += fetch_currents(brand)
    all_m += fetch_thenewsapi(brand)

    # ── Filter: only keep mentions relevant to the brand ─────────────────────
    brand_lower  = brand.lower()
    brand_words  = [w for w in brand_lower.split() if len(w) > 2]
    filtered = []
    for m in all_m:
        text = (m.get("title","") + " " + m.get("summary","")).lower()
        # Keep if brand name appears OR from a search-based source (already filtered)
        if m.get("source") in ("Google News","Bing News","Yahoo Finance"):
            filtered.append(m)
        elif any(w in text for w in brand_words):
            filtered.append(m)

    # ── Deduplicate & score ───────────────────────────────────────────────────
    seen, unique = set(), []
    for m in filtered:
        k = m["title"][:60].lower()
        if k not in seen:
            seen.add(k); m["impact_score"]=impact_score(m); unique.append(m)
    unique.sort(key=lambda x:x["impact_score"],reverse=True)
    return unique

# ── Build Full Audit ──────────────────────────────────────────────────────────
def build_audit(brand, comp, mentions, comp_mentions):
    bs = compute_stats(mentions)
    cs = compute_stats(comp_mentions) if comp else None
    bh = brand_health_score(bs)
    ch = brand_health_score(cs) if cs else None
    bkw= extract_keywords(mentions)
    ckw= extract_keywords(comp_mentions) if comp else []
    bc,_= crisis_detector(mentions)
    cc,_= crisis_detector(comp_mentions) if comp else (False,0)
    bsov,csov = share_of_voice(bs["total"], cs["total"] if cs else 0)

    pestle  = compute_pestle(mentions)
    porter  = compute_porter(mentions, brand)
    bcg     = compute_bcg(brand, comp, bs, cs, mentions, comp_mentions)
    storm   = compute_storm(brand, comp, mentions, bs, bh, pestle, porter)
    so_what = compute_so_what(brand, comp, bs, bh, pestle, porter, bcg, mentions)
    warning = compute_early_warning(mentions, brand)

    c_pestle = compute_pestle(comp_mentions) if comp else {}
    c_porter = compute_porter(comp_mentions, comp) if comp else {}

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
        "pestle":pestle,"comp_pestle":c_pestle,
        "porter":porter,"comp_porter":c_porter,
        "bcg":bcg,"storm":storm,"so_what":so_what,"warnings":warning,
    }

# ── PDF ───────────────────────────────────────────────────────────────────────
def generate_pdf(audit, mentions, comp_mentions):
    pdf = FPDF(); pdf.set_auto_page_break(auto=True,margin=15); pdf.add_page()
    pdf.set_fill_color(26,26,46); pdf.rect(0,0,210,38,'F')
    pdf.set_text_color(255,255,255); pdf.set_font("Helvetica","B",18)
    pdf.set_xy(10,8); pdf.cell(0,10,"BrandLens — Complete Brand Intelligence Audit",ln=True)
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

    bs=audit["brand_stats"]; cs=audit.get("comp_stats") or {}
    sec("Brand Health & Sentiment")
    pdf.set_font("Helvetica","B",10)
    pdf.cell(95,7,f"{audit['brand']} — Health: {audit['brand_health']}/100",border=1,align="C")
    if audit["competitor"]: pdf.cell(95,7,f"{audit['competitor']} — Health: {audit['comp_health']}/100",border=1,align="C")
    pdf.ln(8)
    hdrs=["Metric",audit["brand"]]+(([audit["competitor"]]) if audit["competitor"] else [])
    cw=190//len(hdrs); pdf.set_font("Helvetica","B",9)
    for h in hdrs: pdf.cell(cw,7,h,border=1,align="C")
    pdf.ln(); pdf.set_font("Helvetica","",9)
    rows=[("Total",bs["total"],cs.get("total","-")),
          ("Positive",f"{bs['positive']} ({bs['pos_pct']}%)",f"{cs.get('positive','-')} ({cs.get('pos_pct','-')}%)"),
          ("Negative",f"{bs['negative']} ({bs['neg_pct']}%)",f"{cs.get('negative','-')} ({cs.get('neg_pct','-')}%)"),
          ("Avg Score",bs["avg_score"],cs.get("avg_score","-")),
          ("Health",f"{audit['brand_health']}/100",f"{audit['comp_health']}/100" if audit['comp_health'] else "-")]
    for row in rows:
        for cell in row[:len(hdrs)]: pdf.cell(cw,6,str(cell),border=1)
        pdf.ln()
    pdf.ln(4)

    sec("PESTLE Analysis")
    for factor, data in audit["pestle"].items():
        pdf.set_font("Helvetica","B",9); pdf.set_text_color(26,26,46)
        pdf.cell(0,6,f"{factor}: {data['risk']} RISK ({data['score']}/100) — {data['count']} mentions",ln=True)
        pdf.set_font("Helvetica","",8); pdf.set_text_color(80,80,80)
        for ex in data["examples"][:1]:
            pdf.multi_cell(0,5,f"  → {ex['title'][:90]}")
        pdf.set_text_color(0,0,0)
    pdf.ln(3)

    sec("Porter's 5 Forces")
    for force, data in audit["porter"].items():
        pdf.set_font("Helvetica","B",9); pdf.cell(0,6,f"{force}: {data['intensity']} ({data['score']}/100)",ln=True)
    pdf.ln(3)

    sec("BCG Matrix")
    b=audit["bcg"]["brand"]
    body(f"{audit['brand']}: {b['class']} — SOV {b['sov']}%, Growth {b['growth']}%")
    if audit["bcg"]["competitor"]:
        c=audit["bcg"]["competitor"]
        body(f"{audit['competitor']}: {c['class']} — SOV {c['sov']}%, Growth {c['growth']}%")
    pdf.ln(2)

    sec("STORM Analysis — Executive Briefing")
    body(audit["storm"]["briefing"]["one_para"])
    pdf.ln(2)
    pdf.set_font("Helvetica","B",9); pdf.cell(0,6,"5 Key Findings:",ln=True)
    for i,f in enumerate(audit["storm"]["briefing"]["findings"],1):
        body(f"{i}. {f['finding']} (Supported by: {f['support']})")
    pdf.ln(2)
    sec("STORM Verdict")
    v=audit["storm"]["verdict"]
    body(f"Overall Grade: {v['overall_grade']} | Conviction: {v['conviction']}")
    body(f"Bull: {v['bull_case']}")
    body(f"Base: {v['base_case']}")
    body(f"Bear: {v['bear_case']}")
    pdf.ln(2)

    sec("So What? — Business Decisions")
    for d in audit["so_what"]:
        pdf.set_font("Helvetica","B",9); pdf.cell(0,6,f"{d['priority']}: {d['decision']}",ln=True)
        body(f"Why: {d['why']}")
        body(f"What: {d['what']}")
        body(f"If not: {d['if_not']}")
        pdf.ln(1)

    sec("Early Warning System")
    for w in audit["warnings"]:
        pdf.set_font("Helvetica","B",9); pdf.cell(0,6,f"{w['level']}: {w['title']}",ln=True)
        body(f"{w['desc']} → {w['action']}")

    sec("Recommendations")
    for r in audit["brand_recs"]: body(f"• {r}")

    sec("Top Mentions by Impact")
    for m in (mentions+comp_mentions)[:8]:
        pdf.set_font("Helvetica","B",9); pdf.set_text_color(26,26,46)
        pdf.multi_cell(0,5,m["title"][:100])
        pdf.set_font("Helvetica","",8); pdf.set_text_color(80,80,80)
        pdf.cell(0,5,f"{m['source']} | {m['sentiment']['label']} | Impact: {m['impact_score']}/100",ln=True)
        pdf.set_text_color(0,0,0); pdf.ln(1)

    pdf.set_y(-18); pdf.set_font("Helvetica","I",8); pdf.set_text_color(150,150,150)
    pdf.cell(0,5,f"BrandLens v3 · Pranav Krishnan · TAPMI Manipal · {audit['generated_at']}",align="C")
    return pdf.output()

# ── Routes ────────────────────────────────────────────────────────────────────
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
                     download_name=f"{brand.replace(' ','_')}_brandlens_{datetime.now().strftime('%Y%m%d')}.csv")

@app.route("/export/pdf",methods=["POST"])
def export_pdf():
    data=request.get_json(); audit=data.get("audit",{}); mentions=data.get("mentions",[]); comp_mentions=data.get("comp_mentions",[])
    pdf_bytes=generate_pdf(audit,mentions,comp_mentions)
    return send_file(io.BytesIO(bytes(pdf_bytes)),mimetype="application/pdf",as_attachment=True,
                     download_name=f"{audit.get('brand','brand').replace(' ','_')}_brandlens_v3.pdf")

if __name__=="__main__":
    print("\n🚀 BrandLens v3 → http://localhost:5000\n")
    app.run(debug=True,port=5000)
