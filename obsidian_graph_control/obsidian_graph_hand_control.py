#!/usr/bin/env python3
"""
Obsidian Graph View - Hand Controller
Điều khiển Graph View bằng webcam thông qua MediaPipe + OpenCV + PyAutoGUI.

Cử chỉ:
- Chỉ giơ ngón trỏ: di chuyển con trỏ.
- Chụm ngón cái + ngón trỏ: giữ chuột trái; thả ra để click.
  * Chụm và kéo trên vùng trống của Graph View để pan sơ đồ.
  * Chụm và kéo trên node để di chuyển node.
- Giơ ngón trỏ + ngón giữa: cuộn/zoom theo chuyển động lên xuống.
- Nắm bàn tay: tạm dừng điều khiển chuột.
- Nhấn Q trong cửa sổ camera để thoát.

Lưu ý:
- Mở Obsidian -> Graph View trước khi chạy.
- Khi pan, đặt con trỏ lên vùng trống, không đặt lên node.
- Trên Wayland/Hyprland, ứng dụng Python có thể không được phép giả lập chuột.
  Nếu con trỏ không hoạt động, thử phiên X11 hoặc cấu hình ydotool riêng.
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

# Vùng bàn tay trong khung camera được ánh xạ sang màn hình.
# Tăng các giá trị này nếu con trỏ quá nhạy.
FRAME_MARGIN = 0.12
SMOOTHING = 0.28
PINCH_THRESHOLD = 0.045
SCROLL_SENSITIVITY = 85
WINDOW_NAME = "Obsidian Hand Controller"

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.0


def distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def finger_is_up(hand, tip_id, pip_id):
    """Kiểm tra ngón tay có duỗi hay không (trục y ảnh hướng xuống)."""
    return hand.landmark[tip_id].y < hand.landmark[pip_id].y


def draw_label(image, text, y, color=(255, 255, 255)):
    cv2.putText(
        image, text, (18, y), cv2.FONT_HERSHEY_SIMPLEX,
        0.65, color, 2, cv2.LINE_AA
    )


def main():
    screen_w, screen_h = pyautogui.size()
    cap = cv2.VideoCapture(CAMERA_INDEX)

    if not cap.isOpened():
        print("Không mở được webcam. Hãy kiểm tra CAMERA_INDEX hoặc quyền camera.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)

    mp_hands = mp.solutions.hands
    mp_draw = mp.solutions.drawing_utils

    smooth_x, smooth_y = screen_w / 2, screen_h / 2
    previous_scroll_y = None
    mouse_held = False
    last_hand_seen = time.time()

    print("Đã khởi động. Mở Obsidian Graph View để bắt đầu.")
    print("Q: thoát | Nắm tay: tạm dừng | Ctrl+C: dừng trong terminal")

    try:
        with mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            model_complexity=1,
            min_detection_confidence=0.65,
            min_tracking_confidence=0.60,
        ) as hands:

            while True:
                ok, frame = cap.read()
                if not ok:
                    print("Không đọc được hình ảnh từ webcam.")
                    break

                frame = cv2.flip(frame, 1)
                frame = cv2.resize(frame, (CAMERA_WIDTH, CAMERA_HEIGHT))
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                result = hands.process(rgb)

                status = "No hand detected"
                status_color = (0, 180, 255)

                if result.multi_hand_landmarks:
                    hand_marks = result.multi_hand_landmarks[0]
                    lm = hand_marks.landmark
                    last_hand_seen = time.time()

                    mp_draw.draw_landmarks(
                        frame, hand_marks, mp_hands.HAND_CONNECTIONS
                    )

                    index_up = finger_is_up(hand_marks, 8, 6)
                    middle_up = finger_is_up(hand_marks, 12, 10)
                    ring_up = finger_is_up(hand_marks, 16, 14)
                    pinky_up = finger_is_up(hand_marks, 20, 18)

                    pinch = distance(lm[4], lm[8]) < PINCH_THRESHOLD
                    two_fingers = index_up and middle_up and not ring_up and not pinky_up
                    fist = not index_up and not middle_up and not ring_up and not pinky_up

                    # Tọa độ đầu ngón trỏ -> tọa độ màn hình.
                    raw_x = (lm[8].x - FRAME_MARGIN) / (1 - 2 * FRAME_MARGIN)
                    raw_y = (lm[8].y - FRAME_MARGIN) / (1 - 2 * FRAME_MARGIN)
                    raw_x = max(0.0, min(1.0, raw_x))
                    raw_y = max(0.0, min(1.0, raw_y))

                    target_x = raw_x * screen_w
                    target_y = raw_y * screen_h
                    smooth_x += (target_x - smooth_x) * SMOOTHING
                    smooth_y += (target_y - smooth_y) * SMOOTHING

                    # Vẽ điểm điều khiển ở đầu ngón trỏ.
                    px = int(lm[8].x * CAMERA_WIDTH)
                    py = int(lm[8].y * CAMERA_HEIGHT)
                    cv2.circle(frame, (px, py), 10, (0, 255, 0), -1)

                    if fist:
                        status = "PAUSED - open your hand"
                        status_color = (0, 165, 255)
                        previous_scroll_y = None
                        if mouse_held:
                            pyautogui.mouseUp(button="left")
                            mouse_held = False

                    elif two_fingers and not pinch:
                        status = "ZOOM / SCROLL"
                        status_color = (255, 200, 0)
                        if mouse_held:
                            pyautogui.mouseUp(button="left")
                            mouse_held = False

                        # Di chuyển bàn tay lên/xuống để zoom Graph View.
                        current_y = (lm[8].y + lm[12].y) / 2
                        if previous_scroll_y is not None:
                            delta = previous_scroll_y - current_y
                            if abs(delta) > 0.012:
                                amount = int(delta * SCROLL_SENSITIVITY)
                                if amount:
                                    pyautogui.moveTo(
                                        int(smooth_x), int(smooth_y),
                                        duration=0
                                    )
                                    pyautogui.scroll(amount)
                        previous_scroll_y = current_y

                    else:
                        previous_scroll_y = None
                        pyautogui.moveTo(
                            int(smooth_x), int(smooth_y), duration=0
                        )

                        if pinch:
                            status = "DRAG / CLICK - release fingers to finish"
                            status_color = (0, 255, 0)
                            if not mouse_held:
                                pyautogui.mouseDown(button="left")
                                mouse_held = True
                        else:
                            status = "CURSOR - pinch to click/drag"
                            status_color = (255, 255, 255)
                            if mouse_held:
                                pyautogui.mouseUp(button="left")
                                mouse_held = False

                else:
                    previous_scroll_y = None
                    # Tự nhả chuột nếu bàn tay biến mất để tránh kẹt nút.
                    if mouse_held and time.time() - last_hand_seen > 0.35:
                        pyautogui.mouseUp(button="left")
                        mouse_held = False

                draw_label(frame, "OBSIDIAN GRAPH - HAND CONTROL", 30)
                draw_label(frame, status, 62, status_color)
                draw_label(frame, "Index: move | Pinch: click/drag | Two fingers: zoom",  CAMERA_HEIGHT - 42)
                draw_label(frame, "Fist: pause | Q: quit", CAMERA_HEIGHT - 14)

                cv2.imshow(WINDOW_NAME, frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q") or key == ord("Q"):
                    break

    except pyautogui.FailSafeException:
        print("\nĐã kích hoạt PyAutoGUI failsafe (con trỏ ở góc trên trái).")
    except KeyboardInterrupt:
        print("\nĐã dừng bởi người dùng.")
    finally:
        if mouse_held:
            try:
                pyautogui.mouseUp(button="left")
            except Exception:
                pass
        cap.release()
        cv2.destroyAllWindows()
        print("Đã tắt Hand Controller.")


if __name__ == "__main__":
    main()
