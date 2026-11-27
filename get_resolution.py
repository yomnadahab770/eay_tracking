import tkinter as tk
import ctypes

# الطريقة الأولى: عبر tkinter
root = tk.Tk()
root.withdraw()
w_tk = root.winfo_screenwidth()
h_tk = root.winfo_screenheight()
root.destroy()
print(f"Tkinter screen size: {w_tk} x {h_tk}")

# الطريقة الثانية: عبر Windows API (أكثر دقة مع DPI)
try:
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    w_api = user32.GetSystemMetrics(0)
    h_api = user32.GetSystemMetrics(1)
    print(f"Windows API (DPI aware): {w_api} x {h_api}")
except Exception as e:
    print(f"Error: {e}")