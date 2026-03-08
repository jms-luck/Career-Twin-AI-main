import os
import threading
import time
from typing import Any

import cv2
import mediapipe as mp
import numpy as np

try:
    import winsound
except ImportError:
    winsound = None


class AttentionMonitor:
    """Runs webcam-based attention tracking in a background thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._running = False
        self._latest_alert: dict[str, Any] | None = None
        self._last_alert_ts = 0.0
        self._cooldown_seconds = float(os.getenv("ATTENTION_ALERT_COOLDOWN", "3"))
        self._show_window = os.getenv("ATTENTION_MONITOR_SHOW_WINDOW", "1") != "0"

    def start(self) -> dict[str, Any]:
        with self._lock:
            if self._running:
                return {"started": True, "already_running": True}
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            self._running = True
        return {"started": True, "already_running": False}

    def stop(self) -> dict[str, Any]:
        thread: threading.Thread | None = None
        with self._lock:
            if not self._running:
                return {"stopped": True, "was_running": False}
            self._stop_event.set()
            thread = self._thread
        if thread:
            thread.join(timeout=2)
        with self._lock:
            self._running = False
            self._thread = None
        return {"stopped": True, "was_running": True}

    def consume_alert(self) -> dict[str, Any] | None:
        with self._lock:
            alert = self._latest_alert
            self._latest_alert = None
            return alert

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "has_pending_alert": self._latest_alert is not None,
            }

    def _publish_alert(self, message: str, direction: str) -> None:
        now = time.time()
        if now - self._last_alert_ts < self._cooldown_seconds:
            return
        self._last_alert_ts = now

        if winsound is not None:
            try:
                winsound.Beep(1000, 200)
            except Exception:
                pass

        with self._lock:
            self._latest_alert = {
                "message": message,
                "direction": direction,
                "timestamp": int(now),
            }

    def _run_loop(self) -> None:
        mp_drawing = mp.solutions.drawing_utils
        mp_face_mesh = mp.solutions.face_mesh
        mp_face_detection = mp.solutions.face_detection

        drawing_spec = mp_drawing.DrawingSpec(thickness=1, circle_radius=1)
        cap = cv2.VideoCapture(0)

        if not cap.isOpened():
            with self._lock:
                self._latest_alert = {
                    "message": "Attention monitor could not access webcam.",
                    "direction": "camera_error",
                    "timestamp": int(time.time()),
                }
                self._running = False
            return

        try:
            with mp_face_mesh.FaceMesh(
                max_num_faces=5,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            ) as face_mesh, mp_face_detection.FaceDetection(
                model_selection=0,
                min_detection_confidence=0.5,
            ) as face_detection:
                while not self._stop_event.is_set() and cap.isOpened():
                    success, frame = cap.read()
                    if not success:
                        continue

                    image = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
                    detection_results = face_detection.process(image)

                    if detection_results.detections:
                        for detection in detection_results.detections:
                            bbox = detection.location_data.relative_bounding_box
                            ih, iw, _ = image.shape
                            x = int(bbox.xmin * iw)
                            y = int(bbox.ymin * ih)
                            w = int(bbox.width * iw)
                            h = int(bbox.height * ih)
                            cv2.rectangle(image, (x, y), (x + w, y + h), (0, 255, 0), 2)
                            cv2.putText(
                                image,
                                "Face Detected",
                                (x, max(15, y - 10)),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.5,
                                (0, 255, 0),
                                1,
                            )

                    results = face_mesh.process(image)
                    image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

                    if results.multi_face_landmarks:
                        face_count = len(results.multi_face_landmarks)
                        cv2.putText(
                            image,
                            f"Faces: {face_count}",
                            (20, 25),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            (0, 255, 255),
                            2,
                        )
                        if face_count > 1:
                            cv2.putText(
                                image,
                                "Multiple Faces Detected",
                                (20, 50),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.65,
                                (0, 0, 255),
                                2,
                            )

                        for face_landmarks in results.multi_face_landmarks:
                            mp_drawing.draw_landmarks(
                                image=image,
                                landmark_list=face_landmarks,
                                landmark_drawing_spec=drawing_spec,
                                connection_drawing_spec=drawing_spec,
                            )

                            face_3d: list[list[float]] = []
                            face_2d: list[list[float]] = []
                            nose_2d = (0, 0)
                            nose_3d = (0.0, 0.0, 0.0)

                            for idx, lm in enumerate(face_landmarks.landmark):
                                if idx in (33, 263, 1, 61, 291, 199):
                                    x_coord = int(lm.x * image.shape[1])
                                    y_coord = int(lm.y * image.shape[0])
                                    if idx == 1:
                                        nose_2d = (x_coord, y_coord)
                                        nose_3d = (
                                            lm.x * image.shape[1],
                                            lm.y * image.shape[0],
                                            lm.z * 3000,
                                        )
                                    face_2d.append([x_coord, y_coord])
                                    face_3d.append([x_coord, y_coord, lm.z])

                            if len(face_2d) < 6 or len(face_3d) < 6:
                                continue

                            face_2d_np = np.array(face_2d, dtype=np.float64)
                            face_3d_np = np.array(face_3d, dtype=np.float64)

                            focal_length = float(image.shape[1])
                            cam_matrix = np.array(
                                [
                                    [focal_length, 0, image.shape[1] / 2],
                                    [0, focal_length, image.shape[0] / 2],
                                    [0, 0, 1],
                                ]
                            )
                            dist_matrix = np.zeros((4, 1), dtype=np.float64)

                            solved, rot_vec, trans_vec = cv2.solvePnP(
                                face_3d_np,
                                face_2d_np,
                                cam_matrix,
                                dist_matrix,
                            )
                            if not solved:
                                continue

                            rmat, _ = cv2.Rodrigues(rot_vec)
                            angles, _, _, _, _, _ = cv2.RQDecomp3x3(rmat)

                            x_angle = angles[0] * 360
                            y_angle = angles[1] * 360
                            z_angle = angles[2] * 360

                            attention_status = "Focused"
                            direction = "Forward"
                            if y_angle < -10:
                                direction = "Looking Left"
                                attention_status = "Distracted"
                            elif y_angle > 10:
                                direction = "Looking Right"
                                attention_status = "Distracted"
                            elif x_angle < -10:
                                direction = "Looking Down"
                                attention_status = "Distracted"
                            elif x_angle > 10:
                                direction = "Looking Up"
                                attention_status = "Distracted"

                            if attention_status == "Distracted":
                                self._publish_alert(
                                    message=f"You seem distracted ({direction}). Please focus on the lesson.",
                                    direction=direction,
                                )
                                cv2.putText(
                                    image,
                                    "ALERT: Please focus on class",
                                    (20, 80),
                                    cv2.FONT_HERSHEY_SIMPLEX,
                                    0.75,
                                    (0, 0, 255),
                                    2,
                                )

                            p1 = (int(nose_2d[0]), int(nose_2d[1]))
                            p2 = (int(nose_2d[0] + y_angle * 10), int(nose_2d[1]))
                            cv2.line(image, p1, p2, (255, 0, 0), 3)

                            status_color = (0, 0, 255) if attention_status == "Distracted" else (0, 255, 0)
                            cv2.putText(
                                image,
                                f"Status: {attention_status}",
                                (20, 110),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.6,
                                status_color,
                                2,
                            )
                            cv2.putText(
                                image,
                                direction,
                                (20, 135),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.55,
                                (0, 255, 0),
                                2,
                            )
                            cv2.putText(
                                image,
                                f"x: {np.round(x_angle, 2)} y: {np.round(y_angle, 2)} z: {np.round(z_angle, 2)}",
                                (20, 160),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.5,
                                (0, 0, 255),
                                1,
                            )

                    if self._show_window:
                        cv2.imshow("Tutor Attention Monitor", image)
                        if cv2.waitKey(10) & 0xFF == ord("q"):
                            self._stop_event.set()
                            break
        except Exception:
            with self._lock:
                self._latest_alert = {
                    "message": "Attention monitor encountered an error.",
                    "direction": "monitor_error",
                    "timestamp": int(time.time()),
                }
        finally:
            cap.release()
            if self._show_window:
                try:
                    cv2.destroyWindow("Tutor Attention Monitor")
                except Exception:
                    cv2.destroyAllWindows()
            with self._lock:
                self._running = False
                self._thread = None


_monitor = AttentionMonitor()


def start_attention_monitor() -> dict[str, Any]:
    return _monitor.start()


def stop_attention_monitor() -> dict[str, Any]:
    return _monitor.stop()


def consume_attention_alert() -> dict[str, Any] | None:
    return _monitor.consume_alert()


def get_attention_monitor_status() -> dict[str, Any]:
    return _monitor.status()
