#!/usr/bin/env python3

"""
ISHA PROFESSIONAL INTELLIGENCE V7.2.0

Speech • Language • Hearing • Communication

Designed for Indian SLP/Audiology professionals.

PIPELINES
---------
1. Clinical / Research / Policy / Technology news
2. Upcoming national/international conferences >=90 days away
3. Government Audiology / SLP vacancies open NOW

DESIGN PRINCIPLES
-----------------
- Prefer recent developments over static resources
- Prefer official professional sources
- Include Indian developments first when equally relevant
- Support Audiology + full SLP scope
- Deduplicate syndicated/repeated stories
- Never classify a generic resource page as a job
- Never classify a static practice portal as news
- Require evidence for open government vacancies
- Preserve/migrate existing SQLite memory
- Never allow source-health database errors to crash workflow
"""

from __future__ import annotations

import os
import re
import json
import sqlite3
import hashlib
import difflib
import io
import warnings
from datetime import datetime, timedelta, date
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
import yaml
from pypdf import PdfReader

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning
from dateutil import parser as dtparser
from zoneinfo import ZoneInfo


# ============================================================
# BASIC SETTINGS
# ============================================================

warnings.filterwarnings(
    "ignore",
    category=MarkupResemblesLocatorWarning,
)

ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = ROOT / "data"
AUDIT_DIR = ROOT / "audit"

DATA_DIR.mkdir(parents=True, exist_ok=True)
AUDIT_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_FILE = DATA_DIR / "feeds_v7_2_0.yaml"

DATABASE = DATA_DIR / "alert_memory.sqlite"

IST = ZoneInfo("Asia/Kolkata")

NEWS_DAYS = 7
MEMORY_DAYS = 30

MAX_NEWS = 40
MAX_CONFERENCES = 8
MAX_JOBS = None  # No arbitrary cap: include every verified open vacancy found.

MIN_CONFERENCE_DAYS = 0
MAX_CONFERENCE_DAYS = 365
RUN_STARTED_AT = None

TIMEOUT = 25

HEADERS = {
    "User-Agent":
        "Mozilla/5.0 "
        "(compatible; ISHA-Professional-"
        "Intelligence/7.2.0)"
}


# ============================================================
# PROFESSIONAL TOPICS
# ============================================================

TOPICS = {

    "Paediatric Audiology": [
        "paediatric audiology", "pediatric audiology", "paediatric hearing", "pediatric hearing",
        "newborn hearing screening", "infant hearing", "early hearing detection", "early intervention",
        "childhood hearing loss", "congenital hearing loss", "school hearing screening", "universal newborn hearing screening", "newborn hearing programme", "hearing screening programme", "hearing screening protocol", "early identification", "early intervention programme",
    ],

    "Adult & Geriatric Audiology": [
        "presbycusis", "age-related hearing loss", "age related hearing loss", "geriatric hearing",
        "adult-onset hearing loss", "adult hearing loss", "hearing loss in older adults",
    ],

    "Diagnostic Audiology": [
        "pure-tone audiometry", "pure tone audiometry", "behavioural audiometry", "behavioral audiometry",
        "speech audiometry", "speech perception", "tympanometry", "immittance", "acoustic reflex",
        "hearing assessment", "audiological assessment", "diagnostic audiology", "differential diagnosis", "diagnostic pathway", "diagnostic protocol", "speech in noise test", "auditory neuropathy spectrum disorder", "auditory neuropathy",
    ],

    "Electrophysiology & Objective Tests": [
        "auditory brainstem response", "auditory brainstem responses", "abr", " bera ",
        "auditory steady-state response", "assr", "otoacoustic emission", "otoacoustic emissions",
        "oae", "dpoae", "teoae", "electrocochleography", "ecochg", "auditory evoked potential",
        "cortical auditory evoked", "middle latency response", "acoustic emission",
    ],

    "Occupational Hearing & Conservation": [
        "occupational hearing loss", "occupational noise", "noise-induced hearing loss",
        "noise induced hearing loss", "hearing conservation", "industrial hearing loss",
        "workplace noise", "occupational audiology", "noise exposure",
    ],

    "Ototoxicity": [
        "ototoxicity", "ototoxic", "cisplatin hearing", "aminoglycoside hearing",
        "drug-induced hearing loss", "drug induced hearing loss", "otoprotective",
    ],

    "CAPD / Auditory Processing": [
        "central auditory processing", "central auditory processing disorder",
        "auditory processing disorder", "auditory processing", "capd", "apd",
        "listening difficulties", "dichotic listening", "temporal processing",
    ],

    "Hearing Aids & Assistive Listening": [
        "hearing aid", "hearing aids", "hearing aid fitting", "hearing aid technology",
        "assistive listening", "remote microphone", "fm system", "auracast", "bluetooth le audio",
        "hearing loop", "personal sound amplification", "bone conduction device",
        "hearing rehabilitation", "hearing assistive technology", "hearing aid verification", "real ear measurement", "probe microphone", "hearing aid outcomes", "cochlear implant candidacy", "implant mapping", "implant rehabilitation", "remote microphone system",
    ],

    "Developmental & Neurodevelopmental": [
        "autism", "autism spectrum disorder", "adhd", "attention deficit hyperactivity",
        "intellectual disability", "intellectual developmental disorder", "learning disability",
        "learning disorder", "specific learning disorder", "developmental disability", "developmental screening", "early communication intervention", "parent mediated intervention",
        "neurodevelopmental disorder", "social communication disorder",
    ],

    "Language & Learning Disorders": [
        "developmental language disorder", "language disorder", "language delay",
        "language impairment", "specific language impairment", "literacy disorder", "language assessment", "language intervention", "language therapy", "language outcomes",
        "reading disorder", "dyslexia", "written language",
    ],

    "Cognitive-Communication": [
        "cognitive communication", "cognitive-communication", "right hemisphere disorder",
        "executive function", "traumatic brain injury", "brain injury communication",
        "dementia communication", "cognitive rehabilitation",
    ],

    "Audiology": [
        "audiology",
        "audiologist",
        "hearing loss",
        "hearing aid",
        "hearing aids",
        "hearing device",
        "hearing technology",
        "hearing rehabilitation",
        "audiological",
        "auditory",
    ],

    "Cochlear Implant": [
        "cochlear implant",
        "cochlear implants",
        "cochlear implantation",
        "auditory implant",
        "implantable hearing",
    ],

    "Vestibular": [
        "vestibular",
        "vertigo",
        "dizziness",
        "balance disorder",
        "bppv",
        "vestibular migraine",
        "vestibular rehabilitation",
        "pppd",
        "persistent postural perceptual dizziness",
    ],

    "Tinnitus": [
        "tinnitus",
        "hyperacusis",
        "misophonia",
    ],

    "Stuttering / Fluency": [
        "stuttering",
        "stutter",
        "stammering",
        "stammer",
        "cluttering",
        "fluency disorder",
        "fluency", "stuttering assessment", "stuttering intervention", "cluttering assessment",
    ],

    "Speech Sound Disorders": [
        "articulation disorder",
        "articulation disorders",
        "speech sound disorder",
        "speech-sound disorder",
        "phonological disorder",
        "phonology",
        "speech intelligibility", "speech sound assessment", "phonological intervention", "articulation therapy", "speech sound intervention",
    ],

    "Apraxia / Motor Speech": [
        "apraxia",
        "childhood apraxia",
        "motor speech",
        "acquired apraxia",
    ],

    "Dysarthria": [
        "dysarthria",
        "dysarthric", "dysarthria assessment", "dysarthria treatment", "motor speech assessment",
    ],

    "Aphasia": [
        "aphasia",
        "aphasic", "aphasia assessment", "aphasia therapy", "post stroke aphasia",
        "language rehabilitation",
        "post-stroke language",
    ],

    "Developmental Language": [
        "developmental language disorder",
        "developmental language",
        "language disorder",
        "language delay",
        "dld",
    ],

    "Cleft / Craniofacial": [
        "cleft palate",
        "cleft lip",
        "cleft lip and palate",
        "craniofacial",
        "velopharyngeal",
        "velopharyngeal dysfunction",
        "hypernasality",
        "hyponasality",
    ],

    "Voice": [
        "voice disorder",
        "dysphonia",
        "vocal fold",
        "vocal folds",
        "vocal cord",
        "laryng",
        "voice therapy", "voice assessment", "voice rehabilitation", "vocal hygiene",
    ],

    "Dysphagia / Feeding": [
        "dysphagia",
        "swallowing",
        "swallow disorder",
        "feeding disorder",
        "pediatric feeding",
        "aspiration", "clinical swallowing assessment", "instrumental swallowing assessment", "fiberoptic endoscopic evaluation of swallowing", "videofluoroscopic swallowing study", "swallowing rehabilitation", "feeding intervention",
        "fees",
        "vfss",
        "videofluoroscopic swallow",
        "iddsi",
    ],

    "AAC": [
        "augmentative and alternative communication",
        "augmentative communication",
        "alternative communication",
        "aac",
        "speech generating device",
        "communication device",
    ],

    "Neurogenic Communication": [
        "stroke",
        "traumatic brain injury",
        "tbi",
        "parkinson",
        "parkinson's",
        "als",
        "dementia",
        "multiple sclerosis",
        "neurogenic communication",
    ],

    "Autism / Social Communication": [
        "autism",
        "autism spectrum",
        "social communication",
        "pragmatic language",
    ],

    "Orofacial Myofunctional": [
        "orofacial myofunctional",
        "orofacial myofunctional disorder",
        "omd",
        "ankyloglossia",
        "tongue tie",
    ],

    "Head & Neck": [
        "head and neck cancer",
        "head and neck rehabilitation",
        "laryngectomy",
        "alaryngeal",
        "tracheostomy",
    ],

    "Research / AI / Technology": [
        "clinical trial",
        "clinical research",
        "artificial intelligence",
        "machine learning",
        "digital health",
        "telepractice",
        "telehealth",
        "speech technology",
        "wearable",
        "diagnostic technology",
        "call for proposals",
        "call for research proposals",
        "research grant",
        "research funding",
        "extramural grant",
        "extramural research",
        "investigator initiated",
        "project proposal",
        "funding opportunity",
        "seed grant",
        "research fellowship",
        "grant-in-aid",
        "grant in aid",
        "expression of interest",
        "eoi",
        "anveshan",
        "nischayak",
        "dhr-hrd",
        "research scheme",
    ],

    "Speech-Language Pathology": [
        "speech-language pathology", "speech language pathology",
        "speech-language pathologist", "speech language pathologist",
        "speech and language therapy", "speech therapy",
    ],
    "Professional Policy": [
        "swasthya sangam", "ncahp", "allied and healthcare professionals",
        "asha advocate", "advocacy", "policy priorities", "workforce",
        "service delivery", "coverage", "payment policy",
        "scope of practice",
        "professional standard",
        "clinical guideline",
        "practice guideline",
        "position statement",
        "reimbursement",
        "medicare",
        "medicaid",
        "coding",
        "cpt",
        "regulation",
        "licensure",
        "policy",
    ],
}


