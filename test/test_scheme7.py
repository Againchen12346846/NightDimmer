#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方案 7: 覆盖颜色窗口"""

import time
import tkinter as tk

print("=" * 50)
print("方案 7: 覆盖颜色窗口")
print("=" * 50)
print()

try:
    root = tk.Tk()

    # 全屏
    root.attributes('-fullscreen', True)
    # 始终在最上层
    root.attributes('-topmost', True)
    # 透明度 30%
    root.attributes('-alpha', 0.3)
    # 设置背景色为橙色 (模拟暖色)
    root.configure(bg='#FF8C00')

    # 禁用窗口装饰
    root.overrideredirect(True)

    print("✅ 覆盖窗口已创建")
    print("   橙色滤镜 (30% 透明度)")
    print("\n注意:")
    print("  - 窗口会覆盖在所有程序之上")
    print("  - 鼠标点击会被遮挡")
    print("  - 按回车键关闭窗口")

    # 按 Enter 关闭
    def on_key(event):
        if event.keysym == 'Return':
            root.destroy()

    root.bind('<Key>', on_key)
    root.focus_set()

    root.mainloop()

    print("✅ 窗口已关闭")

except Exception as e:
    print(f"❌ 错误: {e}")
