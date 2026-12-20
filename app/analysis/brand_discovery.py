
import os
import json
import re
import requests

from urllib.parse import urlparse

from app import db
from app.models import ProtectedMaterial


TAVILY_SEARCH_URL = "https://api.tavily.com/search"

GENERIC_WORDS = {
    "sale", "welcome", "open", "closed", "hotel",
    "restaurant", "coffee", "tea", "food", "fresh",
    "quality", "best", "original", "official",
    "limited", "company", "products", "services",
    "store", "shop", "menu", "contact", "since",
    "new", "free", "offer", "offers", "discount",
    "super", "market", "established", "copyright",
    "reserved", "www", "com", "in"
}


def normalize_brand_name(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


# ==========================================
# EXTRACT BRAND CANDIDATES
# ==========================================

def extract_brand_candidates(ocr_results):

    candidates = set()

    for result in ocr_results or []:

        if not result.get("ocr_success"):
            continue

        extracted_text = result.get("extracted_text", "")

        for line in extracted_text.splitlines():

            candidate = re.sub(
                r"[^a-zA-Z0-9&.' -]",
                " ",
                line
            )

            candidate = re.sub(
                r"\s+",
                " ",
                candidate
            ).strip(" .-'")

            if not candidate:
                continue

            words = candidate.split()

            if len(candidate) < 3 or len(candidate) > 40:
                continue

            if len(words) > 4:
                continue

            normalized = normalize_brand_name(candidate)

            if len(normalized) < 3:
                continue

            if len(words) == 1 and normalized in GENERIC_WORDS:
                continue

            if all(
                normalize_brand_name(word) in GENERIC_WORDS
                for word in words
            ):
                continue

            if not any(char.isalpha() for char in candidate):
                continue

            candidates.add(candidate)

    return sorted(candidates)


# ==========================================
# ONLINE BRAND SEARCH
# ==========================================

def search_brand_online(brand_name):

    if not brand_name or not isinstance(brand_name, str):
        return {
            "success": False,
            "message": "Invalid brand name.",
            "results": []
        }

    brand_name = brand_name.strip()

    if len(brand_name) < 3:
        return {
            "success": False,
            "message": "Brand name is too short.",
            "results": []
        }

    api_key = os.getenv("TAVILY_API_KEY")

    if not api_key:
        return {
            "success": False,
            "message": "TAVILY_API_KEY is missing.",
            "results": []
        }

    query = f'"{brand_name}" official brand company India'

    payload = {
        "api_key": api_key,
        "query": query,
        "search_depth": "advanced",
        "max_results": 5,
        "include_answer": False
    }

    try:

        response = requests.post(
            TAVILY_SEARCH_URL,
            json=payload,
            timeout=20
        )

        response.raise_for_status()

        data = response.json()

        results = []

        for item in data.get("results", []):

            url = item.get("url", "")
            parsed_url = urlparse(url)

            if parsed_url.scheme not in ("http", "https"):
                continue

            if not parsed_url.netloc:
                continue

            results.append({
                "title": item.get("title", ""),
                "url": url,
                "content": item.get("content", "")
            })

        return {
            "success": True,
            "query": query,
            "results": results
        }

    except requests.RequestException:

        return {
            "success": False,
            "message": "Unable to connect to web search.",
            "results": []
        }

    except ValueError:

        return {
            "success": False,
            "message": "Invalid search response.",
            "results": []
        }


# ==========================================
# CHECK EXISTING BRAND
# ==========================================

def find_existing_brand(brand_name):

    normalized_name = normalize_brand_name(brand_name)

    existing_brands = ProtectedMaterial.query.filter_by(
        media_type="trademark"
    ).all()

    for brand in existing_brands:

        if normalize_brand_name(brand.label) == normalized_name:
            return brand

        terms = re.split(
            r"[,;\n|]",
            brand.registered_terms or ""
        )

        for term in terms:

            if normalize_brand_name(term) == normalized_name:
                return brand

    return None


# ==========================================
# FILTER RELEVANT SEARCH RESULTS
# ==========================================

def filter_relevant_results(brand_name, results):

    normalized_name = normalize_brand_name(brand_name)

    relevant_results = []

    for item in results:

        title = item.get("title", "")
        content = item.get("content", "")

        combined_text = title + " " + content

        normalized_content = normalize_brand_name(
            combined_text
        )

        # Require the complete normalized brand name.
        if normalized_name not in normalized_content:
            continue

        # Reject results with almost no descriptive information.
        if len(content.strip()) < 80:
            continue

        relevant_results.append(item)

    return relevant_results


# ==========================================
# DISCOVER AND SAVE BRAND
# ==========================================

def discover_and_save_brand(brand_name):

    brand_name = str(brand_name).strip()

    if not brand_name:

        return {
            "success": False,
            "status": "INVALID_NAME",
            "brand": brand_name
        }

    try:

        existing_brand = find_existing_brand(brand_name)

        if existing_brand:

            return {
                "success": True,
                "status": "ALREADY_EXISTS",
                "brand": existing_brand.label,
                "reference_status": existing_brand.reference_status,
                "message": "Brand already exists in registry."
            }

        search_result = search_brand_online(brand_name)

        if not search_result["success"]:

            return {
                "success": False,
                "status": "SEARCH_FAILED",
                "brand": brand_name,
                "message": search_result.get("message")
            }

        results = search_result.get("results", [])

        relevant_results = filter_relevant_results(
            brand_name,
            results
        )

        if not relevant_results:

            return {
                "success": False,
                "status": "INSUFFICIENT_EVIDENCE",
                "brand": brand_name,
                "message": "No sufficiently relevant online information found."
            }

        # Store only the relevant source URLs.
        source_urls = list(dict.fromkeys(
            item["url"] for item in relevant_results
        ))[:3]

        # Store concise source descriptions.
        descriptions = []

        for item in relevant_results[:3]:

            title = item.get("title", "").strip()
            content = item.get("content", "").strip()

            if title or content:

                descriptions.append(
                    f"Source: {title}\n{content[:500]}"
                )

        description = "\n\n".join(descriptions)[:2000]

        new_brand = ProtectedMaterial(
            label=brand_name,
            media_type="trademark",
            registered_terms=brand_name,
            category="Uncategorized",
            reference_status="UNVERIFIED",
            description=description,
            source_urls=json.dumps(
                source_urls,
                ensure_ascii=False
            ),
            discovery_query=search_result["query"][:255]
        )

        db.session.add(new_brand)
        db.session.commit()

        return {
            "success": True,
            "status": "NEW_BRAND_ADDED",
            "brand": brand_name,
            "reference_status": "UNVERIFIED",
            "source_urls": source_urls,
            "message": "Brand added as unverified. Trademark ownership has not been established."
        }

    except Exception:

        db.session.rollback()

        return {
            "success": False,
            "status": "DATABASE_ERROR",
            "brand": brand_name,
            "message": "Unable to save brand to database."
        }