# ============================================================
# LOW-VALUE / STATIC CONTENT
# ============================================================

STATIC_PATTERNS = [
    "/practice-portal/",
    "/practiceportal/",
    "/consumers/",
    "/consumer/",
    "/membership/",
    "/about/",
    "/education/",
    "/resources/",
    "/products/",
    "/services/",
    "/departments/",
    "/department/",
    "/clinical-topics/",
    "/privacy-policy", "/privacy/", "/public/communication-disorder/",
    "/centre-of-excellence/", "/footer/", "/contact-us", "/contact/",
    "/news-events/", "/news_events/", "/jobs/",
]

LOW_VALUE = [
    "privacy policy", "about us", "contact us", "information for audiologists",
    "membership",
    "member benefits",
    "registration fee",
    "exhibitor",
    "exhibit hall",
    "sponsor",
    "sponsorship",
    "hotel",
    "travel package",
    "podcast",
    "webinar registration",
    "course registration",
    "ceu",
    "continuing education course",
    "patient handout",
    "patient information",
    "consumer guide",
    "consumer information",
    "shop",
    "buy now",
]


HIGH_VALUE = [
    "guideline",
    "clinical practice guideline",
    "consensus",
    "systematic review",
    "meta-analysis",
    "clinical trial",
    "randomized",
    "diagnostic",
    "treatment",
    "therapy",
    "intervention",
    "approval",
    "regulation",
    "policy",
    "reimbursement",
    "medicare",
    "government",
    "notification",
    "standard",
    "recommendation",
    "research",
    "study",
    "technology",
    "artificial intelligence",
    "machine learning",
    "device",
    "cpt",
    "coding",
    "position statement",
    "public consultation",
    "call for proposals",
    "research grant",
    "extramural",
    "funding opportunity",
    "grant-in-aid",
    "fellowship",
    "screening protocol", "early identification", "diagnostic pathway",
    "clinical assessment", "validated assessment", "outcome measure",
    "patient-reported outcome", "auditory rehabilitation", "speech-language intervention",
    "swallowing assessment", "dysphagia management", "hearing aid verification",
]


# ============================================================
# JOB TERMS
# ============================================================

JOB_TERMS = [
    "audiologist", "audiologist grade", "audiology grade",
    "audiology officer", "audiology technician", "audiometric technician",
    "speech therapist", "speech-language pathologist",
    "speech language pathologist", "speech and language therapist",
    "speech-language therapist", "speech and hearing technician",
    "audiologist and speech therapist", "audiologist & speech therapist",
    "audiologist cum speech therapist", "auditory verbal therapist",
    "clinical audiologist", "speech language pathologist",
    "speech-language pathologist", "speech-language therapist",
    "speech and language therapist", "speech therapist",
    "slp grade",
]

JOB_QUALIFICATION_TERMS = [
    "baslp", "b.aslp", "b a slp", "bachelor in audiology",
    "bachelor of audiology", "bachelor in audiology speech language pathology",
    "maslp", "m.aslp", "m a slp", "m.sc audiology", "msc audiology",
    "m.sc speech language pathology", "msc speech language pathology",
    "master in audiology", "master of audiology",
    "m.sc. audiology", "m.sc audiology", "msc audiology",
    "m.sc. speech language pathology", "m.sc speech language pathology",
    "m.sc. speech-language pathology", "msc speech-language pathology",
    "msc slp", "m.sc slp", "master of science in audiology",
    "master of science in speech language pathology",
    "master of science in speech-language pathology",
    "bachelor of speech and hearing", "bachelor's in speech and hearing",
    "bachelor degree in speech and hearing",
    "bachelor of audiology and speech language pathology",
    "bachelor's degree in audiology and speech language pathology",
    "audiology and speech language pathology",
    "diploma in audiometry",
]

JOB_SIGNALS = [
    "recruitment", "recruiting", "vacancy", "vacancies", "apply",
    "application", "appointment", "walk-in", "walk in", "last date",
    "closing date", "deadline", "applications invited", "online application",
    "eligible candidates", "applications are invited", "advertisement",
    "employment notice", "recruitment notice", "notification", "careers",
]
JOB_EXCLUDE = [
    "result", "results", "admission", "course", "training", "internship",
    "volunteer", "scope of practice", "syllabus", "curriculum",
    "answer key", "answer keys", "provisional selection list",
    "selected candidates", "waitlist", "waitlisted candidates",
]


# ============================================================
# TIME
# ============================================================

def now_ist():
    return datetime.now(IST)


def today():
    return now_ist().date()


# ============================================================
# TEXT
# ============================================================

def clean_text(value):

    if value is None:
        return ""

    value = str(value)

    if re.match(
        r"^https?://",
        value.strip(),
        re.I,
    ):
        return value.strip()

    soup = BeautifulSoup(
        value,
        "html.parser",
    )

    text = soup.get_text(
        " ",
        strip=True,
    )

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


def normalize(value):

    text = clean_text(value).lower()

    text = re.sub(
        r"https?://\S+",
        " ",
        text,
    )

    text = re.sub(
        r"[^a-z0-9\s]",
        " ",
        text,
    )

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


def hash_key(value):

    return hashlib.sha256(
        normalize(value).encode(
            "utf-8"
        )
    ).hexdigest()[:32]


# ============================================================
# DATE
# ============================================================

def parse_date(value):

    if not value:
        return None

    try:
        parsed = dtparser.parse(
            str(value),            fuzzy=True,            dayfirst=True,        )
        if parsed.tzinfo is None:

            parsed = parsed.replace(
                tzinfo=IST
            )

        return parsed.astimezone(IST)

    except Exception:

        return None


def extract_date(text):

    patterns = [

        r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+20\d{2}\b",

        r"\b\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+20\d{2}\b",

        r"\b20\d{2}-\d{1,2}-\d{1,2}\b",

        r"\b\d{1,2}/\d{1,2}/20\d{2}\b",
    ]

    for pattern in patterns:

        match = re.search(
            pattern,
            text or "",
            re.I,
        )

        if match:

            parsed = parse_date(
                match.group(0)
            )

            if parsed:

                return parsed

    return None


# ============================================================
# HTTP
# ============================================================

def fetch(url):

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=TIMEOUT,
        allow_redirects=True,
    )

    response.raise_for_status()

    return response.text


# ============================================================
# DATABASE
# ============================================================

def init_database():

    con = sqlite3.connect(
        DATABASE
    )

    try:

        con.execute(
            """
            CREATE TABLE IF NOT EXISTS seen (
                key TEXT PRIMARY KEY,
                kind TEXT,
                title TEXT,
                url TEXT,
                first_seen TEXT,
                last_seen TEXT,
                last_alerted TEXT
            )
            """
        )

        con.execute(
            """
            CREATE TABLE IF NOT EXISTS source_health (
                source TEXT PRIMARY KEY,
                checked_at TEXT,
                checked TEXT,
                ok INTEGER,
                count INTEGER,
                error TEXT
            )
            """
        )

        # ----------------------------------------------------
        # Safe migration
        # ----------------------------------------------------

        seen_columns = {
            row[1]
            for row in con.execute(
                "PRAGMA table_info(seen)"
            )
        }

        for column in [
            "kind",
            "title",
            "url",
            "first_seen",
            "last_seen",
            "last_alerted",
        ]:

            if column not in seen_columns:

                con.execute(
                    f"""
                    ALTER TABLE seen
                    ADD COLUMN {column} TEXT
                    """
                )

        source_columns = {
            row[1]
            for row in con.execute(
                "PRAGMA table_info(source_health)"
            )
        }

        for column, datatype in [
            ("checked_at", "TEXT"),
            ("checked", "TEXT"),
            ("ok", "INTEGER"),
            ("count", "INTEGER"),
            ("error", "TEXT"),
            ("focus", "TEXT"),
        ]:

            if column not in source_columns:

                con.execute(
                    f"""
                    ALTER TABLE source_health
                    ADD COLUMN {column} {datatype}
                    """
                )

        # Synchronize legacy/current timestamp fields
        con.execute(
            """
            UPDATE source_health
            SET checked_at = checked
            WHERE checked_at IS NULL
            AND checked IS NOT NULL
            """
        )

        con.execute(
            """
            UPDATE source_health
            SET checked = checked_at
            WHERE checked IS NULL
            AND checked_at IS NOT NULL
            """
        )

        con.commit()

    finally:

        con.close()


