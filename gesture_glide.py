# stable_glide.py
import cv2
import pyautogui
import os
import time
import numpy as np
from cvzone.HandTrackingModule import HandDetector
from collections import deque

# -------- SETTINGS --------
CAM_INDEX = 0              # 0 = PC cam, 1 = iVCam (change if needed)
FRAME_W, FRAME_H = 960, 540 # camera capture resolution (tweak for speed)
DETECTION_CONF = 0.7        # media pipe detection confidence (0.5-0.85)
MAX_HANDS = 1
GESTURE_COOLDOWN = 2.0      # seconds between same gesture actions
STABLE_FRAMES_REQUIRED = 3  # must see same gesture this many processed frames to act
PROCESS_EVERY_N_FRAMES = 1  # process every frame (increase to 2 to reduce CPU)
FLIP_HORIZONTAL = False     # set True if your video is mirrored and you need flip

# PowerPoint path (update to your path if needed)
PPT_PATH = r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE"

# -------- STATE --------
last_action_time = 0.0
frame_count = 0
# queue of last observed gesture patterns (for stability)
gesture_queue = deque(maxlen=STABLE_FRAMES_REQUIRED)
# mapping last fired time per gesture name (extra safety)
last_fired = {}

# smoothing for pointer
smoothening = 6
plocX, plocY = 0, 0
clocX, clocY = 0, 0

# screen size for pointer mapping
screen_w, screen_h = pyautogui.size()

# Initialize camera + detector
cap = cv2.VideoCapture(CAM_INDEX)
cap.set(3, FRAME_W)
cap.set(4, FRAME_H)
detector = HandDetector(detectionCon=DETECTION_CONF, maxHands=MAX_HANDS)

print("Starting stable GLIDE. Press 'q' to quit.")

# helper: human-readable name for a fingers pattern
def pattern_name(fingers):
    # returns string key for pattern
    return ''.join(['1' if f==1 else '0' for f in fingers])

# helper: stable check
def is_stable_pattern(key):
    # pattern must appear STABLE_FRAMES_REQUIRED times in the recent queue
    return len(gesture_queue) == STABLE_FRAMES_REQUIRED and all(x == key for x in gesture_queue)

# helper: attempt fire (ensures global cooldown)
def try_fire(name):
    global last_action_time
    now = time.time()
    if now - last_action_time < GESTURE_COOLDOWN:
        return False
    # also per-gesture cooldown optionally
    last_action_time = now
    last_fired[name] = now
    return True

