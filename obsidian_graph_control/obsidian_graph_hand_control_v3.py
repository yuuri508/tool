#!/usr/bin/env python3
"""
Obsidian Graph View - Hand Controller V3
Single-hand controls preserve the V1 gestures.
Dual-hand mode adds independent hand roles and two-hand zoom.

Controls:
Single hand:
  - Index finger: move cursor
  - Thumb + index pinch: hold left mouse (click/drag)
  - Index + middle fingers: scroll/zoom
  - Fist: pause

Two hands:
  - Right hand: cursor and node drag
  - Left-hand pinch: pan (left hand temporarily owns the mouse)
  - Both index fingertips moving apart/together: zoom at current cursor
  - Right fist: pause

Press Q in the camera window to quit.
"""

import sys
import time
import math

try:
    import cv2
    import mediapipe as mp
    import pyautogui
except ImportError as exc:
    print(f"Thiếu thư viện: {exc}")
    print("Cài bằng: python -m pip install opencv-python mediapipe pyautogui")
    sys.exit(1)


# ------------------------- CONFIG -------------------------
CAMERA_INDEX = 0
CAMERA_WIDTH = 960
CAMERA_HEIGHT = 540

MIRROR_CAMERA = True
SWAP_HANDS = False

FRAME_MARGIN = 0.12
SMOOTHING = 0.28
PINCH_THRESHOLD = 0.045
SCROLL_SENSITIVITY = 85

TWO_HAND_ZOOM_DEADZONE = 0.012
TWO_HAND_ZOOM_SENSITIVITY = 90
ZOOM_INTERVAL = 0.045

HAND_LOST_RELEASE_SECONDS = 0.35
WINDOW_NAME = "Obsidian Hand Controller V3"

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.0


def distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def finger_is_up(hand, tip_id, pip_id):
    return hand.landmark[tip_id].y < hand.landmark[pip_id].y


def get_gestures(hand):
    lm = hand.landmark
    index_up = finger_is_up(hand, 8, 6)
    middle_up = finger_is_up(hand, 12, 10)
    ring_up = finger_is_up(hand, 16, 14)
    pinky_up = finger_is_up(hand, 20, 18)

    return {
        "pinch": distance(lm[4], lm[8]) < PINCH_THRESHOLD,
        "two_fingers": index_up and middle_up and not ring_up and not pinky_up,
        "fist": not index_up and not middle_up and not ring_up and not pinky_up,
        "index": lm[8],
        "palm": lm[9],
    }


def mapped_position(point, screen_w, screen_h):
    x = (point.x - FRAME_MARGIN) / (1 - 2 * FRAME_MARGIN)
    y = (point.y - FRAME_MARGIN) / (1 - 2 * FRAME_MARGIN)
    x = max(0.0, min(1.0, x))
    y = max(0.0, min(1.0, y))
    return x * screen_w, y * screen_h


def draw_text(image, text, y, color=(240, 240, 240), scale=0.62):
    cv2.putText(
        image, text, (18, y), cv2.FONT_HERSHEY_SIMPLEX,
        scale, color, 2, cv2.LINE_AA
    )


def release_mouse():
    try:
        pyautogui.mouseUp(button="left")
    except Exception:
        pass


class CursorController:
    """
    Relative handoff calibration:
    when control changes hands/modes, anchor the new hand to the current
    desktop cursor position. This prevents the cursor snapping to the
    new hand's absolute camera coordinate.
    """

    def __init__(self, screen_w, screen_h):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.owner = None
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.smooth_x, self.smooth_y = pyautogui.position()

    def move_from_hand(self, owner, point):
        raw_x, raw_y = mapped_position(point, self.screen_w, self.screen_h)

        if owner != self.owner:
            current_x, current_y = pyautogui.position()
            self.offset_x = current_x - raw_x
            self.offset_y = current_y - raw_y
            self.smooth_x, self.smooth_y = current_x, current_y
            self.owner = owner

        target_x = max(0, min(self.screen_w - 1, raw_x + self.offset_x))
        target_y = max(0, min(self.screen_h - 1, raw_y + self.offset_y))

        self.smooth_x += (target_x - self.smooth_x) * SMOOTHING
        self.smooth_y += (target_y - self.smooth_y) * SMOOTHING
        pyautogui.moveTo(int(self.smooth_x), int(self.smooth_y), duration=0)

    def reset_owner(self):
        self.owner = None