def was_seen(key):

    con = sqlite3.connect(
        DATABASE
    )

    try:

        row = con.execute(
            """
            SELECT last_alerted
            FROM seen
            WHERE key = ?
            """,
            (key,),
        ).fetchone()

    finally:

        con.close()

    if not row or not row[0]:

        return False

    parsed = parse_date(
        row[0]
    )

    if not parsed:

        return False

    return (
        now_ist() - parsed
        <
        timedelta(
            days=MEMORY_DAYS
        )
    )


def remember(
    key,
    kind,
    title,
    url,
):

    timestamp = now_ist().isoformat()

    con = sqlite3.connect(
        DATABASE
    )

    try:

        con.execute(
            """
            INSERT INTO seen
            (
                key,
                kind,
                title,
                url,
                first_seen,
                last_seen,
                last_alerted
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(key)
            DO UPDATE SET
                kind=excluded.kind,
                title=excluded.title,
                url=excluded.url,
                last_seen=excluded.last_seen,
                last_alerted=excluded.last_alerted
            """,
            (
                key,
                kind,
                title,
                url,
                timestamp,
                timestamp,
                timestamp,
            ),
        )

        con.commit()

    finally:

        con.close()


# ============================================================# SOURCE HEALTH
# ============================================================

def source_health(
    source,
    ok,
    count=0,
    error="",
    focus="",
):

    timestamp = now_ist().isoformat()

    con = sqlite3.connect(
        DATABASE
    )

    try:
        columns = {
            row[1]
            for row in con.execute(
                "PRAGMA table_info(source_health)"
            )
        }

        # Ensure both legacy and current fields exist
        if "checked_at" not in columns:

            con.execute(
                """
                ALTER TABLE source_health
                ADD COLUMN checked_at TEXT
                """
            )

        if "checked" not in columns:

            con.execute(
                """
                ALTER TABLE source_health
                ADD COLUMN checked TEXT
                """
            )

        if "ok" not in columns:

            con.execute(
                """
                ALTER TABLE source_health
                ADD COLUMN ok INTEGER
                """
            )

        if "count" not in columns:

            con.execute(
                """
                ALTER TABLE source_health
                ADD COLUMN count INTEGER
                """
            )

        if "error" not in columns:

            con.execute(
                """
                ALTER TABLE source_health
                ADD COLUMN error TEXT
                """
            )

        if "focus" not in columns:
            con.execute("ALTER TABLE source_health ADD COLUMN focus TEXT")

        con.execute(
            """
            INSERT INTO source_health
            (
                source,
                checked_at,
                checked,
                ok,
                count,
                error,
                focus
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source)
            DO UPDATE SET
                checked_at=excluded.checked_at,
                checked=excluded.checked,
                ok=excluded.ok,
                count=excluded.count,
                error=excluded.error,
                focus=excluded.focus
            """,
            (
                source,
                timestamp,
                timestamp,
                int(ok),
                int(count),
                str(error)[:1500],
                str(focus)[:250],
            ),
        )

        con.commit()

    finally:

        con.close()


# ============================================================
# TOPIC DETECTION
# ============================================================

def topics_for(text):

    normalized = normalize(
        text
    )

    found = []

    for topic, terms in TOPICS.items():

        for term in terms:

            if normalize(term) in normalized:

                found.append(
                    topic
                )

                break

    return found


# ============================================================
# STATIC RESOURCE FILTER
# ============================================================

def static_resource(
    url,
    title,
):

    value = (
        str(url)
        + " "
        + str(title)
    ).lower()

    return any(
        pattern in value
        for pattern in STATIC_PATTERNS
    )


def low_value(text):

    normalized = normalize(
        text
    )

    return any(
        normalize(term) in normalized
        for term in LOW_VALUE
    )


# ============================================================
# LINKS
# ============================================================

def links_from_page(
    base_url,
    html,
):

    soup = BeautifulSoup(
        html,
        "html.parser",
    )

    output = []

    for anchor in soup.find_all(
        "a",
        href=True,
    ):

        title = clean_text(
            anchor.get_text(
                " ",
                strip=True,
            )
        )

        if not title:
            continue

        url = urljoin(
            base_url,
            anchor["href"],
        )

        if not url.startswith(
            (
                "http://",
                "https://",
            )
        ):
            continue

        output.append(
            (
                title,
                url,
            )
        )
    return output
# ============================================================# ARTICLE METADATA# ============================================================

def inspect_article(url):

    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").lower()
        is_pdf = "application/pdf" in content_type or urlparse(response.url).path.lower().endswith(".pdf")
        if is_pdf:
            reader = PdfReader(io.BytesIO(response.content))
            raw_pages = [(page.extract_text() or "") for page in reader.pages[:35]]
            extracted = clean_text(" ".join(raw_pages))
            pdf_title = clean_text(reader.metadata.title) if reader.metadata and reader.metadata.title else ""
            if not pdf_title and raw_pages:
                candidate_lines = [clean_text(line) for line in raw_pages[0].splitlines() if clean_text(line)]
                for line in candidate_lines[:18]:
                    normalized_line = normalize(line)
                    if len(line) >= 18 and any(term in normalized_line for term in [
                        "call for", "research proposal", "extramural",
                        "grant", "funding", "fellowship", "expression of interest",
                    ]):
                        pdf_title = line[:240]
                        break
            return {"title": pdf_title, "summary": "", "published": extract_date(extracted), "body": extracted[:20000]}

        soup = BeautifulSoup(response.text, "html.parser")
        title = clean_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
        meta = soup.find("meta", attrs={"name": "description"})
        description = clean_text(meta.get("content", "")) if meta else ""
        published = None
        selectors = [
            "time[datetime]", "meta[property='article:published_time']",
            "meta[property='og:article:published_time']", "meta[name='date']",
            "meta[name='pubdate']", "meta[name='publication_date']",
        ]
        for selector in selectors:
            node = soup.select_one(selector)
            if not node:
                continue
            value = node.get("datetime") or node.get("content") or node.get_text(" ", strip=True)
            published = parse_date(value) or extract_date(value)
            if published:
                break
        body = clean_text(soup.get_text(" ", strip=True))
        return {"title": title, "summary": description, "published": published, "body": body[:20000]}
    except Exception as exc:
        return {"title": "", "summary": "", "published": None, "body": "", "error": str(exc)[:300]}


# ============================================================
# NEWS SCORING
# ============================================================

def news_score(item):

    text = normalize(
        item["title"]
        + " "
        + item.get(
            "summary",
            "",
        )
        + " "
        + item.get(
            "body",
            "",
        )[:3000]
    )

    score = 0

    # Source authority
    if item.get(
        "official"
    ):

        score += 10

    # Indian relevance
    indian_terms = [
        "india",
        "indian",
        "isha",
        "rci",
        "ncahp",
        "aiish",
        "ayjnih",
        "pgimer",
        "aiims",
        "nimhans",
        "government of india",
    ]

    if any(
        normalize(term) in text
        for term in indian_terms
    ):

        score += 7

    # Topic relevance
    score += min(
        10,
        len(
            item.get(
                "topics",
                [],
            )
        ) * 2,
    )

    # High-value development terms
    for term in HIGH_VALUE:

        if normalize(term) in text:

            score += 2

    # Additional weight for clinically actionable material. This favours
    # practice guidance and assessment/intervention updates over generic news.
    clinical_action_terms = [
        "screening protocol", "clinical practice guideline", "practice guideline",
        "diagnostic pathway", "differential diagnosis", "assessment protocol",
        "diagnostic accuracy", "treatment outcome", "therapy outcome",
        "evidence-based practice", "evidence based practice",
        "hearing aid verification", "real ear measurement",
        "auditory rehabilitation", "speech-language intervention",
        "swallowing assessment", "dysphagia management",
        "clinical recommendations", "consensus statement",
    ]
    if any(normalize(term) in text for term in clinical_action_terms):
        score += 7

    # Current article signal
    if item.get(
        "published"
    ):

        age = (
            now_ist()
            -
            item["published"]
        ).days

        if age <= 1:

            score += 8

        elif age <= 3:

            score += 5

        elif age <= 7:

            score += 2

    # Static/consumer penalties
    for term in LOW_VALUE:

        if normalize(term) in text:

            score -= 7

    return score


# ============================================================
# RSS / ATOM FEED DISCOVERY
# ============================================================

