from app.analysis.rights_checker import check_trademark_text


def check_brand_evidence(
    logo_ocr_results=None,
    full_image_text="",
    video_logo_matches=None,
    video_full_frame_matches=None,
    logo_detected=False,
    video_logo_detected=False
):

    logo_ocr_results = logo_ocr_results or []
    video_logo_matches = video_logo_matches or []
    video_full_frame_matches = video_full_frame_matches or []

    logo_region_text = []

    for result in logo_ocr_results:

        if result.get("ocr_success"):

            text = result.get("extracted_text", "").strip()

            if text:
                logo_region_text.append(text)

    logo_text = "\n".join(logo_region_text)

    logo_matches = check_trademark_text(logo_text)
    full_matches = check_trademark_text(full_image_text)

    combined_logo_matches = (
        logo_matches.get("matches", []) + video_logo_matches
    )

    combined_full_matches = (
        full_matches.get("matches", []) + video_full_frame_matches
    )

    verified_brands = []
    demo_brands = []

    for match in combined_logo_matches:

        status = str(
            match.get("reference_status", "DEMO")
        ).upper()

        brand = match.get("brand", "Unknown")

        if status == "VERIFIED":
            verified_brands.append(brand)
        else:
            demo_brands.append(brand)

    verified_brands = sorted(set(verified_brands))
    demo_brands = sorted(set(demo_brands))

    strong_support = bool(verified_brands)

    possible_match = bool(
        combined_logo_matches
        or combined_full_matches
        or logo_detected
        or video_logo_detected
    )

    if strong_support:

        decision = "FLAG"

        explanation = (
            "A registered brand term was detected inside a logo region. "
            "Additional rights evidence is required before blocking."
        )

    elif combined_logo_matches or combined_full_matches:

        decision = "FLAG"

        explanation = (
            "Possible registered brand text was detected. "
            "Brand identity or rights status needs review."
        )

    elif logo_detected or video_logo_detected:

        decision = "FLAG"

        explanation = (
            "A possible logo region was detected, but OCR could not "
            "identify the brand name. This requires further review."
        )

    else:

        decision = "ACCEPT"

        explanation = (
            "No logo regions or registered brand terms were detected "
            "by the currently implemented checks."
        )

    return {
        "decision": decision,
        "verified_brands": verified_brands,
        "demo_brands": demo_brands,
        "logo_region_matches": combined_logo_matches,
        "full_frame_matches": combined_full_matches,
        "strong_support": strong_support,
        "possible_match": possible_match,
        "explanation": explanation
    }