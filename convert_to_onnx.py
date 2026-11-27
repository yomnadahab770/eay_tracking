# ==========================================
# AURA - L2CS-Net to ONNX Converter
# Professional Model Exporter
# ==========================================

import os
import torch
import torch.nn as nn
from torchvision.models import resnet50
from pathlib import Path

# ─── 1. تعريف معمارية الموديل بالظبط زي ما هي في النظام ──────────────
class L2CSNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.backbone = resnet50(weights=None)
        self.backbone.fc = nn.Identity()
        self.fc_yaw_gaze = nn.Linear(2048, 90)
        self.fc_pitch_gaze = nn.Linear(2048, 90)

    def forward(self, x):
        feat = self.backbone(x)
        yaw = self.fc_yaw_gaze(feat)
        pitch = self.fc_pitch_gaze(feat)
        return yaw, pitch

def convert_model():
    print("=" * 60)
    print("🔄 AURA Model Converter: PyTorch (.pkl) to ONNX")
    print("=" * 60)

    # تحديد مسارات الملفات
    base_dir = Path(__file__).parent.resolve()
    models_dir = base_dir / "models"
    pkl_path = models_dir / "L2CSNet_gaze360.pkl"
    onnx_path = models_dir / "L2CSNet_gaze360.onnx"

    if not pkl_path.exists():
        print(f"❌ Error: Model file not found at {pkl_path}")
        return

    print("⏳ 1. Initializing L2CS-Net Architecture...")
    net = L2CSNet()
    
    print("📥 2. Loading PyTorch Weights (.pkl)...")
    device = torch.device('cpu') # التحويل دايماً يفضل يكون على الـ CPU
    checkpoint = torch.load(str(pkl_path), map_location=device, weights_only=False)
    
    # تنظيف وتجهيز القاموس بتاع الأوزان (زي ما عملنا في محرك الكاميرا)
    if isinstance(checkpoint, dict) and 'state_dict' in checkpoint:
        state_dict = checkpoint['state_dict']
    else:
        state_dict = checkpoint if isinstance(checkpoint, dict) else checkpoint.state_dict()

    new_state_dict = {}
    for k, v in state_dict.items():
        if not k.startswith('backbone.') and not k.startswith('fc_'):
            new_state_dict[f"backbone.{k}"] = v
        else:
            new_state_dict[k] = v

    # تركيب الأوزان على المعمارية
    net.load_state_dict(new_state_dict, strict=False)
    net.eval() # لازم الموديل يكون في وضع التقييم (Evaluation) قبل التحويل
    print("✅ Weights loaded successfully!")

    print("⚙️ 3. Preparing dummy input tensor (3 channels, 448x448)...")
    # عمل مدخل وهمي بنفس أبعاد الصورة اللي الكاميرا بتبعتها
    dummy_input = torch.randn(1, 3, 448, 448, device=device)

    print("🚀 4. Exporting to ONNX format...")
    try:
        torch.onnx.export(
            net,                           # الموديل
            dummy_input,                   # المدخل الوهمي
            str(onnx_path),                # مسار الحفظ
            export_params=True,            # حفظ الأوزان جوه الملف
            opset_version=14,              # إصدار التوافق (14 ممتاز ومستقر)
            do_constant_folding=True,      # تسريع الموديل بدمج الثوابت (Optimization)
            input_names=['input'],         # اسم المدخل الليONNX هيستخدمه
            output_names=['yaw', 'pitch'], # أسماء المخرجات
            dynamic_axes={                 # السماح بتغيير حجم الـ Batch مستقبلاً لو احتجنا
                'input': {0: 'batch_size'},
                'yaw': {0: 'batch_size'},
                'pitch': {0: 'batch_size'}
            }
        )
        print("=" * 60)
        print(f"🎉 SUCCESS: Model successfully exported to ONNX!")
        print(f"📁 Location: {onnx_path}")
        print(f"⚖️ Size: {os.path.getsize(onnx_path) / (1024*1024):.2f} MB")
        print("=" * 60)
        print("💡 You can now run main_v2.py and it will automatically use the ultra-fast ONNX engine.")
        
    except Exception as e:
        print(f"❌ Error during export: {e}")

if __name__ == "__main__":
    # لازم نتأكد إن مكتبة onnx متسطبة
    try:
        import onnx
        import onnxruntime as ort
    except ImportError:
        print("⚠️ 'onnx' library is missing. Installing it now...")
        os.system("pip install onnx onnxruntime")
        print("✅ Installed. Proceeding with conversion...\n")
        
    convert_model()