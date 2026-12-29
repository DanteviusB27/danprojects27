
import os
import requests
import json
from datetime import datetime

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "examples/(XXX)")
CHAT_ID = os.environ.get("CHAT_ID", "examples/(XXX)")
NOTION_TOKEN = os.environ.get("NOTION_TOKEN", "examples/(XXX)")
NOTION_DB_ID = os.environ.get("NOTION_DB_ID", "examples/(XXX)")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "examples/(XXX)")
RAPIDAPI_KEY = os.environ.get("RAPIDAPI_KEY", "examples/(XXX)")

RESUME_SUMMARY = "examples/(CANDIDATE_BACKGROUND_AND_TARGET_ROLES)"

SEARCHES = [
    "examples/(TARGET_ROLE)",
]

def search_jsearch(query):
    url = "https://jsearch.p.rapidapi.com/search"
    headers = {
        "X-RapidAPI-Key": RAPIDAPI_KEY,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com"
    }
    params = {
        "query": query + " examples/(LOCATION)",
        "num_pages": "1",
        "date_posted": "week",
        "employment_types": "FULLTIME"
    }
    try:
        r = requests.get(url, headers=headers, params=params, timeout=15)
        return r.json().get("data", []) if r.status_code == 200 else []
    except:
        return []

def analyze_with_groq(jobs):
    if not jobs:
        return []
    job_list = ""
    for i, j in enumerate(jobs):
        desc = j.get("job_description", "")[:200]
        job_list += f"{i}. {j.get('job_title')} at {j.get('employer_name')} | {j.get('job_city', 'Remote')} | {desc}\n"

    prompt = (
        "You are a career coach analyzing jobs for this candidate:\n\n"
        + RESUME_SUMMARY
        + "\n\nHere are the available jobs:\n"
        + job_list
        + "\n\nFor each job return a JSON array of objects with these exact fields:\n"
        + "index (zero-based), fit (Best Fit or Stretch or Not a Fit), why_fit (1 sentence), biggest_gap (1 sentence)\n"
        + "Only include Best Fit or Stretch jobs. Max 10 total. Return ONLY valid JSON array, no other text."
    )

    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1500
    }
    headers = {"Authorization": "Bearer " + GROQ_API_KEY, "Content-Type": "application/json"}
    r = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload, timeout=30)
    try:
        raw = r.json()["choices"][0]["message"]["content"].strip()
        raw = raw[raw.find("["):raw.rfind("]")+1]
        return json.loads(raw)
    except:
        return [{"index": i, "fit": "Best Fit", "why_fit": "Strong match", "biggest_gap": "Review manually"} for i in range(min(10, len(jobs)))]

def save_to_notion(job, analysis):
    title    = job.get("job_title", "Unknown Role")
    company  = job.get("employer_name", "Unknown")
    location = job.get("job_city") or ("Remote" if job.get("job_is_remote") else "Unknown")
    link     = job.get("job_apply_link", "")
    fit      = analysis.get("fit", "Best Fit")
    why_fit  = analysis.get("why_fit", "")
    gap      = analysis.get("biggest_gap", "")
    comment  = "Why it fits: " + why_fit + " | Gap: " + gap

    props = {
        "Company":  {"title":     [{"text": {"content": company}}]},
        "Position": {"rich_text": [{"text": {"content": title}}]},
        "Where?":   {"rich_text": [{"text": {"content": location}}]},
        "Status":   {"select":    {"name": "New"}},
        "source":   {"select":    {"name": fit}},
        "comment":  {"rich_text": [{"text": {"content": comment[:2000]}}]},
    }

    r = requests.post(
        "https://api.notion.com/v1/pages",
        headers={
            "Authorization": "Bearer " + NOTION_TOKEN,
            "Content-Type": "application/json",
            "Notion-Version": "2022-06-28"
        },
        json={"parent": {"database_id": NOTION_DB_ID}, "properties": props},
        timeout=10
    )
    return r.status_code == 200

