#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NightDimmer - Windows系统托盘亮度调节应用
通过调节屏幕亮度提醒用户适时停止使用电脑
"""

import os
import sys
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Tuple, List, Optional
from datetime import datetime, timedelta
import logging
from logging.handlers import RotatingFileHandler

# 第三方库
try:
    import pystray
    from PIL import Image, ImageDraw
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
except ImportError as e:
    print(f"缺少依赖库: {e}")
    print("请运行: pip install -r requirements.txt")
    sys.exit(1)


def setup_logging(log_file: str) -> logging.Logger:
    """配置日志系统"""
    logger = logging.getLogger("NightDimmer")
    logger.setLevel(logging.DEBUG)

    # 避免重复添加handler
    if logger.handlers:
        return logger

    # 文件处理器 - 单文件，最大10MB
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,
        backupCount=0,
        encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)

    # 格式
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    file_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    return logger


# ==================== 配置管理 ====================

@dataclass
class AppConfig:
    """应用配置数据结构"""
    normal_brightness: int = 100      # 正常亮度(%)
    dim_brightness: int = 10          # 暗亮度(%)
    dim_time: str = "22:00"           # 变暗时间
    recover_time: str = "05:00"       # 恢复时间
    flash_duration: int = 3           # 闪烁动画时长(秒)
    flash_count: int = 3              # 闪烁次数

    def validate(self) -> bool:
        """验证配置有效性"""
        try:
            # 验证时间格式
            datetime.strptime(self.dim_time, "%H:%M")
            datetime.strptime(self.recover_time, "%H:%M")
            # 验证数值范围
            assert 0 <= self.normal_brightness <= 100
            assert 0 <= self.dim_brightness <= 100
            assert 0 < self.flash_duration <= 60
            assert 0 < self.flash_count <= 10
            return True
        except (ValueError, AssertionError):
            return False


class ConfigManager:
    """配置文件管理器"""

    DEFAULT_CONFIG = AppConfig()

    def __init__(self, config_path: str, logger: logging.Logger | None = None):
        self.config_path = config_path
        self.logger = logger or logging.getLogger("NightDimmer")
        self.config = self._load_or_create_config()

    def _load_or_create_config(self) -> AppConfig:
        """加载配置文件，不存在则创建默认配置"""
        if os.path.exists(self.config_path):
            try:
                return self._parse_config()
            except Exception as e:
                self.logger.warning(f"配置文件解析失败，使用默认配置: {e}")
                return self.DEFAULT_CONFIG
        else:
            self._create_default_config()
            return self.DEFAULT_CONFIG

    def _parse_config(self) -> AppConfig:
        """解析XML配置文件"""
        tree = ET.parse(self.config_path)
        root = tree.getroot()

        def get_int(tag: str, default: int) -> int:
            elem = root.find(tag)
            return int(elem.text) if elem is not None and elem.text else default

        def get_str(tag: str, default: str) -> str:
            elem = root.find(tag)
            return elem.text if elem is not None and elem.text else default

        config = AppConfig(
            normal_brightness=get_int("NormalBrightness", self.DEFAULT_CONFIG.normal_brightness),
            dim_brightness=get_int("DimBrightness", self.DEFAULT_CONFIG.dim_brightness),
            dim_time=get_str("DimTime", self.DEFAULT_CONFIG.dim_time),
            recover_time=get_str("RecoverTime", self.DEFAULT_CONFIG.recover_time),
            flash_duration=get_int("FlashDuration", self.DEFAULT_CONFIG.flash_duration),
            flash_count=get_int("FlashCount", self.DEFAULT_CONFIG.flash_count)
        )

        if not config.validate():
            self.logger.warning("配置验证失败，使用默认配置")
            return self.DEFAULT_CONFIG

        return config

    def _create_default_config(self):
        """创建默认配置文件"""
        root = ET.Element("Configuration")
        
        ET.SubElement(root, "NormalBrightness").text = str(self.DEFAULT_CONFIG.normal_brightness)
        ET.SubElement(root, "DimBrightness").text = str(self.DEFAULT_CONFIG.dim_brightness)
        ET.SubElement(root, "DimTime").text = self.DEFAULT_CONFIG.dim_time
        ET.SubElement(root, "RecoverTime").text = self.DEFAULT_CONFIG.recover_time
        ET.SubElement(root, "FlashDuration").text = str(self.DEFAULT_CONFIG.flash_duration)
        ET.SubElement(root, "FlashCount").text = str(self.DEFAULT_CONFIG.flash_count)

        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ")
        tree.write(self.config_path, encoding="utf-8", xml_declaration=True)
        self.logger.info(f"已创建默认配置文件: {self.config_path}")

    def reload(self) -> AppConfig:
        """重新加载配置"""
        self.config = self._load_or_create_config()
        return self.config


# ==================== 亮度控制 ====================

class BrightnessController:
    """屏幕亮度控制器 - 使用 screen-brightness-control 库"""

    def __init__(self, logger: logging.Logger | None = None):
        self.logger = logger or logging.getLogger("NightDimmer")
        self._original_brightness = None
        self._animation_interrupted = False  # 动画中断标志
        try:
            import screen_brightness_control as sbc
            self.sbc = sbc
            self._original_brightness = sbc.get_brightness()[0]
            self.logger.info(f"亮度控制器初始化成功，当前亮度: {self._original_brightness}%")
        except ImportError:
            self.logger.error("缺少 screen-brightness-control 库，请运行: pip install screen-brightness-control")
            self.sbc = None
        except Exception as e:
            self.logger.error(f"亮度控制器初始化失败: {e}")
            self.sbc = None

    def interrupt_animation(self):
        """中断正在进行的动画"""
        self._animation_interrupted = True
        self.logger.info("收到中断信号，正在停止动画")

    def reset_interrupt(self):
        """重置中断标志"""
        self._animation_interrupted = False

    def set_brightness(self, brightness: int) -> bool:
        """
        设置屏幕亮度
        :param brightness: 亮度值(0-100)
        :return: 是否成功
        """
        if self.sbc is None:
            self.logger.error("亮度控制器未初始化")
            return False
        
        try:
            brightness = max(0, min(100, brightness))
            self.sbc.set_brightness(brightness)
            self.logger.debug(f"亮度已设置: {brightness}%")
            return True
        except Exception as e:
            self.logger.error(f"设置亮度失败: {e}")
            return False

    def get_brightness(self) -> int:
        """获取当前亮度"""
        if self.sbc is None:
            return 100
        try:
            return self.sbc.get_brightness()[0]
        except Exception:
            return 100

    def flash_animation(self, normal_brightness: int, dim_brightness: int,
                        duration: float = 3.0, count: int = 3) -> bool:
        """
        执行闪烁动画：在指定时间内进行多次由亮到暗的变化，最后保持暗
        :param normal_brightness: 正常亮度
        :param dim_brightness: 暗亮度
        :param duration: 总时长(秒)
        :param count: 闪烁次数
        :return: 是否成功
        """
        if self.sbc is None:
            self.logger.error("亮度控制器未初始化")
            return False

        # 重置中断标志
        self._animation_interrupted = False

        try:
            # 每次闪烁的时间
            flash_time = duration / count
            # 每次闪烁内的渐变步数
            steps = 20
            step_time = flash_time / steps

            for cycle in range(count):
                # 检查是否被中断
                if self._animation_interrupted:
                    self.logger.info("闪烁动画被中断")
                    return False

                self.logger.info(f"闪烁动画 第 {cycle + 1}/{count} 次")

                # 由亮到暗渐变
                for i in range(steps):
                    # 每步都检查中断
                    if self._animation_interrupted:
                        self.logger.info("闪烁动画被中断")
                        return False

                    progress = i / steps
                    brightness = int(normal_brightness - (normal_brightness - dim_brightness) * progress)
                    self.set_brightness(brightness)
                    time.sleep(step_time)

                # 如果不是最后一次，短暂保持暗亮度后快速恢复亮
                if cycle < count - 1:
                    if self._animation_interrupted:
                        self.logger.info("闪烁动画被中断")
                        return False
                    time.sleep(0.1)

                    # 快速恢复到亮
                    if self._animation_interrupted:
                        self.logger.info("闪烁动画被中断")
                        return False
                    self.set_brightness(normal_brightness)
                    time.sleep(0.1)

            # 检查最后一次设置前是否被中断
            if self._animation_interrupted:
                self.logger.info("闪烁动画被中断")
                return False

            # 最后保持在暗亮度
            self.set_brightness(dim_brightness)
            self.logger.info(f"闪烁动画完成，保持暗亮度: {dim_brightness}%")
            return True

        except Exception as e:
            self.logger.error(f"闪烁动画失败: {e}")
            return False

    def reset(self, normal_brightness: int = 100):
        """重置为正常亮度"""
        self.set_brightness(normal_brightness)




# ==================== 时间调度器 ====================

class BrightnessScheduler:
    """亮度调度器"""

    def __init__(self, config: AppConfig, controller: BrightnessController, logger: logging.Logger | None = None):
        self.config = config
        self.controller = controller
        self.logger = logger or logging.getLogger("NightDimmer")
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.current_brightness = config.normal_brightness
        self._is_dim_state = False  # 当前是否处于暗状态
        self._is_changing = False  # 是否正在执行亮度变化
        self._last_dim_date = None  # 上次执行变暗的日期
        self._last_recover_date = None  # 上次执行恢复的日期
        self._grace_end_time = None  # 宽限结束时间
        self._grace_was_dim_state = False  # 宽限开始时的状态（宽限结束后是否需要变暗）

    def _parse_time(self, time_str: str) -> Tuple[int, int]:
        """解析时间字符串"""
        h, m = map(int, time_str.split(":"))
        return h, m

    def _is_in_dim_period(self) -> bool:
        """判断当前是否处于暗时间段"""
        now = datetime.now()
        current_minutes = now.hour * 60 + now.minute

        dim_h, dim_m = self._parse_time(self.config.dim_time)
        dim_minutes = dim_h * 60 + dim_m

        rec_h, rec_m = self._parse_time(self.config.recover_time)
        rec_minutes = rec_h * 60 + rec_m

        if dim_minutes > rec_minutes:
            # 变暗时间 > 恢复时间 (例如: 22:00变暗, 07:00恢复)
            # 夜间时段: dim_time 到 次日 recover_time
            return current_minutes >= dim_minutes or current_minutes < rec_minutes
        else:
            # 变暗时间 < 恢复时间
            return dim_minutes <= current_minutes < rec_minutes

    def _should_flash_today(self) -> bool:
        """检查今天是否应该执行闪烁动画"""
        today = datetime.now().date()
        if self._last_dim_date != today:
            return True
        return False

    def _should_recover_today(self) -> bool:
        """检查今天是否应该执行恢复"""
        today = datetime.now().date()
        if self._last_recover_date != today:
            return True
        return False

    def _is_in_grace_period(self) -> bool:
        """
        检查是否处于宽限期内
        :return: 是否在宽限期内
        """
        if self._grace_end_time is None:
            return False

        now = datetime.now()
        remaining_seconds = int((self._grace_end_time - now).total_seconds())

        if remaining_seconds <= 0:
            # 宽限期已过，恢复之前的变暗计划
            self.logger.info("宽限期已结束")
            self._grace_end_time = None
            return False

        return True

    def set_grace_minutes(self, minutes: int):
        """
        设置宽限时间
        :param minutes: 宽限分钟数
        """
        # 如果正在执行动画，先中断
        if self._is_changing:
            self.logger.info("正在执行亮度变化，发送中断信号")
            self.controller.interrupt_animation()

        now = datetime.now()
        self._grace_end_time = now + timedelta(minutes=minutes)

        # 记录宽限开始时的状态：如果当前应该是暗的，宽限结束后需要变暗
        self._grace_was_dim_state = self._is_in_dim_period()

        self.logger.info(f"设置宽限时间: {minutes}分钟，结束时间: {self._grace_end_time.strftime('%H:%M:%S')}")
        self.logger.info(f"宽限结束后{'需要变暗' if self._grace_was_dim_state else '保持亮度不变'}")

        # 如果当前处于暗状态，立即恢复正常亮度
        if self._is_dim_state:
            self._is_changing = True
            success = self.controller.set_brightness(self.config.normal_brightness)
            self._is_changing = False
            if success:
                self.logger.info(f"宽限期间恢复到正常亮度: {self.config.normal_brightness}%")
                self._is_dim_state = False
                self.current_brightness = self.config.normal_brightness
            else:
                self.logger.error("恢复正常亮度失败")

    def reset_grace(self):
        """取消宽限计时，清除所有宽限设置"""
        if self._grace_end_time is not None:
            self.logger.info("取消宽限计时")
            self._grace_end_time = None
            self._grace_was_dim_state = False

            # 如果当前应该是暗的，直接设置为暗亮度（不执行闪烁动画）
            if self._is_in_dim_period() and not self._is_dim_state:
                self.logger.info("取消宽限后立即设置暗亮度")
                success = self.controller.set_brightness(self.config.dim_brightness)
                if success:
                    self._is_dim_state = True
                    self.current_brightness = self.config.dim_brightness
                else:
                    self.logger.error("取消宽限后设置暗亮度失败")
        else:
            self.logger.info("当前没有宽限计时，无需取消")

    def get_grace_remaining(self) -> Tuple[int, int]:
        """
        获取剩余宽限时间
        :return: (剩余分钟, 剩余秒数)
        """
        if self._grace_end_time is None:
            return (0, 0)

        now = datetime.now()
        remaining_seconds = int((self._grace_end_time - now).total_seconds())

        if remaining_seconds <= 0:
            return (0, 0)

        minutes = remaining_seconds // 60
        seconds = remaining_seconds % 60
        return (minutes, seconds)

    def _schedule_loop(self):
        """调度循环"""
        while self.running:
            try:
                # 如果正在执行亮度变化，跳过本次检查
                if self._is_changing:
                    time.sleep(1)
                    continue

                # 检查是否处于宽限期
                if self._is_in_grace_period():
                    # 宽限期间跳过变暗检查，保持当前状态
                    time.sleep(1)
                    continue

                # 检查当前是否处于暗时间段
                should_be_dim = self._is_in_dim_period()

                # 状态转换：从亮变暗
                if should_be_dim and not self._is_dim_state:
                    self.logger.info(f"进入暗时间段 ({self.config.dim_time} - {self.config.recover_time})，执行闪烁动画")
                    self._is_changing = True
                    success = self.controller.flash_animation(
                        self.config.normal_brightness,
                        self.config.dim_brightness,
                        self.config.flash_duration,
                        self.config.flash_count
                    )
                    self._is_changing = False
                    # 重置中断标志
                    self.controller.reset_interrupt()
                    if success:
                        self._is_dim_state = True
                        self._last_dim_date = datetime.now().date()
                        self.current_brightness = self.config.dim_brightness
                    else:
                        self.logger.error("闪烁动画执行失败")

                # 状态转换：从暗变亮
                elif not should_be_dim and self._is_dim_state:
                    self.logger.info(f"离开暗时间段，恢复正常亮度")
                    self._is_changing = True
                    success = self.controller.set_brightness(self.config.normal_brightness)
                    self._is_changing = False
                    if success:
                        self._is_dim_state = False
                        self._last_recover_date = datetime.now().date()
                        self.current_brightness = self.config.normal_brightness
                    else:
                        self.logger.error("恢复正常亮度失败")

            except Exception as e:
                self.logger.error(f"调度错误: {e}")
                # 发生异常时重置变化标志
                self._is_changing = False

            # 每秒检查一次
            time.sleep(1)

    def start(self):
        """启动调度器"""
        if self.running:
            return

        self.running = True
        self.thread = threading.Thread(target=self._schedule_loop, daemon=True)
        self.thread.start()

        # 启动时根据当前时间段设置亮度（不播放动画）
        if self._is_in_dim_period():
            self.logger.info("启动时处于暗时间段，直接设置暗亮度")
            self.controller.set_brightness(self.config.dim_brightness)
            self.current_brightness = self.config.dim_brightness
            self._is_dim_state = True
        else:
            self.logger.info("启动时处于明亮时间段，设置正常亮度")
            self.controller.set_brightness(self.config.normal_brightness)
            self.current_brightness = self.config.normal_brightness
            self._is_dim_state = False

    def stop(self):
        """停止调度器"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)
            self.thread = None

    def update_config(self, config: AppConfig):
        """更新配置"""
        self.config = config


