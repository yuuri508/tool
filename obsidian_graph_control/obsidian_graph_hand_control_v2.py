#!/usr/bin/env python3
"""
Obsidian Graph View - Dual Hand Controller
------------------------------------------
Điều khiển Obsidian Graph View bằng 1 hoặc 2 bàn tay.

Điều khiển một tay (tương thích cách dùng phiên bản cũ):
- Ngón trỏ: di chuyển con trỏ.
- Chụm ngón cái + ngón trỏ: giữ chuột trái; thả ra để kết thúc click/drag.
- Giơ ngón trỏ + ngón giữa: cuộn/zoom theo chuyển động lên xuống.
- Nắm tay: tạm dừng.

Điều khiển hai tay:
- Tay phải: điều khiển con trỏ và pinch để click/kéo node.
- Tay trái: pinch để kéo/pan sơ đồ từ vùng trống.
- Hai tay cùng xuất hiện, không pinch: thay đổi khoảng cách hai ngón trỏ
  để zoom in/out (dùng con lăn chuột).

Lưu ý:
- Mở Obsidian -> Graph View trước khi chạy.
- Để pan, tay trái pinch trên vùng trống của Graph View rồi di chuyển.
- MediaPipe handedness được dùng để phân biệt trái/phải. Nếu webcam hoặc tư thế
  khiến nhãn bị đảo, đổi MIRROR_CAMERA hoặc SWAP_HANDS bên dưới.
- Trên Wayland/Hyprland, PyAutoGUI có thể không giả lập được input. Nếu vậy,
  cần cấu hình công cụ input tương thích Wayland như ydotool.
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


# ------------------------- CẤU HÌNH -------------------------
CAMERA_INDEX = 0
CAMERA_WIDTH = 960
CAMERA_HEIGHT = 540

MIRROR_CAMERA = True
SWAP_HANDS = False

FRAME_MARGIN = 0.12
SMOOTHING = 0.28
PINCH_THRESHOLD = 0.045
SCROLL_SENSITIVITY = 85

# Hai tay zoom: ngưỡng thay đổi khoảng cách giữa hai đầu ngón trỏ.
TWO_HAND_ZOOM_DEADZONE = 0.012
TWO_HAND_ZOOM_SENSITIVITY = 9.0

# Tự nhả chuột nếu tay điều khiển biến mất.
HAND_LOST_RELEASE_SECONDS = 0.35

WINDOW_NAME = "Obsidian Dual Hand Controller"

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.0


def distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def finger_is_up(hand, tip_id, pip_id):
    return hand.landmark[tip_id].y < hand.landmark[pip_id].y


def hand_gestures(hand):
    lm = hand.landmark
    index_up = finger_is_up(hand, 8, 6)
    middle_up = finger_is_up(hand, 12, 10)
    ring_up = finger_is_up(hand, 16, 14)
    pinky_up = finger_is_up(hand, 20, 18)

    return {
        "pinch": distance(lm[4], lm[8]) < PINCH_THRESHOLD,
        "two_fingers": (
            index_up and middle_up and not ring_up and not pinky_up
        ),
        "fist": not index_up and not middle_up and not ring_up and not pinky_up,
        "index_up": index_up,
        "palm": lm[9],
        "index": lm[8],
    }


def screen_position(point, screen_w, screen_h):
    raw_x = (point.x - FRAME_MARGIN) / (1 - 2 * FRAME_MARGIN)
    raw_y = (point.y - FRAME_MARGIN) / (1 - 2 * FRAME_MARGIN)
    raw_x = max(0.0, min(1.0, raw_x))
    raw_y = max(0.0, min(1.0, raw_y))
    return raw_x * screen_w, raw_y * screen_h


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


def main():
    screen_w, screen_h = pyautogui.size()
    cap = cv2.VideoCapture(CAMERA_INDEX)

    if not cap.isOpened():
        print("Không mở được webcam. Kiểm tra CAMERA_INDEX hoặc quyền camera.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)

    # MediaPipe Tasks/new API và API legacy khác nhau. File này dùng API
    # legacy mp.solutions, vì vậy cần mediapipe 0.10.x tương thích.
    if not hasattr(mp, "solutions"):
        print("MediaPipe hiện tại không có mp.solutions.")
        print("Hãy dùng môi trường Python 3.12 với mediapipe==0.10.21.")
        cap.release()
        return

    mp_hands = mp.solutions.hands
    mp_draw = mp.solutions.drawing_utils

    smooth_x, smooth_y = screen_w / 2, screen_h / 2
    mouse_held = False
    last_control_seen = time.time()
    previous_single_scroll_y = None
    previous_two_hand_span = None
    last_zoom_time = 0.0

    print("Obsidian Dual Hand Controller đã khởi động.")
    print("Tay phải: cursor/node | Tay trái: pan | Hai tay: zoom")
    print("Một tay vẫn hỗ trợ: cursor, pinch drag, hai ngón zoom, nắm tay pause.")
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

                        # Khi nhãn không rõ, dùng tay đầu tiên làm tay phải
                        # để vẫn có thể sử dụng như chế độ một tay.
                        if label not in ("Left", "Right"):
                            label = "Right" if "Right" not in detected else "Left"

                        # Tránh ghi đè nếu nhãn bị trùng.
                        if label in detected:
                            label = "Left" if label == "Right" else "Right"

                        detected[label] = {
                            "marks": hand_marks,
                            "gesture": hand_gestures(hand_marks),
                        }

                        wrist = hand_marks.landmark[0]
                        cv2.putText(
                            frame, label.upper(),
                            (int(wrist.x * CAMERA_WIDTH), int(wrist.y * CAMERA_HEIGHT) - 18),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                            (80, 230, 255), 2, cv2.LINE_AA
                        )

                status = "NO HAND"
                detail = "Show one or both hands to camera"
                color = (0, 180, 255)
                now = time.time()

                left = detected.get("Left")
                right = detected.get("Right")
                hand_count = len(detected)

                # ---------------------- HAI TAY ----------------------
                if left and right:
                    lg = left["gesture"]
                    rg = right["gesture"]
                    left_index = left["marks"].landmark[8]
                    right_index = right["marks"].landmark[8]

                    # Nắm tay phải là pause an toàn, đồng thời nhả chuột.
                    if rg["fist"]:
                        status = "PAUSED"
                        detail = "Open your right hand to resume"
                        color = (0, 165, 255)
                        previous_two_hand_span = None
                        previous_single_scroll_y = None
                        if mouse_held:
                            release_mouse()
                            mouse_held = False

                    # Hai tay không pinch: khoảng cách hai đầu ngón trỏ điều khiển zoom.
                    elif not lg["pinch"] and not rg["pinch"]:
                        status = "TWO-HAND ZOOM"
                        detail = "Move index fingertips apart / together"
                        color = (255, 210, 70)

                        span = distance(left_index, right_index)
                        if previous_two_hand_span is not None:
                            delta = span - previous_two_hand_span
                            if abs(delta) >= TWO_HAND_ZOOM_DEADZONE:
                                amount = int(delta * TWO_HAND_ZOOM_SENSITIVITY * 10)
                                if amount and now - last_zoom_time > 0.045:
                                    # Tâm zoom nằm giữa hai đầu ngón trỏ.
                                    center_x = (left_index.x + right_index.x) / 2
                                    center_y = (left_index.y + right_index.y) / 2
                                    sx, sy = screen_position(
                                        type("P", (), {"x": center_x, "y": center_y})(),
                                        screen_w, screen_h
                                    )
                                    pyautogui.moveTo(int(sx), int(sy), duration=0)
                                    pyautogui.scroll(amount)
                                    last_zoom_time = now
                        previous_two_hand_span = span
                        previous_single_scroll_y = None
                        if mouse_held:
                            release_mouse()
                            mouse_held = False

                    # Tay trái pinch: pan từ vị trí tay trái trên vùng trống.
                    elif lg["pinch"]:
                        status = "LEFT HAND PAN"
                        detail = "Left pinch + move on empty graph space"
                        color = (80, 230, 130)
                        sx, sy = screen_position(left_index, screen_w, screen_h)
                        smooth_x += (sx - smooth_x) * SMOOTHING
                        smooth_y += (sy - smooth_y) * SMOOTHING
                        pyautogui.moveTo(int(smooth_x), int(smooth_y), duration=0)
                        if not mouse_held:
                            pyautogui.mouseDown(button="left")
                            mouse_held = True
                        previous_two_hand_span = None
                        previous_single_scroll_y = None

                    # Tay phải pinch: click/drag node; nếu không pinch thì rê chuột.
                    else:
                        status = "RIGHT HAND CONTROL"
                        detail = "Right index moves | right pinch clicks/drags"
                        color = (100, 220, 255)
                        sx, sy = screen_position(right_index, screen_w, screen_h)
                        smooth_x += (sx - smooth_x) * SMOOTHING
                        smooth_y += (sy - smooth_y) * SMOOTHING
                        pyautogui.moveTo(int(smooth_x), int(smooth_y), duration=0)

                        if rg["pinch"]:
                            if not mouse_held:
                                pyautogui.mouseDown(button="left")
                                mouse_held = True
                            status = "RIGHT HAND DRAG"
                        elif mouse_held:
                            release_mouse()
                            mouse_held = False

                        previous_two_hand_span = None
                        previous_single_scroll_y = None

                    last_control_seen = now

                # ---------------------- MỘT TAY / FALLBACK ----------------------
                elif hand_count == 1:
                    side = "Right" if right else "Left"
                    item = right if right else left
                    marks = item["marks"]
                    g = item["gesture"]
                    lm = marks.landmark

                    # Tay trái đơn lẻ vẫn có thể điều khiển như phiên bản cũ.
                    index = lm[8]
                    sx, sy = screen_position(index, screen_w, screen_h)
                    smooth_x += (sx - smooth_x) * SMOOTHING
                    smooth_y += (sy - smooth_y) * SMOOTHING

                    if g["fist"]:
                        status = "PAUSED"
                        detail = "Open your hand to resume"
                        color = (0, 165, 255)
                        previous_single_scroll_y = None
                        if mouse_held:
                            release_mouse()
                            mouse_held = False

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
                                    pyautogui.moveTo(int(smooth_x), int(smooth_y), duration=0)
                                    pyautogui.scroll(amount)
                        previous_single_scroll_y = current_y
                        if mouse_held:
                            release_mouse()
                            mouse_held = False

                    else:
                        previous_single_scroll_y = None
                        pyautogui.moveTo(int(smooth_x), int(smooth_y), duration=0)
                        if g["pinch"]:
                            status = "ONE-HAND DRAG"
                            detail = "Pinch to hold left mouse; release to click"
                            color = (80, 230, 130)
                            if not mouse_held:
                                pyautogui.mouseDown(button="left")
                                mouse_held = True
                        else:
                            status = "ONE-HAND CURSOR"
                            detail = "Index moves | pinch to click/drag"
                            color = (235, 235, 235)
                            if mouse_held:
                                release_mouse()
                                mouse_held = False

                    last_control_seen = now
                    previous_two_hand_span = None

                else:
                    status = "NO HAND"
                    detail = "Show your hand to resume"
                    previous_single_scroll_y = None
                    previous_two_hand_span = None

                    if mouse_held and now - last_control_seen > HAND_LOST_RELEASE_SECONDS:
                        release_mouse()
                        mouse_held = False

                # ---------------------- HUD ----------------------
                overlay = frame.copy()
                cv2.rectangle(overlay, (0, 0), (CAMERA_WIDTH, 112), (15, 18, 28), -1)
                cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

                draw_text(frame, "OBSIDIAN GRAPH  /  DUAL HAND CONTROLLER", 28)
                draw_text(frame, f"{status}  |  HANDS: {hand_count}/2", 60, color, 0.66)
                draw_text(frame, detail, 91, (220, 220, 220), 0.52)

                cv2.putText(
                    frame,
                    "RIGHT: cursor + pinch drag   LEFT: pinch pan   BOTH: spread/together zoom",
                    (18, CAMERA_HEIGHT - 38), cv2.FONT_HERSHEY_SIMPLEX,
                    0.47, (230, 230, 230), 1, cv2.LINE_AA
                )
                cv2.putText(
                    frame, "FIST: pause   |   Q: quit",
                    (18, CAMERA_HEIGHT - 14), cv2.FONT_HERSHEY_SIMPLEX,
                    0.47, (230, 230, 230), 1, cv2.LINE_AA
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
        print("Đã tắt Dual Hand Controller.")


if __name__ == "__main__":
    main()
