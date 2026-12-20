
import hashlib
import mimetypes
import os
import tempfile
from io import BytesIO

from PIL import Image, UnidentifiedImageError

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    current_app
)

from flask_login import login_required, current_user

from app import db
from app.models import Scan

from app.analysis.rights_checker import (
    check_exact_hash,
    calculate_perceptual_hash,
    check_perceptual_hash,
    check_trademark_text
)

from app.analysis.logo_detector import detect_logos

from app.analysis.ocr_detector import (
    extract_logo_text,
    extract_text
)

from app.analysis.video_analyzer import analyze_video
from app.analysis.brand_evidence_checker import check_brand_evidence

from app.analysis.brand_discovery import (
    extract_brand_candidates,
    discover_and_save_brand
)


analysis = Blueprint("analysis", __name__)

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}
VIDEO_EXTENSIONS = {"mp4", "webm"}


@analysis.route("/scan", methods=["GET", "POST"])
@login_required
def scan():

    if request.method == "POST":

        discovered_brands = []

        uploaded_file = request.files.get("media_file")

        if not uploaded_file or not uploaded_file.filename:
            flash("Please select a media file.", "error")
            return redirect(url_for("analysis.scan"))

        filename = os.path.basename(uploaded_file.filename)
        extension = os.path.splitext(filename)[1].lower().lstrip(".")

        allowed_extensions = current_app.config["ALLOWED_EXTENSIONS"]

        if not filename or extension not in allowed_extensions:
            flash("Unsupported media file format.", "error")
            return redirect(url_for("analysis.scan"))

        file_data = uploaded_file.read()

        if not file_data:
            flash("The uploaded file is empty.", "error")
            return redirect(url_for("analysis.scan"))

        file_size = len(file_data)

        max_file_size = current_app.config.get("MAX_CONTENT_LENGTH")

        if max_file_size and file_size > max_file_size:
            flash("File exceeds the maximum upload size.", "error")
            return redirect(url_for("analysis.scan"))

        sha256_hash = hashlib.sha256(file_data).hexdigest()

        media_type = (
            mimetypes.guess_type(filename)[0]
            or "application/octet-stream"
        )

        is_image = extension in IMAGE_EXTENSIONS
        is_video = extension in VIDEO_EXTENSIONS

        # INITIALIZE ANALYSIS

        perceptual_hash = None

        logo_results = []
        logo_ocr_results = []

        video_result = {
            "success": False,
            "frames_analyzed": 0,
            "total_logo_detections": 0,
            "logo_detected": False,
            "trademark_matches": [],
            "text_only_matches": [],
            "frame_reports": [],
            "error": None
        }

        full_image_ocr = {
            "success": False,
            "text": "",
            "error": None
        }

        logo_error = None
        video_error = None

        trademark_result = {
            "matched": False,
            "matches": [],
            "message": "Trademark matching was not performed."
        }

        brand_evidence = {
            "decision": "ACCEPT",
            "verified_brands": [],
            "demo_brands": [],
            "logo_region_matches": [],
            "full_frame_matches": [],
            "strong_support": False,
            "possible_match": False,
            "explanation": "Brand evidence analysis was not performed."
        }

        exact_result = check_exact_hash(sha256_hash)

        similar_result = {
            "matched": False,
            "material": None,
            "distance": None,
            "message": "Perceptual matching was not performed."
        }

        # IMAGE ANALYSIS

        if is_image:

            try:

                perceptual_hash = calculate_perceptual_hash(file_data)

                similar_result = check_perceptual_hash(perceptual_hash)

                image = Image.open(BytesIO(file_data)).convert("RGB")

                logo_results = detect_logos(image)

                # LOGO REGION OCR

                if logo_results:

                    logo_ocr_results = extract_logo_text(
                        image,
                        logo_results
                    )

                # AUTOMATIC BRAND DISCOVERY
                # Only logo-region OCR is used to reduce false positives.

                if logo_ocr_results:

                    try:

                        brand_candidates = extract_brand_candidates(
                            logo_ocr_results
                        )

                        for brand_name in brand_candidates:

                            try:

                                discovery_result = discover_and_save_brand(
                                    brand_name
                                )

                                discovered_brands.append(
                                    discovery_result
                                )

                            except Exception:

                                current_app.logger.exception(
                                    "Brand discovery failed for %s.",
                                    brand_name
                                )

                    except Exception:

                        current_app.logger.exception(
                            "Brand candidate extraction failed."
                        )

                # FULL IMAGE OCR

                full_image_ocr = extract_text(image)

                # BRAND EVIDENCE CHECK

                brand_evidence = check_brand_evidence(
                    logo_ocr_results=logo_ocr_results,
                    full_image_text=(
                        full_image_ocr.get("text", "")
                        if full_image_ocr.get("success")
                        else ""
                    ),
                    logo_detected=bool(logo_results)
                )

            except (UnidentifiedImageError, OSError, ValueError):

                logo_error = "Uploaded image could not be processed."

            except Exception:

                current_app.logger.exception(
                    "Image analysis failed."
                )

                logo_error = "Image analysis could not be completed."

            # COLLECT IMAGE OCR TEXT

            extracted_text_parts = []

            for ocr_result in logo_ocr_results:

                extracted_text = ocr_result.get(
                    "extracted_text",
                    ""
                )

                if extracted_text:
                    extracted_text_parts.append(extracted_text)

            if (
                full_image_ocr.get("success")
                and full_image_ocr.get("text")
            ):

                extracted_text_parts.append(
                    full_image_ocr["text"]
                )

            combined_ocr_text = "\n".join(extracted_text_parts)

            # TRADEMARK MATCHING

            if combined_ocr_text:

                try:

                    trademark_result = check_trademark_text(
                        combined_ocr_text
                    )

                except Exception:

                    current_app.logger.exception(
                        "Image trademark matching failed."
                    )

                    trademark_result = {
                        "matched": False,
                        "matches": [],
                        "message": (
                            "Trademark matching could not be completed."
                        )
                    }

        # VIDEO ANALYSIS

        elif is_video:

            temporary_video_path = None

            try:

                with tempfile.NamedTemporaryFile(
                    suffix="." + extension,
                    delete=False
                ) as temporary_file:

                    temporary_file.write(file_data)
                    temporary_video_path = temporary_file.name

                video_result = analyze_video(
                    temporary_video_path,
                    interval_seconds=2
                )

                if not video_result.get("success"):

                    video_error = video_result.get(
                        "error",
                        "Video analysis failed."
                    )

                elif not video_result.get("frames_analyzed", 0):

                    video_error = (
                        "Video opened, but no frames were analyzed."
                    )

                    video_result["success"] = False

                else:

                    logo_region_matches = video_result.get(
                        "trademark_matches",
                        []
                    )

                    full_frame_matches = video_result.get(
                        "text_only_matches",
                        []
                    )

                    # BRAND EVIDENCE CHECK

                    brand_evidence = check_brand_evidence(
                        video_logo_matches=logo_region_matches,
                        video_full_frame_matches=full_frame_matches,
                        video_logo_detected=bool(
                            video_result.get("logo_detected", False)
                        )
                    )

                    # COMBINE VIDEO TRADEMARK MATCHES

                    combined_video_matches = (
                        logo_region_matches + full_frame_matches
                    )

                    if combined_video_matches:

                        trademark_result = {
                            "matched": True,
                            "matches": combined_video_matches,
                            "message": (
                                "Possible trademark text was found in "
                                "sampled video frames. Review the evidence "
                                "source and timestamp."
                            )
                        }

                    else:

                        trademark_result = {
                            "matched": False,
                            "matches": [],
                            "message": (
                                "No registered trademark terms matched "
                                "the sampled video frames."
                            )
                        }

            except Exception:

                current_app.logger.exception(
                    "Video analysis failed."
                )

                video_error = (
                    "Video analysis could not be completed."
                )

            finally:

                if (
                    temporary_video_path
                    and os.path.exists(temporary_video_path)
                ):

                    try:

                        os.remove(temporary_video_path)

                    except OSError:

                        current_app.logger.exception(
                            "Could not delete temporary video file."
                        )

        # AGGREGATE VIDEO RESULTS

        video_frame_reports = video_result.get(
            "frame_reports",
            []
        )

        video_logo_count = video_result.get(
            "total_logo_detections",
            0
        )

        video_logo_detected = video_result.get(
            "logo_detected",
            False
        )

        # RIGHTS EXPOSURE RISK SCORE

        rights_score = 0

        if exact_result["matched"]:

            rights_score = 100

        elif similar_result["matched"]:

            rights_score = 70

        elif trademark_result["matched"]:

            rights_score = 65

        elif is_video and video_logo_detected:

            highest_video_confidence = 0

            for frame in video_frame_reports:

                for logo in frame.get("logo_detections", []):

                    highest_video_confidence = max(
                        highest_video_confidence,
                        float(logo.get("confidence", 0))
                    )

            rights_score = round(
                30 + (highest_video_confidence * 50),
                2
            )

        elif logo_results:

            highest_confidence = max(
                item["confidence"] for item in logo_results
            )

            rights_score = round(
                30 + (highest_confidence * 50),
                2
            )

        # DEPLOYMENT READINESS SCORE

        readiness_score = 100

        # PROVENANCE SCORE
        # Metadata and C2PA checks are not implemented yet.

        provenance_score = 0

        # AUTOMATIC DECISION: ACCEPT / FLAG / BLOCK

        analysis_incomplete = bool(
            (is_image and logo_error)
            or (
                is_video
                and (
                    video_error
                    or not video_result.get("success")
                )
            )
            or (not is_image and not is_video)
        )

        if exact_result["matched"]:

            decision = "BLOCK"

        elif (
            similar_result["matched"]
            or trademark_result["matched"]
            or logo_results
            or video_logo_detected
            or analysis_incomplete
        ):

            decision = "FLAG"

        else:

            decision = "ACCEPT"

        # CONFIDENCE

        if exact_result["matched"]:

            confidence = 100

        elif similar_result["matched"]:

            confidence = 85

        elif trademark_result["matched"]:

            confidence = 75

        elif is_video and video_logo_detected:

            highest_video_confidence = 0

            for frame in video_frame_reports:

                for logo in frame.get("logo_detections", []):

                    highest_video_confidence = max(
                        highest_video_confidence,
                        float(logo.get("confidence", 0))
                    )

            confidence = round(
                highest_video_confidence * 100,
                2
            )

        elif logo_results:

            confidence = round(
                max(
                    item["confidence"]
                    for item in logo_results
                ) * 100,
                2
            )

        else:

            confidence = 0

        # DETAILED EVIDENCE REPORT

        evidence = []

        evidence.append("FILE INFORMATION")
        evidence.append("Filename: " + filename)
        evidence.append("Media type: " + media_type)
        evidence.append("File size: " + str(file_size) + " bytes")

        evidence.append("")
        evidence.append("1. RIGHTS EXPOSURE ANALYSIS")

        evidence.append(
            "Exact hash check: " + exact_result["message"]
        )

        if similar_result["matched"]:

            evidence.append(
                "Perceptual match: Possible protected material: "
                + str(similar_result["material"])
                + ". Similarity distance: "
                + str(similar_result["distance"])
            )

        else:

            evidence.append(
                "Perceptual hash check: "
                + similar_result["message"]
            )

        # IMAGE LOGO RESULTS

        evidence.append("")
        evidence.append("IMAGE LOGO DETECTION")

        if logo_results:

            evidence.append(
                "YOLO detected "
                + str(len(logo_results))
                + " possible logo region(s)."
            )

            for index, logo in enumerate(
                logo_results,
                start=1
            ):

                evidence.append(
                    "Logo "
                    + str(index)
                    + " confidence: "
                    + str(
                        round(logo["confidence"] * 100, 2)
                    )
                    + "%; bounding box: "
                    + str(logo["bounding_box"])
                )

        elif is_image and logo_error:

            evidence.append(logo_error)

        elif is_image:

            evidence.append(
                "YOLO did not detect a logo region."
            )

        # VIDEO FRAME RESULTS

        evidence.append("")
        evidence.append("VIDEO FRAME ANALYSIS")

        if is_video and video_result.get("success"):

            evidence.append(
                "Video duration: "
                + str(
                    video_result.get("duration_seconds", 0)
                )
                + " seconds."
            )

            evidence.append(
                "Frames analyzed: "
                + str(video_result.get("frames_analyzed", 0))
            )

            evidence.append(
                "Total possible logo detections: "
                + str(video_logo_count)
            )

            for frame in video_frame_reports:

                evidence.append("")

                evidence.append(
                    "Frame "
                    + str(
                        frame.get("frame_number", "Unknown")
                    )
                    + " | Timestamp: "
                    + str(
                        frame.get("timestamp_seconds", 0)
                    )
                    + " seconds"
                )

                if frame.get("error"):

                    evidence.append(
                        "Frame analysis error: "
                        + str(frame["error"])
                    )

                    continue

                evidence.append(
                    "Logo regions detected: "
                    + str(frame.get("logo_count", 0))
                )

                for index, logo in enumerate(
                    frame.get("logo_detections", []),
                    start=1
                ):

                    evidence.append(
                        "Logo "
                        + str(index)
                        + " confidence: "
                        + str(
                            round(
                                float(
                                    logo.get("confidence", 0)
                                ) * 100,
                                2
                            )
                        )
                        + "%"
                    )

                full_ocr = frame.get(
                    "full_image_ocr",
                    {}
                )

                frame_text = (
                    full_ocr.get("text", "")
                    if (
                        isinstance(full_ocr, dict)
                        and full_ocr.get("success")
                    )
                    else ""
                )

                if frame_text:

                    evidence.append(
                        "Full-frame extracted text: "
                        + frame_text.replace("\n", " ")
                    )

                else:

                    evidence.append(
                        "No readable full-frame text found in this frame."
                    )

                logo_region_text = frame.get(
                    "logo_region_text",
                    ""
                )

                if logo_region_text:

                    evidence.append(
                        "Logo-region extracted text: "
                        + logo_region_text.replace("\n", " ")
                    )

                for match in frame.get(
                    "logo_region_trademark_matches",
                    []
                ):

                    evidence.append(
                        "Logo-region trademark: "
                        + str(match.get("brand", "Unknown"))
                        + " | Matched term: "
                        + str(
                            match.get("matched_term", "Unknown")
                        )
                    )

                for match in frame.get(
                    "full_frame_trademark_matches",
                    []
                ):

                    evidence.append(
                        "Full-frame text trademark "
                        "(weaker evidence): "
                        + str(match.get("brand", "Unknown"))
                        + " | Matched term: "
                        + str(
                            match.get("matched_term", "Unknown")
                        )
                    )

        elif is_video:

            evidence.append(
                "Video frame analysis failed: "
                + str(
                    video_error
                    or video_result.get("error")
                    or "No video analysis result available."
                )
            )

        # IMAGE LOGO REGION OCR

        evidence.append("")
        evidence.append("IMAGE LOGO REGION OCR")

        if logo_ocr_results:

            for ocr_result in logo_ocr_results:

                evidence.append(
                    "Logo region "
                    + str(ocr_result.get("region", "Unknown"))
                    + " OCR status: "
                    + (
                        "Successful"
                        if ocr_result.get("ocr_success")
                        else "Failed"
                    )
                )

                extracted_text = ocr_result.get(
                    "extracted_text",
                    ""
                )

                if extracted_text:

                    evidence.append(
                        "Extracted text: "
                        + extracted_text.replace("\n", " ")
                    )

                else:

                    evidence.append(
                        "No readable text found in this logo region."
                    )

        elif is_image:

            evidence.append(
                "No logo-region OCR results were available."
            )

        # FULL IMAGE OCR

        evidence.append("")
        evidence.append("FULL IMAGE OCR")

        if is_image and full_image_ocr.get("success"):

            if full_image_ocr.get("text"):

                evidence.append(
                    "Full-image extracted text: "
                    + full_image_ocr["text"].replace("\n", " ")
                )

            else:

                evidence.append(
                    "Full-image OCR completed, but no readable "
                    "text was found."
                )

        elif is_image:

            evidence.append(
                "Full-image OCR failed: "
                + str(
                    full_image_ocr.get("error", "Unknown error")
                )
            )

        else:

            evidence.append(
                "For videos, OCR is performed separately "
                "on sampled frames."
            )

        # TRADEMARK MATCHING RESULTS

        evidence.append("")
        evidence.append("TRADEMARK REGISTRY MATCHING")

        if trademark_result["matched"]:

            evidence.append(
                "POSSIBLE TRADEMARK MATCHES: "
                + str(len(trademark_result["matches"]))
            )

            for index, match in enumerate(
                trademark_result["matches"],
                start=1
            ):

                evidence.append("")
                evidence.append(
                    "Trademark match " + str(index)
                )

                evidence.append(
                    "Brand: "
                    + str(match.get("brand", "Unknown"))
                )

                evidence.append(
                    "Matched registered term: "
                    + str(
                        match.get("matched_term", "Unknown")
                    )
                )

                evidence.append(
                    "Category: "
                    + str(
                        match.get("category", "Not specified")
                    )
                )

                evidence.append(
                    "Reference status: "
                    + str(
                        match.get("reference_status", "DEMO")
                    )
                )

                evidence.append(
                    "Description: "
                    + str(
                        match.get("description") or "Not provided"
                    )
                )

                if match.get("timestamp_seconds") is not None:

                    evidence.append(
                        "Video timestamp: "
                        + str(match["timestamp_seconds"])
                        + " seconds."
                    )

                evidence.append(
                    "Evidence: "
                    + str(
                        match.get(
                            "message",
                            "Possible registered trademark text detected."
                        )
                    )
                )

            evidence.append(
                "OCR matches indicate potential trademark exposure. "
                "OCR text alone does not prove infringement or "
                "unauthorized use."
            )

        else:

            evidence.append(
                trademark_result["message"]
            )

        evidence.append(
            "Symbol-only brand identification is not yet implemented."
        )

        evidence.append(
            "Rights exposure risk score: "
            + str(rights_score)
            + "/100."
        )

        # BRAND DISCOVERY RESULTS

        evidence.append("")
        evidence.append("AUTOMATIC BRAND DISCOVERY")

        if discovered_brands:

            for index, discovery in enumerate(
                discovered_brands,
                start=1
            ):

                evidence.append("")
                evidence.append(
                    "Discovery " + str(index)
                )

                if isinstance(discovery, dict):

                    evidence.append(
                        "Brand: "
                        + str(
                            discovery.get(
                                "brand",
                                discovery.get(
                                    "brand_name",
                                    "Unknown"
                                )
                            )
                        )
                    )

                    evidence.append(
                        "Status: "
                        + str(
                            discovery.get(
                                "status",
                                "Unknown"
                            )
                        )
                    )

                    evidence.append(
                        "Message: "
                        + str(
                            discovery.get(
                                "message",
                                "No additional details."
                            )
                        )
                    )

                else:

                    evidence.append(str(discovery))

        else:

            evidence.append(
                "No new brand candidates were discovered "
                "during this scan."
            )

        evidence.append(
            "Automatically discovered brands are UNVERIFIED. "
            "Online search results do not establish trademark "
            "registration or ownership."
        )

        # BRAND EVIDENCE ASSESSMENT

        evidence.append("")
        evidence.append("BRAND EVIDENCE ASSESSMENT")

        evidence.append(
            "Brand checker decision: "
            + str(
                brand_evidence.get("decision", "UNKNOWN")
            )
        )

        evidence.append(
            "Verified brands in logo regions: "
            + (
                ", ".join(
                    brand_evidence.get("verified_brands", [])
                )
                or "None"
            )
        )

        evidence.append(
            "Demo brands: "
            + (
                ", ".join(
                    brand_evidence.get("demo_brands", [])
                )
                or "None"
            )
        )

        evidence.append(
            "Assessment: "
            + str(
                brand_evidence.get(
                    "explanation",
                    "Not available."
                )
            )
        )

        # PROVENANCE ANALYSIS

        evidence.append("")
        evidence.append("2. PROVENANCE ANALYSIS")

        evidence.append(
            "Metadata and C2PA validation are not yet implemented. "
            "No provenance conclusion can be made."
        )

        # DEPLOYMENT READINESS

        evidence.append("")
        evidence.append("3. DEPLOYMENT READINESS")

        evidence.append(
            "File extension: Allowed."
        )

        evidence.append(
            "Upload size: "
            + str(file_size)
            + " bytes."
        )

        evidence.append(
            "Preliminary deployment readiness score: "
            + str(readiness_score)
            + "/100."
        )

        # DECISION EXPLANATION

        evidence.append("")
        evidence.append("DECISION EXPLANATION")

        if decision == "BLOCK":

            evidence.append(
                "BLOCK: An exact fingerprint match was found "
                "in the protected-material registry."
            )

        elif decision == "FLAG" and similar_result["matched"]:

            evidence.append(
                "FLAG: A visually similar protected image was "
                "detected. Review is recommended."
            )

        elif decision == "FLAG" and trademark_result["matched"]:

            evidence.append(
                "FLAG: OCR text matched one or more registered "
                "trademark terms. This potential rights concern "
                "requires review."
            )

        elif decision == "FLAG" and (
            logo_results or video_logo_detected
        ):

            evidence.append(
                "FLAG: Possible logo regions were detected. "
                "Brand identity and rights status require review."
            )

        elif analysis_incomplete:

            if is_video:

                failure_reason = (
                    video_error
                    or video_result.get("error")
                    or "Video analysis did not complete."
                )

            elif is_image:

                failure_reason = (
                    logo_error
                    or "Image analysis did not complete."
                )

            else:

                failure_reason = (
                    "This media type does not yet have an "
                    "implemented analysis pipeline."
                )

            evidence.append(
                "FLAG: Analysis could not be fully completed. "
                + str(failure_reason)
                + " This result requires caution and is not "
                "an ACCEPT clearance."
            )

        else:

            evidence.append(
                "ACCEPT: No matching protected material or "
                "possible logo was found by the currently "
                "implemented checks. Metadata/C2PA provenance "
                "and other unimplemented checks are not covered "
                "by this result."
            )

        report = "\n".join(evidence)

        # SAVE SCAN

        scan_record = Scan(
            user_id=current_user.id,
            filename=filename,
            media_type=media_type,
            file_size=file_size,
            sha256=sha256_hash,
            perceptual_hash=perceptual_hash,
            automatic_decision=decision,
            final_decision=decision,
            provenance_score=provenance_score,
            rights_score=rights_score,
            readiness_score=readiness_score,
            confidence=confidence,
            full_report=report
        )

        try:

            db.session.add(scan_record)
            db.session.commit()

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Failed to save scan record."
            )

            flash(
                "Could not save the scan record.",
                "error"
            )

            return redirect(
                url_for("analysis.scan")
            )

        return redirect(
            url_for(
                "analysis.result",
                scan_id=scan_record.id
            )
        )

    return render_template("scan.html")


# RESULT PAGE

@analysis.route("/result/<int:scan_id>")
@login_required
def result(scan_id):

    scan_record = Scan.query.filter_by(
        id=scan_id,
        user_id=current_user.id
    ).first_or_404()

    return render_template(
        "result.html",
        scan=scan_record
    )
