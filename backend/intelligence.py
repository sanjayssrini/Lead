"""Scout: Grok-style smart virtual assistant, intent scorer, competitor detector, and DM drafter."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from backend.models import CalendarEvent, Customer, Product, ScrapeRun

HIGH_INTENT_PHRASES = [
    ("looking for", 26),
    ("recommendations", 26),
    ("recommend", 22),
    ("anyone tried", 24),
    ("what should i buy", 28),
    ("worth buying", 26),
    ("worth it", 22),
    ("need help", 18),
    ("struggling with", 20),
    ("tired of", 18),
    ("switch from", 22),
    ("suggestions", 22),
    ("best ", 14),
    ("where can i get", 24),
    ("starting out", 16),
    ("beginner", 14),
    ("budget", 16),
    ("which one", 20),
    ("review", 14),
    ("honest opinion", 20),
    ("in india", 16),
    ("₹", 16),
    ("under 2", 14),
    ("under 1", 14),
    ("should i", 22),
    ("can i", 16),
    ("i need", 20),
    ("i'm looking", 24),
    ("im looking", 24),
    ("any good", 20),
    ("confused between", 22),
    ("which is better", 22),
    ("please suggest", 22),
]

FITNESS_SIGNALS = [
    ("protein", 14, "Clean Nutrition & Protein"),
    ("whey", 16, "Clean Nutrition & Protein"),
    ("creatine", 16, "Muscle & Strength"),
    ("pre-workout", 16, "Daily Energy & Pre-Workout"),
    ("preworkout", 16, "Daily Energy & Pre-Workout"),
    ("dumbbell", 16, "Home Gym Setup"),
    ("dumbbells", 16, "Home Gym Setup"),
    ("kettlebell", 16, "Home Gym Setup"),
    ("home gym", 18, "Home Gym Setup"),
    ("resistance band", 18, "Home Gym Setup"),
    ("bands", 12, "Home Gym Setup"),
    ("weight loss", 15, "Weight Loss & Conditioning"),
    ("lose weight", 15, "Weight Loss & Conditioning"),
    ("fat loss", 15, "Weight Loss & Conditioning"),
    ("cutting", 12, "Weight Loss & Conditioning"),
    ("soreness", 15, "Recovery & Mobility"),
    ("recovery", 14, "Recovery & Mobility"),
    ("magnesium", 14, "Recovery & Mobility"),
    ("bloat", 16, "Clean Nutrition & Protein"),
    ("bloating", 18, "Clean Nutrition & Protein"),
    ("pcod", 16, "Recovery & Mobility"),
    ("pcos", 16, "Recovery & Mobility"),
    ("trustified", 18, "Clean Nutrition & Protein"),
    ("vegetarian", 12, "Clean Nutrition & Protein"),
    ("workout", 10, "General Fitness"),
    ("gym", 10, "Muscle & Strength"),
    ("running", 12, "Running & Endurance"),
    ("shoes", 10, "Running & Endurance"),
    ("5k", 12, "Running & Endurance"),
    ("10k", 12, "Running & Endurance"),
    ("postpartum", 16, "Recovery & Mobility"),
    ("pilates", 12, "Recovery & Mobility"),
    ("strength", 12, "Muscle & Strength"),
    ("muscle", 12, "Muscle & Strength"),
    ("energy", 10, "Daily Energy & Pre-Workout"),
]

COMPETITOR_BRANDS = [
    "MuscleBlaze",
    "Optimum Nutrition",
    "Avvatar",
    "Nakpro",
    "Isopure",
    "Myprotein",
    "Asitis",
    "As-It-Is",
    "The Whole Truth",
    "Whole Truth",
    "Superyou",
    "Cosmix",
    "GNC",
    "Wellcore",
    "Boldfit",
    "Decathlon",
    "Amul",
    "Atom",
    "Fuel One",
]

SPAM_PENALTIES = [
    ("use my code", 45),
    ("link in bio", 35),
    ("dm me for coaching", 45),
    ("comment \"coach\"", 45),
    ("comment coach", 40),
    ("shop now", 35),
    ("free giveaway", 40),
    ("crypto", 60),
    ("onlyfans", 70),
    ("discount code", 35),
    ("affiliate", 35),
    ("followers ·", 45),
    ("followers,", 40),
    ("talking about this", 45),
    ("price index", 40),
    ("best price in india", 40),
    ("top 5 ", 35),
    ("top 7 ", 35),
    ("top 10 ", 35),
    ("brands compared", 35),
    ("join wtf", 40),
    ("is now live", 35),
    ("our wide selection", 40),
    ("sebi", 55),
    ("research analyst", 55),
    ("stock", 35),
]

RECIPE_OR_MEME_PENALTIES = [
    ("recipe", 24),
    ("thai red curry", 26),
    ("cook ", 16),
    ("ingredients:", 22),
    ("meme", 25),
    ("shitpost", 30),
    ("import", 24),
    ("quick-commerce", 28),
    ("share of", 22),
    ("80-90%", 25),
    ("dairy superpower", 28),
]


def _extract_first_name(display_name: str, username: str) -> str:
    clean = (display_name or "").strip()
    if clean:
        clean_no_sub = re.sub(r"\([^)]*\)", "", clean).replace("u/", "").strip()
        part = re.split(r"[\s|·_]+", clean_no_sub)[0]
        if part and len(part) >= 2 and part.isalpha():
            return part
    handle = (username or "").lstrip("@").split(".")[0].split("_")[0]
    if handle and len(handle) >= 2 and handle[:1].isalpha():
        return handle.capitalize()
    return "there"


def _extract_budget_hint(post_text: str) -> str:
    m = re.search(r"(?:under|below|within|around|on)\s*(?:₹|rs\.?|inr)?\s*\d[\d,]*", post_text, re.I)
    if m:
        return m.group(0).strip()
    m2 = re.search(r"₹\s*\d[\d,]*", post_text)
    return m2.group(0).strip() if m2 else ""


def _extract_competitors(post_text: str) -> list[str]:
    low = post_text.lower()
    return [b for b in COMPETITOR_BRANDS if b.lower() in low]


def _match_product(
    text_lower: str,
    fitness_goal: str,
    products: list[Product],
) -> tuple[str, float, str]:
    if not products:
        return "Custom Fitness Starter Kit", 1499.0, "clean daily essentials without fillers"

    best_product = products[0]
    best_score = -1
    for product in products:
        if not product.active:
            continue
        score = 0
        try:
            kws = json.loads(product.keywords_json or "[]")
        except Exception:
            kws = []
        for kw in kws:
            if kw.lower() in text_lower:
                score += 10
        if product.category.lower() in fitness_goal.lower():
            score += 4
        if score > best_score:
            best_score = score
            best_product = product

    return best_product.name, float(best_product.price or 0.0), best_product.pitch


def draft_dm_message(
    username: str,
    display_name: str,
    post_text: str,
    recommended_product: str,
    pain_points: list[str],
    tone: str = "friendly",
    client_name: str = "Maya",
) -> str:
    """Draft a sharp, non-spammy DM tailored to the exact post, competitor mention, and budget."""
    first = _extract_first_name(display_name, username)
    competitors = _extract_competitors(post_text)
    budget = _extract_budget_hint(post_text)
    topic = pain_points[0] if pain_points else "your training routine"

    context_hook = ""
    if competitors and budget:
        context_hook = f"saw your post comparing {competitors[0]} ({budget})"
    elif competitors:
        context_hook = f"saw your question about {competitors[0]}"
    elif budget:
        context_hook = f"saw you asking about options {budget}"
    else:
        context_hook = f"came across your post about {topic}"

    snippet_hint = post_text.strip().replace("\n", " ")
    if len(snippet_hint) > 85:
        snippet_hint = snippet_hint[:82].rsplit(" ", 1)[0] + "..."

    if tone == "punchy":
        return (
            f"Hey {first} — {context_hook}. "
            f"A lot of folks run into that exact frustration before switching. "
            f"We built {recommended_product} specifically to solve it cleanly without filler. "
            f"Want the quick ingredient/cost-per-serving breakdown?"
        )
    if tone == "coach":
        return (
            f"Hey {first}! Saw what you shared (\"{snippet_hint}\"). "
            f"From working with people troubleshooting {topic}, usually a small label/formulation tweak fixes it faster than changing your whole routine. "
            f"Happy to share an honest comparison alongside our {recommended_product}—what's your main goal over the next 4–6 weeks?"
        )
    # friendly
    return (
        f"Hey {first}! Just {context_hook} and felt that immediately. "
        f"I run a small fitness line and we put together {recommended_product} after hearing that exact issue from customers. "
        f"Zero pressure at all—happy to share how it compares if you're still deciding!"
    )


def analyze_lead(
    username: str,
    display_name: str,
    post_text: str,
    target_keywords: list[str],
    products: list[Product],
    tone: str = "friendly",
    client_name: str = "Maya",
) -> dict[str, Any]:
    """Deeply qualify a post: buying stage, competitor mentions, budget, product match, and DM."""
    text_lower = (post_text or "").lower()
    score = 20
    pain_points: list[str] = []
    matched_keywords: list[str] = []
    goal_votes: dict[str, int] = {}

    for kw in target_keywords:
        kw_l = kw.strip().lower()
        if kw_l and kw_l in text_lower:
            matched_keywords.append(kw.strip())
            score += 8

    buying_signal_hits = 0
    for phrase, pts in HIGH_INTENT_PHRASES:
        if phrase in text_lower:
            score += pts
            buying_signal_hits += 1
            if phrase in ("bloating", "struggling with", "tired of") and phrase not in pain_points:
                pain_points.append(phrase)

    for signal, pts, goal in FITNESS_SIGNALS:
        if signal in text_lower:
            score += pts
            goal_votes[goal] = goal_votes.get(goal, 0) + pts
            if signal not in pain_points:
                pain_points.append(signal)

    competitors = _extract_competitors(post_text)
    if competitors:
        score += 14
        if competitors[0] not in pain_points:
            pain_points.insert(0, competitors[0])

    budget = _extract_budget_hint(post_text)
    if budget:
        score += 12

    if "?" in post_text:
        score += 12

    is_spam = False
    for spam_phrase, penalty in SPAM_PENALTIES:
        if spam_phrase in text_lower:
            score -= penalty
            is_spam = True

    for noise_phrase, penalty in RECIPE_OR_MEME_PENALTIES:
        if noise_phrase in text_lower and buying_signal_hits == 0:
            score -= penalty

    # Reject non-English / Indonesian / CJK snippets when targeting English/Indian market
    if re.search(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", post_text):
        score -= 60
    indo_tokens = (" yang ", " enak ", " bikin ", " itu ", " bgt ", " dong ", " dengan ", " untuk ")
    if sum(1 for tok in indo_tokens if tok in f" {text_lower} ") >= 2:
        score -= 55

    # Penalize declarative advice-givers who aren't asking to buy anything
    advisor_phrases = ("you should", "try using", "go for ", "i recommend ", "i use ", "take 5g", "clinical takeaway", "do each move")
    if any(ap in text_lower for ap in advisor_phrases) and "?" not in post_text and buying_signal_hits == 0:
        score -= 26

    has_fitness_context = any(
        w in text_lower
        for w in (
            "workout",
            "gym",
            "lift",
            "lifting",
            "run",
            "running",
            "fitness",
            "exercise",
            "training",
            "muscle",
            "weight",
            "cardio",
            "pilates",
            "yoga",
            "macro",
            "creatine",
            "whey",
            "pre-workout",
            "preworkout",
            "dumbbell",
            "kettlebell",
            "resistance band",
            "sore",
            "recovery",
            "shoes",
            "protein",
            "supplement",
            "supplements",
            "bulking",
            "cutting",
            "fat burn",
            "nutrition",
        )
    )
    if not has_fitness_context:
        score -= 22

    has_first_person_or_q = "?" in post_text or any(
        p in text_lower for p in (" i ", "i'm", "im ", "my ", "anyone", "looking for", "recommend", "help", "suggestions")
    )
    if ("http://" in text_lower or "https://" in text_lower) and not has_first_person_or_q:
        score -= 18

    intent_score = max(0, min(100, score))
    fitness_goal = (
        max(goal_votes.items(), key=lambda x: x[1])[0]
        if goal_votes
        else "General Fitness"
    )
    recommended_product, deal_value, pitch = _match_product(text_lower, fitness_goal, products)

    if is_spam:
        buyer_stage = "Likely Promo / Skip"
    elif competitors or budget or buying_signal_hits >= 1 and "?" in post_text:
        buyer_stage = "Ready to Buy"
    elif intent_score >= 60:
        buyer_stage = "Comparing Options"
    elif intent_score >= 40:
        buyer_stage = "Problem-Aware"
    else:
        buyer_stage = "Early Signal"

    top_pain = ", ".join(pain_points[:2]) if pain_points else "fitness products"
    extras = []
    if competitors:
        extras.append(f"already knows {', '.join(competitors[:2])}")
    if budget:
        extras.append(f"budget {budget}")
    extra_clause = f" ({' · '.join(extras)})" if extras else ""

    if is_spam:
        summary = "Heads-up: looks like an ad or promo account—probably best to skip."
    elif intent_score >= 75:
        summary = (
            f"Great fit{extra_clause}! Actively asking about {top_pain} — "
            f"your {recommended_product} matches what they want."
        )
    elif intent_score >= 50:
        summary = (
            f"Good fit{extra_clause} — talking about {top_pain}. "
            f"Start friendly before mentioning {recommended_product}."
        )
    else:
        summary = (
            f"Worth a look — mentioned {top_pain}. "
            f"A quick, helpful hello is enough here."
        )

    dm = draft_dm_message(
        username=username,
        display_name=display_name,
        post_text=post_text,
        recommended_product=recommended_product,
        pain_points=pain_points,
        tone=tone,
        client_name=client_name,
    )

    return {
        "intent_score": intent_score,
        "fitness_goal": fitness_goal,
        "recommended_product": recommended_product,
        "deal_value": deal_value,
        "pain_points": pain_points[:5],
        "matched_keywords": matched_keywords[:8],
        "assistant_summary": summary,
        "drafted_dm": dm,
    }


def _build_db_context_snapshot(db: Session, customer_id: Optional[int]) -> dict[str, Any]:
    counts = dict(
        db.execute(select(Customer.status, func.count(Customer.id)).group_by(Customer.status)).all()
    )
    revenue = float(
        db.scalar(select(func.coalesce(func.sum(Customer.deal_value), 0.0)).where(Customer.status == "success"))
        or 0.0
    )
    top_leads = db.scalars(
        select(Customer)
        .where(Customer.status.in_(["new", "pending"]))
        .order_by(Customer.intent_score.desc(), Customer.created_at.desc())
        .limit(8)
    ).all()
    upcoming_calls = db.scalars(
        select(CalendarEvent)
        .where(CalendarEvent.start_at >= datetime.now(timezone.utc))
        .order_by(CalendarEvent.start_at.asc())
        .limit(5)
    ).all()
    platform_rows = db.execute(
        select(
            Customer.platform,
            func.count(Customer.id),
            func.sum(case((Customer.status == "success", 1), else_=0)),
        ).group_by(Customer.platform)
    ).all()
    products = db.scalars(select(Product).where(Product.active.is_(True))).all()
    selected = db.get(Customer, customer_id) if customer_id else None
    last_run = db.scalar(select(ScrapeRun).order_by(ScrapeRun.id.desc()).limit(1))

    return {
        "counts": counts,
        "revenue": revenue,
        "top_leads": top_leads,
        "upcoming_calls": upcoming_calls,
        "platform_rows": platform_rows,
        "products": products,
        "selected": selected,
        "last_run": last_run,
    }


def _try_external_llm(
    provider: str,
    api_key: str,
    model: str,
    user_message: str,
    context_text: str,
    history: list[dict[str, str]] | None = None,
) -> Optional[tuple[str, str]]:
    """Optional live LLM call when the client provides an xAI Grok, OpenAI, or Gemini key."""
    if not api_key or provider == "local":
        return None

    system_prompt = (
        "You are Scout, a sharp, witty, straight-talking virtual assistant for an Indian fitness products marketer. "
        "Your style is smart, concise, zero corporate jargon, and genuinely helpful—like a sharp founder partner. "
        "Ground every answer strictly in the live CRM data provided below. Never invent leads or metrics."
    )
    history_text = ""
    if history:
        history_text = "\nRECENT CHAT:\n" + "\n".join(
            f"{h['role'].upper()}: {h['text'][:300]}" for h in history[-6:]
        )
    full_user = f"LIVE CRM SNAPSHOT:\n{context_text}{history_text}\n\nUSER QUESTION:\n{user_message}"

    try:
        if provider in ("xai", "openai"):
            url = (
                "https://api.x.ai/v1/chat/completions"
                if provider == "xai"
                else "https://api.openai.com/v1/chat/completions"
            )
            chosen_model = model or ("grok-3-mini" if provider == "xai" else "gpt-4o-mini")
            resp = httpx.post(
                url,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": chosen_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": full_user},
                    ],
                    "temperature": 0.6,
                },
                timeout=18,
            )
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"].strip()
                return text, f"{provider}:{chosen_model}"

        elif provider == "gemini":
            chosen_model = model or "gemini-2.5-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{chosen_model}:generateContent?key={api_key}"
            resp = httpx.post(
                url,
                json={"contents": [{"parts": [{"text": f"{system_prompt}\n\n{full_user}"}]}]},
                timeout=18,
            )
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                return text, f"gemini:{chosen_model}"
    except Exception:
        return None
    return None


def answer_assistant_query(
    db: Session,
    message: str,
    customer_id: Optional[int] = None,
    tone: str = "friendly",
    settings: Optional[dict[str, Any]] = None,
    history: Optional[list[dict[str, str]]] = None,
) -> dict[str, Any]:
    """Smart Grok-style virtual assistant powered by live SQLite CRM state + optional LLM key."""
    snap = _build_db_context_snapshot(db, customer_id)
    settings = settings or {}
    q = message.strip().lower()
    selected: Optional[Customer] = snap["selected"]
    actions: list[dict[str, Any]] = []
    curr = settings.get("currency_symbol", "₹")

    # Try external LLM first if client supplied an API key
    provider = settings.get("llm_provider", "local")
    api_key = settings.get("llm_api_key", "")
    if provider != "local" and api_key:
        selected_desc = (
            f"Selected Lead: @{selected.username} on {selected.platform}, status={selected.status}, "
            f"intent={selected.intent_score}, posted={selected.post_created_at}, post={selected.post_text[:300]}, match={selected.recommended_product}"
            if selected
            else "No single lead selected."
        )
        top_desc = "\n".join(
            f"- #{c.id} @{c.username} ({c.platform}, {c.intent_score}/100, {c.status}): {c.post_text[:120]}"
            for c in snap["top_leads"]
        )
        ctx = (
            f"Region: {settings.get('target_region', 'India')}, Currency: {curr}\n"
            f"Counts: {snap['counts']}, Closed Revenue: {curr}{snap['revenue']:.0f}\n"
            f"Top Leads:\n{top_desc}\n"
            f"Upcoming Calls: {len(snap['upcoming_calls'])}\n"
            f"{selected_desc}"
        )
        ext = _try_external_llm(provider, api_key, settings.get("llm_model", ""), message, ctx, history)
        if ext:
            return {"reply": ext[0], "engine": ext[1], "suggested_dm": None, "actions": []}

    if any(k in q for k in ("help", "how do i", "how does", "what do i do", "start", "guide")):
        reply = (
            "Super simple 3-step routine:\n\n"
            "1. Click **Find 10 New People** at the top—I'll scan Reddit, Instagram, X, Threads & Facebook and bring back fresh buyers.\n"
            "2. Click **Copy Message & Open Chat** on any card—it copies the message and opens their DM directly.\n"
            "3. When they reply, click **Book a Call**, **Bought Product!**, or **Skip**. That's it!"
        )
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": [{"type": "run_scrape", "label": "Find 10 New People", "payload": {}}]}

    # Check if user asked to add a subreddit directly in chat: e.g. "add r/bangalore" or "add subreddit yoga"
    sub_match = re.search(r"(?:add|track|watch|include)\s+(?:subreddit\s+)?r?/([A-Za-z0-9_]{2,30})", message, re.I)
    if sub_match and "subreddit" in q or (sub_match and "r/" in q):
        sub_name = sub_match.group(1)
        return {
            "reply": f"Smart move—adding **r/{sub_name}** to your Reddit Scout list. Click below to add it and pull 10 fresh leads right away.",
            "engine": "local-scout",
            "suggested_dm": None,
            "actions": [
                {"type": "add_subreddit", "label": f"+ Add r/{sub_name} & Scout", "payload": {"subreddit": sub_name}}
            ],
        }

    # Inline custom tweak to DM (e.g. "mention free shipping", "add sample pack", "make it warmer")
    if selected and any(k in q for k in ("mention", "include", "shorter", "warmer", "casual", "less salesy")):
        base_dm = selected.drafted_dm or ""
        if "shorter" in q or "short" in q:
            first = _extract_first_name(selected.display_name, selected.username)
            suggested_dm = (
                f"Hey {first}! Saw your post—have you tried {selected.recommended_product}? "
                f"Happy to share the details if you're still looking!"
            )
        elif "mention" in q or "include" in q:
            extra_note = re.sub(r"^.*?(?:mention|include)\s+", "", message, flags=re.I).strip(" .!\"'")
            suggested_dm = f"{base_dm.rstrip()} Also happy to share {extra_note} if that helps!"
        else:
            first = _extract_first_name(selected.display_name, selected.username)
            suggested_dm = (
                f"Hi {first} :) Saw what you posted earlier and just wanted to say hello—zero pitch, "
                f"just happy to share what worked for our customers using {selected.recommended_product} if you want!"
            )
        return {
            "reply": f"Updated the message for **@{selected.username}**:\n\n> {suggested_dm}\n\nTap below to put it on their card!",
            "engine": "local-scout",
            "suggested_dm": suggested_dm,
            "actions": [
                {
                    "type": "apply_dm",
                    "label": "Use This Message",
                    "payload": {"customer_id": selected.id, "drafted_dm": suggested_dm, "tone": tone},
                }
            ],
        }

    # Score breakdown for selected card
    if selected and any(k in q for k in ("why", "score", "breakdown", "qualify", "reason", "detail")):
        comps = _extract_competitors(selected.post_text)
        budget = _extract_budget_hint(selected.post_text)
        posted_str = (
            selected.post_created_at.strftime("%d %b %Y, %I:%M %p UTC")
            if selected.post_created_at
            else "unknown post time"
        )
        reply = (
            f"Here's why **@{selected.username}** scored **`{selected.intent_score}/100`**:\n\n"
            f"• **Posted**: `{posted_str}`\n"
            f"• **Goal Detected**: {selected.fitness_goal}\n"
            f"• **Product Fit**: {selected.recommended_product} (`{curr}{selected.deal_value:,.0f}`)\n"
            f"• **Competitors Spotted**: {', '.join(comps) if comps else 'None'}\n"
            f"• **Budget Cue**: {budget or 'None stated'}\n"
            f"• **Assessment**: {selected.assistant_summary}"
        )
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": []}

    # Rewrite / draft DM / follow-up (skip if user asked who to contact first)
    is_who_first = ("who" in q and ("first" in q or "priorit" in q or "best" in q))
    if not is_who_first and any(
        k in q for k in ("rewrite", "draft", "dm", "message", "opener", "follow up", "followup", "reply")
    ):
        target = selected or (snap["top_leads"][0] if snap["top_leads"] else None)
        if not target:
            return {
                "reply": "Your inbox is empty right now, so there's nobody to message yet. Hit **Find 10 New People** and I'll sweep fresh prospects for you.",
                "engine": "local-scout",
                "suggested_dm": None,
                "actions": [{"type": "run_scrape", "label": "Find 10 New People", "payload": {}}],
            }

        chosen_tone = "punchy" if "punch" in q or "short" in q else ("coach" if "coach" in q else tone)
        if "follow" in q:
            first = _extract_first_name(target.display_name, target.username)
            suggested_dm = (
                f"Hey {first}, quick nudge on this—no rush at all. Just wanted to make sure my earlier note didn't get buried. "
                f"If you're still sorting out {target.fitness_goal.lower()}, happy to share an honest tip (even if you pick another brand)."
            )
            reply = (
                f"Low-pressure follow-up for **@{target.username}** ({target.platform}):\n\n"
                f"> {suggested_dm}"
            )
        else:
            try:
                pains = json.loads(target.pain_points_json or "[]")
            except Exception:
                pains = []
            suggested_dm = draft_dm_message(
                username=target.username,
                display_name=target.display_name,
                post_text=target.post_text,
                recommended_product=target.recommended_product or "Clean Whey Isolate",
                pain_points=pains,
                tone=chosen_tone,
                client_name=settings.get("client_name", "Maya"),
            )
            reply = (
                f"Dialed in a **{chosen_tone}** opener for **@{target.username}** (`{target.intent_score}/100` intent · fit: **{target.recommended_product}**):\n\n"
                f"> {suggested_dm}\n\n"
                f"Apply it directly to their card?"
            )
        actions.append(
            {
                "type": "apply_dm",
                "label": f"Use DM on @{target.username}",
                "payload": {"customer_id": target.id, "drafted_dm": suggested_dm, "tone": chosen_tone},
            }
        )
        actions.append(
            {
                "type": "select_customer",
                "label": f"Inspect @{target.username}",
                "payload": {"customer_id": target.id},
            }
        )
        return {"reply": reply, "engine": "local-scout", "suggested_dm": suggested_dm, "actions": actions}

    # Competitor / objection battlecards
    if any(k in q for k in ("objection", "expensive", "price", "too much", "already have", "think about it", "compare", "muscleblaze", "optimum", "avvatar", "nakpro")):
        per_serving = "₹65" if curr == "₹" else "$1.60"
        reply = (
            "Here's how to disarm fitness-product pushback without sounding scripted:\n\n"
            f"• **\"Too expensive\"** → *\"Totally fair. Broken down per serving it's around {per_serving}—less than an outside coffee. Want to try a single pack before any combo?\"*\n"
            "• **\"I already use MuscleBlaze / ON / Nakpro\"** → *\"Solid pick. Most folks only try ours when they want cleaner digestion or zero artificial aftertaste. Happy to send the exact ingredient diff if you ever get curious.\"* \n"
            "• **\"Let me think about it\"** → *\"Of course. Want me to check back next Tuesday once you've hit a few sessions?\"*"
        )
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": []}

    # Patterns / daily briefing
    if any(k in q for k in ("brief", "pattern", "trend", "insight", "recommend")):
        leads = snap["top_leads"]
        if not leads:
            return {
                "reply": "Nothing in the inbox yet for a briefing. Hit **Find 10 New People** to sweep Reddit, Instagram, X, Threads, and Facebook.",
                "engine": "local-scout",
                "suggested_dm": None,
                "actions": [{"type": "run_scrape", "label": "Find 10 New People", "payload": {}}],
            }
        goal_counts: dict[str, int] = {}
        prod_counts: dict[str, int] = {}
        for c in leads:
            goal_counts[c.fitness_goal] = goal_counts.get(c.fitness_goal, 0) + 1
            prod_counts[c.recommended_product] = prod_counts.get(c.recommended_product, 0) + 1
        top_goal = max(goal_counts.items(), key=lambda x: x[1])[0]
        top_prod = max(prod_counts.items(), key=lambda x: x[1])[0]
        hot = [c for c in leads if c.intent_score >= 70]
        reply = (
            f"**Daily Scout Briefing:**\n\n"
            f"• **Hottest right now**: {len(hot)} leads scoring 70+ intent.\n"
            f"• **Dominant demand**: `{top_goal}` — **{top_prod}** is your #1 match today.\n"
            f"• **Top pick to DM immediately**: **@{leads[0].username}** ({leads[0].platform}, `{leads[0].intent_score}/100`)."
        )
        actions.append(
            {"type": "select_customer", "label": f"Open @{leads[0].username}", "payload": {"customer_id": leads[0].id}}
        )
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": actions}

    if any(k in q for k in ("call", "calendar", "schedule", "upcoming", "meeting")):
        calls = snap["upcoming_calls"]
        if not calls:
            reply = "Your calendar is wide open right now—no upcoming calls booked. Pick any warm lead and click **Book Call** to schedule & sync to Google Calendar or `.ICS`."
            actions.append({"type": "navigate", "label": "Open Pipeline", "payload": {"view": "pipeline"}})
        else:
            lines = ["Here's what's on your books next:"]
            for ev in calls:
                when = ev.start_at.strftime("%b %d · %I:%M %p UTC")
                lines.append(f"• **{ev.title}** — `{when}` ({ev.duration_mins}m)")
            reply = "\n".join(lines)
            actions.append({"type": "navigate", "label": "Open Calendar", "payload": {"view": "calendar"}})
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": actions}

    if any(k in q for k in ("scrape", "scan", "find", "new lead", "scout", "10")):
        last = snap["last_run"]
        note = (
            f"Last Scout sweep pulled **{last.inserted_new} new leads** "
            f"(blocked {last.skipped_duplicate_post} duplicate posts & {last.skipped_duplicate_user} repeat users)."
            if last
            else "No Scout sweep has run yet."
        )
        reply = f"{note}\n\nReady to grab the next **10 fresh fitness customers**?"
        actions.append({"type": "run_scrape", "label": "Find 10 New People", "payload": {}})
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": actions}

    if any(k in q for k in ("stat", "pipeline", "platform", "convert", "revenue", "summary", "how are")):
        counts = snap["counts"]
        total = sum(counts.values())
        plat_lines = []
        for plat, cnt, wins in snap["platform_rows"]:
            plat_lines.append(f"• **{plat.title()}**: {cnt} leads ({wins or 0} won)")
        plat_block = "\n".join(plat_lines) if plat_lines else "• No platform records yet."
        reply = (
            f"Here's the straight scoreboard:\n\n"
            f"• **Total Prospects Stored**: {total}\n"
            f"• **Fresh Leads**: {counts.get('new', 0)} · **DM Sent**: {counts.get('pending', 0)} · "
            f"**Calls Booked**: {counts.get('call_scheduled', 0)} · **Won**: {counts.get('success', 0)} · "
            f"**Passed**: {counts.get('rejected', 0)}\n"
            f"• **Closed Value**: `{curr}{snap['revenue']:,.0f}`\n\n"
            f"**By Platform:**\n{plat_block}"
        )
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": []}

    # Default smart brief (rank top leads cleanly when user asks who to message first)
    if selected and not is_who_first:
        reply = (
            f"Looking at **@{selected.username}** (`{selected.platform}` · Intent `{selected.intent_score}/100`):\n\n"
            f"• **Read**: {selected.assistant_summary}\n"
            f"• **Best Product Pitch**: {selected.recommended_product} (`{curr}{selected.deal_value:,.0f}`)\n"
            f"• **Next Move**: Hit **Copy Message & Open DM**, then mark **DM Sent**."
        )
        actions.append(
            {
                "type": "apply_dm",
                "label": f"Refresh DM for @{selected.username}",
                "payload": {"customer_id": selected.id, "drafted_dm": selected.drafted_dm, "tone": tone},
            }
        )
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": actions}

    leads = snap["top_leads"]
    if not leads:
        reply = (
            "Your list is empty right now. Click **Find 10 New People** to scan Reddit, Instagram, X, Threads, and Facebook—or tap **+ Add Someone** to paste any customer you spotted."
        )
        actions.append({"type": "run_scrape", "label": "Find 10 New People", "payload": {}})
        return {"reply": reply, "engine": "local-scout", "suggested_dm": None, "actions": actions}

    lines = ["Here's who I'd DM first—ranked by real buying intent, zero fluff:"]
    for c in leads[:3]:
        lines.append(
            f"• **@{c.username}** ({c.platform} · `{c.intent_score}/100`) — wants *{c.fitness_goal}* → pitch **{c.recommended_product}**"
        )
        actions.append(
            {
                "type": "select_customer",
                "label": f"Open @{c.username}",
                "payload": {"customer_id": c.id},
            }
        )
    return {"reply": "\n".join(lines), "engine": "local-scout", "suggested_dm": None, "actions": actions}
