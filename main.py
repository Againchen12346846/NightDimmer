#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fadeAlarm - Windows系统托盘色温调节应用
通过调节屏幕色温提醒用户适时停止使用电脑
"""

import os
import sys
import threading
import time
import ctypes
import math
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
    logger = logging.getLogger("fadeAlarm")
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
    normal_color_temp: int = 6500      # 正常色温(K)
    night_color_temp: int = 2000       # 夜间色温(K)
    dim_time: str = "22:00"            # 变暗时间
    recover_time: str = "07:00"        # 恢复时间
    transition_duration: int = 5       # 过渡时长(分钟)
    brightness: int = 100              # 亮度(0-100)

    def validate(self) -> bool:
        """验证配置有效性"""
        try:
            # 验证时间格式
            datetime.strptime(self.dim_time, "%H:%M")
            datetime.strptime(self.recover_time, "%H:%M")
            # 验证数值范围
            assert 1000 <= self.normal_color_temp <= 10000
            assert 1000 <= self.night_color_temp <= 10000
            assert 0 < self.transition_duration <= 60
            assert 0 < self.brightness <= 100
            return True
        except (ValueError, AssertionError):
            return False


class ConfigManager:
    """配置文件管理器"""

    DEFAULT_CONFIG = AppConfig()

    def __init__(self, config_path: str, logger: logging.Logger | None = None):
        self.config_path = config_path
        self.logger = logger or logging.getLogger("fadeAlarm")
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
            normal_color_temp=get_int("NormalColorTemp", self.DEFAULT_CONFIG.normal_color_temp),
            night_color_temp=get_int("NightColorTemp", self.DEFAULT_CONFIG.night_color_temp),
            dim_time=get_str("DimTime", self.DEFAULT_CONFIG.dim_time),
            recover_time=get_str("RecoverTime", self.DEFAULT_CONFIG.recover_time),
            transition_duration=get_int("TransitionDuration", self.DEFAULT_CONFIG.transition_duration),
            brightness=get_int("Brightness", self.DEFAULT_CONFIG.brightness)
        )

        if not config.validate():
            self.logger.warning("配置验证失败，使用默认配置")
            return self.DEFAULT_CONFIG

        return config

    def _create_default_config(self):
        """创建默认配置文件"""
        root = ET.Element("Configuration")
        
        ET.SubElement(root, "NormalColorTemp").text = str(self.DEFAULT_CONFIG.normal_color_temp)
        ET.SubElement(root, "NightColorTemp").text = str(self.DEFAULT_CONFIG.night_color_temp)
        ET.SubElement(root, "DimTime").text = self.DEFAULT_CONFIG.dim_time
        ET.SubElement(root, "RecoverTime").text = self.DEFAULT_CONFIG.recover_time
        ET.SubElement(root, "TransitionDuration").text = str(self.DEFAULT_CONFIG.transition_duration)
        ET.SubElement(root, "Brightness").text = str(self.DEFAULT_CONFIG.brightness)

        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ")
        tree.write(self.config_path, encoding="utf-8", xml_declaration=True)
        self.logger.info(f"已创建默认配置文件: {self.config_path}")

    def reload(self) -> AppConfig:
        """重新加载配置"""
        self.config = self._load_or_create_config()
        return self.config


# ==================== Gamma Ramp 色温控制 ====================

class GammaRampController:
    """Windows Gamma Ramp 色温控制器"""

    def __init__(self):
        # 获取DC句柄
        self.hdc = ctypes.windll.user32.GetDC(0)
        self.gamma_array = (ctypes.c_ushort * 256)()

    def _get_dc(self):
        """重新获取DC句柄"""
        if self.hdc:
            ctypes.windll.user32.ReleaseDC(0, self.hdc)
        self.hdc = ctypes.windll.user32.GetDC(0)
        return self.hdc != 0

    def _color_temp_to_rgb(self, temp: int) -> Tuple[float, float, float]:
        """
        色温(K)转换为RGB值
        基于Tanner Helland算法
        """
        temp = max(1000, min(40000, temp))
        temp_f = temp / 100.0

        # 红色分量
        if temp_f <= 66:
            red = 255.0
        else:
            red = 329.698727446 * pow(temp_f - 60, -0.1332047592)
            red = max(0, min(255, red))

        # 绿色分量
        if temp_f <= 66:
            green = 99.4708025861 * math.log(temp_f) - 161.1195681661
        else:
            green = 288.1221695283 * pow(temp_f - 60, -0.0755148492)
        green = max(0, min(255, green))

        # 蓝色分量
        if temp_f >= 66:
            blue = 255.0
        elif temp_f <= 19:
            blue = 0.0
        else:
            blue = 138.5177312231 * math.log(temp_f - 10) - 305.0447927307
            blue = max(0, min(255, blue))

        return (red / 255.0, green / 255.0, blue / 255.0)

    def _apply_gamma_ramp(self, r_ramp: List[int], g_ramp: List[int], b_ramp: List[int]) -> bool:
        """应用Gamma Ramp到显示器"""
        logger = logging.getLogger("fadeAlarm")

        # 确保 Ramp 值不为空
        if not r_ramp or not g_ramp or not b_ramp:
            logger.error("Gamma Ramp 数组为空")
            return False

        # 确保 Ramp 值不为全 0
        if all(v == 0 for v in r_ramp) and all(v == 0 for v in g_ramp) and all(v == 0 for v in b_ramp):
            logger.error("Gamma Ramp 所有值均为 0")
            return False

        # 构建Gamma Ramp数组结构
        class GammaRamp(ctypes.Structure):
            _fields_ = [
                ("red", ctypes.c_ushort * 256),
                ("green", ctypes.c_ushort * 256),
                ("blue", ctypes.c_ushort * 256),
            ]

        ramp = GammaRamp()
        for i in range(256):
            ramp.red[i] = r_ramp[i]
            ramp.green[i] = g_ramp[i]
            ramp.blue[i] = b_ramp[i]

        logger.debug(f"调用 SetDeviceGammaRamp, HDC={self.hdc}, R[0]={r_ramp[0]}, G[0]={g_ramp[0]}, B[0]={b_ramp[0]}, R[255]={r_ramp[255]}, G[255]={g_ramp[255]}, B[255]={b_ramp[255]}")

        # 调用Windows API
        result = ctypes.windll.gdi32.SetDeviceGammaRamp(self.hdc, ctypes.byref(ramp))
        success = result != 0

        if not success:
            logger.error(f"SetDeviceGammaRamp 失败，返回值: {result}, HDC: {self.hdc}")
            # 尝试重新获取DC
            logger.info("尝试重新获取 DC...")
            if self._get_dc():
                logger.info("DC 已重新获取，重试...")
                result = ctypes.windll.gdi32.SetDeviceGammaRamp(self.hdc, ctypes.byref(ramp))
                success = result != 0
                logger.debug(f"重试 SetDeviceGammaRamp 返回: {result}, 成功: {success}")

        logger.debug(f"SetDeviceGammaRamp 最终结果: {'成功' if success else '失败'}")
        return success

    def set_color_temp(self, temp: int, brightness: int = 100) -> bool:
        """
        设置屏幕色温
        :param temp: 色温值(K), 如6500表示正常, 2000表示暖色
        :param brightness: 亮度百分比(0-100)
        :return: 是否成功
        """
        r_factor, g_factor, b_factor = self._color_temp_to_rgb(temp)
        brightness_factor = brightness / 100.0

        # 构建Gamma Ramp查找表
        r_ramp = []
        g_ramp = []
        b_ramp = []

        for i in range(256):
            # 标准Gamma曲线 (2.2)
            value = (i / 255.0) ** (1.0 / 2.2) * 65535

            # 应用色温因子，确保最小值不为0
            r_val = max(0, int(value * r_factor * brightness_factor))
            g_val = max(0, int(value * g_factor * brightness_factor))
            b_val = max(0, int(value * b_factor * brightness_factor))

            # 确保 Ramp 值在有效范围内 (0-65535)
            r_ramp.append(min(65535, max(0, r_val)))
            g_ramp.append(min(65535, max(0, g_val)))
            b_ramp.append(min(65535, max(0, b_val)))

        # 确保第一个值不为0（防止全黑）
        if r_ramp[0] == 0 and g_ramp[0] == 0 and b_ramp[0] == 0:
            r_ramp[0] = 1
            g_ramp[0] = 1
            b_ramp[0] = 1

        return self._apply_gamma_ramp(r_ramp, g_ramp, b_ramp)

    def reset(self):
        """重置为默认色温(6500K)"""
        self.set_color_temp(6500, 100)

    def __del__(self):
        """释放DC句柄"""
        if self.hdc:
            ctypes.windll.user32.ReleaseDC(0, self.hdc)




# ==================== 时间调度器 ====================

class ColorScheduler:
    """色温调度器"""

    def __init__(self, config: AppConfig, controller: GammaRampController, logger: logging.Logger | None = None):
        self.config = config
        self.controller = controller
        self.logger = logger or logging.getLogger("fadeAlarm")
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.transitioning = False
        self.current_temp = config.normal_color_temp

    def _parse_time(self, time_str: str) -> Tuple[int, int]:
        """解析时间字符串"""
        h, m = map(int, time_str.split(":"))
        return h, m

    def _get_current_state(self) -> Tuple[int, float]:
        """
        判断当前应该处于什么色温状态
        返回: (目标色温, 过渡进度)
        """
        now = datetime.now()
        current_minutes = now.hour * 60 + now.minute

        dim_h, dim_m = self._parse_time(self.config.dim_time)
        dim_minutes = dim_h * 60 + dim_m

        rec_h, rec_m = self._parse_time(self.config.recover_time)
        rec_minutes = rec_h * 60 + rec_m

        transition_minutes = self.config.transition_duration

        # 判断当前时间段
        if dim_minutes > rec_minutes:
            # 变暗时间 > 恢复时间 (例如: 22:00变暗, 07:00恢复)
            # 夜间时段: dim_time 到 次日 recover_time
            if current_minutes >= dim_minutes:
                # 已过变暗时间，处于夜间时段
                minutes_since_dim = current_minutes - dim_minutes
                if minutes_since_dim < transition_minutes:
                    # 正在过渡到夜间色温
                    progress = minutes_since_dim / transition_minutes
                    return self.config.night_color_temp, progress
                else:
                    # 已在夜间色温
                    return self.config.night_color_temp, 1.0
            elif current_minutes < rec_minutes:
                # 还没到恢复时间，仍处于夜间时段
                minutes_to_rec = rec_minutes - current_minutes
                if minutes_to_rec > transition_minutes:
                    # 已在夜间色温
                    return self.config.night_color_temp, 1.0
                else:
                    # 正在过渡到正常色温
                    progress = (transition_minutes - minutes_to_rec) / transition_minutes
                    return self.config.normal_color_temp, progress
            else:
                # 白天时段
                return self.config.normal_color_temp, 1.0
        else:
            # 变暗时间 < 恢复时间 (例如: 14:00变暗, 18:00恢复)
            # 这种情况较少见，但仍需处理
            if dim_minutes <= current_minutes < rec_minutes:
                minutes_since_dim = current_minutes - dim_minutes
                if minutes_since_dim < transition_minutes:
                    progress = minutes_since_dim / transition_minutes
                    return self.config.night_color_temp, progress
                else:
                    return self.config.night_color_temp, 1.0
            else:
                return self.config.normal_color_temp, 1.0

    def _calculate_temp_at_progress(self, from_temp: int, to_temp: int, progress: float) -> int:
        """计算过渡过程中的色温"""
        return int(from_temp + (to_temp - from_temp) * progress)

    def _schedule_loop(self):
        """调度循环"""
        while self.running:
            try:
                target_temp, progress = self._get_current_state()

                if progress < 1.0:
                    # 处于过渡阶段
                    from_temp = self.config.normal_color_temp if target_temp == self.config.night_color_temp else self.config.night_color_temp
                    current_temp = self._calculate_temp_at_progress(from_temp, target_temp, progress)
                else:
                    current_temp = target_temp

                if current_temp != self.current_temp:
                    success = self.controller.set_color_temp(current_temp, self.config.brightness)
                    if success:
                        self.current_temp = current_temp
                        self.logger.info(f"色温已设置: {current_temp}K")
                    else:
                        self.logger.error(f"设置色温失败: {current_temp}K")

            except Exception as e:
                self.logger.error(f"调度错误: {e}")

            # 每秒检查一次
            time.sleep(1)

    def start(self):
        """启动调度器"""
        if self.running:
            return

        self.running = True
        self.thread = threading.Thread(target=self._schedule_loop, daemon=True)
        self.thread.start()

        # 启动时立即应用当前应该的色温
        target_temp, progress = self._get_current_state()
        if progress < 1.0:
            from_temp = self.config.normal_color_temp if target_temp == self.config.night_color_temp else self.config.night_color_temp
            current_temp = self._calculate_temp_at_progress(from_temp, target_temp, progress)
        else:
            current_temp = target_temp

        success = self.controller.set_color_temp(current_temp, self.config.brightness)
        if success:
            self.current_temp = current_temp
            self.logger.info(f"启动时应用色温: {current_temp}K")
        else:
            self.logger.error(f"启动时设置色温失败: {current_temp}K")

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
                 scheduler: ColorScheduler,
                 controller: GammaRampController,
                 logger: logging.Logger | None = None):
        self.config_manager = config_manager
        self.scheduler = scheduler
        self.controller = controller
        self.logger = logger or logging.getLogger("fadeAlarm")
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
        
        # 橙色圆圈代表色温
        draw.ellipse(
            [center - radius, center - radius, center + radius, center + radius],
            fill=(255, 165, 0, 200),
            outline=(255, 200, 100, 255),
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

    def _test_normal_temp(self, icon):
        """测试正常色温"""
        success = self.controller.set_color_temp(self.config_manager.config.normal_color_temp,
                                                 self.config_manager.config.brightness)
        if success:
            self.logger.info(f"测试正常色温: {self.config_manager.config.normal_color_temp}K")
        else:
            self.logger.error(f"设置正常色温失败")

    def _test_night_temp(self, icon):
        """测试夜间色温"""
        success = self.controller.set_color_temp(self.config_manager.config.night_color_temp,
                                                 self.config_manager.config.brightness)
        if success:
            self.logger.info(f"测试夜间色温: {self.config_manager.config.night_color_temp}K")
        else:
            self.logger.error(f"设置夜间色温失败")

    def _test_reset(self, icon):
        """测试重置"""
        self.controller.reset()
        self.logger.info("测试重置色温")

    def _exit_app(self, icon):
        """退出应用"""
        # 恢复默认色温
        self.controller.reset()
        self.logger.info("已恢复默认色温")
        
        # 停止调度器
        self.scheduler.stop()
        
        # 停止托盘
        icon.stop()

    def run(self):
        """运行托盘应用"""
        icon_image = self._create_icon_image()
        
        menu = pystray.Menu(
            pystray.MenuItem("测试 - 正常色温", self._test_normal_temp),
            pystray.MenuItem("测试 - 夜间色温", self._test_night_temp),
            pystray.MenuItem("测试 - 重置色温", self._test_reset),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("打开配置文件", self._open_config_file),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", self._exit_app)
        )
        
        self.tray_icon = pystray.Icon("fadeAlarm", icon_image, "fadeAlarm", menu)
        self.tray_icon.run()


# ==================== 主程序 ====================

class FadeAlarmApp:
    """fadeAlarm主应用"""

    def __init__(self):
        # 确定配置文件路径
        if getattr(sys, 'frozen', False):
            # 打包后的EXE
            app_dir = os.path.dirname(sys.executable)
        else:
            # 开发环境
            app_dir = os.path.dirname(os.path.abspath(__file__))

        # 初始化日志
        self.log_file = os.path.join(app_dir, "fadeAlarm.log")
        self.logger = setup_logging(self.log_file)

        self.config_path = os.path.join(app_dir, "Configuration.xml")

        # 初始化组件
        self.config_manager = ConfigManager(self.config_path, self.logger)
        self.controller = GammaRampController()
        self.scheduler = ColorScheduler(self.config_manager.config, self.controller, self.logger)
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
        self.logger.info("fadeAlarm 启动中...")
        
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
        self.logger.info("正在关闭 fadeAlarm...")
        
        # 恢复默认色温
        self.controller.reset()
        
        # 停止调度器
        self.scheduler.stop()
        
        # 停止文件监视
        if self.watcher:
            self.watcher.stop()

        self.logger.info("fadeAlarm 已退出")


def main():
    """程序入口"""
    app = FadeAlarmApp()
    app.run()


if __name__ == "__main__":
    main()