def main():
    screen_w, screen_h = pyautogui.size()
    cursor = CursorController(screen_w, screen_h)
    cap = cv2.VideoCapture(CAMERA_INDEX)

    if not cap.isOpened():
        print("Không mở được webcam. Kiểm tra CAMERA_INDEX hoặc quyền camera.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)

    if not hasattr(mp, "solutions"):
        print("MediaPipe hiện tại không có mp.solutions.")
        print("Hãy dùng môi trường Python tương thích, ví dụ mediapipe 0.10.x.")
        cap.release()
        return

    mp_hands = mp.solutions.hands
    mp_draw = mp.solutions.drawing_utils

    mouse_held = False
    last_control_seen = time.time()
    previous_single_scroll_y = None
    previous_two_hand_span = None
    last_zoom_time = 0.0

    print("Obsidian Hand Controller V3 đã khởi động.")
    print("Một tay: giữ toàn bộ thao tác V1.")
    print("Hai tay: phải = cursor, trái pinch = pan, hai tay = zoom.")
    print("Q: thoát | Ctrl+C: dừng")

    try:
        with mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            model_complexity=1,
            min_detection_confidence=0.65,
            min_tracking_confidence=0.60,
        ) as hands:

            while True:
                ok, frame = cap.read()
                if not ok:
                    print("Không đọc được hình ảnh từ webcam.")
                    break

                if MIRROR_CAMERA:
                    frame = cv2.flip(frame, 1)
                frame = cv2.resize(frame, (CAMERA_WIDTH, CAMERA_HEIGHT))
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                result = hands.process(rgb)

                detected = {}
                if result.multi_hand_landmarks:
                    handedness_list = result.multi_handedness or []

                    for i, hand_marks in enumerate(result.multi_hand_landmarks):
                        mp_draw.draw_landmarks(
                            frame, hand_marks, mp_hands.HAND_CONNECTIONS
                        )

                        label = "Unknown"
                        if i < len(handedness_list):
                            label = handedness_list[i].classification[0].label

                        if SWAP_HANDS:
                            label = {"Left": "Right", "Right": "Left"}.get(label, label)

                        if label not in ("Left", "Right"):
                            label = "Right" if "Right" not in detected else "Left"
                        if label in detected:
                            label = "Left" if label == "Right" else "Right"

                        detected[label] = {
                            "marks": hand_marks,
                            "gesture": get_gestures(hand_marks),
                        }

                        wrist = hand_marks.landmark[0]
                        cv2.putText(
                            frame, label.upper(),
                            (int(wrist.x * CAMERA_WIDTH), int(wrist.y * CAMERA_HEIGHT) - 18),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                            (80, 230, 255), 2, cv2.LINE_AA
                        )

                now = time.time()
                left = detected.get("Left")
                right = detected.get("Right")
                hand_count = len(detected)

                status = "NO HAND"
                detail = "Show one hand to control"
                color = (0, 180, 255)

                def stop_drag():
                    nonlocal mouse_held
                    if mouse_held:
                        release_mouse()
                        mouse_held = False

                # ---------------------- TWO-HAND MODE ----------------------
                if left and right:
                    lg = left["gesture"]
                    rg = right["gesture"]
                    left_index = lg["index"]
                    right_index = rg["index"]

                    if rg["fist"]:
                        status = "PAUSED"
                        detail = "Open your right hand to resume"
                        color = (0, 165, 255)
                        previous_two_hand_span = None
                        previous_single_scroll_y = None
                        stop_drag()
                        cursor.reset_owner()

                    elif lg["pinch"]:
                        # Pan takes temporary ownership of the one physical mouse.
                        # Right-hand cursor movement is suspended until pan ends.
                        status = "LEFT HAND PAN"
                        detail = "Left pinch + move over empty graph space"
                        color = (80, 230, 130)
                        cursor.move_from_hand("left-pan", left_index)
                        if not mouse_held:
                            pyautogui.mouseDown(button="left")
                            mouse_held = True
                        previous_two_hand_span = None
                        previous_single_scroll_y = None

                    elif not lg["pinch"] and not rg["pinch"]:
                        status = "TWO-HAND ZOOM"
                        detail = "Move index fingertips apart / together"
                        color = (255, 210, 70)

                        span = distance(left_index, right_index)
                        if previous_two_hand_span is not None:
                            delta = span - previous_two_hand_span
                            if abs(delta) >= TWO_HAND_ZOOM_DEADZONE:
                                amount = int(delta * TWO_HAND_ZOOM_SENSITIVITY)
                                if amount and now - last_zoom_time >= ZOOM_INTERVAL:
                                    # Intentionally do NOT move the cursor here.
                                    pyautogui.scroll(amount)
                                    last_zoom_time = now
                        previous_two_hand_span = span
                        previous_single_scroll_y = None
                        stop_drag()
                        cursor.reset_owner()

                    else:
                        # Right hand owns cursor and node drag.
                        status = "RIGHT HAND CONTROL"
                        detail = "Right index moves | right pinch clicks/drags"
                        color = (100, 220, 255)
                        cursor.move_from_hand("right-cursor", right_index)

                        if rg["pinch"]:
                            if not mouse_held:
                                pyautogui.mouseDown(button="left")
                                mouse_held = True
                            status = "RIGHT HAND DRAG"
                        else:
                            stop_drag()

                        previous_two_hand_span = None
                        previous_single_scroll_y = None

                    last_control_seen = now

                # ---------------------- ONE-HAND / FALLBACK MODE ----------------------
                elif hand_count == 1:
                    side = "Right" if right else "Left"
                    item = right if right else left
                    g = item["gesture"]
                    marks = item["marks"]
                    lm = marks.landmark
                    index = g["index"]

                    if g["fist"]:
                        status = "PAUSED"
                        detail = "Open your hand to resume"
                        color = (0, 165, 255)
                        previous_single_scroll_y = None
                        stop_drag()
                        cursor.reset_owner()

                    elif g["two_fingers"] and not g["pinch"]:
                        status = "ONE-HAND ZOOM"
                        detail = "Move two raised fingers up/down"
                        color = (255, 210, 70)

                        current_y = (lm[8].y + lm[12].y) / 2
                        if previous_single_scroll_y is not None:
                            delta = previous_single_scroll_y - current_y
                            if abs(delta) > 0.012:
                                amount = int(delta * SCROLL_SENSITIVITY)
                                if amount:
                                    # Keep zoom at the current cursor location.
                                    pyautogui.scroll(amount)
                        previous_single_scroll_y = current_y
                        stop_drag()
                        cursor.reset_owner()

                    else:
                        previous_single_scroll_y = None
                        cursor.move_from_hand(f"single-{side.lower()}", index)

                        if g["pinch"]:
                            status = "ONE-HAND DRAG"
                            detail = "Pinch to hold left mouse; release to finish"
                            color = (80, 230, 130)
                            if not mouse_held:
                                pyautogui.mouseDown(button="left")
                                mouse_held = True
                        else:
                            status = "ONE-HAND CURSOR"
                            detail = "Index moves | pinch to click/drag"
                            color = (235, 235, 235)
                            stop_drag()

                    previous_two_hand_span = None
                    last_control_seen = now

                else:
                    previous_single_scroll_y = None
                    previous_two_hand_span = None
                    cursor.reset_owner()
                    if mouse_held and now - last_control_seen > HAND_LOST_RELEASE_SECONDS:
                        stop_drag()

                # ---------------------- HUD ----------------------
                overlay = frame.copy()
                cv2.rectangle(overlay, (0, 0), (CAMERA_WIDTH, 112), (15, 18, 28), -1)
                cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

                draw_text(frame, "OBSIDIAN GRAPH  /  HAND CONTROLLER V3", 28)
                draw_text(frame, f"{status}  |  HANDS: {hand_count}/2", 60, color, 0.66)
                draw_text(frame, detail, 91, (220, 220, 220), 0.52)

                cv2.putText(
                    frame,
                    "ONE HAND: index / pinch / two fingers / fist",
                    (18, CAMERA_HEIGHT - 38), cv2.FONT_HERSHEY_SIMPLEX,
                    0.50, (230, 230, 230), 1, cv2.LINE_AA
                )
                cv2.putText(
                    frame, "TWO HANDS: RIGHT cursor | LEFT pinch pan | BOTH spread zoom | Q quit",
                    (18, CAMERA_HEIGHT - 14), cv2.FONT_HERSHEY_SIMPLEX,
                    0.43, (230, 230, 230), 1, cv2.LINE_AA
                )

                cv2.imshow(WINDOW_NAME, frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q")):
                    break

    except pyautogui.FailSafeException:
        print("\nPyAutoGUI failsafe: con trỏ ở góc trên trái. Đã dừng an toàn.")
    except KeyboardInterrupt:
        print("\nĐã dừng bởi người dùng.")
    finally:
        if mouse_held:
            release_mouse()
        cap.release()
        cv2.destroyAllWindows()
        print("Đã tắt Hand Controller V3.")


if __name__ == "__main__":
    main()
