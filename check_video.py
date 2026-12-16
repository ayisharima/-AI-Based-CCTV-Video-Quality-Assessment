import sys

import cv2


def main():
    if len(sys.argv) != 2:
        print("Usage: python check_video.py <video_path>")
        sys.exit(1)

    path = sys.argv[1]
    cap = cv2.VideoCapture(path)
    opened = cap.isOpened()
    print(f"Opened: {opened}")
    if not opened:
        sys.exit(1)

    print(f"Width: {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}")
    print(f"Height: {int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}")
    print(f"FPS: {cap.get(cv2.CAP_PROP_FPS)}")
    print(f"Frame count: {int(cap.get(cv2.CAP_PROP_FRAME_COUNT))}")

    ok, frame = cap.read()
    if ok:
        cv2.imwrite("first_frame.jpg", frame)
        print("Saved first frame to first_frame.jpg")
    else:
        print("Could not read first frame")
    cap.release()


if __name__ == "__main__":
    main()
