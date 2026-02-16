#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试 SetDeviceGammaRamp API 是否可用"""

import ctypes
import time

# 使用 WinDLL 并启用错误追踪
user32 = ctypes.WinDLL('user32.dll', use_last_error=True)
gdi32 = ctypes.WinDLL('gdi32.dll', use_last_error=True)

def get_last_error():
    """获取 Windows 最后错误信息"""
    error_code = ctypes.get_last_error()
    if error_code != 0:
        error_buf = ctypes.create_unicode_buffer(512)
        ctypes.windll.kernel32.FormatMessageW(
            0x00001000,  # FORMAT_MESSAGE_FROM_SYSTEM
            None,
            error_code,
            0,
            error_buf,
            512,
            None
        )
        return error_code, error_buf.value.strip()
    return 0, None

def test_set_device_gamma_ramp():
    """测试 SetDeviceGammaRamp API"""
    print("=" * 50)
    print("SetDeviceGammaRamp API 测试")
    print("=" * 50)
    print()

    # 获取 DC 句柄
    hdc = user32.GetDC(0)
    if hdc == 0:
        print("❌ 获取 DC 句柄失败")
        err_code, err_msg = get_last_error()
        if err_msg:
            print(f"   错误代码: {err_code}")
            print(f"   错误信息: {err_msg}")
        return False
    print(f"✅ 获取 DC 句柄成功: {hdc}")
    print()

    # 构建 Gamma Ramp 结构
    class GammaRamp(ctypes.Structure):
        _fields_ = [
            ("red", ctypes.c_ushort * 256),
            ("green", ctypes.c_ushort * 256),
            ("blue", ctypes.c_ushort * 256),
        ]

    # 测试 1: 标准曲线（无色温变化）
    print("测试 1: 标准曲线（无色温变化）")
    ramp1 = GammaRamp()
    for i in range(256):
        value = (i / 255.0) ** (1.0 / 2.2) * 65535
        ramp1.red[i] = int(value)
        ramp1.green[i] = int(value)
        ramp1.blue[i] = int(value)

    ctypes.windll.kernel32.SetLastError(0)  # 清除之前的错误
    result1 = gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp1))
    success1 = result1 != 0
    print(f"  R[0]={ramp1.red[0]}, R[255]={ramp1.red[255]}")
    print(f"  SetDeviceGammaRamp 返回: {result1}, 成功: {success1}")

    if not success1:
        err_code, err_msg = get_last_error()
        if err_msg:
            print(f"   错误代码: {err_code}")
            print(f"   错误信息: {err_msg}")

    if success1:
        print("  ✅ 标准曲线设置成功")
    else:
        print("  ❌ 标准曲线设置失败")
    print()
    time.sleep(2)

    # 测试 2: 暖色调（减少蓝色）
    print("测试 2: 暖色调（减少蓝色）")
    ramp2 = GammaRamp()
    for i in range(256):
        value = (i / 255.0) ** (1.0 / 2.2) * 65535
        ramp2.red[i] = int(value * 1.0)    # 红色 100%
        ramp2.green[i] = int(value * 0.8)   # 绿色 80%
        ramp2.blue[i] = int(value * 0.3)   # 蓝色 30%

    ctypes.windll.kernel32.SetLastError(0)
    result2 = gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp2))
    success2 = result2 != 0
    print(f"  R[0]={ramp2.red[0]}, G[0]={ramp2.green[0]}, B[0]={ramp2.blue[0]}")
    print(f"  R[255]={ramp2.red[255]}, G[255]={ramp2.green[255]}, B[255]={ramp2.blue[255]}")
    print(f"  SetDeviceGammaRamp 返回: {result2}, 成功: {success2}")

    if not success2:
        err_code, err_msg = get_last_error()
        if err_msg:
            print(f"   错误代码: {err_code}")
            print(f"   错误信息: {err_msg}")

    if success2:
        print("  ✅ 暖色调设置成功")
    else:
        print("  ❌ 暖色调设置失败")
    print()
    time.sleep(2)

    # 测试 3: 冷色调（增加蓝色）
    print("测试 3: 冷色调（增加蓝色）")
    ramp3 = GammaRamp()
    for i in range(256):
        value = (i / 255.0) ** (1.0 / 2.2) * 65535
        ramp3.red[i] = int(value * 0.9)   # 红色 90%
        ramp3.green[i] = int(value * 0.9)  # 绿色 90%
        ramp3.blue[i] = int(value * 1.0)  # 蓝色 100%

    ctypes.windll.kernel32.SetLastError(0)
    result3 = gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp3))
    success3 = result3 != 0
    print(f"  R[0]={ramp3.red[0]}, G[0]={ramp3.green[0]}, B[0]={ramp3.blue[0]}")
    print(f"  R[255]={ramp3.red[255]}, G[255]={ramp3.green[255]}, B[255]={ramp3.blue[255]}")
    print(f"  SetDeviceGammaRamp 返回: {result3}, 成功: {success3}")

    if not success3:
        err_code, err_msg = get_last_error()
        if err_msg:
            print(f"   错误代码: {err_code}")
            print(f"   错误信息: {err_msg}")

    if success3:
        print("  ✅ 冷色调设置成功")
    else:
        print("  ❌ 冷色调设置失败")
    print()
    time.sleep(2)

    # 测试 4: 强暖色调（模拟 2000K）
    print("测试 4: 强暖色调（模拟 2000K）")
    ramp4 = GammaRamp()
    for i in range(256):
        value = (i / 255.0) ** (1.0 / 2.2) * 65535
        # 2000K 的 RGB 因子约为 (1.0, 0.5, 0.05)
        ramp4.red[i] = int(value * 1.0)
        ramp4.green[i] = int(value * 0.5)
        ramp4.blue[i] = int(value * 0.05)

    # 确保第一个值不为 0
    if ramp4.red[0] == 0 and ramp4.green[0] == 0 and ramp4.blue[0] == 0:
        ramp4.red[0] = 1
        ramp4.green[0] = 1
        ramp4.blue[0] = 1

    ctypes.windll.kernel32.SetLastError(0)
    result4 = gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp4))
    success4 = result4 != 0
    print(f"  R[0]={ramp4.red[0]}, G[0]={ramp4.green[0]}, B[0]={ramp4.blue[0]}")
    print(f"  R[255]={ramp4.red[255]}, G[255]={ramp4.green[255]}, B[255]={ramp4.blue[255]}")
    print(f"  SetDeviceGammaRamp 返回: {result4}, 成功: {success4}")

    if not success4:
        err_code, err_msg = get_last_error()
        if err_msg:
            print(f"   错误代码: {err_code}")
            print(f"   错误信息: {err_msg}")

    if success4:
        print("  ✅ 强暖色调设置成功")
    else:
        print("  ❌ 强暖色调设置失败")
    print()
    time.sleep(2)

    # 测试 5: 重置为默认
    print("测试 5: 重置为默认色温")
    ramp5 = GammaRamp()
    for i in range(256):
        value = (i / 255.0) ** (1.0 / 2.2) * 65535
        ramp5.red[i] = int(value)
        ramp5.green[i] = int(value)
        ramp5.blue[i] = int(value)

    ctypes.windll.kernel32.SetLastError(0)
    result5 = gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp5))
    success5 = result5 != 0
    print(f"  SetDeviceGammaRamp 返回: {result5}, 成功: {success5}")

    if not success5:
        err_code, err_msg = get_last_error()
        if err_msg:
            print(f"   错误代码: {err_code}")
            print(f"   错误信息: {err_msg}")

    if success5:
        print("  ✅ 重置成功")
    else:
        print("  ❌ 重置失败")
    print()

    # 释放 DC 句柄
    user32.ReleaseDC(0, hdc)
    print("DC 句柄已释放")
    print()

    # 总结
    print("=" * 50)
    print("测试结果总结:")
    print(f"  测试 1 (标准曲线): {'✅ 通过' if success1 else '❌ 失败'}")
    print(f"  测试 2 (暖色调):   {'✅ 通过' if success2 else '❌ 失败'}")
    print(f"  测试 3 (冷色调):   {'✅ 通过' if success3 else '❌ 失败'}")
    print(f"  测试 4 (强暖色调): {'✅ 通过' if success4 else '❌ 失败'}")
    print(f"  测试 5 (重置):     {'✅ 通过' if success5 else '❌ 失败'}")
    print("=" * 50)

    all_success = success1 and success2 and success3 and success4 and success5
    if all_success:
        print("✅ 所有测试通过！SetDeviceGammaRamp API 可用")
    else:
        print("❌ 部分测试失败！SetDeviceGammaRamp API 可能不可用")

    return all_success


if __name__ == "__main__":
    print("按回车键开始测试...")
    input()
    test_set_device_gamma_ramp()
    print("\n按回车键退出...")
    input()

