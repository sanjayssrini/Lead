"""Initial Indian-market product catalog, default settings, and optional transparent sample-lead loader."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import AppSetting, Product
from backend.scraper import ingest_candidates

DEFAULT_PRODUCTS = [
    {
        "name": "Clean Whey Isolate (Unflavored / Kesar-Badam)",
        "category": "Clean Nutrition & Protein",
        "price": 1899.0,
        "pitch": "lab-tested zero-bloat whey isolate with digestive enzymes and no artificial thickeners",
        "keywords": ["protein", "whey", "bloat", "digest", "shake", "vegetarian", "macros", "trustified", "labdoor"],
        "product_url": "https://example.com/clean-whey",
    },
    {
        "name": "Pure Creatine + Electrolytes Blend",
        "category": "Muscle & Strength",
        "price": 999.0,
        "pitch": "micronized daily strength + Indian-summer hydration without sugary fillers",
        "keywords": ["creatine", "strength", "muscle", "plateau", "hydration", "electrolyte", "cramp"],
        "product_url": "https://example.com/creatine-hydrate",
    },
    {
        "name": "Zero-Crash Morning Pre-Workout",
        "category": "Daily Energy & Pre-Workout",
        "price": 1299.0,
        "pitch": "smooth 6am training focus with zero beta-alanine tingles or afternoon crash",
        "keywords": ["pre-workout", "preworkout", "energy", "tired", "morning workout", "jitter", "crash"],
        "product_url": "https://example.com/clean-pre",
    },
    {
        "name": "Pro Fabric Glute & Mobility Band Kit",
        "category": "Home Gym Setup",
        "price": 899.0,
        "pitch": "non-slip heavy fabric bands ideal for home workouts, travel, and warmups",
        "keywords": ["bands", "resistance band", "home workout", "glute", "travel", "pilates", "postpartum", "pcod", "pcos"],
        "product_url": "https://example.com/fabric-bands",
    },
    {
        "name": "Compact Adjustable Kettlebell (4–18 kg)",
        "category": "Home Gym Setup",
        "price": 3499.0,
        "pitch": "replaces 4 weights in one square foot for apartment home gyms",
        "keywords": ["home gym", "dumbbell", "dumbbells", "kettlebell", "apartment", "weights", "strength"],
        "product_url": "https://example.com/kettlebell",
    },
    {
        "name": "Night Magnesium + Muscle Recovery Balm",
        "category": "Recovery & Mobility",
        "price": 799.0,
        "pitch": "calms sore legs and deepens sleep after heavy training or 5k/10k runs",
        "keywords": ["sore", "soreness", "recovery", "magnesium", "sleep", "running", "knees", "5k", "marathon"],
        "product_url": "https://example.com/recovery-balm",
    },
]

DEFAULT_SETTINGS = {
    "brand_name": "StrideDesk Fitness India",
    "client_name": "Maya",
    "target_region": "India",
    "currency_symbol": "₹",
    "target_keywords": [
        "whey protein",
        "protein",
        "creatine",
        "pre-workout",
        "home gym",
        "dumbbells",
        "resistance bands",
        "weight loss",
        "fat loss",
        "recovery",
        "fitness",
    ],
    "enabled_platforms": ["reddit", "instagram", "x", "threads", "facebook"],
    "reddit_subreddits": [
        "Fitness_India",
        "indianfitness",
        "TwoXIndia",
        "Fitness",
        "homegym",
        "Supplements",
        "loseit",
    ],
    "reddit_search_all": True,
    "default_dm_tone": "friendly",
    "default_meeting_link": "https://meet.google.com/new",
    "llm_provider": "local",
    "llm_api_key": "",
    "llm_model": "",
    "x_bearer_token": "",
    "reddit_client_id": "",
    "reddit_client_secret": "",
    "threads_access_token": "",
    "instagram_access_token": "",
    "instagram_user_id": "",
    "apify_token": "",
    "apify_dataset_ids": [],
}

SAMPLE_CANDIDATES = [
    {
        "platform": "reddit",
        "username": "ananya_blr_lifts",
        "display_name": "Ananya R.",
        "post_text": "Looking for recommendations on a clean whey protein in India under ₹2500 that doesn't cause crazy bloating after morning workouts? Tired of overly sweet flavors.",
        "post_url": "https://www.reddit.com/r/Fitness_India/comments/sample_in_01/",
        "external_post_id": "sample_in_rd_01",
    },
    {
        "platform": "x",
        "username": "rohan_fits_mum",
        "display_name": "Rohan Deshmukh",
        "post_text": "Setting up a tiny home gym in my Mumbai apartment. Best adjustable kettlebell or dumbbell recommendations that don't eat up floor space?",
        "post_url": "https://x.com/rohan_fits_mum/status/1800000102",
        "external_post_id": "sample_in_x_02",
    },
    {
        "platform": "instagram",
        "username": "meera.runs.delhi",
        "display_name": "Meera Kapoor",
        "post_text": "Anyone tried a clean pre-workout for 6am lifts without making my face itch and crashing before work? Need suggestions available in India.",
        "post_url": "https://www.instagram.com/p/sample-meera-03/",
        "external_post_id": "sample_in_ig_03",
    },
    {
        "platform": "threads",
        "username": "pune_home_cardio",
        "display_name": "Kriti Verma",
        "post_text": "Starting postpartum & PCOS-friendly home workouts next week—worth buying heavy fabric resistance bands that don't roll up?",
        "post_url": "https://www.threads.com/@pune_home_cardio/post/sample_in_04",
        "external_post_id": "sample_in_th_04",
    },
    {
        "platform": "facebook",
        "username": "vikram_10k",
        "display_name": "Vikram Nair",
        "post_text": "Legs are wrecked after Bengaluru 10k prep this week. Anyone have magnesium or recovery balm recommendations that actually help soreness?",
        "post_url": "https://www.facebook.com/vikram_10k/posts/sample_in_05",
        "external_post_id": "sample_in_fb_05",
    },
]


def ensure_defaults(db: Session) -> dict:
    """Seed editable default products and settings once without overwriting user edits."""
    existing_products = db.scalars(select(Product).limit(1)).first()
    if existing_products is None:
        try:
            for prod in DEFAULT_PRODUCTS:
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
            db.commit()
        except IntegrityError:
            db.rollback()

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
        deprecated = {"bluesky", "mastodon", "lemmy"}
        if any(p in deprecated for p in merged.get("enabled_platforms", [])):
            merged["enabled_platforms"] = list(DEFAULT_SETTINGS["enabled_platforms"])
            setting_row.value_json = json.dumps(merged)
            db.commit()
        return merged
    except Exception:
        return dict(DEFAULT_SETTINGS)


def load_sample_leads(db: Session, settings: dict):
    """Explicitly load transparent Indian-audience sample leads across Reddit/X/IG (deduplicated!)."""
    now = datetime.now(timezone.utc)
    aged_samples = []
    for idx, item in enumerate(SAMPLE_CANDIDATES):
        copy = dict(item)
        copy["post_created_at"] = (now - timedelta(hours=(idx * 2 + 1), minutes=17)).isoformat()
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
        extra_notes="Explicitly loaded Indian fitness sample leads (deduplicated on repeat clicks).",
    )
