"""Find the hands in a guitar video with MediaPipe -> CSV of fingertip positions over time + a few check images.

Runs in its own venv (MediaPipe pins its own package versions):
    third_party/video-venv/bin/python tools/hand_track.py video/stock/clip.mp4

Step 1 of the video phase (docs/video_plan.md): can we find the fretting hand at all? Turning the hand's position
into a fret number needs the neck's position too (a static camera + 2 marked points, or neck detection).
"""
import csv
import os
import sys

import cv2
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions

MODEL = "third_party/models/hand_landmarker.task"
FPS = 10        # frames per second we look at: hand position changes slowly, video is 25-30
TIPS = {"thumb": 4, "index": 8, "middle": 12, "ring": 16, "pinky": 20}


def track(path):
    """-> list of rows: time, hand ('L'/'R' as seen in the image), detection score, wrist + fingertip x,y (0-1)."""
    opts = vision.HandLandmarkerOptions(base_options=BaseOptions(model_asset_path=MODEL), num_hands=2,
                                        running_mode=vision.RunningMode.VIDEO)
    rows, shots, looked = [], [], 0
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    step = max(1, round(fps / FPS))
    with vision.HandLandmarker.create_from_options(opts) as det:
        n = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if n % step == 0:
                small = cv2.resize(frame, (1280, int(1280 * frame.shape[0] / frame.shape[1])))
                img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
                res = det.detect_for_video(img, int(n * 1000 / fps))
                t = n / fps
                looked += 1
                for lms, hd in zip(res.hand_landmarks, res.handedness):
                    # MediaPipe names hands as if the image were a mirror (selfie); flip to what the camera sees
                    side = "L" if hd[0].category_name == "Right" else "R"
                    rows.append([round(t, 2), side, round(hd[0].score, 2), lms[0].x, lms[0].y]
                                + [v for k in TIPS.values() for v in (lms[k].x, lms[k].y)])
                if len(shots) < 3 and n >= len(shots) * fps * 4:  # a check image every ~4 s
                    shots.append((t, small.copy(), res))
            n += 1
    return rows, shots, looked


def draw(img, res):
    h, w = img.shape[:2]
    for lms in res.hand_landmarks:
        for c in vision.HandLandmarksConnections.HAND_CONNECTIONS:
            pa, pb = lms[c.start], lms[c.end]
            cv2.line(img, (int(pa.x * w), int(pa.y * h)), (int(pb.x * w), int(pb.y * h)), (0, 255, 0), 2)
        tip = lms[TIPS["index"]]
        cv2.circle(img, (int(tip.x * w), int(tip.y * h)), 8, (0, 0, 255), -1)
    return img


if __name__ == "__main__":
    path = sys.argv[1]
    name = os.path.basename(path).split("-")[0].split("_")[0]
    rows, shots, frames = track(path)
    os.makedirs("video/tracks", exist_ok=True)
    with open(f"video/tracks/{name}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time", "hand", "score", "wrist_x", "wrist_y"] + [f"{k}_{a}" for k in TIPS for a in "xy"])
        w.writerows(rows)
    for side in "LR":
        seen = len({r[0] for r in rows if r[1] == side})
        print(f"{name}: hand {side} found in {seen}/{frames} frames ({seen / max(1, frames):.0%})")
    for k, (t, img, res) in enumerate(shots):
        cv2.imwrite(f"video/tracks/{name}_{k}.jpg", draw(img, res))
