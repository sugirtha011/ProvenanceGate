
from app.analysis.video_detector import extract_video_frames
from app.analysis.logo_detector import detect_logos
from app.analysis.ocr_detector import extract_text, extract_logo_text
from app.analysis.rights_checker import check_trademark_text


def analyze_video(video_path, interval_seconds=2):

    video_result = extract_video_frames(
        video_path,
        interval_seconds=interval_seconds
    )

    if not video_result["success"]:
        return {
            "success": False,
            "error": video_result.get("error", "Video extraction failed."),
            "frames_analyzed": 0,
            "detections": [],
            "trademark_matches": [],
            "text_only_matches": [],
            "logo_detected": False
        }

    frame_reports = []
    all_logo_matches = []
    all_text_matches = []
    total_logo_detections = 0

    for frame_index, frame_data in enumerate(
        video_result["frames"], start=1
    ):

        image = frame_data["frame_image"]
        timestamp = frame_data["timestamp_seconds"]

        try:
            # Detect possible logo regions
            logos = detect_logos(image)

            # OCR the complete frame (webpage text, browser text, etc.)
            full_ocr = extract_text(image)

            # OCR only the detected logo regions
            logo_ocr = (
                extract_logo_text(image, logos)
                if logos else []
            )

            full_text = (
                full_ocr.get("text", "")
                if full_ocr.get("success") else ""
            )

            logo_text_parts = [
                item.get("extracted_text", "")
                for item in logo_ocr
                if item.get("ocr_success")
                and item.get("extracted_text")
            ]

            logo_region_text = "\n".join(logo_text_parts)

            # Match text from logo regions separately
            logo_match_result = check_trademark_text(
                logo_region_text
            )

            # Match full-frame text separately
            full_match_result = check_trademark_text(
                full_text
            )

            logo_matches = logo_match_result.get("matches", [])
            text_matches = full_match_result.get("matches", [])

            total_logo_detections += len(logos)

            for match in logo_matches:
                all_logo_matches.append({
                    **match,
                    "evidence_source": "logo_region_ocr",
                    "timestamp_seconds": timestamp,
                    "frame_number": frame_index
                })

            for match in text_matches:
                all_text_matches.append({
                    **match,
                    "evidence_source": "full_frame_ocr",
                    "timestamp_seconds": timestamp,
                    "frame_number": frame_index
                })

            frame_reports.append({
                "frame_number": frame_index,
                "timestamp_seconds": timestamp,

                "logo_detected": len(logos) > 0,
                "logo_count": len(logos),
                "logo_detections": logos,

                "full_image_ocr": full_ocr,
                "full_frame_trademark_matches": text_matches,

                "logo_region_ocr": logo_ocr,
                "logo_region_text": logo_region_text,
                "logo_region_trademark_matches": logo_matches
            })

        except Exception as error:
            frame_reports.append({
                "frame_number": frame_index,
                "timestamp_seconds": timestamp,
                "error": str(error),
                "logo_detected": False,
                "logo_count": 0,
                "full_frame_trademark_matches": [],
                "logo_region_trademark_matches": []
            })

    return {
        "success": True,
        "duration_seconds": video_result.get(
            "duration_seconds", 0
        ),
        "frames_analyzed": len(frame_reports),

        "total_logo_detections": total_logo_detections,
        "logo_detected": total_logo_detections > 0,

        # Stronger evidence category: text inside detected logo regions
        "trademark_matches": all_logo_matches,

        # Weaker evidence category: text anywhere in the frame
        "text_only_matches": all_text_matches,

        "frame_reports": frame_reports,

        "message": (
            "Video analysis completed."
            if frame_reports
            else "No video frames could be analyzed."
        )
    }
