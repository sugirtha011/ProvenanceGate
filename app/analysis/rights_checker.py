
from io import BytesIO
import re
import unicodedata

import imagehash
from PIL import Image, UnidentifiedImageError

from app.models import ProtectedMaterial


# --------------------------------------------------
# PERCEPTUAL HASH
# --------------------------------------------------

def calculate_perceptual_hash(file_data):
    try:
        image = Image.open(BytesIO(file_data)).convert("RGB")
        return str(imagehash.phash(image))

    except (UnidentifiedImageError, OSError, ValueError):
        return None


# --------------------------------------------------
# EXACT HASH CHECK
# --------------------------------------------------

def check_exact_hash(file_hash):
    if not file_hash:
        return {
            "matched": False,
            "material": None,
            "message": "File fingerprint is unavailable."
        }

    protected_material = ProtectedMaterial.query.filter_by(
        sha256=file_hash
    ).first()

    if protected_material:
        return {
            "matched": True,
            "material": protected_material.label,
            "message": "Exact match found in protected-material registry."
        }

    return {
        "matched": False,
        "material": None,
        "message": "No exact match found in the protected-material registry."
    }


# --------------------------------------------------
# PERCEPTUAL HASH CHECK
# --------------------------------------------------

def check_perceptual_hash(file_hash, threshold=5):
    if not file_hash:
        return {
            "matched": False,
            "material": None,
            "distance": None,
            "message": "Perceptual fingerprint is unavailable."
        }

    materials = ProtectedMaterial.query.filter(
        ProtectedMaterial.perceptual_hash.isnot(None)
    ).all()

    uploaded_hash = imagehash.hex_to_hash(file_hash)

    for material in materials:
        try:
            registered_hash = imagehash.hex_to_hash(
                material.perceptual_hash
            )

            distance = uploaded_hash - registered_hash

            if distance <= threshold:
                return {
                    "matched": True,
                    "material": material.label,
                    "distance": distance,
                    "message": "Visually similar protected image detected."
                }

        except (ValueError, TypeError):
            continue

    return {
        "matched": False,
        "material": None,
        "distance": None,
        "message": "No visually similar protected image found."
    }


# --------------------------------------------------
# TEXT NORMALIZATION
# --------------------------------------------------

def normalize_trademark_text(text):
    """
    Normalize text for case-insensitive trademark comparison.
    Removes punctuation differences and extra spaces.
    """

    if not text:
        return ""

    text = unicodedata.normalize("NFKC", str(text))
    text = text.casefold()

    # Keep letters and numbers, replace punctuation with spaces.
    text = re.sub(r"[^\w\s]", " ", text)

    # Remove extra spaces.
    text = re.sub(r"\s+", " ", text).strip()

    return text


# --------------------------------------------------
# TRADEMARK TEXT CHECK
# --------------------------------------------------

def check_trademark_text(extracted_text):
    """
    Compare OCR-extracted text against registered trademark terms.

    Returns possible matches with:
    - Brand name
    - Matched registered term
    - Category
    - Reference status
    - Description

    A text match indicates potential risk, not proven infringement.
    """

    if not extracted_text or not str(extracted_text).strip():
        return {
            "matched": False,
            "matches": [],
            "message": "No readable text available for trademark screening."
        }

    normalized_ocr = normalize_trademark_text(extracted_text)

    trademarks = ProtectedMaterial.query.filter_by(
        media_type="trademark"
    ).order_by(
        ProtectedMaterial.label.asc()
    ).all()

    matches = []
    already_matched = set()

    for trademark in trademarks:

        registered_terms = trademark.registered_terms or ""

        # Include the brand name as a searchable term too.
        terms = [trademark.label]

        # Support comma, semicolon and newline separated terms.
        additional_terms = re.split(
            r"[,;\n]+",
            registered_terms
        )

        terms.extend(additional_terms)

        for term in terms:

            original_term = term.strip()
            normalized_term = normalize_trademark_text(original_term)

            if not normalized_term:
                continue

            # Match complete words or phrases, not partial words.
            pattern = (
                r"(?<!\w)"
                + re.escape(normalized_term)
                + r"(?!\w)"
            )

            if re.search(pattern, normalized_ocr):

                unique_key = (
                    trademark.id,
                    normalized_term
                )

                if unique_key in already_matched:
                    continue

                already_matched.add(unique_key)

                matches.append({
                    "brand": trademark.label,
                    "matched_term": original_term,
                    "category": trademark.category or "Not specified",
                    "reference_status": (
                        trademark.reference_status or "DEMO"
                    ),
                    "description": trademark.description or "",
                    "message": (
                        "Possible registered trademark text detected."
                    )
                })

    return {
        "matched": len(matches) > 0,
        "matches": matches,
        "message": (
            "Possible trademark text matches detected."
            if matches
            else "No registered trademark terms matched the extracted text."
        )
    }