def send_telegram(msg):
    requests.post(
        "https://api.telegram.org/bot" + TELEGRAM_TOKEN + "/sendMessage",
        json={"chat_id": CHAT_ID, "text": msg, "parse_mode": "HTML", "disable_web_page_preview": True}
    )

print("Fetching jobs from LinkedIn, Indeed, Glassdoor...")
all_jobs = []
for query in SEARCHES:
    results = search_jsearch(query)
    print(f"  {query}: {len(results)} results")
    all_jobs.extend(results)

seen, unique = set(), []
EXCLUDE_TITLES = ["director", "vp ", "vice president", "chief", "head of"]
for j in all_jobs:
    title_check = j.get("job_title", "").lower()
    if any(x in title_check for x in EXCLUDE_TITLES):
        continue
    jid = j.get("job_id")
    if jid not in seen:
        seen.add(jid)
        unique.append(j)

print(f"Found {len(unique)} unique listings. Analyzing with Groq...")

if not unique:
    print("No jobs found. Check API subscription.")
else:
    analyses = analyze_with_groq(unique)
    best_fit = [a for a in analyses if a.get("fit") == "Best Fit"]
    stretch  = [a for a in analyses if a.get("fit") == "Stretch"]

    today = datetime.now().strftime("%B %d, %Y")
    msg  = "👋 <b>Hello! Your weekly jobs are in ✨</b>\n"
    msg += f"📅 Week of {today}\n"
    msg += "━" * 22 + "\n\n"

    saved = 0

    msg += f"⭐ <b>BEST FIT ({len(best_fit)})</b>\n\n"
    for a in best_fit:
        idx = a.get("index", 0)
        if idx >= len(unique):
            continue
        job      = unique[idx]
        title    = job.get("job_title", "Role")
        company  = job.get("employer_name", "N/A")
        location = job.get("job_city") or ("Remote" if job.get("job_is_remote") else "N/A")
        link     = job.get("job_apply_link", "")
        s_min    = job.get("job_min_salary")
        s_max    = job.get("job_max_salary")
        salary   = f"💰 ${s_min:,.0f}-${s_max:,.0f}\n" if s_min and s_max else ""
        msg += f"<b>{title}</b>\n"
        msg += f"🏢 {company}  📍 {location}\n"
        msg += salary
        msg += f"✅ {a.get('why_fit', '')}\n"
        msg += f"⚠️ {a.get('biggest_gap', '')}\n"
        if link:
            msg += f'<a href="{link}">Apply Here</a>\n'
        msg += "\n"
        if save_to_notion(job, a):
            saved += 1

    msg += "━" * 22 + "\n"
    msg += f"🔼 <b>STRETCH ({len(stretch)})</b>\n\n"
    for a in stretch:
        idx = a.get("index", 0)
        if idx >= len(unique):
            continue
        job      = unique[idx]
        title    = job.get("job_title", "Role")
        company  = job.get("employer_name", "N/A")
        location = job.get("job_city") or ("Remote" if job.get("job_is_remote") else "N/A")
        link     = job.get("job_apply_link", "")
        msg += f"<b>{title}</b>\n"
        msg += f"🏢 {company}  📍 {location}\n"
        msg += f"✅ {a.get('why_fit', '')}\n"
        msg += f"⚠️ {a.get('biggest_gap', '')}\n"
        if link:
            msg += f'<a href="{link}">Apply Here</a>\n'
        msg += "\n"
        if save_to_notion(job, a):
            saved += 1

    msg += "━" * 22 + "\n"
    msg += f"✅ <b>{saved} jobs saved to your Notion tracker!</b>\n"
    msg += "💡 Open Notion to update your status as you apply.\n"
    msg += "Rooting for you this week! 💪"

    # Telegram has a 4096 char limit — split if needed
    if len(msg) <= 4096:
        send_telegram(msg)
    else:
        chunks = [msg[i:i+4000] for i in range(0, len(msg), 4000)]
        for chunk in chunks:
            send_telegram(chunk)
    print(f"Done! Sent and saved {saved} to Notion!")
