#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试替代的屏幕颜色控制方案"""

import ctypes
import ctypes.wintypes as wintypes
import time

print("=" * 50)
print("测试替代方案")
print("=" * 50)
print()

# 方案 1: 尝试使用 SetDeviceGammaRampEx (Windows 8.1+)
print("方案 1: SetDeviceGammaRampEx (Windows 8.1+)")
print("-" * 40)

user32 = ctypes.WinDLL('user32.dll', use_last_error=True)
gdi32 = ctypes.WinDLL('gdi32.dll', use_last_error=True)

# 定义函数签名
GetDC = user32.GetDC
GetDC.argtypes = [wintypes.HWND]
GetDC.restype = wintypes.HDC

ReleaseDC = user32.ReleaseDC
ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
ReleaseDC.restype = ctypes.c_int

# 尝试 SetDeviceGammaRampEx
try:
    # 定义标志常量
    EDD_GET_DEVICE_NAMESPACE = 0x00000001

    # 定义 GammaRamp 结构
    class GammaRamp(ctypes.Structure):
        _fields_ = [
            ("red", ctypes.c_ushort * 256),
            ("green", ctypes.c_ushort * 256),
            ("blue", ctypes.c_ushort * 256),
        ]

    hdc = GetDC(0)
    print(f"获取 DC: {hdc}")

    # 构建测试 Ramp
    ramp = GammaRamp()
    for i in range(256):
        value = int((i / 255.0) ** (1.0 / 2.2) * 65535)
        ramp.red[i] = int(value * 1.0)
        ramp.green[i] = int(value * 0.8)
        ramp.blue[i] = int(value * 0.5)

    # 尝试标准 SetDeviceGammaRamp
    print("\n尝试标准 SetDeviceGammaRamp...")
    result = gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp))
    print(f"结果: {result}")
    if result == 0:
        print("❌ 标准 SetDeviceGammaRamp 失败")

        # 尝试 SetDeviceGammaRampEx
        print("\n尝试 SetDeviceGammaRampEx...")
        try:
            SetDeviceGammaRampEx = gdi32.SetDeviceGammaRampEx
            SetDeviceGammaRampEx.argtypes = [wintypes.HDC, ctypes.POINTER(GammaRamp), ctypes.DWORD]
            SetDeviceGammaRampEx.restype = ctypes.c_int

            result_ex = SetDeviceGammaRampEx(hdc, ctypes.byref(ramp), 0)
            print(f"结果: {result_ex}")
            if result_ex != 0:
                print("✅ SetDeviceGammaRampEx 成功")
            else:
                print("❌ SetDeviceGammaRampEx 失败")
        except Exception as e:
            print(f"❌ SetDeviceGammaRampEx 不可用: {e}")
    else:
        print("✅ 标准 SetDeviceGammaRamp 成功")

    ReleaseDC(0, hdc)

except Exception as e:
    print(f"❌ 方案 1 错误: {e}")

print()

# 方案 2: 尝试使用 ICC 色彩配置文件
print("方案 2: ICC 色彩配置文件")
print("-" * 40)
print("需要使用 Windows Color System (WCS) API")
print("这涉及复杂的 COM 接口，需要安装色彩配置文件")
print("暂不实现")
print()

# 方案 3: 尝试使用 DisplayConfiguration API
print("方案 3: DisplayConfiguration API")
print("-" * 40)
print("Windows 8.1+ 提供了新的显示器配置 API")
print("但主要用于亮度控制，不直接支持色温")
print("暂不实现")
print()

# 方案 4: 使用第三方库 - wmi
print("方案 4: WMI 查询显示器信息")
print("-" * 40)
try:
    import wmi
    c = wmi.WMI()
    monitors = c.Win32_DesktopMonitor()
    print(f"检测到 {len(monitors)} 个显示器")
    for i, m in enumerate(monitors):
        print(f"显示器 {i+1}: {m.Name}")
    print("注意: WMI 只能查询，不能控制色温")
except ImportError:
    print("需要安装: pip install wmi pywin32")
    print("但 WMI 无法控制色温")
except Exception as e:
    print(f"❌ WMI 错误: {e}")
print()

# 方案 5: 使用第三方库 - screen-brightness-control
print("方案 5: screen-brightness-control 库")
print("-" * 40)
try:
    import screen_brightness_control as sbc
    print("✅ screen-brightness-control 可用")
    current = sbc.get_brightness()
    print(f"当前亮度: {current}%")

    # 测试调节亮度
    print("测试调节亮度到 50%...")
    sbc.set_brightness(50)
    time.sleep(1)
    print("恢复亮度...")
    sbc.set_brightness(current)
    print("✅ 亮度控制成功")

    print("注意: 此库只支持亮度，不支持色温")
except ImportError:
    print("需要安装: pip install screen-brightness-control")
    print("但只支持亮度控制，不支持色温")
except Exception as e:
    print(f"❌ screen-brightness-control 错误: {e}")
print()

# 方案 6: 使用第三方库 - display
print("方案 6: display 库")
print("-" * 40)
try:
    from display import Display
    d = Display()
    print(f"显示器数量: {d.get_display_count()}")
    print("注意: display 库主要用于多显示器管理，不支持色温")
except ImportError:
    print("需要安装: pip install display")
    print("但主要管理多显示器，不支持色温")
except Exception as e:
    print(f"❌ display 错误: {e}")
print()

# 方案 7: 使用 f.lux 风格的方案 - 覆盖颜色
print("方案 7: 覆盖颜色窗口")
print("-" * 40)
print("创建一个全屏半透明窗口覆盖整个桌面")
print("使用 Tkinter 或 PyQt 实现")
try:
    import tkinter as tk
    import threading

    root = tk.Tk()
    root.attributes('-fullscreen', True)
    root.attributes('-topmost', True)
    root.attributes('-alpha', 0.3)  # 30% 透明度
    root.configure(bg='orange')  # 橙色滤镜

    print("✅ 覆盖窗口已创建 (3秒后关闭)")
    print("   注意: 这会影响所有窗口的交互")

    def close_overlay():
        time.sleep(3)
        root.destroy()

    threading.Thread(target=close_overlay, daemon=True).start()
    root.mainloop()

except Exception as e:
    print(f"❌ 覆盖窗口错误: {e}")
print()

print("=" * 50)
print("总结:")
print("  1. SetDeviceGammaRamp/Ex: ❌ 失败 (可能需要管理员权限)")
print("  2. ICC 色彩配置: ⚠️  复杂，需要专业知识")
print("  3. DisplayConfiguration API: ⚠️  不支持色温")
print("  4. WMI: ❌ 不支持色温控制")
print("  5. screen-brightness-control: ⚠️  只支持亮度")
print("  6. display 库: ❌ 不支持色温")
print("  7. 覆盖颜色窗口: ✅ 可用但有局限性")
print()
print("推荐方案:")
print("  - 如果需要精确色温控制: 尝试以管理员权限运行")
print("  - 如果只需简单夜间模式: 使用覆盖窗口方案")
print("=" * 50)