# main loop
prev_time = time.time()
while True:
    success, img = cap.read()
    if not success:
        print("Camera not detected!")
        break

    frame_count += 1
    # optionally skip frames for performance
    if PROCESS_EVERY_N_FRAMES > 1 and (frame_count % PROCESS_EVERY_N_FRAMES != 0):
        # still show image
        cv2.imshow("GLIDE Stable Control", img)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
        continue

    # optionally flip horizontally (toggle if mirrored)
    if FLIP_HORIZONTAL:
        img = cv2.flip(img, 1)

    hands, img = detector.findHands(img, draw=True)  # draw True for debug

    # FPS display
    curr_time = time.time()
    fps = 1 / (curr_time - prev_time) if (curr_time - prev_time) > 0 else 0
    prev_time = curr_time
    cv2.putText(img, f"FPS: {int(fps)}", (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,255,0), 2)

    # default show mode.;
    cv2.putText(img, f"Mode: Stable (need {STABLE_FRAMES_REQUIRED} frames)", (10, 45),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200,200,0), 2)

    if hands:
        hand = hands[0]
        handType = hand["type"]  # "Right" or "Left"
        lmList = hand["lmList"]
        fingers = detector.fingersUp(hand)  # list of 5 ints 0/1
        key = pattern_name(fingers)  # e.g. "01000"

        # push to queue for stability checking
        gesture_queue.append(key)

        # draw pattern text
        cv2.putText(img, f"{handType} {fingers}", (10, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2)

        # Only consider right hand gestures
        if handType == "Right":
            # check stability: only act if stable
            if is_stable_pattern(key):
                # NEXT - index only -> [0,1,0,0,0] => "01000"
                if key == "01000":
                    if try_fire("next"):
                        pyautogui.press('right')
                        print("➡️ Next Slide")

                # PREV - thumb only -> [1,0,0,0,0] => "10000"
                elif key == "10000":
                    if try_fire("prev"):
                        pyautogui.press('left')
                        print("⬅️ Previous Slide")

                # OPEN PPT - all 5 -> "11111"
                elif key == "11111":
                    if try_fire("open_ppt"):
                        try:
                            os.startfile(PPT_PATH)
                            print("🟢 PowerPoint opened")
                        except Exception as e:
                            print("Failed to open PPT:", e)

                # UNDO - thumb+index+pinky -> [1,1,0,0,1] => "11001"
                elif key == "01001":  # thumb + pinky gesture
                    if try_fire("open_files"):
                            pyautogui.hotkey('ctrl', 'o')
                            print("📂 Open File Menu inside PPT")


                        # CLOSE PPT - index + pinky
                elif key == "11001" and try_fire("close_ppt"):
                            os.system("taskkill /im POWERPNT.EXE /f")
                            print("🔴 PowerPoint Closed")


                # POINTER MODE - index+middle -> [0,1,1,0,0] => "01100"
                elif key == "01100":
                    # map index fingertip (lmList[8]) to screen and smooth
                    x_cam, y_cam = lmList[8][0], lmList[8][1]
                    # flip x for mirror feel if FLIP_HORIZONTAL is False (camera physical mirror)
                    # we will flip horizontally by default here (user-friendly)
                    x_source = FRAME_W - x_cam
                    # map to screen
                    x_screen = np.interp(x_source, [0, FRAME_W], [0, screen_w])
                    y_screen = np.interp(y_cam, [0, FRAME_H], [0, screen_h])
                    # smooth
                    clocX = plocX + (x_screen - plocX) / smoothening
                    clocY = plocY + (y_screen - plocY) / smoothening
                    pyautogui.moveTo(clocX, clocY)
                    plocX, plocY = clocX, clocY
                    # pointer does not consume cooldown (so you can move freely). If you want clicks to debounce, they use cooldown below.
                    # show pointer coords
                    cv2.circle(img, (int(x_cam), int(y_cam)), 8, (255,0,0), cv2.FILLED)
                    cv2.putText(img, f"Pointer ({int(x_screen)},{int(y_screen)})", (10,110), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255,0,0), 2)

                # CLICK / SELECT - thumb+index+middle -> [1,1,1,0,0] => "11100"
                elif key == "11100":
                    if try_fire("click"):
                        pyautogui.click()
                        print("🖱 Clicked / Selected")

                # Add more gesture checks here...
            else:
                # not yet stable, keep showing a small indicator
                cv2.putText(img, f"Stabilizing: {len(gesture_queue)}/{STABLE_FRAMES_REQUIRED}", (10, 140),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,200,200), 2)
        else:
            cv2.putText(img, "Waiting for Right hand...", (10, 140), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,150,255), 2)
    else:
        # no hands - clear queue
        gesture_queue.clear()

    # draw cooldown indicator
    if last_action_time > 0:
        since = time.time() - last_action_time
        cd = max(0, GESTURE_COOLDOWN - since)
        cv2.putText(img, f"Cooldown: {cd:.1f}s", (10, 165), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200,100,0), 2)

    cv2.imshow("GLIDE Stable Control", img)
    key = cv2.waitKey(1) & 0xFF
    if key == ord('q'):
        break
    if key == ord('f'):  # quick toggle flip
        FLIP_HORIZONTAL = not FLIP_HORIZONTAL
        print("FLIP_HORIZONTAL =", FLIP_HORIZONTAL)

# cleanup
cap.release()
cv2.destroyAllWindows()