def feed_entries_from_content(base_url, content):
    """Return dated RSS/Atom entries without treating feed metadata as HTML links."""
    try:
        soup = BeautifulSoup(content, "xml")
        nodes = soup.find_all("item") or soup.find_all("entry")
        entries = []
        for node in nodes[:500]:
            title_node = node.find("title")
            title = clean_text(title_node.get_text(" ", strip=True)) if title_node else ""
            link_node = node.find("link")
            if not link_node:
                continue
            link = link_node.get("href") or link_node.get_text(" ", strip=True)
            link = urljoin(base_url, clean_text(link))
            if not title or urlparse(link).scheme not in ("http", "https"):
                continue
            date_value = ""
            for tag in ("pubDate", "published", "updated", "date", "dc:date"):
                date_node = node.find(tag)
                if date_node:
                    date_value = date_node.get("datetime") or date_node.get_text(" ", strip=True)
                    if date_value:
                        break
            summary_node = node.find("description") or node.find("summary") or node.find("content:encoded")
            summary = clean_text(summary_node.get_text(" ", strip=True)) if summary_node else ""
            entries.append({
                "title": title,
                "url": link,
                "published": parse_date(date_value) or extract_date(date_value),
                "summary": summary[:1500],
            })
        return entries
    except Exception:
        return []


def discover_news_entries(source_url, html):
    """Prefer RSS/Atom; fall back to article links on the source page."""
    entries = feed_entries_from_content(source_url, html)
    if entries:
        return entries

    soup = BeautifulSoup(html, "html.parser")
    feed_urls = []
    for node in soup.find_all("link", href=True):
        mime = str(node.get("type", "")).lower()
        rel = " ".join(node.get("rel", [])).lower() if isinstance(node.get("rel"), list) else str(node.get("rel", "")).lower()
        if ("rss" in mime or "atom" in mime or "alternate" in rel) and ("rss" in mime or "atom" in mime):
            feed_urls.append(urljoin(source_url, node["href"]))
    for feed_url in list(dict.fromkeys(feed_urls))[:4]:
        try:
            feed_content = fetch(feed_url)
            entries = feed_entries_from_content(feed_url, feed_content)
            if entries:
                return entries
        except Exception:
            continue

    return [
        {"title": title, "url": link, "published": None, "summary": ""}
        for title, link in links_from_page(source_url, html)
    ]


# ============================================================
# SOURCE FOCUS CLASSIFICATION
# ============================================================

def source_focus(name, url=""):
    value = normalize(str(name) + " " + str(url))
    groups = [
        ("Vestibular", ["barany", "vestibular", "dizziness", "balance", "neuropt"]),
        ("Tinnitus", ["tinnitus", "ata.org"]),
        ("Dysphagia & feeding", ["dysphagia", "swallow", "feeding", "iddsi"]),
        ("AAC", ["aac", "augmentative", "alternative communication", "communication matters", "atia"]),
        ("Research & technology", ["pubmed", "clinicaltrials", "nidcd", "nih", "fda", "ieee", "cochrane", "technology", "research"]),
        ("Professional policy", ["rci", "ncahp", "depwd", "gazette", "pib", "ministry", "policy", "advocacy", "notifications"]),
        ("Audiology & hearing", ["audiology", "hearing", "hhtm", "aaa", "bsa", "cochlear", "med-el", "advanced bionics"]),
        ("Speech-language pathology", ["speech", "slp", "asha", "rcslt", "aiish"]),
    ]
    matched = [label for label, terms in groups if any(normalize(term) in value for term in terms)]
    return ", ".join(dict.fromkeys(matched)) or "General ASLP"


# ============================================================
# RESEARCH FUNDING / CALL RELEVANCE
# ============================================================

RESEARCH_CALL_SIGNALS = [
    "call for proposal", "call for research", "research grant",
    "extramural", "funding opportunity", "grant-in-aid", "grant in aid",
    "investigator initiated", "expression of interest", "eoi",
    "research fellowship", "project proposal", "seed grant",
]

ASLP_RESEARCH_AREAS = [
    "audiology", "hearing loss", "hearing impairment", "cochlear implant",
    "speech", "speech-language", "speech language", "language disorder",
    "communication disorder", "communication disorders", "aphasia",
    "dysarthria", "stuttering", "autism", "neurodevelopment",
    "developmental delay", "dysphagia", "swallowing", "feeding disorder",
    "voice disorder", "laryngeal", "vestibular", "balance disorder",
    "vertigo", "tinnitus", "assistive technology", "augmentative",
    "alternative communication", "aac", "rehabilitation", "stroke",
    "traumatic brain injury", "dementia", "parkinson", "neurological",
    "disability", "cognitive", "neurogenic", "sensory impairment",
]

def is_research_call(text):
    value = normalize(text)
    return any(normalize(term) in value for term in RESEARCH_CALL_SIGNALS)

def research_call_relevance(text):
    value = normalize(text)
    matched = [term for term in ASLP_RESEARCH_AREAS if normalize(term) in value]
    return bool(matched), matched[:8]


def research_call_source(source_name, source_url):
    value = normalize(str(source_name) + " " + str(source_url))
    trusted_domains = [
        "icmr.gov.in", "epms.icmr.org.in", "schemes.dhr.gov.in",
        "dhr.gov.in", "anrfonline.in", "serbonline.in", "dst.gov.in",
        "dbtepromis.nic.in", "dbtindia.gov.in", "birac.nic.in",
        "indiascienceandtechnology.gov.in", "gov.in", "nic.in",
    ]
    return any(normalize(domain) in value for domain in trusted_domains)


def extract_call_headline(article_body, fallback):
    if normalize(fallback) not in {"open document", "view", "download", "read more", "click here"}:
        return fallback
    for line in (article_body or "").splitlines():
        line = clean_text(line)
        normalized = normalize(line)
        if len(line) >= 18 and any(term in normalized for term in [
            "call for", "research proposal", "extramural", "grant",
            "funding", "fellowship", "expression of interest",
        ]):
            return line[:240]
    return fallback


# ============================================================
# NEWS COLLECTION
# ============================================================

