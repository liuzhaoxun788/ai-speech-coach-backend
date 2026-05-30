import time
import re
from typing import Tuple

# 注意：生产环境需安装 webrtcvad 库: pip install webrtcvad
# 如果本地暂时没装，可以先用一个伪逻辑替代，这里提供标准工业级写法
try:
    import webrtcvad
except ImportError:
    webrtcvad = None


class AcousticAnalyzer:
    def __init__(self, sample_rate: int = 16000, mode: int = 3):
        """
        初始化声学感知插件
        :param sample_rate: 音频采样率，默认 16000Hz (16kHz 是 ASR 最常用的采样率)
        :param mode: VAD 激进程度 (0-3)，3 代表最激进，对静音过滤最严格
        """
        self.sample_rate = sample_rate
        
        if webrtcvad:
            self.vad = webrtcvad.Vad(mode)
        else:
            print("[Warning] webrtcvad 库未安装，VAD 功能将降级为全量通过。")
            self.vad = None
            
        # 统计指标初始化
        self.total_tokens = 0
        self.start_time = None
        
        # 敏感语气词过滤列表
        self.filler_words = ["嗯", "啊", "那个", "就是", "然后", "呃", "哇"]

    def process_chunk(self, pcm_data: bytes) -> bool:
        """
        输入 PCM 原始音频块，利用 WebRTC VAD 检测当前块是否包含人声。
        
        【🚨 架构师闭坑提示】：
        WebRTC VAD 对输入的音频帧长有极其严格的要求！
        必须是 10ms、20ms 或 30ms 的音频数据。
        对于 16000Hz 采样率、16bit 单声道音频：
        - 10ms = 16000 * 0.01 * 2 bytes = 320 字节
        - 20ms = 640 字节
        - 30ms = 960 字节
        前端 WebSocket 发包时必须切成这种固定长度的块，否则本函数会抛出异常。
        """
        if not self.vad:
            return True # 降级策略：没安装库时默认全部认为是有声音
            
        if not pcm_data:
            return False

        try:
            # 检测该帧是否为发言人声
            is_speech = self.vad.is_speech(pcm_data, self.sample_rate)
            return is_speech
        except Exception as e:
            # 如果字节数不符合 10/20/30ms 要求，webrtcvad 会报错
            print(f"[Acoustic] VAD 处理异常 (检查帧长是否合规): {str(e)}")
            return False

    def analyze_semantics(self, incremental_text: str) -> Tuple[float, int]:
        """
        结合 ASR 实时吐出的增量文本，计算当前的即时语速（TPM）和本次片段的语气词数量。
        :param incremental_text: ASR 刚刚转写出来的这一句文本
        :return: (即时语速 TPM, 本句话语气词数量)
        """
        # 延迟初始化计时器，在用户真正开始说话时才算时间
        if self.start_time is None:
            self.start_time = time.time()
            
        # 1. 统计中文字符数 (Token 计数)
        # 去除文本中的空格和标点符号，保证字数计算纯粹
        clean_text = re.sub(r'[^\w\u4e00-\u9fa5]', '', incremental_text)
        current_tokens = len(clean_text)
        self.total_tokens += current_tokens
        
        # 2. 计算从开始演讲到当前的总时长（分钟）
        elapsed_minutes = (time.time() - self.start_time) / 60.0
        
        # 3. 计算即时语速 (Tokens per Minute - 每分钟字数)
        # 正常中文演讲语速通常在 200 - 250 字/分钟
        if elapsed_minutes > 0.01: # 避免刚开始演讲时除以 0
            tpm = self.total_tokens / elapsed_minutes
        else:
            tpm = 0.0
            
        # 4. 统计本句话中包含的非语义语气词数量
        current_filler_count = 0
        for word in self.filler_words:
            # 查找该语气词在增量文本里出现了几次
            matches = re.findall(word, incremental_text)
            current_filler_count += len(matches)
            
        return round(tpm, 1), current_filler_count

    def check_alert_threshold(self, tpm: float, filler_count: int) -> str:
        """
        核心决策矩阵：判断用户的表达状态是否异常。
        根据语速和语气词，返回对应的控制信号，用于驱动前端虚拟听众 Avatar 改变表情。
        """
        # 异常情况 1：语速轰炸（超过 320 字/分钟），听众会感到困惑
        if tpm > 320:
            print(f"[Acoustic 预警] 语速过快: {tpm} TPM")
            return "AVATAR_CONFUSED"
            
        # 异常情况 2：语气词连发（单句超过 3 个语气词），听众会感到不耐烦
        if filler_count >= 3:
            print(f"[Acoustic 预警] 语气词高频: 这一句出现了 {filler_count} 个语气词")
            return "AVATAR_IMPATIENT"
            
        # 异常情况 3：语速过慢（低于 120 字/分钟），听众可能会昏昏欲睡
        if 0 < tpm < 120:
            print(f"[Acoustic 预警] 语速过慢: {tpm} TPM")
            return "AVATAR_SLEEPY"
            
        # 一切正常
        return "AVATAR_NORMAL"