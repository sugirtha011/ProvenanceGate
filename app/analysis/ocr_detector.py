
import os
import shutil

import pytesseract
from PIL import Image, ImageEnhance, ImageFilter


# ==========================================
# TESSERACT CONFIGURATION
# ==========================================

def configure_tesseract():

    # 1. Environment variable
    tesseract_path = os.getenv("TESSERACT_CMD")

    # 2. Automatically detect from system PATH
    if not tesseract_path:
        tesseract_path = shutil.which("tesseract")

    # 3. Windows fallback path
    if not tesseract_path:
        windows_path = r"E:\tesseract\tesseract.exe"

        if os.path.isfile(windows_path):
            tesseract_path = windows_path

    if tesseract_path:
        pytesseract.pytesseract.tesseract_cmd = tesseract_path


configure_tesseract()


# ==========================================
# EXTRACT TEXT FROM IMAGE
# ==========================================

def extract_text(image):
    """Extract text from an image using Tesseract OCR."""

    try:

        if not isinstance(image, Image.Image):
            image = Image.open(image)

        image = image.convert("RGB")

        image = image.resize(
            (image.width * 2, image.height * 2)
        )

        image = ImageEnhance.Contrast(image).enhance(2)

        image = image.filter(ImageFilter.SHARPEN)

        text = pytesseract.image_to_string(
            image,
            lang="eng",
            config="--psm 6"
        )

        return {
            "success": True,
            "text": text.strip()
        }

    except Exception as error:

        return {
            "success": False,
            "text": "",
            "error": str(error)
        }


# ==========================================
# EXTRACT TEXT FROM DETECTED LOGO REGIONS
# ==========================================

def extract_logo_text(image, detections):
    """Extract text separately from each YOLO-detected logo region."""

    if not isinstance(image, Image.Image):
        image = Image.open(image)

    image = image.convert("RGB")

    results = []

    for index, detection in enumerate(detections, start=1):

        try:

            box = detection["bounding_box"]

            x1 = int(box["x1"])
            y1 = int(box["y1"])
            x2 = int(box["x2"])
            y2 = int(box["y2"])

            # Crop detected logo region
            logo_crop = image.crop(
                (x1, y1, x2, y2)
            )

            # Extract OCR text
            ocr_result = extract_text(logo_crop)

            results.append({
                "region": index,
                "logo_confidence": detection["confidence"],
                "extracted_text": ocr_result["text"],
                "ocr_success": ocr_result["success"]
            })

        except Exception as error:

            results.append({
                "region": index,
                "extracted_text": "",
                "ocr_success": False,
                "error": str(error)
            })

    return results