def collect_news(
    config
):

    candidates = []

    for source in config.get(
        "news_sources",
        [],
    ):

        name = source.get(
            "name",
            "Unknown",
        )

        url = source.get(
            "url",
            "",
        )

        if not url:
            continue

        accepted = 0
        focus = source_focus(name, url)
        specialist_source = any(label in focus for label in [
            "Vestibular", "Tinnitus", "Dysphagia & feeding", "AAC"
        ])
        # Journal RSS feeds should be inspected even when article titles do not
        # contain a specialty keyword; relevant topic tags are assigned after
        # the article abstract/body has been retrieved.
        peer_reviewed_journal_source = (
            "journal rss" in normalize(name)
            or "ear and hearing" in normalize(name)
        )
        specialist_source = specialist_source or peer_reviewed_journal_source
        manufacturer_source = any(term in normalize(name + " " + url) for term in [
            "cochlear.com", "pronews.cochlear", "medel.com", "advancedbionics.com"
        ])

        try:

            html = fetch(
                url
            )

            entries = discover_news_entries(url, html)

            for entry in entries[:700]:
                link_title = entry.get("title", "")
                link_url = entry.get("url", "")
                feed_published = entry.get("published")
                feed_summary = entry.get("summary", "")

                # Cheap first-pass filter
                quick_text = (
                    link_title
                    + " "
                    + link_url
                )

                detected = topics_for(
                    quick_text
                )
                # Specialist and official funding portals may label PDF links
                # only as "Open Document". Inspect those documents to identify
                # the actual call title and ASLP relevance.
                funding_portal = research_call_source(name, url)
                # Manufacturer newsrooms may use model names or product language
                # that does not contain standard audiology keywords in the link title.
                if not detected and not specialist_source and not funding_portal and not manufacturer_source:
                    continue

                if static_resource(
                    link_url,
                    link_title,
                ):

                    continue

                # We deliberately do NOT reject
                # merely because the title contains
                # words like "research" or "clinical".

                article = inspect_article(
                    link_url
                )

                title = (
                    article["title"]
                    or extract_call_headline(article.get("body", ""), link_title)
                    or link_title
                )
                title = extract_call_headline(article.get("body", ""), title)

                summary = article["summary"] or feed_summary

                body = article[
                    "body"
                ]

                combined = (
                    title
                    + " "
                    + summary
                    + " "
                    + body
                )

                # Recruitment notices belong in the dedicated vacancy section.
                normalized_headline = normalize(title + " " + summary)
                job_notice = any(
                    normalize(term) in normalized_headline
                    for term in [
                        "recruitment", "vacancy", "vacancies",
                        "applications invited", "walk in interview",
                        "job opening", "last date to apply",
                    ]
                )
                if job_notice and (
                    has_relevant_role(combined)
                    or has_relevant_qualification(combined)
                ):
                    continue

                detected = topics_for(
                    combined
                )

                # Funding calls are retained only when a central-government
                # funding notice has a clear ASLP/communication/rehabilitation
                # connection, or is a broad investigator-led health grant
                # that can reasonably support multidisciplinary ASLP work.
                call_notice = is_research_call(title + " " + summary + " " + body)
                call_deadline = extract_deadline(title + " " + summary + " " + body) if call_notice else None
                if call_notice and call_deadline and call_deadline < today():
                    continue
                relevant_call, matched_areas = research_call_relevance(title + " " + summary + " " + body)
                broad_health_call = (
                    call_notice
                    and research_call_source(name, url)
                    and any(term in normalize(title + " " + summary + " " + body) for term in [
                        "health research", "biomedical research", "medical research",
                        "allied disciplines", "multidisciplinary", "investigator initiated",
                    ])
                )
                if call_notice and not (relevant_call or broad_health_call):
                    continue
                if call_notice and (relevant_call or broad_health_call):
                    if "Research / AI / Technology" not in detected:
                        detected.append("Research / AI / Technology")

                if not detected:

                    continue

                published = (
                    article["published"]
                    or feed_published
                    or extract_date(title + " " + summary)
                    or (extract_date(body) if call_notice else None)
                )

                if not published:

                    continue

                if published.date() > today():

                    continue

                age = (
                    today()
                    -
                    published.date()
                ).days

                # Ordinary news stays within the rolling 7-day window.
                # A verified research funding call remains eligible while its
                # submission deadline is still open, even if announced earlier.
                active_funding_call = bool(
                    call_notice and call_deadline and call_deadline >= today()
                )
                if age < 0 or (age > NEWS_DAYS and not active_funding_call):

                    continue

                if low_value(
                    title
                    + " "
                    + summary
                ):

                    continue

                item = {
                    "title":
                        title,

                    "url":
                        link_url,

                    "source":
                        name,

                    "official":
                        bool(
                            source.get(
                                "official",
                                False,
                            )
                        ),

                    "topics":
                        detected,

                    "published":
                        published,

                    "summary":
                        summary,

                    "body":
                        body,

                    "content_type":
                        "Research funding call" if call_notice else "News / research update",

                    "research_relevance":
                        (
                            "Direct ASLP-area match: " + ", ".join(matched_areas)
                            if relevant_call
                            else (
                                "Broad biomedical/health research funding; multidisciplinary ASLP participation may be possible subject to scheme eligibility."
                                if broad_health_call
                                else ""
                            )
                        ),

                    "application_deadline":
                        call_deadline,
                }

                item["score"] = news_score(
                    item
                )

                # Strong relevance threshold
                if item["score"] < 14:

                    continue

                item["key"] = hash_key(
                    title
                )

                if was_seen(item["key"]) and not active_funding_call:
                    continue

                candidates.append(
                    item
                )

                accepted += 1

            source_health(
                name,
                True,
                accepted,
                focus=focus,
            )

        except Exception as exc:

            source_health(
                name,
                False,
                0,
                str(exc),
                focus=source_focus(name, url),
            )

    # Deduplicate by canonical URL and near-identical titles.
    clusters = []
    for item in candidates:
        if not item.get("title") or not item.get("url"):
            continue
        parsed = urlparse(item["url"])
        canonical = (parsed.netloc.lower().removeprefix("www."), parsed.path.rstrip("/"))
        normalized_title = normalize(item["title"])
        match = None
        for cluster in clusters:
            rep_item = cluster[0]
            rep_url = urlparse(rep_item["url"])
            rep_canonical = (rep_url.netloc.lower().removeprefix("www."), rep_url.path.rstrip("/"))
            rep_title = normalize(rep_item["title"])
            ratio = difflib.SequenceMatcher(None, normalized_title, rep_title).ratio()
            a, b = set(normalized_title.split()), set(rep_title.split())
            overlap = len(a & b) / max(1, len(a | b))
            if canonical == rep_canonical or ratio >= 0.86 or overlap >= 0.82:
                match = cluster
                break
        if match is None:
            clusters.append([item])
        else:
            match.append(item)

    final = []
    for cluster in clusters:
        cluster.sort(key=lambda x: (x.get("score", 0), bool(x.get("official")), bool(x.get("published"))), reverse=True)
        best = cluster[0]
        best["sources"] = list(dict.fromkeys(item.get("source", "") for item in cluster if item.get("source")))
        final.append(best)
    final.sort(key=lambda x: (x.get("score", 0), x.get("published") or now_ist()), reverse=True)

    # Reserve space for specialist topics so general/high-volume sources do not dominate.
    priority_topics = [
        "Paediatric Audiology", "Adult & Geriatric Audiology",
        "Diagnostic Audiology", "Electrophysiology & Objective Tests",
        "Occupational Hearing & Conservation", "Ototoxicity",
        "CAPD / Auditory Processing", "Hearing Aids & Assistive Listening",
        "Cochlear Implant", "Vestibular", "Tinnitus",
        "Developmental & Neurodevelopmental", "Language & Learning Disorders",
        "Developmental Language", "Speech Sound Disorders", "Stuttering / Fluency",
        "Voice", "Cleft / Craniofacial", "Apraxia / Motor Speech",
        "Dysarthria", "Aphasia", "Neurogenic Communication",
        "Dysphagia / Feeding", "AAC", "Orofacial Myofunctional",
        "Head & Neck", "Cognitive-Communication",
        "Research / AI / Technology", "Professional Policy",
    ]
    selected = []
    selected_keys = set()

    # Keep open research funding calls visible together; unlike ordinary news,
    # these remain actionable until their stated submission deadline.
    active_calls = [
        item for item in final
        if item.get("content_type") == "Research funding call"
        and item.get("application_deadline")
        and item["application_deadline"] >= today()
    ]
    for item in active_calls[:4]:
        key = item.get("key") or hash_key(item.get("url", ""))
        if key not in selected_keys and len(selected) < MAX_NEWS:
            selected.append(item)
            selected_keys.add(key)

    for topic in priority_topics:
        topic_items = [item for item in final if topic in item.get("topics", [])]
        for item in topic_items[:3]:
            key = item.get("key") or hash_key(item.get("url", ""))
            if key not in selected_keys and len(selected) < MAX_NEWS:
                selected.append(item)
                selected_keys.add(key)
    for item in final:
        key = item.get("key") or hash_key(item.get("url", ""))
        if key not in selected_keys and len(selected) < MAX_NEWS:
            selected.append(item)
            selected_keys.add(key)
    selected.sort(key=lambda x: (x.get("score", 0), x.get("published") or now_ist()), reverse=True)
    return selected[:MAX_NEWS]


# ============================================================
# CONFERENCES
# ============================================================

# Known high-priority events are used as seeds.
# The system can also read additional conference
# records supplied in feeds_v7_2_0.yaml.

KNOWN_CONFERENCES = [

    {
        "name": "International Conference on Hearing, Effective Communication and Swallowing (ICHECS 2027)",
        "start": "2027-01-26", "end": "2027-01-27",
        "location": "Online",
        "organizer": "International Conference on Hearing, Effective Communication and Swallowing",
        "url": "https://speechandhearingconference.com/",
        "priority": 98,
    },
    {
        "name": "ISHACON 2027",
        "start": "2027-01-29", "end": "2027-01-31",
        "location": "Vizag Conventions, Visakhapatnam, Andhra Pradesh, India",
        "organizer": "Indian Speech-Language and Hearing Association / APASLPA",
        "url": "https://ishacon2027.com/",
        "priority": 100,
    },
    {
        "name": "WSHA 2027 Annual Convention",
        "start": "2027-02-04", "end": "2027-02-05",
        "location": "The Ingleside Resort, Pewaukee, Wisconsin, USA",
        "organizer": "Wisconsin Speech-Language Pathology and Audiology Association",
        "url": "https://www.wisha.org/events/EventDetails.aspx?id=1115309",
        "priority": 82,
    },
    {
        "name": "3rd Pancyprian Conference on Speech and Language Therapy",
        "start": "2027-02-12", "end": "2027-02-13",
        "location": "European University Cyprus, Nicosia, Cyprus",
        "organizer": "Cyprus Association of Speech and Language Therapists",
        "url": "https://slpconferencecy2027.com/",
        "priority": 84,
    },


    {
        "name":
            "AAA Annual Convention 2027",

        "start":
            "2027-04-07",

        "end":
            "2027-04-10",

        "location":
            "USA",

        "organizer":
            "American Academy of Audiology",

        "url":
            "https://www.audiology.org/",

        "priority":
            90,
    },
]


def verify_conference(
    event
):

    try:

        html = fetch(
            event["url"]
        )

        text = normalize(
            BeautifulSoup(
                html,
                "html.parser",
            ).get_text(
                " ",
                strip=True,
            )
        )

        event_words = [
            word
            for word in normalize(
                event["name"]
            ).split()
            if len(word) > 3
        ]

        matches = sum(
            word in text
            for word in event_words        )

        return matches >= 1

    except Exception:

        return False


def collect_conferences(
    config
):

    all_events = []
    all_events.extend(
        KNOWN_CONFERENCES
    )
    all_events.extend(
        config.get(
            "conferences",
            [],
        )
    )

    unique = {}
    for event in all_events:
        try:

            start = date.fromisoformat(
                event["start"]
            )

        except Exception:

            continue

        days = (
            start
            -
            today()
        ).days

        if days < MIN_CONFERENCE_DAYS or days > MAX_CONFERENCE_DAYS:

            continue


        key = hash_key(
            event["name"]
        )

        event = dict(
            event
        )

        event[
            "days_away"
        ] = days

        unique[key] = event

    events = list(
        unique.values()
    )

    events.sort(
        key=lambda x:
            (
                x.get(
                    "priority",
                    50,
                ),
                -x[
                    "days_away"
                ],
            ),
        reverse=True,
    )

    return events[
        :MAX_CONFERENCES
    ]


# ============================================================
# GOVERNMENT JOBS
# ============================================================

def government_domain(url):
    host = urlparse(url).netloc.lower().split(":")[0]
    return host.endswith((".gov.in", ".nic.in", ".edu.in", ".ac.in")) or host == "gov.in"


