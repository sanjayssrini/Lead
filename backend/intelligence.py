"""Smart Intelligence Engine: South India geo-NLP (Dravidian code-mix), Herbalife matcher,
Golden-Hour decay scoring, 3-step SalesBot persuasion, Objection Buster, and Smart Brain."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from backend.models import AppSetting, CalendarEvent, Customer, Product, ScrapeRun

SOUTH_INDIA_STATES = ["Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"]

STATE_LOCATION_SIGNALS: dict[str, dict[str, Any]] = {
    "Tamil Nadu": {
        "cities": {
            "chennai": "Chennai",
            "madras": "Chennai",
            "coimbatore": "Coimbatore",
            "kovai": "Coimbatore",
            "madurai": "Madurai",
            "trichy": "Trichy",
            "tiruchirappalli": "Trichy",
            "salem": "Salem",
            "erode": "Erode",
            "tiruppur": "Tiruppur",
            "vellore": "Vellore",
            "thanjavur": "Thanjavur",
            "thoothukudi": "Thoothukudi",
            "nagercoil": "Nagercoil",
            "hosur": "Hosur",
            "kanchipuram": "Kanchipuram",
            "tambaram": "Chennai",
            "anna nagar": "Chennai",
            "velachery": "Chennai",
            "adyar": "Chennai",
            "t nagar": "Chennai",
            "omr": "Chennai",
            "porur": "Chennai",
            "mylapore": "Chennai",
        },
        "state_terms": ["tamil nadu", "tamilnadu", "tamil", "pondicherry", "puducherry"],
        "subs": {"chennai", "tamilnadu", "coimbatore", "madurai", "kollywood", "tamil_nadu"},
        "dialect": ["anna", "akka", "machan", "machi", "nanba", "thalaiva", "vanakkam", "konjam", "romba", "nalla", "saapadu", "da", "bro chennai"],
        "unicode_range": (0x0B80, 0x0BFF),
        "greeting": "Vanakkam",
    },
    "Karnataka": {
        "cities": {
            "bengaluru": "Bengaluru",
            "bangalore": "Bengaluru",
            "blr": "Bengaluru",
            "mysuru": "Mysuru",
            "mysore": "Mysuru",
            "mangaluru": "Mangaluru",
            "mangalore": "Mangaluru",
            "hubballi": "Hubballi",
            "hubli": "Hubballi",
            "dharwad": "Dharwad",
            "belagavi": "Belagavi",
            "belgaum": "Belagavi",
            "udupi": "Udupi",
            "tumkur": "Tumakuru",
            "tumakuru": "Tumakuru",
            "whitefield": "Bengaluru",
            "indiranagar": "Bengaluru",
            "koramangala": "Bengaluru",
            "jayanagar": "Bengaluru",
            "hsr layout": "Bengaluru",
            "btm layout": "Bengaluru",
            "electronic city": "Bengaluru",
            "marathahalli": "Bengaluru",
            "yelahanka": "Bengaluru",
            "malleshwaram": "Bengaluru",
        },
        "state_terms": ["karnataka", "kannada", "namma bengaluru"],
        "subs": {"bangalore", "bengaluru", "karnataka", "mysore", "mangalore", "bengaluruspeaks"},
        "dialect": ["maga", "guru", "machaa", "sakkath", "beku", "illa", "namaskara", "kelsa", "tumba", "blr"],
        "unicode_range": (0x0C80, 0x0CFF),
        "greeting": "Namaskara",
    },
    "Kerala": {
        "cities": {
            "kochi": "Kochi",
            "cochin": "Kochi",
            "ernakulam": "Kochi",
            "thiruvananthapuram": "Thiruvananthapuram",
            "trivandrum": "Thiruvananthapuram",
            "kozhikode": "Kozhikode",
            "calicut": "Kozhikode",
            "thrissur": "Thrissur",
            "kollam": "Kollam",
            "kannur": "Kannur",
            "palakkad": "Palakkad",
            "kottayam": "Kottayam",
            "alappuzha": "Alappuzha",
            "malappuram": "Malappuram",
            "kakkanad": "Kochi",
            "edappally": "Kochi",
            "infopark": "Kochi",
            "technopark": "Thiruvananthapuram",
        },
        "state_terms": ["kerala", "malayalam", "mallu", "malayali"],
        "subs": {"kerala", "kochi", "trivandrum", "malayalam", "teensofkerala", "coconaad"},
        "dialect": ["cheta", "chetta", "chechi", "mwone", "mone", "adipoli", "poli", "naattil", "namaskaram", "kurachu", "njan"],
        "unicode_range": (0x0D00, 0x0D7F),
        "greeting": "Namaskaram",
    },
    "Andhra Pradesh": {
        "cities": {
            "visakhapatnam": "Visakhapatnam",
            "vizag": "Visakhapatnam",
            "vijayawada": "Vijayawada",
            "guntur": "Guntur",
            "tirupati": "Tirupati",
            "nellore": "Nellore",
            "kakinada": "Kakinada",
            "rajahmundry": "Rajahmundry",
            "kurnool": "Kurnool",
            "anantapur": "Anantapur",
            "kadapa": "Kadapa",
            "amaravati": "Amaravati",
            "ongole": "Ongole",
            "eluru": "Eluru",
            "srikakulam": "Srikakulam",
            "vizianagaram": "Vizianagaram",
            "bhimavaram": "Bhimavaram",
        },
        "state_terms": ["andhra pradesh", "andhra", "seemandhra", "rayalaseema", "telugu"],
        "subs": {"andhra_pradesh", "andhrapradesh", "visakhapatnam", "vizag", "vijayawada", "tirupati", "telugu", "ni_bondha"},
        "dialect": ["garu", "annaya", "akkaya", "tammudu", "bava", "bagundi", "kavali", "namaste", "manchi", "chala"],
        "unicode_range": (0x0C00, 0x0C7F),
        "greeting": "Namaskaram",
    },
}

OUTSIDE_INDIA_AND_GLOBAL_TERMS = [
    "delhi", "new delhi", "ncr", "gurgaon", "gurugram", "noida", "faridabad", "ghaziabad",
    "mumbai", "navi mumbai", "thane", "bandra", "andheri", "pune", "nagpur", "nashik",
    "kolkata", "calcutta", "ahmedabad", "surat", "vadodara", "jaipur", "udaipur",
    "chandigarh", "ludhiana", "amritsar", "lucknow", "kanpur", "varanasi", "indore",
    "bhopal", "patna", "guwahati", "bhubaneswar", "hyderabad", "secunderabad", "telangana",
    "usa", "u.s.", "united states", "new york", "nyc", "los angeles", "chicago", "texas",
    "california", "london", "uk", "manchester", "toronto", "canada", "vancouver", "sydney",
    "melbourne", "australia", "dubai", "uae", "singapore", "walmart", "target", "costco",
    "gnc usa", "fda", "nhs", "zip code", "pounds", "lbs",
]

HIGH_INTENT_PHRASES = [
    ("weight loss", 30),
    ("weight gain", 30),
    ("fat loss", 30),
    ("muscle gain", 30),
    ("looking for", 26),
    ("recommendations", 26),
    ("recommend", 22),
    ("anyone tried", 24),
    ("anyone using", 22),
    ("what should i buy", 28),
    ("worth buying", 26),
    ("worth trying", 24),
    ("worth it", 22),
    ("need help", 18),
    ("need advice", 22),
    ("any advice", 20),
    ("any suggestions", 24),
    ("please suggest", 24),
    ("suggest", 18),
    ("struggling with", 22),
    ("tired of", 20),
    ("suffering from", 20),
    ("facing", 14),
    ("unable to lose", 24),
    ("not losing weight", 24),
    ("plateau", 16),
    ("switch from", 22),
    ("considering", 18),
    ("suggestions", 22),
    ("best ", 14),
    ("where can i get", 24),
    ("starting out", 16),
    ("beginner", 14),
    ("budget", 16),
    ("which one", 20),
    ("honest opinion", 20),
    ("honest review", 20),
    ("under ₹", 18),
    ("under rs", 18),
    ("₹", 14),
    ("should i", 22),
    ("can i", 14),
    ("i need", 20),
    ("i'm looking", 24),
    ("im looking", 24),
    ("any good", 20),
    ("confused between", 22),
    ("which is better", 22),
    ("how to lose", 22),
    ("how to reduce", 22),
    ("for my mom", 22),
    ("for my mother", 22),
    ("for my parents", 22),
]

NON_BUYER_NOISE_PHRASES = (
    "gym buddy", "workout buddy", "workout partner", "accountability partner",
    "running buddy", "badminton partner", "tennis partner", "sync schedules",
    "gym partner", "spotting", "female buddy", "train together",
    "gym membership", "cultpass", "cult pass", "selling ticket", "race ticket",
    "[wts]", "flatmate", "roommate", "1bhk", "2bhk", "3bhk", "renting",
    "for rent", "apartment", "tenant", "followed me", "staring at me",
    "harass", "stalk", "roadside drain", "cover slabs", "amazon fresh",
    "consultancy tender", "pwd has floated", "dysp office", "kseb",
    "revision acl surgery", "acl surgery", "commercial gym equipment",
    "changing my name", "non-refundable deposit", "toothsi", "mandatory in clubs",
)

SELLER_CREATOR_MARKERS = (
    "use my code", "link in bio", "dm me for coaching", "dm to order",
    "dm me to", "shop now", "free giveaway", "discount code", "affiliate",
    "followers ·", "followers,", "talking about this", "price index",
    "best price in india", "top 5 ", "top 7 ", "top 10 ", "brands compared",
    "is now live", "our wide selection", "sebi", "research analyst",
    "stock", "distributor id", "become an associate", "work from home income",
    "comment \"", "comment “", "save this video", "save this reel",
    "follow @", "my client", "client transformation", "book your consultation",
    "slots open", "how to order", "challenge day",
)

WELLNESS_SIGNALS = [
    ("formula 1", 20, "Weight Management & Meals"),
    ("herbalife", 20, "Weight Management & Meals"),
    ("afresh", 20, "Energy & Tea/Coffee Swap"),
    ("personalized protein", 20, "Protein & Toning"),
    ("skin booster", 20, "Skin, Hair & Bridal Glow"),
    ("collagen", 18, "Skin, Hair & Bridal Glow"),
    ("skin glow", 18, "Skin, Hair & Bridal Glow"),
    ("dull skin", 16, "Skin, Hair & Bridal Glow"),
    ("hair fall", 16, "Skin, Hair & Bridal Glow"),
    ("hairfall", 16, "Skin, Hair & Bridal Glow"),
    ("hair loss", 16, "Skin, Hair & Bridal Glow"),
    ("losing hair", 16, "Skin, Hair & Bridal Glow"),
    ("losing my hair", 16, "Skin, Hair & Bridal Glow"),
    ("hair thinning", 16, "Skin, Hair & Bridal Glow"),
    ("hard water", 12, "Skin, Hair & Bridal Glow"),
    ("herbal aloe", 20, "Digestive Wellness"),
    ("aloe", 14, "Digestive Wellness"),
    ("acidity", 18, "Digestive Wellness"),
    ("bloating", 18, "Digestive Wellness"),
    ("bloat", 16, "Digestive Wellness"),
    ("constipation", 18, "Digestive & Gut Cleanse"),
    ("gut health", 16, "Digestive & Gut Cleanse"),
    ("cell-u-loss", 20, "Contour & Fluid Balance"),
    ("water retention", 18, "Contour & Fluid Balance"),
    ("puffy", 14, "Contour & Fluid Balance"),
    ("inch loss", 18, "Protein & Toning"),
    ("belly fat", 18, "Weight Management & Meals"),
    ("weight loss", 18, "Weight Management & Meals"),
    ("lose weight", 18, "Weight Management & Meals"),
    ("fat loss", 18, "Weight Management & Meals"),
    ("postpartum", 18, "Weight Management & Meals"),
    ("pcod", 18, "Weight Management & Meals"),
    ("pcos", 18, "Weight Management & Meals"),
    ("quit chai", 16, "Energy & Tea/Coffee Swap"),
    ("quit tea", 16, "Energy & Tea/Coffee Swap"),
    ("quit coffee", 16, "Energy & Tea/Coffee Swap"),
    ("3pm crash", 18, "Energy & Tea/Coffee Swap"),
    ("energy crash", 18, "Energy & Tea/Coffee Swap"),
    ("fatigue", 15, "Energy & Tea/Coffee Swap"),
    ("tired", 12, "Energy & Tea/Coffee Swap"),
    ("joint pain", 18, "Joint & Mobility Care"),
    ("knee pain", 18, "Joint & Mobility Care"),
    ("stairs", 14, "Joint & Mobility Care"),
    ("cholesterol", 18, "Heart & Cholesterol Care"),
    ("triglycerides", 16, "Heart & Brain Wellness"),
    ("omega 3", 16, "Heart & Brain Wellness"),
    ("hydrat", 15, "Sports & Summer Hydration"),
    ("electrolyte", 16, "Sports & Summer Hydration"),
    ("cramps", 15, "Sports & Summer Hydration"),
    ("marathon", 15, "Sports & Summer Hydration"),
    ("10k", 14, "Sports & Summer Hydration"),
    ("5k", 14, "Sports & Summer Hydration"),
    ("soreness", 15, "Sports & Muscle Recovery"),
    ("recovery", 14, "Sports & Muscle Recovery"),
    ("calcium", 15, "Bone & Daily Micronutrients"),
    ("vitamin d", 15, "Bone & Daily Micronutrients"),
    ("multivitamin", 14, "Bone & Daily Micronutrients"),
    ("immunity", 14, "Ayurveda Immunity & Stress"),
    ("brain fog", 15, "Ayurveda Immunity & Stress"),
    ("picky eater", 18, "Family & Kids Nutrition"),
    ("dinoshake", 18, "Family & Kids Nutrition"),
    ("protein", 13, "Protein & Toning"),
    ("whey", 13, "Protein & Toning"),
    ("creatine", 13, "Sports & Muscle Recovery"),
    ("meal replacement", 18, "Weight Management & Meals"),
    ("workout", 10, "Sports & Muscle Recovery"),
    ("gym", 10, "Sports & Muscle Recovery"),
    ("running", 11, "Sports & Summer Hydration"),
    ("yoga", 11, "Wellness & Mobility"),
    ("pilates", 11, "Wellness & Mobility"),
]

LIFE_EVENT_PATTERNS = [
    ("Bridal / Wedding Prep", ("bridal", "wedding", "bride", "marriage", "engagement", "sangeet")),
    ("Postpartum Recovery", ("postpartum", "after delivery", "c-section", "c section", "after pregnancy", "new mom")),
    ("PCOS / Hormonal Balance", ("pcos", "pcod", "thyroid", "hormonal", "irregular period")),
    ("Office Fatigue & Chai Swap", ("3pm", "office", "desk job", "tea addiction", "chai", "quit coffee", "slump", "night shift")),
    ("Digestive Relief", ("acidity", "bloating", "bloat", "constipation", "acid reflux", "gas trouble", "gut")),
    ("Parents Knee & Joint Care", ("mother knee", "father knee", "parents", "knee pain", "joint pain", "stairs")),
    ("Sports & Race Prep", ("marathon", "10k", "5k", "cricket", "badminton", "cycling", "dehydration", "cramps")),
    ("Kids Nutrition", ("picky eater", "fussy eater", "kids nutrition", "school", "child weight")),
]

COMPETITOR_BRANDS = [
    "Ensure", "Protinex", "Amway Nutrilite", "Kapiva", "Oziva", "Cosmix", "The Whole Truth",
    "Whole Truth", "MuscleBlaze", "Optimum Nutrition", "Wellbeing Nutrition", "Fast&Up",
    "Avvatar", "Nakpro", "Isopure", "Myprotein", "GNC", "Amul", "Ensure Diabetes",
]

SPAM_PENALTIES = [
    ("use my code", 45),
    ("link in bio", 38),
    ("dm me for coaching", 45),
    ("dm to order", 45),
    ("shop now", 38),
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
    ("is now live", 35),
    ("our wide selection", 40),
    ("sebi", 55),
    ("research analyst", 55),
    ("stock", 35),
    ("distributor id", 35),
    ("become an associate", 40),
    ("work from home income", 50),
]

RECIPE_OR_MEME_PENALTIES = [
    ("recipe", 24),
    ("thai red curry", 26),
    ("ingredients:", 22),
    ("meme", 25),
    ("shitpost", 30),
    ("quick-commerce", 28),
    ("dairy superpower", 28),
]


def is_non_buyer_or_seller(text: str) -> bool:
    """Reject social meetup/buddy requests, real-estate/civic chatter, and coach/promo posts."""
    low = f" {(text or '').lower()} "
    if any(np in low for np in NON_BUYER_NOISE_PHRASES):
        return True
    if any(sm in low for sm in SELLER_CREATOR_MARKERS):
        return True
    # Reject fitness-equipment commercial inquiries unless they also mention nutrition/shakes
    if ("gym" in low or "workout" in low) and any(
        bad in low for bad in ("buddy", "partner", "membership", "equipment", "near me", "best gym", "good gym", "fees", "trainer")
    ) and not any(
        nut in low for nut in ("protein", "shake", "weight loss", "fat loss", "herbalife", "afresh", "aloe", "nutrition", "supplement", "diet", "pcos")
    ):
        return True
    return False


def _word_hit(text_lower: str, phrase: str) -> bool:
    escaped = re.escape(phrase.lower())
    return bool(re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", text_lower))


def detect_south_india_location(
    text: str,
    source_hint: str = "",
    target_states: Optional[list[str]] = None,
) -> dict[str, Any]:
    """
    Harrigin-style text geocoding + DravidianCodeMix (arXiv:2106.09460) cue detector.
    Strictly identifies Tamil Nadu, Karnataka, Kerala, and Andhra Pradesh posts while flagging outside regions.
    """
    combined = f"{text or ''} {source_hint or ''}".lower()
    allowed = list(target_states) if target_states else list(SOUTH_INDIA_STATES)

    best_state = ""
    best_city = ""
    best_score = 0
    matched_signals: list[str] = []
    dialect_cues: list[str] = []

    sub_match = re.search(r"r/([a-z0-9_]+)", combined)
    sub_name = sub_match.group(1) if sub_match else ""
    outside_sub_stems = (
        "hyderabad", "telangana", "mumbai", "delhi", "pune", "kolkata",
        "odisha", "berhampur", "gujarat", "punjab", "haryana", "bihar", "goa",
    )
    sub_has_outside = bool(sub_name and any(o in sub_name for o in outside_sub_stems))
    dynamic_sub_stems: dict[str, tuple[str, ...]] = {
        "Tamil Nadu": ("chennai", "tamil", "coimbatore", "madurai", "salem", "trichy", "madras", "pondicherry", "kovai"),
        "Karnataka": ("bangalore", "bengaluru", "karnataka", "mysore", "mysuru", "mangalore", "udupi", "bondhaluru"),
        "Kerala": ("kerala", "kochi", "cochin", "trivandrum", "thiruvananthapuram", "calicut", "kozhikode", "thrissur", "mallu", "malayalam"),
        "Andhra Pradesh": ("andhra", "vizag", "visakhapatnam", "vijayawada", "guntur", "tirupati", "nellore", "rajahmundry", "kakinada"),
    }

    for state, cfg in STATE_LOCATION_SIGNALS.items():
        pts = 0
        found_city = ""
        state_signals: list[str] = []
        state_dialects: list[str] = []

        if sub_name and not sub_has_outside and (
            sub_name in cfg["subs"] or any(st_stem in sub_name for st_stem in dynamic_sub_stems.get(state, ()))
        ):
            pts += 45
            state_signals.append(f"r/{sub_name}")

        for city_key, city_canon in cfg["cities"].items():
            if _word_hit(combined, city_key):
                pts += 35
                if not found_city:
                    found_city = city_canon
                state_signals.append(city_canon)

        for st_term in cfg["state_terms"]:
            if _word_hit(combined, st_term):
                pts += 30
                state_signals.append(state)

        for d_tok in cfg["dialect"]:
            if _word_hit(combined, d_tok):
                pts += 12
                if d_tok not in state_dialects:
                    state_dialects.append(d_tok)

        u_start, u_end = cfg.get("unicode_range", (0, 0))
        if u_start and u_end and any(u_start <= ord(ch) <= u_end for ch in combined):
            pts += 32
            state_signals.append(f"{state} native script")

        if pts > best_score:
            best_score = pts
            best_state = state
            best_city = found_city
            matched_signals = state_signals[:4]
            dialect_cues = state_dialects[:4]

    # Explicit Indian fitness/women hubs boost when no outside region conflicts
    has_outside = any(_word_hit(combined, o) for o in OUTSIDE_INDIA_AND_GLOBAL_TERMS)
    if sub_has_outside or (has_outside and not best_city and best_score < 60):
        return {
            "is_south_india": False,
            "state": "",
            "city": "",
            "confidence": 0,
            "signals": [],
            "dialect_cues": dialect_cues,
            "is_excluded_outside": True,
        }
    if best_score >= 25:
        is_south = best_state in allowed
        return {
            "is_south_india": is_south,
            "state": best_state if is_south else best_state,
            "city": best_city,
            "confidence": min(100, best_score),
            "signals": matched_signals,
            "dialect_cues": dialect_cues,
            "is_excluded_outside": not is_south,
        }

    # Soft dialect cue alone requires at least 2 regional code-mix hits or India hint
    if len(dialect_cues) >= 2 and not has_outside:
        is_south = best_state in allowed
        return {
            "is_south_india": is_south,
            "state": best_state,
            "city": best_city,
            "confidence": min(75, best_score + 25),
            "signals": matched_signals,
            "dialect_cues": dialect_cues,
            "is_excluded_outside": not is_south,
        }

    return {
        "is_south_india": False,
        "state": "",
        "city": "",
        "confidence": 0,
        "signals": [],
        "dialect_cues": dialect_cues,
        "is_excluded_outside": has_outside,
    }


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
    # Only extract realistic rupee/currency budgets (never street numbers like "on 80 Feet Road")
    m_curr = re.search(
        r"(?:(?:under|below|within|around|budget|max)\s+)?(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\s*k)?",
        post_text,
        re.I,
    )
    if m_curr:
        return m_curr.group(0).strip()
    m_word = re.search(
        r"(?:under|below|within|budget|spend)\s+(\d[\d,]*)(?:\s*(k|rupees))?\b",
        post_text,
        re.I,
    )
    if m_word:
        raw_full = m_word.group(0).strip()
        num_val = int(m_word.group(1).replace(",", ""))
        has_k = bool(m_word.group(2))
        tail = post_text[m_word.end() : m_word.end() + 18].lower()
        non_money_units = ("day", "week", "month", "year", "hr", "hour", "min", "kg", "gm", "g ", "ft", "feet", "km", "k ")
        if not any(tail.lstrip().startswith(u) for u in non_money_units) and (has_k or num_val >= 250):
            return raw_full
    return ""


def _extract_competitors(post_text: str) -> list[str]:
    low = post_text.lower()
    return [b for b in COMPETITOR_BRANDS if b.lower() in low]


def _detect_life_event(text_lower: str) -> str:
    for label, triggers in LIFE_EVENT_PATTERNS:
        if any(t in text_lower for t in triggers):
            return label
    return ""


def _match_product(
    text_lower: str,
    fitness_goal: str,
    products: list[Product],
    target_keywords: Optional[list[str]] = None,
) -> tuple[str, float, str, str, float]:
    """Match the exact Herbalife product + smart wellness combo bundle cleanly."""
    if not products:
        return (
            "Herbalife Formula 1 Nutritional Shake Mix",
            2179.0,
            "balanced daily nutrition & healthy weight management shake",
            "Formula 1 Shake + Afresh Energy Mix",
            2991.0,
        )

    active_prods = [p for p in products if p.active] or products
    scored: list[tuple[int, Product]] = []
    kw_filter_lower = [k.strip().lower() for k in (target_keywords or []) if k.strip()]

    for product in active_prods:
        score = 0
        prod_name_l = product.name.lower()
        try:
            kws = json.loads(product.keywords_json or "[]")
        except Exception:
            kws = []

        for kw in kws:
            kw_l = str(kw).lower()
            if kw_l and kw_l in text_lower:
                # Longer specific phrases earn higher weight so Skin Booster beats generic protein
                score += 12 + min(8, len(kw_l.split()) * 3)
            if kw_l and any(tk in kw_l or kw_l in tk for tk in kw_filter_lower):
                score += 3

        for tk in kw_filter_lower:
            if len(tk) >= 3 and tk in prod_name_l and tk in text_lower:
                score += 15

        if product.category and product.category.lower() in fitness_goal.lower():
            score += 8
        scored.append((score, product))

    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best_product = scored[0]

    # Secondary complementary product for a smart Herbalife combo bundle
    bundle_name = best_product.name
    bundle_price = float(best_product.price or 0.0)
    for sc2, second in scored[1:4]:
        if second.id != best_product.id and sc2 >= 8:
            bundle_name = f"{best_product.name} + {second.name}"
            bundle_price = float(best_product.price or 0.0) + float(second.price or 0.0)
            break

    return best_product.name, float(best_product.price or 0.0), best_product.pitch, bundle_name, bundle_price


def generate_warmup_comment(
    display_name: str,
    username: str,
    post_text: str,
    pain_points: list[str],
    region_state: str = "",
) -> str:
    """SalesBot 2.0 (arXiv:2404.18564) non-salesy public reply hook before sending DM."""
    first = _extract_first_name(display_name, username)
    topic = pain_points[0] if pain_points else "this routine"
    greeting = STATE_LOCATION_SIGNALS.get(region_state, {}).get("greeting", "Hey")
    low = (post_text or "").lower()

    if any(w in low for w in ("bloat", "acidity", "gas", "stomach")):
        return f"{greeting} {first}! Completely relate — morning stomach heaviness is super annoying. Adding warm water + gut-friendly aloe & timing protein right makes a huge difference. Happy to share what helped me!"
    if any(w in low for w in ("bridal", "wedding", "glow", "collagen")):
        return f"{greeting} {first}, congrats on the prep! Starting clean hydration + marine collagen 30–45 days out gives the best natural glow without heavy creams. Happy to share simple tips if you'd like!"
    if any(w in low for w in ("tired", "3pm", "chai", "coffee", "crash", "fatigue")):
        return f"{greeting} {first}! That post-lunch crash is so real with sugary milk tea. Switching just the 3pm cup to a light herbal antioxidant lift helped tons — happy to share!"
    if any(w in low for w in ("knee", "joint", "stairs", "parents", "amma", "appa")):
        return f"{greeting} {first}! Knee stiffness on stairs gets much easier to support with daily glucosamine + calcium/vitamin D care alongside gentle movement. Happy to share options!"
    return (
        f"{greeting} {first}! Great question about {topic} — small daily nutrition consistency usually "
        f"works much better than crash diets. Sent a quick note or happy to share what worked locally!"
    )


def draft_dm_message(
    username: str,
    display_name: str,
    post_text: str,
    recommended_product: str,
    pain_points: list[str],
    tone: str = "friendly",
    client_name: str = "Maya",
    region_state: str = "",
    region_city: str = "",
) -> str:
    """Draft a sharp, non-spammy DM with Friendly, Short, Coach, and South-India Regional moods."""
    first = _extract_first_name(display_name, username)
    competitors = _extract_competitors(post_text)
    budget = _extract_budget_hint(post_text)
    topic = pain_points[0] if pain_points else "your wellness goal"
    place_tag = f" in {region_city}" if region_city else (f" in {region_state}" if region_state else "")

    if competitors and budget:
        context_hook = f"saw your post{place_tag} comparing {competitors[0]} ({budget})"
    elif competitors:
        context_hook = f"saw your question{place_tag} about {competitors[0]}"
    elif budget:
        context_hook = f"saw you asking about options{place_tag} {budget}"
    else:
        context_hook = f"came across your post{place_tag} about {topic}"

    snippet_hint = post_text.strip().replace("\n", " ")
    if len(snippet_hint) > 85:
        snippet_hint = snippet_hint[:82].rsplit(" ", 1)[0] + "..."

    if tone == "punchy":
        return (
            f"Hey {first} — {context_hook}. "
            f"Many folks in South India run into that same struggle. "
            f"Our {recommended_product} solves it cleanly with simple daily use. "
            f"Want the quick cost-per-day & nutrition breakdown?"
        )
    if tone == "coach":
        return (
            f"Hey {first}! Saw what you shared (\"{snippet_hint}\"). "
            f"As a nutrition coach working around {topic}, pairing simple hydration + targeted daily nutrients works way faster than restrictive dieting. "
            f"Happy to share how people pair {recommended_product}—what target do you want to hit in the next 21 days?"
        )
    if tone == "regional":
        salutation = STATE_LOCATION_SIGNALS.get(region_state, {}).get("greeting", "Vanakkam")
        warm_tag = (
            "Anna/Akka" if region_state == "Tamil Nadu"
            else "Garu" if region_state == "Andhra Pradesh"
            else "Friend"
        )
        return (
            f"{salutation} {first}! ({warm_tag}) {context_hook.capitalize()}! "
            f"I coach families across {region_state or 'South India'} with simple daily wellness plans—our {recommended_product} "
            f"fits right into regular South Indian home food with zero stress. Happy to send a 1-minute routine if you want!"
        )
    return (
        f"Hey {first}! Just {context_hook} and totally get that. "
        f"I guide local customers on Herbalife nutrition and {recommended_product} has been super helpful for this exact goal. "
        f"Zero pressure at all—happy to share the routine & details if you're still looking!"
    )


def generate_objection_reply(customer: Customer, reply_text: str, tone: str = "friendly") -> dict[str, str]:
    """Classify prospect hesitation (Price / Safety / Doctor / Time / MLM) and draft a confident calm reply."""
    low = (reply_text or "").lower()
    first = _extract_first_name(customer.display_name, customer.username)
    prod = customer.recommended_product or "Herbalife Formula 1"
    price = float(customer.deal_value or 2179.0)
    per_day = max(25, round(price / 30))

    if any(k in low for k in ("expensive", "cost", "price", "budget", "high", "money", "cheap")):
        return {
            "detected_objection": "Price / Budget Concern",
            "strategy": "Reframe total pack MRP to daily meal/snack cost (₹/day)",
            "suggested_reply": (
                f"Totally hear you, {first}! Looking at the full box price feels big at first, "
                f"but each serving of {prod} actually comes to roughly ₹{per_day}/day — less than a café coffee or snack, "
                f"and replaces a full meal or unhealthy craving. We can also start with a simple single-product trial routine!"
            ),
        }

    if any(k in low for k in ("safe", "side effect", "liver", "kidney", "harm", "chemical", "steroid")):
        return {
            "detected_objection": "Safety & Ingredient Doubt",
            "strategy": "Lead with transparency, FSSAI label clarity, water intake & physician openness",
            "suggested_reply": (
                f"Really smart question to ask, {first}. Authentic Herbalife India products are FSSAI-licensed daily nutrition foods "
                f"(soy/whey protein, vitamins, fiber, botanicals) meant alongside balanced home meals and proper water intake—not steroids or fat-burners. "
                f"I always share the exact ingredient label upfront so you or your doctor can check every single item comfortably!"
            ),
        }

    if any(k in low for k in ("doctor", "dietitian", "family", "ask", "husband", "wife", "mom", "parents")):
        return {
            "detected_objection": "Doctor / Family Approval",
            "strategy": "Respect medical/family trust and send clean nutrition facts sheet",
            "suggested_reply": (
                f"Of course, {first}—always good to check with family or your doctor! "
                f"Shall I send a simple 1-page ingredient & nutrition label photo for {prod} so you can show them clearly?"
            ),
        }

    if any(k in low for k in ("mlm", "pyramid", "network", "chain", "sell", "join")):
        return {
            "detected_objection": "MLM / Selling Pressure Concern",
            "strategy": "Eliminate recruitment pressure—focus 100% on product usage",
            "suggested_reply": (
                f"No worries at all, {first}—zero business talk or recruitment here! "
                f"You only use whatever nutrition fits your own health goal, with simple weekly WhatsApp/call check-ins if you want coaching. "
                f"No obligation whatsoever!"
            ),
        }

    if any(k in low for k in ("time", "busy", "cook", "prepare", "work", "office")):
        return {
            "detected_objection": "Busy Schedule / Time Constraint",
            "strategy": "Highlight 2-minute shaker convenience vs skipping breakfast",
            "suggested_reply": (
                f"That's actually why busy office folks love {prod}, {first} — it literally takes 60–90 seconds in a shaker bottle "
                f"so you never skip breakfast or grab oily snacks during back-to-back calls!"
            ),
        }

    return {
        "detected_objection": "General Hesitation / Curious",
        "strategy": "Ask one gentle discovery question + low-friction 21-day habit framing",
        "suggested_reply": (
            f"Thanks for being open, {first}! To make sure I only suggest what genuinely suits you — "
            f"what's your biggest priority right now (energy, gentle weight loss, digestion, or glowing skin)?"
        ),
    }


def _compute_golden_window_boost(post_created_at: Optional[datetime]) -> tuple[int, str]:
    """Temporal decay scoring (arXiv:2512.01171): reward fresh posts, penalize stale posts."""
    if post_created_at is None:
        return 0, "Date unverified"
    dt = post_created_at if post_created_at.tzinfo else post_created_at.replace(tzinfo=timezone.utc)
    age_hours = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
    if age_hours <= 6:
        return 14, "Golden Window (<6h)"
    if age_hours <= 24:
        return 9, "Fresh (<24h)"
    if age_hours <= 72:
        return 4, "Recent (<3d)"
    if age_hours <= 168:
        return 0, "This Week"
    if age_hours <= 336:
        return -5, "Older (1-2w)"
    return -15, "Stale (>14d)"


def analyze_lead(
    username: str,
    display_name: str,
    post_text: str,
    target_keywords: list[str],
    products: list[Product],
    tone: str = "friendly",
    client_name: str = "Maya",
    post_created_at: Optional[datetime] = None,
    source_hint: str = "",
    target_states: Optional[list[str]] = None,
    query_verified_region: str = "",
) -> dict[str, Any]:
    """Deep buyer qualification: South India geo-NLP, life-event & Herbalife matching, urgency decay, and DMs."""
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

    for signal, pts, goal in WELLNESS_SIGNALS:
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

    geo = detect_south_india_location(
        f"{display_name} {post_text}",
        source_hint=source_hint,
        target_states=target_states,
    )
    if not geo["is_south_india"] and not geo["is_excluded_outside"] and query_verified_region:
        allowed = list(target_states) if target_states else list(SOUTH_INDIA_STATES)
        if query_verified_region in allowed:
            geo = {
                **geo,
                "is_south_india": True,
                "state": query_verified_region,
                "signals": [f"Matched {query_verified_region} query"],
                "confidence": 55,
            }
    if geo["is_south_india"]:
        score += 10
        if geo["dialect_cues"]:
            score += 6
    elif geo["is_excluded_outside"]:
        score -= 40

    fresh_boost, freshness_badge = _compute_golden_window_boost(post_created_at)
    score += fresh_boost

    is_spam = is_non_buyer_or_seller(post_text)
    if is_spam:
        score -= 55
    for spam_phrase, penalty in SPAM_PENALTIES:
        if spam_phrase in text_lower:
            score -= penalty
            is_spam = True

    for noise_phrase, penalty in RECIPE_OR_MEME_PENALTIES:
        if noise_phrase in text_lower and buying_signal_hits == 0:
            score -= penalty

    if re.search(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", post_text):
        score -= 60
    indo_tokens = (" yang ", " enak ", " bikin ", " itu ", " bgt ", " dong ", " dengan ", " untuk ")
    if sum(1 for tok in indo_tokens if tok in f" {text_lower} ") >= 2:
        score -= 55

    advisor_phrases = ("you should", "try using", "go for ", "i recommend ", "i use ", "take 5g", "clinical takeaway", "do each move")
    if any(ap in text_lower for ap in advisor_phrases) and "?" not in post_text and buying_signal_hits == 0:
        score -= 26

    nutrition_product_cues = (
        "weight loss", "fat loss", "belly fat", "lose weight", "inch loss",
        "herbalife", "formula 1", "afresh", "aloe", "collagen", "skin booster",
        "skin glow", "dull skin", "hair fall", "hairfall", "joint pain", "knee pain",
        "acidity", "bloating", "bloat", "constipation", "gut health", "cholesterol",
        "pcod", "pcos", "postpartum", "3pm", "chai", "fatigue", "tired", "hydration",
        "electrolyte", "cramps", "protein", "whey", "creatine", "supplement",
        "nutrition", "nutritionist", "dietitian", "dietician", "diet plan",
        "meal replacement", "shake", "dinoshake", "kids nutrition", "omega",
        "calcium", "vitamin d", "glp-1", "weight management", "metabolism",
    )
    has_wellness_context = any(_word_hit(text_lower, w) for w in nutrition_product_cues)
    if not has_wellness_context:
        score -= 45

    has_first_person_or_q = "?" in post_text or any(
        p in text_lower for p in (" i ", "i'm", "im ", "my ", "anyone", "looking for", "recommend", "help", "suggestions", "amma", "appa", "parents")
    )
    if ("http://" in text_lower or "https://" in text_lower) and not has_first_person_or_q:
        score -= 18

    intent_score = max(0, min(100, score))
    fitness_goal = max(goal_votes.items(), key=lambda x: x[1])[0] if goal_votes else "General Wellness"
    life_event = _detect_life_event(text_lower)
    rec_prod, deal_val, _pitch, bundle_name, bundle_val = _match_product(
        text_lower, fitness_goal, products, target_keywords=target_keywords
    )

    if is_spam:
        buyer_stage = "Likely Promo / Skip"
    elif competitors or budget or (buying_signal_hits >= 1 and "?" in post_text):
        buyer_stage = "Ready to Buy"
    elif intent_score >= 60:
        buyer_stage = "Comparing Options"
    elif intent_score >= 40:
        buyer_stage = "Problem-Aware"
    else:
        buyer_stage = "Early Signal"

    why_reasons: list[str] = []
    if geo["state"]:
        place = f"{geo['state']} · {geo['city']}" if geo["city"] else geo["state"]
        why_reasons.append(f"Region: {place}")
    if freshness_badge != "Date unverified":
        why_reasons.append(freshness_badge)
    if life_event:
        why_reasons.append(f"Trigger: {life_event}")
    if pain_points:
        why_reasons.append(f"Need: {', '.join(pain_points[:2])}")
    if competitors:
        why_reasons.append(f"Comparing: {competitors[0]}")
    if budget:
        why_reasons.append(f"Budget: {budget}")
    if geo["dialect_cues"]:
        why_reasons.append(f"Local cues: {', '.join(geo['dialect_cues'][:2])}")

    top_pain = ", ".join(pain_points[:2]) if pain_points else "wellness goals"
    extras = []
    if geo["state"]:
        extras.append(f"{geo['city'] or geo['state']}")
    if competitors:
        extras.append(f"mentioned {', '.join(competitors[:2])}")
    if budget:
        extras.append(f"budget {budget}")
    extra_clause = f" ({' · '.join(extras)})" if extras else ""

    if is_spam:
        summary = "Heads-up: looks like an ad or promo account—probably best to skip."
    elif intent_score >= 75:
        summary = f"Hot South India fit{extra_clause}! Actively asking about {top_pain} — {rec_prod} matches strongly."
    elif intent_score >= 50:
        summary = f"Good fit{extra_clause} — mentioned {top_pain}. Warm up first before suggesting {rec_prod}."
    else:
        summary = f"Early wellness signal — mentioned {top_pain}. Start with a friendly helpful tip."

    dm = draft_dm_message(
        username=username,
        display_name=display_name,
        post_text=post_text,
        recommended_product=rec_prod,
        pain_points=pain_points,
        tone=tone,
        client_name=client_name,
        region_state=geo["state"],
        region_city=geo["city"],
    )
    warmup = generate_warmup_comment(
        display_name=display_name,
        username=username,
        post_text=post_text,
        pain_points=pain_points,
        region_state=geo["state"],
    )

    return {
        "intent_score": intent_score,
        "fitness_goal": fitness_goal,
        "recommended_product": rec_prod,
        "deal_value": deal_val,
        "pain_points": pain_points[:5],
        "matched_keywords": matched_keywords[:8],
        "assistant_summary": summary,
        "drafted_dm": dm,
        "warmup_comment": warmup,
        "region_state": geo["state"],
        "region_city": geo["city"],
        "dialect_cues": geo["dialect_cues"],
        "is_south_india": geo["is_south_india"],
        "is_excluded_outside": geo["is_excluded_outside"],
        "buyer_stage": buyer_stage,
        "life_event": life_event,
        "why_reasons": why_reasons[:5],
        "bundle_suggestion": bundle_name,
        "bundle_value": bundle_val,
        "freshness_badge": freshness_badge,
    }


# ---------------------------------------------------------------------------
# Zero-Firebase-Changes Smart Metadata Companion (stored in AppSetting JSON)
# ---------------------------------------------------------------------------

SMART_META_KEY = "customer_smart_meta"


def get_customer_smart_meta_map(db: Session) -> dict[str, dict[str, Any]]:
    row = db.get(AppSetting, SMART_META_KEY)
    if not row:
        return {}
    try:
        parsed = json.loads(row.value_json or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def save_customer_smart_meta_map(db: Session, meta_map: dict[str, dict[str, Any]]) -> None:
    row = db.get(AppSetting, SMART_META_KEY)
    encoded = json.dumps(meta_map)
    if row is None:
        db.add(AppSetting(key=SMART_META_KEY, value_json=encoded))
    else:
        row.value_json = encoded
    db.flush()


def customer_meta_key(platform: str, username_norm: str) -> str:
    return f"{(platform or '').lower()}:{(username_norm or '').lower()}"


def upsert_customer_meta_entry(
    db: Session,
    customer: Customer,
    patch: dict[str, Any],
) -> dict[str, Any]:
    meta_map = get_customer_smart_meta_map(db)
    key = customer_meta_key(customer.platform, customer.username_norm)
    merged = {**meta_map.get(key, {}), **patch}
    meta_map[key] = merged
    save_customer_smart_meta_map(db, meta_map)
    return merged


def build_smart_brain_briefing(
    db: Session,
    serialized_customers: list[dict[str, Any]],
    upcoming_calls: int,
    closed_revenue: float,
    currency: str = "₹",
) -> dict[str, Any]:
    """Build daily Morning Briefing replacing client manual tracking."""
    now = datetime.now(timezone.utc)
    state_counts = {s: 0 for s in SOUTH_INDIA_STATES}
    golden_window: list[dict[str, Any]] = []
    followup_due: list[dict[str, Any]] = []
    reorder_due: list[dict[str, Any]] = []

    for c in serialized_customers:
        st = c.get("region_state") or ""
        if st in state_counts:
            state_counts[st] += 1

        status = c.get("status")
        if status == "new":
            golden_window.append(c)
        elif status == "pending":
            due_raw = c.get("followup_due_at")
            is_due = False
            if due_raw:
                try:
                    due_dt = datetime.fromisoformat(str(due_raw).replace("Z", "+00:00"))
                    is_due = due_dt <= now + timedelta(hours=6)
                except Exception:
                    is_due = False
            else:
                last_dm = c.get("last_dm_at") or c.get("updated_at")
                if last_dm:
                    try:
                        dm_dt = datetime.fromisoformat(str(last_dm).replace("Z", "+00:00"))
                        is_due = (now - dm_dt).total_seconds() >= 48 * 3600
                    except Exception:
                        pass
            if is_due:
                followup_due.append(c)
        elif status == "success":
            refill_raw = c.get("refill_due_at")
            if refill_raw:
                try:
                    rdt = datetime.fromisoformat(str(refill_raw).replace("Z", "+00:00"))
                    if rdt <= now + timedelta(days=3):
                        reorder_due.append(c)
                except Exception:
                    pass

    golden_window.sort(key=lambda x: (x.get("intent_score", 0)), reverse=True)
    best_state = max(state_counts.items(), key=lambda x: x[1])[0] if any(state_counts.values()) else "Tamil Nadu"

    plan_steps = []
    if golden_window:
        plan_steps.append(f"Strike {min(5, len(golden_window))} fresh South India leads while their post is hot.")
    else:
        plan_steps.append("Tap Find 10 New People to pull fresh TN, KA, KL & AP buyers.")
    if followup_due:
        plan_steps.append(f"Send gentle follow-ups to {len(followup_due)} Waiting Reply prospects due today.")
    if reorder_due:
        plan_steps.append(f"Check in with {len(reorder_due)} past buyers approaching Day-21 shake refill.")
    if upcoming_calls:
        plan_steps.append(f"Prepare for {upcoming_calls} booked wellness call(s) in My Calendar.")

    return {
        "summary_counts": {
            "fresh_to_dm": len(golden_window),
            "followup_due": len(followup_due),
            "reorder_due": len(reorder_due),
            "upcoming_calls": upcoming_calls,
            "closed_revenue": closed_revenue,
            "currency_symbol": currency,
        },
        "state_counts": state_counts,
        "top_region_spotlight": best_state,
        "today_gameplan": plan_steps,
        "golden_window_leads": golden_window[:6],
        "followup_due_leads": followup_due[:6],
        "reorder_due_leads": reorder_due[:6],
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
    if not api_key or provider == "local":
        return None

    system_prompt = (
        "You are Scout, a sharp, warm, straight-talking virtual assistant for a South Indian Herbalife wellness coach "
        "serving Tamil Nadu, Karnataka, Kerala, and Andhra Pradesh. Ground every answer in the live CRM data provided."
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
    """Smart database-aware Herbalife coach & sales assistant (no external key required)."""
    snap = _build_db_context_snapshot(db, customer_id)
    settings = settings or {}
    q = message.strip().lower()
    selected: Optional[Customer] = snap["selected"]
    curr = settings.get("currency_symbol", "₹")

    provider = settings.get("llm_provider", "local")
    api_key = settings.get("llm_api_key", "")
    if provider != "local" and api_key:
        selected_desc = (
            f"Selected Lead: @{selected.username} on {selected.platform}, status={selected.status}, "
            f"intent={selected.intent_score}, post={selected.post_text[:300]}, match={selected.recommended_product}"
            if selected
            else "No single lead selected."
        )
        top_desc = "\n".join(
            f"- #{c.id} @{c.username} ({c.platform}, {c.intent_score}/100, {c.status}): {c.post_text[:120]}"
            for c in snap["top_leads"]
        )
        ctx = (
            f"Region: South India (TN/KA/KL/AP), Currency: {curr}\n"
            f"Counts: {snap['counts']}, Closed Revenue: {curr}{snap['revenue']:.0f}\n"
            f"Top Leads:\n{top_desc}\nUpcoming Calls: {len(snap['upcoming_calls'])}\n{selected_desc}"
        )
        ext = _try_external_llm(provider, api_key, settings.get("llm_model", ""), message, ctx, history)
        if ext:
            return {"reply": ext[0], "engine": ext[1], "suggested_dm": None, "actions": []}

    if any(k in q for k in ("help", "how do i", "how does", "what do i do", "start", "guide")):
        return {
            "reply": (
                "Super simple 3-step routine:\n\n"
                "1. Pick South India states + Herbalife goals and press **Find 10 New People**.\n"
                "2. Optionally copy the warm public comment first, then click **Copy & Send DM**.\n"
                "3. When they reply, use **Objection Buster** or book a call straight to Google Calendar!"
            ),
            "engine": "local-scout",
            "suggested_dm": None,
            "actions": [{"type": "run_scrape", "label": "Find 10 New People", "payload": {}}],
        }

    sub_match = re.search(r"(?:add|track|watch|include)\s+(?:subreddit\s+)?r?/([A-Za-z0-9_]{2,30})", message, re.I)
    if (sub_match and "subreddit" in q) or (sub_match and "r/" in q):
        sub_name = sub_match.group(1)
        return {
            "reply": f"Smart move—adding **r/{sub_name}** to your South India community scout list. Click below to add it & pull fresh leads right now.",
            "engine": "local-scout",
            "suggested_dm": None,
            "actions": [
                {"type": "add_subreddit", "label": f"+ Add r/{sub_name} & Scout", "payload": {"subreddit": sub_name}}
            ],
        }

    if selected and any(k in q for k in ("mention", "include", "shorter", "warmer", "casual", "less salesy", "regional", "tamil", "kannada")):
        base_dm = selected.drafted_dm or ""
        target_tone = "regional" if any(t in q for t in ("regional", "tamil", "kannada", "malayalam", "telugu")) else tone
        if "shorter" in q or "short" in q:
            first = _extract_first_name(selected.display_name, selected.username)
            suggested_dm = f"Hey {first}! Saw your post — have you checked {selected.recommended_product}? Happy to share the 1-min routine!"
        elif "mention" in q or "include" in q:
            extra_note = re.sub(r"^.*?(?:mention|include)\s+", "", message, flags=re.I).strip(" .!\"'")
            suggested_dm = f"{base_dm.rstrip()} Also happy to share {extra_note} if that helps!"
        else:
            pain = json.loads(selected.pain_points_json or "[]")
            suggested_dm = draft_dm_message(
                selected.username,
                selected.display_name,
                selected.post_text,
                selected.recommended_product,
                pain,
                tone=target_tone,
                client_name=settings.get("client_name", "Maya"),
            )
        return {
            "reply": f"Updated message ready for @{selected.username}:\n\n\"{suggested_dm}\"",
            "engine": "local-scout",
            "suggested_dm": suggested_dm,
            "actions": [{"type": "apply_dm", "label": "Use This DM", "payload": {"customer_id": selected.id, "drafted_dm": suggested_dm, "tone": target_tone}}],
        }

    if any(k in q for k in ("who should i dm", "prioritize", "best lead", "top lead", "focus", "message first")):
        top = snap["top_leads"][:3]
        if not top:
            return {
                "reply": "Your inbox is clear! Tap **Find 10 New People** to fetch fresh South Indian buyers.",
                "engine": "local-scout",
                "suggested_dm": None,
                "actions": [{"type": "run_scrape", "label": "Find 10 New People", "payload": {}}],
            }
        lines = ["Here is who to message first right now:"]
        actions = []
        for idx, c in enumerate(top, start=1):
            lines.append(f"{idx}. @{c.username} ({c.platform.upper()}, {c.intent_score}% match) -> {c.recommended_product}")
            actions.append({"type": "select_customer", "label": f"Open @{c.username}", "payload": {"customer_id": c.id}})
        return {"reply": "\n".join(lines), "engine": "local-scout", "suggested_dm": None, "actions": actions}

    if any(k in q for k in ("rewrite", "draft", "punchy", "coach", "friendly")):
        if not selected and snap["top_leads"]:
            selected = snap["top_leads"][0]
        if selected:
            target_tone = "punchy" if "punchy" in q or "short" in q else ("coach" if "coach" in q else ("regional" if "regional" in q else "friendly"))
            pain = json.loads(selected.pain_points_json or "[]")
            suggested_dm = draft_dm_message(
                selected.username,
                selected.display_name,
                selected.post_text,
                selected.recommended_product,
                pain,
                tone=target_tone,
                client_name=settings.get("client_name", "Maya"),
            )
            return {
                "reply": f"Rewrote @{selected.username}'s DM in {target_tone} style:\n\n\"{suggested_dm}\"",
                "engine": "local-scout",
                "suggested_dm": suggested_dm,
                "actions": [{"type": "apply_dm", "label": "Apply This DM", "payload": {"customer_id": selected.id, "drafted_dm": suggested_dm, "tone": target_tone}}],
            }

    if any(k in q for k in ("expensive", "price", "objection", "safe", "side effect", "doctor", "mlm")):
        target = selected or (snap["top_leads"][0] if snap["top_leads"] else None)
        if target:
            obj = generate_objection_reply(target, message, tone=tone)
            return {
                "reply": f"Detected **{obj['detected_objection']}** ({obj['strategy']}):\n\n\"{obj['suggested_reply']}\"",
                "engine": "local-scout",
                "suggested_dm": obj["suggested_reply"],
                "actions": [],
            }

    if selected and any(k in q for k in ("why", "score", "explain")):
        pain = json.loads(selected.pain_points_json or "[]")
        comps = _extract_competitors(selected.post_text)
        bud = _extract_budget_hint(selected.post_text)
        bits = [f"@{selected.username} scored **{selected.intent_score}/100**"]
        if pain:
            bits.append(f"needs: {', '.join(pain[:3])}")
        if comps:
            bits.append(f"comparing: {', '.join(comps)}")
        if bud:
            bits.append(f"budget: {bud}")
        return {
            "reply": " | ".join(bits) + f". Best Herbalife match: **{selected.recommended_product}**.",
            "engine": "local-scout",
            "suggested_dm": None,
            "actions": [],
        }

    counts = snap["counts"]
    total = sum(counts.values())
    if any(k in q for k in ("stat", "pipeline", "summary", "how are my sales", "revenue", "report")):
        return {
            "reply": (
                f"**Live CRM Stats:** Total Prospects Stored: {total} "
                f"(New: {counts.get('new', 0)}, Waiting Reply: {counts.get('pending', 0)}, "
                f"Calls Booked: {counts.get('call_scheduled', 0)}, Bought!: {counts.get('success', 0)}) · "
                f"Sales Won: {curr}{snap['revenue']:.0f} · Upcoming Calls: {len(snap['upcoming_calls'])}"
            ),
            "engine": "local-scout",
            "suggested_dm": None,
            "actions": [{"type": "navigate", "label": "Open Smart Brain", "payload": {"view": "brain"}}],
        }

    if any(k in q for k in ("find", "scrape", "search", "new leads", "more people")):
        return {
            "reply": "Tap below to search Tamil Nadu, Karnataka, Kerala & Andhra Pradesh for fresh buyers right now!",
            "engine": "local-scout",
            "suggested_dm": None,
            "actions": [{"type": "run_scrape", "label": "Find 10 New People", "payload": {}}],
        }

    return {
        "reply": (
            f"You have {counts.get('new', 0)} fresh leads and {counts.get('pending', 0)} waiting for follow-up. "
            f"Ask me 'Who should I message first?', paste a customer objection ('too expensive' / 'side effects'), or ask to rewrite any DM!"
        ),
        "engine": "local-scout",
        "suggested_dm": None,
        "actions": [{"type": "navigate", "label": "Open Smart Brain", "payload": {"view": "brain"}}],
    }
