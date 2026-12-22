"""Bidirectional Hindi <-> English Civic Translator for GovConnect Phase 9.2.

Provides two-tier translation:
1. Live free public translation via Google Translate GTX endpoint (with strict timeout & LRU cache).
2. Deterministic offline Indian Government & Civic Glossary fallback (100% offline/test-safe).
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
from functools import lru_cache
from typing import Any, Literal

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
LATIN_RE = re.compile(r"[A-Za-z]")

# Curated Indian Government, PESB, DoPT, CAG, RBI, Parliament, Supreme Court & Tender Glossary
# Ordered longest-phrase-first for accurate deterministic replacement.
HI_TO_EN_GLOSSARY: tuple[tuple[str, str], ...] = (
    ("अध्यक्ष एवं प्रबंध निदेशक", "Chairman & Managing Director (CMD)"),
    ("प्रबंध निदेशक", "Managing Director"),
    ("निदेशक (मानव संसाधन/कार्मिक/औद्योगिक संबंध)", "Director (HR / Personnel / Industrial Relations)"),
    ("निदेशक (मानव संसाधन/कार्मिक)", "Director (HR / Personnel)"),
    ("निदेशक (मानव संसाधन)", "Director (Human Resources)"),
    ("निदेशक (वित्त)", "Director (Finance)"),
    ("निदेशक (तकनीकी)", "Director (Technical)"),
    ("निदेशक (परिचालन)", "Director (Operations)"),
    ("निदेशक (विपणन)", "Director (Marketing)"),
    ("निदेशक (परियोजनाएं)", "Director (Projects)"),
    ("निदेशक (वाणिज्यिक)", "Director (Commercial)"),
    ("लोक उद्यम चयन बोर्ड", "Public Enterprises Selection Board (PESB)"),
    ("कार्मिक एवं प्रशिक्षण विभाग", "Department of Personnel and Training (DoPT)"),
    ("नियंत्रक एवं महालेखा परीक्षक", "Comptroller and Auditor General (CAG)"),
    ("भारतीय रिजर्व बैंक", "Reserve Bank of India (RBI)"),
    ("सर्वोच्च न्यायालय", "Supreme Court of India"),
    ("भारत का राजपत्र", "Gazette of India"),
    ("मंत्रिमंडल की नियुक्ति समिति", "Appointments Committee of the Cabinet (ACC)"),
    ("केंद्रीय मंत्रिमंडल", "Union Cabinet"),
    ("अनुसूची उन्नयन के परिणामस्वरूप", "consequent upon schedule upgradation"),
    ("बोर्ड स्तर के अधिकारियों", "Board-level executives"),
    ("बोर्ड स्तर के पदों हेतु", "for Board-level posts"),
    ("वेतनमान के उन्नयन", "upgradation of pay scale"),
    ("सतर्कता प्रोफाइल", "vigilance profile"),
    ("आंतरिक बैठक में लिए गए निर्णय", "decisions taken in the internal meeting"),
    ("अनुभव संबंधी विवरण", "experience-related details"),
    ("आवेदन करने वाले अधिकारियों", "officers applying"),
    ("दिशानिर्देश दिनांक", "Guidelines dated"),
    ("से संबंधित दिशानिर्देश", "Guidelines regarding"),
    ("से संबंधित", "regarding"),
    ("के संबंध में", "regarding"),
    ("दिशानिर्देश", "Guidelines"),
    ("दिनांक", "dated"),
    ("विज्ञापन रिक्तियां", "Advertised Vacancies"),
    ("रिक्तियां संग्रह", "Vacancies Archive"),
    ("सिफ़ारिश संग्रह", "Recommendations Archive"),
    ("सिफारिश", "Recommendation"),
    ("अधिसूचना", "Notification"),
    ("कार्यालय ज्ञापन", "Office Memorandum"),
    ("परिपत्र", "Circular"),
    ("आदेश", "Order"),
    ("विधेयक", "Bill"),
    ("अधिनियम", "Act"),
    ("संसद", "Parliament"),
    ("लोकसभा", "Lok Sabha"),
    ("राज्यसभा", "Rajya Sabha"),
    ("निविदा", "Tender"),
    ("परियोजना", "Project"),
    ("मंत्रालय", "Ministry"),
    ("विभाग", "Department"),
    ("सीपीएसई", "CPSE"),
    ("निदेशक", "Director"),
    ("अध्यक्ष", "Chairman"),
    ("सचिव", "Secretary"),
    ("संयुक्त सचिव", "Joint Secretary"),
    ("लाख करोड़", "Lakh Crore"),
    ("करोड़", "Crore"),
    ("लाख", "Lakh"),
    ("रुपये", "Rupees"),
    ("बजट", "Budget"),
    ("नियुक्ति", "Appointment"),
    ("स्थानांतरण", "Transfer"),
    ("पदस्थापना", "Posting"),
    ("चयन", "Selection"),
    ("अंतिम तिथि", "Last Date"),
    ("उपलब्ध कराने", "for providing"),
    ("की", "of"),
    ("के", "of"),
    ("का", "of"),
    ("में", "in"),
    ("हेतु", "for"),
    ("एवं", "and"),
    ("और", "and"),
)

EN_TO_HI_GLOSSARY: tuple[tuple[str, str], ...] = (
    ("Public Enterprises Selection Board (PESB)", "लोक उद्यम चयन बोर्ड (PESB)"),
    ("Department of Personnel and Training (DoPT)", "कार्मिक एवं प्रशिक्षण विभाग (DoPT)"),
    ("Comptroller and Auditor General of India", "भारत के नियंत्रक एवं महालेखा परीक्षक (CAG)"),
    ("Reserve Bank of India", "भारतीय रिजर्व बैंक (RBI)"),
    ("Press Information Bureau", "पत्र सूचना कार्यालय (PIB)"),
    ("Supreme Court of India", "भारत का सर्वोच्च न्यायालय"),
    ("Gazette of India", "भारत का राजपत्र"),
    ("Chairman and Managing Director", "अध्यक्ष एवं प्रबंध निदेशक"),
    ("Chairman & Managing Director", "अध्यक्ष एवं प्रबंध निदेशक"),
    ("Managing Director", "प्रबंध निदेशक"),
    ("Director (Finance)", "निदेशक (वित्त)"),
    ("Director (HR)", "निदेशक (मानव संसाधन)"),
    ("Director (Technical)", "निदेशक (तकनीकी)"),
    ("Director (Operations)", "निदेशक (परिचालन)"),
    ("Union Cabinet", "केंद्रीय मंत्रिमंडल"),
    ("Cabinet approves", "मंत्रिमंडल ने स्वीकृति दी"),
    ("Performance Audit Report", "निष्पादन लेखापरीक्षा रिपोर्ट"),
    ("Compliance Audit Report", "अनुपालन लेखापरीक्षा रिपोर्ट"),
    ("Audit Report", "लेखापरीक्षा रिपोर्ट"),
    ("Government of India", "भारत सरकार"),
    ("Dated Securities", "दिनांकित प्रतिभूतियाँ"),
    ("Treasury Bills", "ट्रेजरी बिल"),
    ("State Development Loans", "राज्य विकास ऋण"),
    ("Auction of", "की नीलामी:"),
    ("Office Memorandum", "कार्यालय ज्ञापन"),
    ("Press Release", "प्रेस विज्ञप्ति"),
    ("Parliament Bill", "संसदीय विधेयक"),
    ("Lok Sabha", "लोकसभा"),
    ("Rajya Sabha", "राज्यसभा"),
    ("Parliament", "संसद"),
    ("Ministry of", "मंत्रालय —"),
    ("Department of", "विभाग —"),
    ("Notification", "अधिसूचना"),
    ("Guidelines", "दिशानिर्देश"),
    ("Circular", "परिपत्र"),
    ("Selection", "चयन"),
    ("Recommendation", "सिफारिश"),
    ("Appointment", "नियुक्ति"),
    ("Vacancy", "रिक्ति"),
    ("Tender", "निविदा"),
    ("Project", "परियोजना"),
    ("Bill", "विधेयक"),
    ("Act", "अधिनियम"),
    ("lakh crore", "लाख करोड़"),
    ("crore", "करोड़"),
    ("lakh", "लाख"),
)


def detect_script_language(text: str | None) -> Literal["hi", "en"]:
    """Detect whether text is predominantly Hindi (Devanagari) or English (Latin)."""
    if not text:
        return "en"
    dev_count = len(DEVANAGARI_RE.findall(text))
    if dev_count == 0:
        return "en"
    lat_count = len(LATIN_RE.findall(text))
    total = dev_count + lat_count
    if total == 0:
        return "en"
    return "hi" if (dev_count / total) >= 0.15 else "en"


def _glossary_translate(text: str, source_lang: Literal["hi", "en"], target_lang: Literal["hi", "en"]) -> str:
    """Deterministic Indian civic glossary translation fallback (offline-safe)."""
    if not text or source_lang == target_lang:
        return text

    out = text
    if source_lang == "hi" and target_lang == "en":
        for hi_term, en_term in HI_TO_EN_GLOSSARY:
            if hi_term in out:
                out = out.replace(hi_term, f" {en_term} ")
        out = re.sub(r"\s+", " ", out).strip()
        return out

    if source_lang == "en" and target_lang == "hi":
        for en_term, hi_term in EN_TO_HI_GLOSSARY:
            out = re.sub(re.escape(en_term), hi_term, out, flags=re.IGNORECASE)
        out = re.sub(r"\s+", " ", out).strip()
        return out

    return out


@lru_cache(maxsize=512)
def _fetch_live_gtx_translation(text: str, source_lang: str, target_lang: str) -> str | None:
    """Call public Google Translate GTX endpoint with short timeout; returns None on error."""
    if os.getenv("GOVCONNECT_OFFLINE_TRANSLATE", "").strip() in ("1", "true", "yes"):
        return None
    snippet = text.strip()[:1200]
    if not snippet:
        return ""
    params = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": source_lang,
            "tl": target_lang,
            "dt": "t",
            "q": snippet,
        }
    )
    url = f"https://translate.googleapis.com/translate_a/single?{params}"
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
    }
    try:
        import httpx

        with httpx.Client(timeout=3.5, follow_redirects=True) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code != 200:
                return None
            data = resp.json()
    except Exception:
        return None

    try:
        if isinstance(data, list) and data and isinstance(data[0], list):
            parts = [str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0]]
            joined = "".join(parts).strip()
            return joined or None
    except (TypeError, IndexError, ValueError, json.JSONDecodeError):
        return None
    return None


def translate_text(
    text: str,
    target_lang: Literal["en", "hi"],
    *,
    source_lang: Literal["en", "hi"] | None = None,
    allow_live: bool = True,
) -> dict[str, Any]:
    """Translate text between Hindi and English with live GTX + offline civic glossary fallback."""
    cleaned = (text or "").strip()
    detected = source_lang or detect_script_language(cleaned)
    if not cleaned or detected == target_lang:
        return {
            "source_lang": detected,
            "target_lang": target_lang,
            "translated_text": cleaned,
            "mode": "NATIVE",
        }

    if allow_live:
        live = _fetch_live_gtx_translation(cleaned, detected, target_lang)
        if live:
            return {
                "source_lang": detected,
                "target_lang": target_lang,
                "translated_text": live,
                "mode": "LIVE_TRANSLATE",
            }

    fallback = _glossary_translate(cleaned, detected, target_lang)
    return {
        "source_lang": detected,
        "target_lang": target_lang,
        "translated_text": fallback,
        "mode": "GLOSSARY_FALLBACK",
    }


def build_bilingual_metadata(
    title: str,
    summary: str | None,
    *,
    allow_live_hi_to_en: bool = True,
    allow_live_en_to_hi: bool = False,
) -> dict[str, Any]:
    """Build bilingual metadata fields for a scraped civic signal.

    By default, Hindi sources are translated live to English during ingest so English feeds
    immediately render clean English, while English sources get fast glossary Hindi on ingest
    and can be upgraded to full neural Hindi on-demand via POST /api/v1/scrapers/translate.
    """
    src_lang = detect_script_language(f"{title} {summary or ''}")

    if src_lang == "hi":
        t_en_res = translate_text(title, "en", source_lang="hi", allow_live=allow_live_hi_to_en)
        s_en_res = (
            translate_text(summary, "en", source_lang="hi", allow_live=allow_live_hi_to_en)
            if summary
            else {"translated_text": None, "mode": "NATIVE"}
        )
        return {
            "source_lang": "hi",
            "title_hi": title,
            "summary_hi": summary,
            "title_en": t_en_res["translated_text"],
            "summary_en": s_en_res["translated_text"],
            "translation_mode": t_en_res["mode"],
        }

    t_hi_res = translate_text(title, "hi", source_lang="en", allow_live=allow_live_en_to_hi)
    s_hi_res = (
        translate_text(summary, "hi", source_lang="en", allow_live=allow_live_en_to_hi)
        if summary
        else {"translated_text": None, "mode": "NATIVE"}
    )
    return {
        "source_lang": "en",
        "title_en": title,
        "summary_en": summary,
        "title_hi": t_hi_res["translated_text"],
        "summary_hi": s_hi_res["translated_text"],
        "translation_mode": t_hi_res["mode"],
    }