def extract_deadline(text):
    patterns = [
        r"(?:last date|last day|closing date|deadline|apply before|applications close|last date for application|last date to apply|submission deadline).{0,220}?(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+20\d{2})",
        r"(?:last date|last day|closing date|deadline|apply before|applications close|last date for application|last date to apply|submission deadline).{0,220}?((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+20\d{2})",
        r"(?:last date|deadline|closing date|last date to apply|submission deadline).{0,180}?(20\d{2}-\d{1,2}-\d{1,2})",
        r"(?:last date|deadline|closing date|last date to apply|submission deadline).{0,180}?(\d{1,2}/\d{1,2}/20\d{2})",
        r"(?:last date|deadline|closing date|last date to apply|submission deadline).{0,180}?(\d{1,2}[.-]\d{1,2}[.-]20\d{2})",
    ]
    for pattern in patterns:
        match = re.search(pattern, text or "", re.I)
        if match:
            parsed = parse_date(match.group(1))
            if parsed:
                return parsed.date()
    return None


def has_relevant_qualification(text):
    normalized = normalize(text)
    return any(normalize(term) in normalized for term in JOB_QUALIFICATION_TERMS)


def has_relevant_role(text):
    normalized = normalize(text)
    return any(normalize(term) in normalized for term in JOB_TERMS)


def job_link_candidate(title, url):
    combined = normalize(str(title) + " " + str(url))
    signals = JOB_TERMS + JOB_QUALIFICATION_TERMS + JOB_SIGNALS + [
        "career", "careers", "jobs", "job opening", "employment",
        "advertisement", "recruitment", "notification", "paramedical",
        "project staff", "technical support", "research assistant",
    ]
    return any(normalize(term) in combined for term in signals)


def genuine_vacancy(title, text):
    title_text = normalize(title)
    combined = normalize(title + " " + text)
    if any(normalize(term) in title_text for term in JOB_EXCLUDE):
        return False
    if not (has_relevant_role(combined) or has_relevant_qualification(combined)):
        return False
    return any(normalize(term) in combined for term in JOB_SIGNALS)


def qualification_evidence(text):
    if not text:
        return ""
    sentences = re.split(r"(?<=[.;])\s+|\n+", text)
    markers = [
        r"\bB.?s*A.?s*S.?s*L.?s*P.?\b", r"\bM.?s*A.?s*S.?s*L.?s*P.?\b",
        r"\bBASLP\b", r"\bMASLP\b",
        r"bachelor.{0,70}(?:audiology|speech.{0,15}language|speech.{0,15}hearing)",
        r"master.{0,70}(?:audiology|speech.{0,15}language|speech.{0,15}hearing)",
        r"M.?s*Sc.?.{0,50}(?:audiology|speech.{0,15}language|speech.{0,15}hearing)",
        r"\bMSc\s+(?:in\s+)?Audiology\b",
        r"\bMSc\s+(?:in\s+)?Speech[ -]Language Pathology\b",
        r"\bM\.?Sc\.?\s+(?:in\s+)?(?:Audiology|Speech[ -]Language Pathology)\b",
    ]
    for sentence in sentences:
        if any(re.search(pattern, sentence, re.I) for pattern in markers):
            cleaned = clean_text(sentence)
            if cleaned:
                return cleaned[:260]
    return ""


def collect_jobs(config):
    jobs = []
    generic_index_titles = {
        "career", "careers", "recruitment", "recruitment notices",
        "vacancy", "vacancies", "current vacancies", "job openings",
        "job opportunities", "employment opportunities", "notifications",
        "recruitment and careers", "career opportunities",
    }

    for source in config.get("job_sources", []):
        name, url = source.get("name", "Unknown"), source.get("url", "")
        if not url:
            continue
        accepted = 0
        try:
            candidate_links = []
            seen_links = set()
            source_links = []
            if source.get("direct_document"):
                candidate_links = [(name, url)]
            else:
                source_links = links_from_page(url, fetch(url))

            def add_candidate(title, link):
                link_text = normalize(str(title) + " " + str(link))
                recruitment_document = any(token in link_text for token in [
                    "recruitment", "paramedical", "notification", "advertisement",
                    "employment notice", "cen", "vacancy", "careers", "jobs",
                    "job opportunities", "recruitment notice",
                ])
                if not job_link_candidate(title, link) and not recruitment_document:
                    return
                parsed = urlparse(link)
                canonical = (parsed.netloc.lower().removeprefix("www."), parsed.path.rstrip("/"))
                if canonical in seen_links:
                    return
                seen_links.add(canonical)
                candidate_links.append((title, link))

            # Crawl one level into official career/recruitment index pages.
            for title, link in source_links[:1200]:
                title_url_text = normalize(str(title) + " " + str(link))
                likely_index = normalize(title) in generic_index_titles or any(
                    token in title_url_text for token in [
                        "recruitment", "career", "vacancy", "notification",
                        "paramedical", "cen", "advertisement", "employment notice",
                        "job opportunity", "current openings",
                    ]
                )
                if likely_index:
                    try:
                        nested = links_from_page(link, fetch(link))
                        for child_title, child_link in nested[:1200]:
                            add_candidate(child_title, child_link)
                    except Exception:
                        continue
                else:
                    add_candidate(title, link)

            for title, link in candidate_links[:220]:
                if not government_domain(link) and not source.get("official", False):
                    continue
                article = inspect_article(link)
                page_title = source.get("job_title") or article.get("title") or clean_text(title)
                body = article.get("body", "")
                configured_details = str(source.get("details", "")) + " " + str(source.get("qualification", ""))
                combined = page_title + " " + title + " " + body + " " + configured_details + " " + name
                if not page_title or not link or not genuine_vacancy(
                    page_title + " " + title,
                    body + " " + configured_details + " " + name,
                ):
                    continue
                if source.get("government_only"):
                    employer_text = normalize(combined)
                    public_employer_terms = [
                        "all india institute of speech and hearing", "aiish",
                        "government of india", "ministry", "aiims", "pgimer",
                        "nimhans", "national institute", "state health society",
                        "district health society", "government of tamil nadu",
                        "chengalpattu district", "national health mission",
                        "ut administration", "government of karnataka",
                        "district health and family welfare society",
                        "government hospital", "govt hospital",
                        "government medical college", "medical college",
                        "government institute", "central institute",
                        "central government", "state government",
                        "state health department", "health department",
                        "directorate of health services", "directorate of medical education",
                        "medical education department", "esic", "employee state insurance",
                        "union territory", "government of punjab", "government of haryana",
                        "government of bihar", "government of karnataka",
                        "government of tamil nadu", "government of maharashtra",
                        "government of kerala", "government of assam",
                    ]
                    if not any(term in employer_text for term in public_employer_terms):
                        continue
                deadline = (
                    date.fromisoformat(source["deadline_override"])
                    if source.get("deadline_override")
                    else (extract_deadline(body) or extract_deadline(combined))
                )
                if not deadline or deadline < today():
                    continue
                if any(normalize(term) in normalize(page_title + " " + title) for term in JOB_EXCLUDE):
                    continue
                if not (has_relevant_role(combined) or has_relevant_qualification(combined)):
                    continue
                employer = "All India Institute of Speech and Hearing (AIISH)" if source.get("government_only") and ("aiish" in normalize(combined) or "all india institute of speech and hearing" in normalize(combined)) else name
                state_sources = (
                    name.startswith("National Health Mission ") and name != "National Health Mission India"
                    or "Medical Services Recruitment Board Tamil Nadu" in name
                    or "West Bengal Health Recruitment Board" in name
                    or "Chengalpattu District" in name
                    or "State Health Society" in name
                )
                level = source.get("level") or ("State" if state_sources else "Central")
                jobs.append({
                    "title": page_title, "institution": employer, "url": link,
                    "deadline": deadline, "qualification": qualification_evidence(body),
                    "source": name, "government_level": level,
                    "location": source.get("location", ""),
                    "details": source.get("details", ""),
                })
                accepted += 1

            source_health("JOB:" + name, True, accepted, focus="Government vacancies")
        except Exception as exc:
            source_health("JOB:" + name, False, 0, str(exc), focus="Government vacancies")

    unique = {}
    for job in jobs:
        parsed = urlparse(job["url"])
        host = parsed.netloc.lower().removeprefix("www.")
        key = hash_key(normalize(job["title"]) + " " + host + " " + job["deadline"].isoformat())
        if key not in unique or (not unique[key].get("qualification") and job.get("qualification")):
            unique[key] = job
    jobs = [
        job for job in unique.values()
        if job.get("title") and job.get("institution") and job.get("url") and job.get("deadline")
    ]
    jobs.sort(key=lambda item: (item["deadline"], item["institution"], item["title"]))
    return jobs


# ============================================================
# PROFESSIONAL IMPACT
# ============================================================

