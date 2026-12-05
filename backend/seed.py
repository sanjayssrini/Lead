"""Brand-agnostic starter product catalog, South India default settings, and sample lead loader."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import AppSetting, Product

LEGACY_GENERIC_PRODUCT_NAMES = {
    "Clean Whey Isolate (Unflavored / Kesar-Badam)",
    "Pure Creatine + Electrolytes Blend",
    "Zero-Crash Morning Pre-Workout",
    "Pro Fabric Glute & Mobility Band Kit",
    "Compact Adjustable Kettlebell (4–18 kg)",
    "Night Magnesium + Muscle Recovery Balm",
}

STARTER_PRODUCTS = [
    {
        "name": "Daily Meal & Nutrition Shake",
        "category": "Weight Management & Meals",
        "price": 1990.0,
        "pitch": "balanced meal-replacement shake with protein, fiber, and essential vitamins for healthy weight management",
        "keywords": [
            "meal replacement", "weight loss", "fat loss", "belly fat",
            "pcod", "pcos", "postpartum", "breakfast shake",
            "wedding weight", "inch loss", "weight management",
        ],
        "product_url": "",
    },
    {
        "name": "Clean Soy & Whey Protein Blend",
        "category": "Protein & Toning",
        "price": 1495.0,
        "pitch": "clean protein isolate blend that curbs evening cravings and supports lean muscle toning",
        "keywords": [
            "protein powder", "protein", "whey", "plant protein",
            "vegetarian protein", "sugar cravings", "hunger", "toning",
            "protein intake", "muscle", "low protein",
        ],
        "product_url": "",
    },
    {
        "name": "Green Tea & Botanical Energy Mix",
        "category": "Energy & Tea/Coffee Swap",
        "price": 790.0,
        "pitch": "low-calorie green tea antioxidant drink that replaces sugary milk chai/coffee and clears afternoon fatigue",
        "keywords": [
            "energy drink", "quit chai", "quit coffee", "quit tea",
            "3pm crash", "tired", "fatigue", "sleepy", "lethargic", "metabolism",
            "office energy", "ginger lemon",
        ],
        "product_url": "",
    },
    {
        "name": "Soothing Aloe & Gut Support",
        "category": "Digestive Wellness",
        "price": 1650.0,
        "pitch": "soothes stomach acidity, reduces post-meal heaviness & bloating, and supports gentle daily hydration",
        "keywords": [
            "aloe", "acidity", "bloating", "gas", "indigestion",
            "gut health", "stomach", "heartburn", "acid reflux", "digestive",
        ],
        "product_url": "",
    },
    {
        "name": "Prebiotic & Soluble Fiber Complex",
        "category": "Digestive & Gut Cleanse",
        "price": 1850.0,
        "pitch": "soluble + insoluble fiber blend that relieves constipation and supports a healthy gut microbiome",
        "keywords": [
            "fiber", "constipation", "gut cleanse", "bowel",
            "bloated stomach", "digestion", "gut health", "prebiotic",
        ],
        "product_url": "",
    },
    {
        "name": "Marine Collagen Skin & Hair Booster",
        "category": "Skin, Hair & Bridal Glow",
        "price": 2990.0,
        "pitch": "hydrolyzed marine collagen peptides + vitamin C to improve skin glow, hair strength, and bridal radiance",
        "keywords": [
            "skin booster", "collagen", "skin glow", "dull skin", "bridal",
            "wedding", "hair fall", "hairfall", "hair loss", "losing hair", "losing my hair",
            "hair thinning", "thinning", "hard water", "pigmentation", "anti aging", "vitamin c",
        ],
        "product_url": "",
    },
    {
        "name": "Electrolyte & Sports Hydration Mix",
        "category": "Sports & Summer Hydration",
        "price": 1350.0,
        "pitch": "low-sugar electrolyte sports fuel for South Indian humidity—ideal for runners, cyclists & daily gym sessions",
        "keywords": [
            "hydrate", "electrolytes", "running", "marathon",
            "5k", "10k", "badminton", "cricket", "dehydration", "cramps", "sweat",
        ],
        "product_url": "",
    },
    {
        "name": "Glucosamine Joint & Mobility Care",
        "category": "Joint & Mobility Care",
        "price": 1790.0,
        "pitch": "glucosamine + herbal blend formulated to comfort stiff knees, stair pain, and everyday joint mobility",
        "keywords": [
            "joint", "joint pain", "knee pain", "stairs", "parents", "mother knee",
            "father knee", "arthritis", "stiffness", "mobility", "glucosamine",
        ],
        "product_url": "",
    },
    {
        "name": "Pure Omega-3 Heart & Brain Softgels",
        "category": "Heart & Brain Wellness",
        "price": 2150.0,
        "pitch": "pure EPA + DHA omega-3 softgels without fishy aftertaste to support heart lipids and mental clarity",
        "keywords": [
            "omega 3", "fish oil", "heart health", "triglycerides",
            "lipid profile", "cholesterol", "brain health",
        ],
        "product_url": "",
    },
    {
        "name": "Calcium + Vitamin D3 Daily Support",
        "category": "Bone & Daily Micronutrients",
        "price": 1150.0,
        "pitch": "daily calcium + vitamin D + mineral support for bone strength, back comfort, and steady energy",
        "keywords": [
            "calcium", "vitamin d", "multivitamin", "weakness",
            "back pain", "low energy", "women wellness", "deficiency",
        ],
        "product_url": "",
    },
]

DEFAULT_PRODUCTS = STARTER_PRODUCTS

SOUTH_INDIA_STATES = [
    "Tamil Nadu",
    "Karnataka",
    "Kerala",
    "Andhra Pradesh",
]

DEFAULT_SETTINGS = {
    "brand_name": "StrideDesk South India",
    "client_name": "Maya",
    "target_region": "India",
    "target_states": list(SOUTH_INDIA_STATES),
    "south_india_only": True,
    "max_post_age_days": 14,
    "dialect_boost": True,
    "currency_symbol": "₹",
    "target_keywords": [
        "weight loss",
        "belly fat",
        "protein powder",
        "hair fall",
        "bloating acidity",
        "skin glow collagen",
        "knee joint pain",
        "pcod pcos diet",
        "quit chai coffee",
        "fitness",
        "nutrition",
        "postpartum weight",
    ],
    "enabled_platforms": ["reddit", "instagram", "x", "threads", "facebook", "quora"],
    "reddit_subreddits": [
        "Chennai",
        "TamilNadu",
        "bangalore",
        "bengaluru",
        "Kochi",
        "Kerala",
        "andhra_pradesh",
        "Visakhapatnam",
        "Fitness_India",
        "indianfitness",
        "TwoXIndia",
        "IndianSkincareAddicts",
    ],
    "reddit_search_all": True,
    "default_dm_tone": "friendly",
    "default_meeting_link": "https://meet.google.com/new",
    "llm_provider": "local",
    "llm_api_key": "",
    "llm_model": "",
    "strict_official_apis": False,
    "x_bearer_token": "",
    "reddit_client_id": "",
    "reddit_client_secret": "",
    "threads_access_token": "",
    "instagram_access_token": "",
    "instagram_user_id": "",
    "facebook_access_token": "",
    "facebook_page_ids": [],
    "apify_token": "",
    "apify_dataset_ids": [],
}

SAMPLE_CANDIDATES = [
    {
        "platform": "reddit",
        "username": "divya_chennai_fit",
        "display_name": "Divya Natarajan",
        "post_text": (
            "Anna Nagar, Chennai — looking for healthy weight loss nutrition and bloated stomach relief "
            "after pregnancy without feeling weak during work. Anyone tried daily meal shakes or aloe support?"
        ),
        "post_url": "https://www.reddit.com/r/Chennai/comments/sample_si_01/",
        "external_post_id": "sample_si_tn_01",
    },
    {
        "platform": "x",
        "username": "karthik_whitefield",
        "display_name": "Karthik Gowda",
        "post_text": (
            "Maga tired of 3pm energy crash in Whitefield Bengaluru office and drinking 4 sugary teas a day. "
            "Looking to switch to a clean low-calorie green tea energy drink?"
        ),
        "post_url": "https://x.com/karthik_whitefield/status/2065657123619697201",
        "external_post_id": "sample_si_ka_02",
    },
    {
        "platform": "instagram",
        "username": "meera_kochi_bride",
        "display_name": "Meera Nair",
        "post_text": (
            "Bridal skincare & wellness prep in Kochi next month! Need honest recommendations for marine collagen "
            "skin booster for glowing skin + reducing puffy ankles before wedding."
        ),
        "post_url": "https://www.instagram.com/p/sample-kochi-03/",
        "external_post_id": "sample_si_kl_03",
    },
    {
        "platform": "threads",
        "username": "sravani_vizag_home",
        "display_name": "Sravani Reddy",
        "post_text": (
            "Hi garu, Visakhapatnam Andhra Pradesh — my amma struggles with knee joint pain climbing stairs "
            "and low vitamin D energy. Please suggest daily calcium or joint support nutrition."
        ),
        "post_url": "https://www.threads.com/@sravani_vizag_home/post/sample_si_04",
        "external_post_id": "sample_si_ap_04",
    },
    {
        "platform": "facebook",
        "username": "arjun_cbe_runs",
        "display_name": "Arjun Kumar",
        "post_text": (
            "Coimbatore marathon prep — summer sweat causing heavy leg cramps after 10k runs. "
            "Looking for clean sports hydration electrolytes and muscle recovery shake without heavy sugar."
        ),
        "post_url": "https://www.facebook.com/arjun_cbe_runs/posts/sample_si_05",
        "external_post_id": "sample_si_tn_05",
    },
]


def seed_starter_products(db: Session, remove_untouched_legacy: bool = False) -> tuple[list[Product], int]:
    """Idempotently load generic starter products without erasing user custom products."""
    existing = list(db.scalars(select(Product).order_by(Product.id.asc())).all())
    if remove_untouched_legacy and existing:
        existing_names = {p.name for p in existing}
        if existing_names.issubset(LEGACY_GENERIC_PRODUCT_NAMES):
            for row in existing:
                db.delete(row)
            db.flush()
            existing = []

    by_name = {p.name.strip().lower(): p for p in existing}
    added = 0
    for prod in STARTER_PRODUCTS:
        if prod["name"].strip().lower() in by_name:
            continue
        db.add(
            Product(
                name=prod["name"],
                category=prod["category"],
                price=prod["price"],
                pitch=prod["pitch"],
                keywords_json=json.dumps(prod["keywords"]),
                product_url=prod["product_url"],
                active=True,
            )
        )
        added += 1
    if added or remove_untouched_legacy:
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
    updated = list(db.scalars(select(Product).order_by(Product.id.asc())).all())
    return updated, added


def ensure_defaults(db: Session) -> dict:
    """Seed South India settings without auto-populating products so new users add their own 3+ items."""
    setting_row = db.get(AppSetting, "app_config")
    if setting_row is None:
        setting_row = AppSetting(key="app_config", value_json=json.dumps(DEFAULT_SETTINGS))
        try:
            db.add(setting_row)
            db.commit()
            return dict(DEFAULT_SETTINGS)
        except IntegrityError:
            db.rollback()
            setting_row = db.get(AppSetting, "app_config")
            if setting_row is None:
                return dict(DEFAULT_SETTINGS)

    try:
        loaded = json.loads(setting_row.value_json)
        merged = {**DEFAULT_SETTINGS, **loaded}
        changed = False
        deprecated = {"bluesky", "mastodon", "lemmy"}
        if any(p in deprecated for p in merged.get("enabled_platforms", [])):
            merged["enabled_platforms"] = list(DEFAULT_SETTINGS["enabled_platforms"])
            changed = True
        if not merged.get("target_states"):
            merged["target_states"] = list(SOUTH_INDIA_STATES)
            changed = True
        if "max_post_age_days" not in loaded:
            merged["max_post_age_days"] = DEFAULT_SETTINGS["max_post_age_days"]
            changed = True
        if "south_india_only" not in loaded:
            merged["south_india_only"] = True
            changed = True
        if "dialect_boost" not in loaded:
            merged["dialect_boost"] = True
            changed = True
        for key in ("strict_official_apis", "facebook_access_token", "facebook_page_ids"):
            if key not in loaded:
                merged[key] = DEFAULT_SETTINGS[key]
                changed = True
        if changed:
            setting_row.value_json = json.dumps(merged)
            db.commit()
        return merged
    except Exception:
        return dict(DEFAULT_SETTINGS)


def load_sample_leads(db: Session, settings: dict):
    """Explicitly load South India buyer samples (TN, KA, KL, AP) with fresh timestamps."""
    from backend.scraper import ingest_candidates

    now = datetime.now(timezone.utc)
    aged_samples = []
    offsets_mins = [28, 85, 160, 290, 420]
    for idx, item in enumerate(SAMPLE_CANDIDATES):
        copy = dict(item)
        delta_m = offsets_mins[idx] if idx < len(offsets_mins) else (idx + 1) * 90
        copy["post_created_at"] = (now - timedelta(minutes=delta_m)).isoformat()
        aged_samples.append(copy)

    return ingest_candidates(
        db=db,
        candidates=aged_samples,
        mode="sample",
        platforms=["reddit", "instagram", "x", "threads", "facebook"],
        keywords=settings.get("target_keywords", DEFAULT_SETTINGS["target_keywords"]),
        min_intent_score=0,
        tone=settings.get("default_dm_tone", "friendly"),
        client_name=settings.get("client_name", "Maya"),
        extra_notes="Explicitly loaded South India (TN/KA/KL/AP) buyer sample leads.",
        target_states=settings.get("target_states", SOUTH_INDIA_STATES),
        south_india_only=False,  # sample leads already belong to TN/KA/KL/AP
        max_age_days=int(settings.get("max_post_age_days", 14) or 14),
    )
