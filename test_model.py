import torch
import cv2
from camera_engine import L2CSPipeline

pipe = L2CSPipeline()
cap = cv2.VideoCapture(0)
while True:
    ret, frame = cap.read()
    if not ret:
        break
    data = pipe.process_frame(frame)
    print(f"Yaw={data['yaw_deg']:.2f} Pitch={data['pitch_deg']:.2f} Source={data['source']}")
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break
cap.release()