def professional_impact(
    item
):

    text = normalize(
        item["title"]
        + " "
        + item.get(
            "summary",
            "",
        )
    )

    if any(
        word in text
        for word in [
            "cpt",
            "reimbursement",
            "medicare",            "payment",
            "coding",
        ]
    ):

        return (
            "Potential implications for "
            "clinical coding, reimbursement "
            "and service delivery."
        )

    if any(
        word in text
        for word in [
            "guideline",
            "consensus",
            "recommendation",
            "standard",
        ]
    ):

        return (
            "May influence evidence-based "
            "assessment, treatment or "
            "professional practice."
        )

    if any(
        word in text
        for word in [
            "artificial intelligence",
            "machine learning",
            "technology",
            "device",
        ]
    ):

        return (
            "Potential implications for "
            "clinical technology, diagnostics "
            "or rehabilitation."
        )

    if any(
        word in text
        for word in [
            "research",
            "study",
            "clinical trial",
        ]
    ):

        return (
            "Relevant new evidence that may "
            "inform clinical practice or future research."
        )

    return (
        "Potential relevance to clinical "
        "practice, research or professional development."
    )


def evidence_profile(item):
    """Describe the publication/update design without assigning an unsupported evidence grade."""
    text = normalize(
        item.get("title", "") + " " +
        item.get("summary", "") + " " +
        item.get("body", "")[:5000]
    )
    source = normalize(item.get("source", ""))
    if item.get("content_type") == "Research funding call":
        return ("Research funding opportunity", "Funding announcements are not clinical evidence; check scheme eligibility, scope and deadline.")
    if any(term in text for term in ["meta analysis", "systematic review", "systematic literature review"]):
        return ("Systematic review / meta-analysis", "Review the search strategy, included-study quality, heterogeneity and certainty of evidence before applying findings.")
    if any(term in text for term in ["randomized controlled trial", "randomised controlled trial", "randomized clinical trial", "randomised clinical trial", "randomized trial", "randomised trial"]):
        return ("Randomised controlled trial", "Interpret the population, comparator, outcomes, sample size, follow-up and risk of bias; a trial announcement is not the same as published results.")
    if any(term in text for term in ["clinical trial", "trial registration", "phase 1", "phase 2", "phase 3"]):
        return ("Clinical trial / trial announcement", "Check trial status, registration, design and published results; registration or authorisation alone does not establish effectiveness.")
    if any(term in text for term in ["diagnostic accuracy", "sensitivity and specificity", "receiver operating characteristic", "roc curve"]):
        return ("Diagnostic accuracy study", "Check reference standard, patient spectrum, sensitivity, specificity and applicability to the clinical setting.")
    if any(term in text for term in ["cohort study", "case control", "case-control", "cross sectional", "cross-sectional", "longitudinal study", "prospective study", "retrospective study"]):
        return ("Observational study", "Association does not establish causation; consider confounding, selection bias and the population studied.")
    if any(term in text for term in ["clinical practice guideline", "practice guideline", "consensus statement", "position statement", "clinical recommendations", "recommendations for clinical"]):
        return ("Guideline / consensus / position statement", "Check the issuing body's authority, evidence-review method, publication date and local applicability.")
    if any(term in text for term in ["case report", "case series"]):
        return ("Case report / case series", "Useful for clinical signals and hypothesis generation, but not sufficient on its own to establish treatment effectiveness.")
    if item.get("content_type") == "Device / product update" or any(term in text for term in ["product launch", "sound processor", "hearing aid platform", "manufacturer announced", "manufacturer says", "company announced"]):
        return ("Manufacturer / product announcement", "Company-reported information is not independent clinical evidence. Verify regulatory status, local availability and peer-reviewed outcomes.")
    if any(term in text for term in ["approval", "clearance", "regulatory", "fda authoriz", "ce mark"]):
        return ("Regulatory / policy update", "Regulatory clearance or authorisation is jurisdiction- and indication-specific; it is not a comparative clinical effectiveness rating.")
    if any(term in text for term in ["grant", "funding", "fellowship", "call for proposal"]):
        return ("Funding / academic opportunity", "Check eligibility, institutional requirements, funding conditions and closing date.")
    if any(term in text for term in ["study finds", "study reports", "researchers found", "researchers report", "published in", "journal"]):
        return ("Research report (design not confirmed)", "The study design and certainty of evidence were not reliably identifiable from the available summary; consult the original publication.")
    if source in ["pubmed", "cochrane"] or "journal" in source:
        return ("Publication / evidence resource", "Open the original publication to assess study design, methods, limitations and clinical applicability.")
    return ("Professional news / update", "This item is presented as a professional update; no formal evidence grade is assigned.")



def clinical_brief(item):
    """Build a cautious, source-led clinical brief without inventing outcomes."""
    source_text = clean_text(item.get("title", "") + " " + item.get("summary", "") + " " + item.get("body", "")[:5000])
    normalized = normalize(source_text)
    topics = item.get("topics", [])
    population = "Not specified in the available source summary."
    population_patterns = [
        (["newborn", "neonate", "infant"], "Newborns / infants (as described in the source)"),
        (["paediatric", "pediatric", "child", "children", "school-age"], "Children / paediatric population (as described in the source)"),
        (["older adults", "geriatric", "age-related", "presbycusis"], "Older adults / geriatric population (as described in the source)"),
        (["adult", "adults"], "Adults (as described in the source)"),
        (["caregiver", "parent-mediated"], "Children and/or caregivers (confirm exact population in the original source)"),
    ]
    for terms, label in population_patterns:
        if any(term in normalized for term in terms):
            population = label
            break
    content_type = item.get("content_type", "Professional update")
    if content_type == "Device / product update":
        key_update = item.get("summary") or "The source announces a product or technology development."
        practice = "For counselling or device selection, confirm local regulatory status, availability, candidacy criteria, compatibility, independent clinical outcomes and service requirements. Manufacturer claims are not comparative evidence."
    elif content_type == "Research funding call":
        key_update = item.get("summary") or "The source describes a research funding opportunity."
        practice = "This is a research opportunity, not evidence for a clinical intervention. Check eligibility, methodology requirements, funding conditions and deadline."
    else:
        key_update = item.get("summary") or "Consult the original source for reported findings and recommendations."
        practice = item.get("research_relevance") or professional_impact(item)
        practice += " Confirm the population, setting, assessment methods, intervention details and outcome measures in the original publication before applying the information."
    evidence_type, evidence_note = evidence_profile(item)
    return {
        "patientPopulation": population,
        "clinicalFocus": ", ".join(topics[:5]) if topics else "Review the original source to confirm the clinical specialty.",
        "keyUpdate": key_update,
        "practiceConsiderations": practice,
        "limitations": evidence_note,
        "evidenceType": evidence_type,
    }


# ============================================================
# FORMAT
# ============================================================

def concise_news_summary(item):
    summary = clean_text(item.get("summary", ""))
    generic = [
        "stay up-to-date", "latest news", "get informed", "consult the original source",
        "consult original source", "not specified in the available source",
        "source for reported findings", "latest updates", "news about",
    ]
    normalized = normalize(summary)
    if not summary or len(summary) < 45 or any(term in normalized for term in generic):
        return ""
    sentence = re.split(r"(?<=[.!?])\s+", summary)[0].strip()
    if len(sentence) > 240:
        sentence = sentence[:237].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."
    return sentence


def format_news(news):
    generic_titles = [
        "hearing aid news", "information for audiologists", "privacy policy",
        "about us", "latest news", "news and events",
    ]
    items = [
        item for item in news
        if item.get("title") and item.get("url") and item.get("source")
        and not any(term in normalize(item.get("title", "")) for term in generic_titles)
    ][:10]
    if not items:
        return ""
    lines = ["CLINICAL, RESEARCH & PROFESSIONAL UPDATES", ""]
    for index, item in enumerate(items, 1):
        lines.append(f"{index}. {clean_text(item['title'])}")
        metadata = " | ".join(part for part in [
            clean_text(item.get("source", "")),
            ", ".join(clean_text(topic) for topic in item.get("topics", [])[:2] if topic),
            item["published"].strftime("%d %b %Y") if item.get("published") else "",
        ] if part)
        if metadata:
            lines.append(metadata)
        summary = concise_news_summary(item)
        if summary:
            lines.append(summary)
        lines.append("Read more: " + item["url"])
        lines.append("")
    return "\n".join(lines).rstrip()


def format_conferences(conferences):
    items = [
        event for event in conferences
        if event.get("name") and event.get("url") and event.get("start")
        and event.get("end") and event.get("location")
    ]
    if not items:
        return ""
    lines = ["UPCOMING CONFERENCES & PROFESSIONAL EVENTS", ""]
    for index, event in enumerate(items, 1):
        lines.extend([
            f"{index}. {event['name']} | {event['start']} to {event['end']}",
            clean_text(event["location"]),
            "Details / registration: " + event["url"],
            "",
        ])
    return "\n".join(lines).rstrip()


def format_jobs(jobs):
    items = [
        job for job in jobs
        if job.get("title") and job.get("institution") and job.get("url")
        and job.get("deadline") and job["deadline"] >= today()
    ]
    if not items:
        return ""
    lines = ["OPEN GOVERNMENT / PUBLIC-SECTOR JOBS (INDIA)", ""]
    for index, job in enumerate(items, 1):
        remaining = (job["deadline"] - today()).days
        lines.append(f"{index}. {clean_text(job['title'])}")
        place = " | ".join(part for part in [
            clean_text(job.get("institution", "")),
            clean_text(job.get("location", "")),
        ] if part)
        if place:
            lines.append(place)
        details = clean_text(job.get("details", ""))
        if details:
            if len(details) > 260:
                details = details[:257].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."
            lines.append(details)
        lines.append(
            f"Deadline: {job['deadline'].strftime('%d %b %Y')} "
            f"({remaining} day{'s' if remaining != 1 else ''} left)"
        )
        lines.append("Official notice: " + job["url"])
        lines.append("")
    return "\n".join(lines).rstrip()