# ==================== 配置文件监视器 ====================

class ConfigFileHandler(FileSystemEventHandler):
    """配置文件变更处理器"""

    def __init__(self, callback):
        self.callback = callback
        self._last_modified = 0

    def on_modified(self, event):
        if event.is_directory:
            return
        
        # 防止重复触发
        now = time.time()
        if now - self._last_modified < 1:
            return
        self._last_modified = now

        self.callback()


class ConfigWatcher:
    """配置文件监视器"""

    def __init__(self, config_path: str, on_change_callback):
        self.config_path = config_path
        self.on_change_callback = on_change_callback
        self.observer = Observer()

    def start(self):
        """启动监视"""
        config_dir = os.path.dirname(self.config_path)
        if not config_dir:
            config_dir = "."
        
        handler = ConfigFileHandler(self.on_change_callback)
        self.observer.schedule(handler, config_dir, recursive=False)
        self.observer.start()

    def stop(self):
        """停止监视"""
        self.observer.stop()
        self.observer.join()


# ==================== 系统托盘 ====================

class SystemTrayApp:
    """系统托盘应用"""

    def __init__(self, config_manager: ConfigManager,
                 scheduler: BrightnessScheduler,
                 controller: BrightnessController,
                 logger: logging.Logger | None = None):
        self.config_manager = config_manager
        self.scheduler = scheduler
        self.controller = controller
        self.logger = logger or logging.getLogger("NightDimmer")
        self.tray_icon = None

    def _create_icon_image(self) -> Image.Image:
        """创建托盘图标"""
        # 创建一个简单的圆形图标
        size = 64
        image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        
        # 绘制太阳/月亮图标
        center = size // 2
        radius = size // 3
        
        # 黄色圆圈代表亮度
        draw.ellipse(
            [center - radius, center - radius, center + radius, center + radius],
            fill=(255, 200, 50, 200),
            outline=(255, 220, 100, 255),
            width=2
        )
        
        return image

    def _open_config_file(self):
        """打开配置文件"""
        config_path = self.config_manager.config_path
        if os.path.exists(config_path):
            os.startfile(config_path)
        else:
            self.logger.warning(f"配置文件不存在: {config_path}")

    def _test_normal_brightness(self, icon):
        """测试正常亮度"""
        success = self.controller.set_brightness(self.config_manager.config.normal_brightness)
        if success:
            self.logger.info(f"测试正常亮度: {self.config_manager.config.normal_brightness}%")
        else:
            self.logger.error("设置正常亮度失败")

    def _test_dim_brightness(self, icon):
        """测试暗亮度"""
        success = self.controller.set_brightness(self.config_manager.config.dim_brightness)
        if success:
            self.logger.info(f"测试暗亮度: {self.config_manager.config.dim_brightness}%")
        else:
            self.logger.error("设置暗亮度失败")

    def _test_flash_animation(self, icon):
        """测试闪烁动画"""
        self.logger.info("手动测试闪烁动画")
        self.controller.flash_animation(
            self.config_manager.config.normal_brightness,
            self.config_manager.config.dim_brightness,
            self.config_manager.config.flash_duration,
            self.config_manager.config.flash_count
        )

    def _test_reset(self, icon):
        """测试重置"""
        normal_brightness = self.config_manager.config.normal_brightness
        self.controller.reset(normal_brightness)
        self.logger.info(f"测试重置亮度到{normal_brightness}%")

    def _grace_10_minutes(self, icon):
        """宽限10分钟"""
        self.scheduler.set_grace_minutes(10)

    def _grace_30_minutes(self, icon):
        """宽限30分钟"""
        self.scheduler.set_grace_minutes(30)

    def _reset_grace(self, icon):
        """重置宽限计时"""
        self.scheduler.reset_grace()

    def _show_grace_remaining(self, icon):
        """显示宽限剩余时间"""
        def show_message():
            try:
                import tkinter as tk
                from tkinter import messagebox

                # 创建新窗口
                root = tk.Tk()
                root.withdraw()

                # 获取剩余时间
                minutes, seconds = self.scheduler.get_grace_remaining()

                if minutes == 0 and seconds == 0:
                    message = "当前没有宽限计时"
                else:
                    message = f"宽限剩余时间：\n{minutes} 分钟 {seconds} 秒"

                # 显示消息框
                messagebox.showinfo("宽限剩余", message)

                # 销毁窗口
                root.destroy()

                self.logger.info(f"显示宽限剩余时间: {minutes}分{seconds}秒")

            except Exception as e:
                self.logger.error(f"显示宽限剩余时间失败: {e}")

        # 在新线程中显示弹窗，避免阻塞托盘
        import threading
        thread = threading.Thread(target=show_message, daemon=True)
        thread.start()

    def _build_menu(self):
        """构建菜单"""
        return pystray.Menu(
            pystray.MenuItem("测试 - 正常亮度", self._test_normal_brightness),
            pystray.MenuItem("测试 - 暗亮度", self._test_dim_brightness),
            pystray.MenuItem("测试 - 闪烁动画", self._test_flash_animation),
            pystray.MenuItem("测试 - 重置亮度", self._test_reset),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("宽限10分钟", self._grace_10_minutes),
            pystray.MenuItem("宽限30分钟", self._grace_30_minutes),
            pystray.MenuItem("宽限剩余", self._show_grace_remaining),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("取消宽限", self._reset_grace),
            pystray.MenuItem("打开配置文件", self._open_config_file),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", self._exit_app)
        )

    def _exit_app(self, icon):
        """退出应用"""
        # 恢复正常亮度
        normal_brightness = self.config_manager.config.normal_brightness
        self.controller.reset(normal_brightness)
        self.logger.info(f"已恢复正常亮度{normal_brightness}%")
        
        # 停止调度器
        self.scheduler.stop()
        
        # 停止托盘
        icon.stop()

    def run(self):
        """运行托盘应用"""
        icon_image = self._create_icon_image()

        # 构建初始菜单
        menu = self._build_menu()

        self.tray_icon = pystray.Icon("NightDimmer", icon_image, "NightDimmer", menu)

        self.tray_icon.run()


