#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方案 5: screen-brightness-control 库"""

import time

print("=" * 50)
print("方案 5: screen-brightness-control 库")
print("=" * 50)
print()

try:
    import screen_brightness_control as sbc

    print("✅ screen-brightness-control 可用")

    current = sbc.get_brightness()
    print(f"当前亮度: {current}%")

    print("\n测试: 由暗到明渐变 (5秒)")
    print("从 10% 逐渐增加到 100%")
    print()

    start_brightness = 10
    end_brightness = 100
    duration = 5  # 秒
    steps = 50
    step_time = duration / steps
    step_size = (end_brightness - start_brightness) / steps

    for i in range(steps + 1):
        brightness = int(start_brightness + step_size * i)
        sbc.set_brightness(brightness)
        print(f"  亮度: {brightness:3d}%")
        time.sleep(step_time)

    print("\n恢复原亮度...")
    sbc.set_brightness(current)
    print(f"✅ 已恢复到 {current}%")

    print("\n注意: 此库只支持亮度，不支持色温")

except ImportError:
    print("❌ 需要安装: pip install screen-brightness-control")
except Exception as e:
    print(f"❌ 错误: {e}")

print("\n按回车键退出...")
input()
