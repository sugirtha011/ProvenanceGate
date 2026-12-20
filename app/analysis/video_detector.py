
import cv2
from PIL import Image


def extract_video_frames(video_path, interval_seconds=2, max_width=960):
    """
    Extract video frames at regular intervals.

    Returns a list containing:
    - timestamp_seconds
    - frame_image (PIL Image)
    """

    frames = []

    video = cv2.VideoCapture(video_path)

    if not video.isOpened():
        return {
            "success": False,
            "frames": [],
            "error": "Unable to open video file."
        }

    fps = video.get(cv2.CAP_PROP_FPS)
    total_frames = video.get(cv2.CAP_PROP_FRAME_COUNT)

    if not fps or fps <= 0 or not total_frames or total_frames <= 0:
        video.release()
        return {
            "success": False,
            "frames": [],
            "error": "Invalid video information."
        }

    duration = total_frames / fps
    interval = max(1, int(fps * interval_seconds))

    frame_number = 0

    try:
        while True:
            success, frame = video.read()

            if not success:
                break

            if frame_number % interval == 0:

                height, width = frame.shape[:2]

                if width > max_width:
                    new_height = int(height * max_width / width)
                    frame = cv2.resize(
                        frame,
                        (max_width, new_height)
                    )

                rgb_frame = cv2.cvtColor(
                    frame,
                    cv2.COLOR_BGR2RGB
                )

                image = Image.fromarray(rgb_frame)

                timestamp = frame_number / fps

                frames.append({
                    "timestamp_seconds": round(timestamp, 2),
                    "frame_image": image
                })

            frame_number += 1

    except Exception as error:
        video.release()
        return {
            "success": False,
            "frames": [],
            "error": str(error)
        }

    video.release()

    return {
        "success": True,
        "duration_seconds": round(duration, 2),
        "total_frames_extracted": len(frames),
        "frames": frames
    }