def source_health_report():
    con = sqlite3.connect(DATABASE)
    try:
        if RUN_STARTED_AT:
            rows = con.execute(
                """
                SELECT source, checked_at, ok, count, error, focus
                FROM source_health
                WHERE checked_at >= ?
                ORDER BY source
                """,
                (RUN_STARTED_AT,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT source, checked_at, ok, count, error, focus FROM source_health ORDER BY source"
            ).fetchall()
    finally:
        con.close()

    sources = []
    for source, checked_at, ok, count, error, focus in rows:
        kind = "jobs" if str(source).startswith("JOB:") else "news"
        sources.append({
            "name": str(source).removeprefix("JOB:"),
            "type": kind,
            "checkedAt": checked_at,
            "available": bool(ok),
            "itemsFound": int(count or 0),
            "error": (error or "")[:300],
            "focus": focus or "General ASLP",
        })
    news = [x for x in sources if x["type"] == "news"]
    jobs = [x for x in sources if x["type"] == "jobs"]
    return {
        "checked": len(sources),
        "available": sum(1 for x in sources if x["available"]),
        "unavailable": sum(1 for x in sources if not x["available"]),
        "news": {"checked": len(news), "available": sum(1 for x in news if x["available"])},
        "jobs": {"checked": len(jobs), "available": sum(1 for x in jobs if x["available"])},
        "sources": sources,
    }


def health_summary():
    report = source_health_report()
    summary = (
        f"News sources: {report['news']['available']}/{report['news']['checked']} available; "
        f"government vacancy sources: {report['jobs']['available']}/{report['jobs']['checked']} available "
        f"in this run."
    )
    news_sources = [item for item in report["sources"] if item["type"] == "news"]
    failed_news = [item for item in news_sources if not item["available"]]
    if news_sources and not report["news"]["available"]:
        summary += (
            "\nWARNING: No monitored news source was reachable. "
            "This is a source-access failure, not evidence that no relevant news exists. "
            "The previous populated digest is retained and must be treated as unverified."
        )
    elif failed_news:
        summary += f"\nUnavailable news sources: {len(failed_news)}."
    if failed_news:
        summary += "\nSource diagnostics (first 8 failures):"
        for item in failed_news[:8]:
            detail = item.get("error") or "No error detail returned."
            summary += f"\n- {item['name']}: {detail[:220]}"
    return summary


# ============================================================
# TELEGRAM
# ============================================================

def send_telegram(
    message
):

    token = os.getenv(
        "TELEGRAM_BOT_TOKEN"
    )

    chat_id = os.getenv(
        "TELEGRAM_CHAT_ID"
    )

    if not token or not chat_id:

        print(
            "Telegram secrets unavailable."
        )

        return

    # Telegram rejects messages longer than 4096 characters. Split long
    # digests into safe chunks so that Telegram cannot block email delivery.
    endpoint = (
        "https://api.telegram.org/"
        f"bot{token}/sendMessage"
    )
    max_chars = 3800
    chunks = []
    remaining = str(message)
    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break
        split_at = remaining.rfind("\\n", 0, max_chars)
        if split_at < max_chars // 2:
            split_at = max_chars
        chunks.append(remaining[:split_at])
        remaining = remaining[split_at:].lstrip()

    for chunk in chunks:
        response = requests.post(
            endpoint,
            json={
                "chat_id": chat_id,
                "text": chunk,
                "disable_web_page_preview": True,
            },
            timeout=25,
        )
        response.raise_for_status()
    print(f"Telegram alert delivered successfully in {len(chunks)} message(s).")


# ============================================================
# MAIN
# ============================================================

def main():

    print(
        "Starting ISHA Professional "
        "Intelligence V7.2.0..."
    )

    init_database()
    global RUN_STARTED_AT
    RUN_STARTED_AT = now_ist().isoformat()

    if not CONFIG_FILE.exists():

        raise FileNotFoundError(
            (
                "Missing configuration: "
                f"{CONFIG_FILE}"
            )
        )

    config = yaml.safe_load(
        CONFIG_FILE.read_text(            encoding="utf-8"
        )
    ) or {}
    print(
        "Collecting clinical/research/policy "        "information..."
    )

    news = collect_news(
        config    )

    print(        f"News retained: {len(news)}"
    )

    print(
        "Checking conferences..."
    )

    conferences = collect_conferences(
        config
    )

    print(
        f"Conferences retained: "
        f"{len(conferences)}"
    )

    print(
        "Checking government vacancies..."
    )
    jobs = collect_jobs(
        config
    )

    print(
        f"Jobs retained: {len(jobs)}"
    )

    message = "\n\n".join(
        part for part in [
            "SPEECH, LANGUAGE, HEARING & COMMUNICATION",
            "DAILY PROFESSIONAL INTELLIGENCE",
            f"Date: {today().strftime('%d %B %Y')} | {now_ist().strftime('%I:%M %p')} IST",
            format_news(news),
            format_conferences(conferences),
            format_jobs(jobs),
        ] if part.strip()
    )

    # Publish structured data for the ASLP-News dashboard.
    health = source_health_report()
    public_news = [{
        "title": item.get("title", ""),
        "url": item.get("url", ""),
        "source": item.get("source", ""),
        "sources": item.get("sources", []),
        "official": bool(item.get("official")),
        "topics": item.get("topics", []),
        "published": item["published"].isoformat() if item.get("published") else "",
        "summary": item.get("summary", ""),
        "professionalRelevance": (
            item.get("research_relevance")
            or professional_impact(item)
        ),
        "contentType": item.get("content_type", "News / research update"),
        "evidenceType": evidence_profile(item)[0],
        "evidenceNote": evidence_profile(item)[1],
        "clinicalBrief": clinical_brief(item),
        "applicationDeadline": item["application_deadline"].isoformat() if item.get("application_deadline") else "",
        "region": "India" if any(token in (str(item.get("source", "")) + " " + str(item.get("url", ""))).lower() for token in ("isha", "aiish", "rci", "ncahp", "gov.in", "nic.in", "india")) else "International",
        "score": item.get("score", 0),
    } for item in news]
    digest_data = {
        "schemaVersion": "1.0",
        "date": today().isoformat(),
        "updatedAt": now_ist().isoformat(),
        "windowDays": NEWS_DAYS,
        "conferenceWindowDays": MAX_CONFERENCE_DAYS,
        "news": public_news,
        "conferences": conferences,
        "jobs": [{
            **job,
            "deadline": job["deadline"].isoformat() if job.get("deadline") else "",
            "governmentLevel": job.get("government_level", "Central"),
        } for job in jobs],
        "sourceHealth": health,
        "editorialNote": (
            "SOURCE ACCESS FAILURE: no monitored news source was reachable in this run. "
            "The previous populated digest is retained for reference and must not be interpreted as current or complete. "
            "Always verify original sources."
            if health.get("news", {}).get("checked", 0) and not health.get("news", {}).get("available", 0)
            else "Only dated, relevant and non-duplicate updates are included. Vacancies are listed only while their application deadline is open. Always verify the original notice."
        ),
    }
    digest_path = DATA_DIR / "latest_digest.json"
    if not public_news and digest_path.exists():
        # Never replace a populated public digest with an empty scan.
        # Retain the last verified news while publishing current source-health
        # information and refreshed conference/job data.
        try:
            previous_digest = json.loads(digest_path.read_text(encoding="utf-8"))
            previous_news = previous_digest.get("news", [])
            if previous_news:
                digest_data["news"] = previous_news
                digest_data["editorialNote"] = (
                    "No current news items were verified in this run. "
                    + (
                        "No monitored news source was reachable; this is a source-access failure, not evidence that no relevant news exists. "
                        if health.get("news", {}).get("checked", 0) and not health.get("news", {}).get("available", 0)
                        else "Reachable sources returned no qualifying new items in this run. "
                    )
                    + f"The last populated digest ({len(previous_news)} items) is retained for reference and must not be treated as a current, complete news feed. "
                    "Always verify original sources."
                )
                print(f"WARNING: Empty news scan; retaining {len(previous_news)} previously verified news items.")
        except Exception as exc:
            print(f"WARNING: Could not read previous digest for empty-scan protection: {exc}")
    digest_path.write_text(
        json.dumps(digest_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Save complete alert
    alert_file = (
        AUDIT_DIR
        /
        (
            "alert_"
            + today().isoformat()
            + "_v7_2_0.txt"
        )
    )

    alert_file.write_text(
        message,
        encoding="utf-8",
    )

    # Remember reported items
    for item in news:

        remember(
            item["key"],
            "news",
            item["title"],
            item["url"],
        )

    for event in conferences:

        remember(
            hash_key(
                event["name"]
            ),
            "conference",
            event["name"],
            event["url"],
        )

    for job in jobs:

        remember(
            hash_key(
                job["title"]
                + " "
                + job["institution"]
            ),
            "job",
            job["title"],
            job["url"],
        )

    print("")
    print("=" * 70)
    print(message)
    print("=" * 70)

    # Telegram is optional. Its failure must never prevent the email
    # broadcast or saving the generated alert/audit.
    try:
        send_telegram(message)
    except Exception as exc:
        print(f"Telegram delivery failed (email delivery will continue): {exc}")


if __name__ == "__main__":

    main()