import sys, time, statistics, psutil, cv2
from ultralytics import YOLO

video = sys.argv[1] if len(sys.argv) > 1 else "samples/person.mp4"
imgsz = int(sys.argv[2]) if len(sys.argv) > 2 else 640
model = YOLO("models/yolov8n.pt")
cap = cv2.VideoCapture(video)
psutil.cpu_percent(None)
times, n = [], 0
t0 = time.perf_counter()
while True:
    ok, frame = cap.read()
    if not ok:
        break
    t = time.perf_counter()
    model.predict(frame, imgsz=imgsz, verbose=False)
    times.append((time.perf_counter() - t) * 1000)
    n += 1
total = time.perf_counter() - t0
print(f"images: {n}  fps: {n/total:.1f}  inférence moy: {statistics.mean(times):.0f} ms  "
      f"p95: {sorted(times)[int(len(times)*.95)]:.0f} ms  CPU: {psutil.cpu_percent(None)}%")