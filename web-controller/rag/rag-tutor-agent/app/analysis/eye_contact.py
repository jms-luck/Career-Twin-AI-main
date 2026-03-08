import os

import cv2
import mediapipe as mp

_MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "face_landmarker.task")


def analyze_eye_contact(video_path: str) -> dict:
    if not os.path.exists(_MODEL_PATH):
        return {"eye_contact_percent": -1, "note": "face_landmarker model not found"}

    try:
        BaseOptions = mp.tasks.BaseOptions
        FaceLandmarker = mp.tasks.vision.FaceLandmarker
        FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
        VisionRunningMode = mp.tasks.vision.RunningMode

        options = FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=_MODEL_PATH),
            running_mode=VisionRunningMode.VIDEO,
            num_faces=1,
        )

        video = cv2.VideoCapture(video_path)
        if not video.isOpened():
            return {"eye_contact_percent": 0, "note": "could not open video"}
        frame_count = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        if frame_count <= 0:
            video.release()
            return {"eye_contact_percent": 0, "note": "no video frames found"}
        fps = video.get(cv2.CAP_PROP_FPS) or 30
        eye_focus_count = 0
        total_frames = 0

        with FaceLandmarker.create_from_options(options) as landmarker:
            frame_idx = 0
            while True:
                success, frame = video.read()
                if not success:
                    break
                total_frames += 1
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
                timestamp_ms = int(frame_idx * 1000 / fps)
                result = landmarker.detect_for_video(mp_image, timestamp_ms)
                frame_idx += 1

                if result.face_landmarks:
                    landmarks = result.face_landmarks[0]
                    left_eye_x = landmarks[33].x
                    right_eye_x = landmarks[263].x
                    nose_tip_x = landmarks[1].x

                    if left_eye_x < nose_tip_x < right_eye_x:
                        eye_focus_count += 1

        video.release()
        eye_focus_percent = (eye_focus_count / total_frames) * 100 if total_frames > 0 else 0
        return {"eye_contact_percent": round(eye_focus_percent, 2)}
    except Exception as e:
        return {"eye_contact_percent": 0, "note": f"eye contact analysis error: {e}"}
