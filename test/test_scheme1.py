#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方案 1: SetDeviceGammaRampEx (Windows 8.1+)"""

import ctypes
import ctypes.wintypes as wintypes
import time

print("=" * 50)
print("方案 1: SetDeviceGammaRampEx (Windows 8.1+)")
print("=" * 50)
print()

user32 = ctypes.WinDLL('user32.dll', use_last_error=True)
gdi32 = ctypes.WinDLL('gdi32.dll', use_last_error=True)

GetDC = user32.GetDC
GetDC.argtypes = [wintypes.HWND]
GetDC.restype = wintypes.HDC

ReleaseDC = user32.ReleaseDC
ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
ReleaseDC.restype = ctypes.c_int

class GammaRamp(ctypes.Structure):
    _fields_ = [
        ("red", ctypes.c_ushort * 256),
        ("green", ctypes.c_ushort * 256),
        ("blue", ctypes.c_ushort * 256),
    ]

hdc = GetDC(0)
print(f"获取 DC: {hdc}")

# 构建暖色调 Ramp
ramp = GammaRamp()
for i in range(256):
    value = int((i / 255.0) ** (1.0 / 2.2) * 65535)
    ramp.red[i] = int(value * 1.0)
    ramp.green[i] = int(value * 0.7)
    ramp.blue[i] = int(value * 0.4)

print("应用暖色调 (R=100%, G=70%, B=40%)")

# 尝试标准 SetDeviceGammaRamp
result = gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp))
print(f"SetDeviceGammaRamp 返回: {result}")

if result == 0:
    print("标准 API 失败，尝试 SetDeviceGammaRampEx...")
    try:
        SetDeviceGammaRampEx = gdi32.SetDeviceGammaRampEx
        SetDeviceGammaRampEx.argtypes = [wintypes.HDC, ctypes.POINTER(GammaRamp), ctypes.DWORD]
        SetDeviceGammaRampEx.restype = ctypes.c_int

        result_ex = SetDeviceGammaRampEx(hdc, ctypes.byref(ramp), 0)
        print(f"SetDeviceGammaRampEx 返回: {result_ex}")
        if result_ex != 0:
            print("✅ 成功！")
        else:
            print("❌ 失败")
    except Exception as e:
        print(f"❌ SetDeviceGammaRampEx 不可用: {e}")
else:
    print("✅ 成功！")

print("\n等待 3 秒...")
time.sleep(3)

# 重置
print("重置为默认色温...")
ramp_reset = GammaRamp()
for i in range(256):
    value = int((i / 255.0) ** (1.0 / 2.2) * 65535)
    ramp_reset.red[i] = value
    ramp_reset.green[i] = value
    ramp_reset.blue[i] = value

gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp_reset))
print("已重置")

ReleaseDC(0, hdc)
print("\n按回车键退出...")
input()
