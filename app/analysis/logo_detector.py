
from pathlib import Path
from ultralytics import YOLO

# Locate the custom trained model
BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "best.pt"

# Load custom logo detection model
model = YOLO(str(MODEL_PATH))


def detect_logos(image_path, confidence=0.25):

    results = model.predict(
        source=image_path,
        conf=confidence,
        verbose=False
    )

    detections = []

    for result in results:
        for box in result.boxes:

            x1, y1, x2, y2 = box.xyxy[0].tolist()

            detections.append({
                "object": "logo",
                "confidence": round(float(box.conf[0]), 4),
                "bounding_box": {
                    "x1": round(x1, 2),
                    "y1": round(y1, 2),
                    "x2": round(x2, 2),
                    "y2": round(y2, 2)
                }
            })

    return detections