# ==================== 主程序 ====================

class NightDimmerApp:
    """NightDimmer主应用"""

    def __init__(self):
        # 确定配置文件路径
        if getattr(sys, 'frozen', False):
            # 打包后的EXE
            app_dir = os.path.dirname(sys.executable)
        else:
            # 开发环境
            app_dir = os.path.dirname(os.path.abspath(__file__))

        # 初始化日志
        self.log_file = os.path.join(app_dir, "NightDimmer.log")
        self.logger = setup_logging(self.log_file)

        self.config_path = os.path.join(app_dir, "Configuration.xml")

        # 初始化组件
        self.config_manager = ConfigManager(self.config_path, self.logger)
        self.controller = BrightnessController(self.logger)
        self.scheduler = BrightnessScheduler(self.config_manager.config, self.controller, self.logger)
        self.watcher = None
        self.tray_app = None

    def _on_config_changed(self):
        """配置文件变更回调"""
        self.logger.info("检测到配置文件变更，重新加载...")
        new_config = self.config_manager.reload()
        self.scheduler.update_config(new_config)
        self.logger.info("配置已更新")

    def run(self):
        """运行应用"""
        self.logger.info("NightDimmer 启动中...")
        
        # 启动配置文件监视
        self.watcher = ConfigWatcher(self.config_path, self._on_config_changed)
        self.watcher.start()
        
        # 启动色温调度器
        self.scheduler.start()
        
        # 启动系统托盘
        self.tray_app = SystemTrayApp(
            self.config_manager,
            self.scheduler,
            self.controller,
            self.logger
        )
        
        try:
            self.tray_app.run()
        except KeyboardInterrupt:
            self.shutdown()

    def shutdown(self):
        """关闭应用"""
        self.logger.info("正在关闭 NightDimmer...")

        # 恢复正常亮度
        normal_brightness = self.config_manager.config.normal_brightness
        self.controller.reset(normal_brightness)
        
        # 停止调度器
        self.scheduler.stop()
        
        # 停止文件监视
        if self.watcher:
            self.watcher.stop()

        self.logger.info("NightDimmer 已退出")


def main():
    """程序入口"""
    app = NightDimmerApp()
    app.run()


if __name__ == "__main__":
    main()
