import asyncio
import time
from enum import Enum
from typing import Dict, Any, List

# 导入我们在 components 里写好的核心组件
from app.components import AcousticAnalyzer, RAGQuestionGenerator

class State(Enum):
    INIT = "STATE_INIT"                   # 1. 初始化状态
    LISTENING = "STATE_LISTENING"         # 2. 演练中倾听状态
    REFLECTION = "STATE_REFLECTION"       # 3. 演练后导师反思状态
    CHALLENGE = "STATE_CHALLENGE"         # 4. 评委对抗质询状态
    FINISHED = "STATE_FINISHED"           # 5. 生命周期结束

class PresentationCoachFSM:
    def __init__(self, websocket_connection):
        self.state = State.INIT
        self.ws = websocket_connection
        
        # 全局会话上下文
        self.context = {
            "t_max": 600,                 # 默认限定时长
            "strictness": "medium",       # 默认严格度
            "outline_text": "",           # PPT/文档解析出的原始大纲
            "session_buffer": "",         # 演练中 ASR 转写的全量文本
            "qa_history": []              # 质询阶段的问答记录
        }
        
        # 核心组件延迟初始化
        self.acoustic_analyzer = None
        self.rag_generator = None
        
        # 异步任务句柄
        self.timer_task = None

    async def handle_event(self, event_type: str, payload: Dict[str, Any] = None):
        """
        状态机核心事件路由引擎。
        根据当前状态 (self.state) 和传入的事件 (event_type)，决定执行什么逻辑，以及是否转移状态。
        """
        payload = payload or {}
        print(f"[FSM] 当前状态: {self.state.value} | 收到事件: {event_type}")

        # ----------------------------------------------------------------
        # 1. STATE_INIT：接收配置，等待启动
        # ----------------------------------------------------------------
        if self.state == State.INIT:
            if event_type == "START_EVT":
                # 接收前端在建立连接时发来的初始化配置
                self.context["t_max"] = payload.get("t_max", 600)
                self.context["strictness"] = payload.get("strictness", "medium")
                self.context["outline_text"] = payload.get("outline_text", "")
                
                # 初始化声学组件
                self.acoustic_analyzer = AcousticAnalyzer()
                
                # 状态转移：进入演练倾听状态
                await self._transition_to_listening()

        # ----------------------------------------------------------------
        # 2. STATE_LISTENING：处理实时音频流，监控节奏
        # ----------------------------------------------------------------
        elif self.state == State.LISTENING:
            if event_type == "AUDIO_CHUNK":
                await self._handle_live_audio(payload.get("audio_bytes", b""))
                
            elif event_type == "FINISH_EVT" or event_type == "TIMEOUT_EVT":
                # 用户主动说“汇报完毕”或时间到
                await self._transition_to_reflection()

        # ----------------------------------------------------------------
        # 3. STATE_REFLECTION：导师中文点评，补缺漏洞
        # ----------------------------------------------------------------
        elif self.state == State.REFLECTION:
            if event_type == "TTS_FINISHED":
                # 导师反馈播发完毕，自动进入评委质询阶段
                await self._transition_to_challenge()

        # ----------------------------------------------------------------
        # 4. STATE_CHALLENGE：严肃评委对抗提问
        # ----------------------------------------------------------------
        elif self.state == State.CHALLENGE:
            if event_type == "REPORT_EVT":
                self.state = State.FINISHED
                await self._generate_final_report()

    # ====================================================================
    # 核心状态转移及具体业务逻辑实现
    # ====================================================================

    async def _transition_to_listening(self):
        self.state = State.LISTENING
        # 通知前端：状态切换成功，开始倒计时
        await self.ws.send_json({
            "type": "STATE_CHANGE",
            "payload": {"new_state": self.state.value, "message": "演练正式开始，请开始你的发言。"}
        })
        # 启动后台计时器任务
        self.timer_task = asyncio.create_task(self._countdown_timer(self.context["t_max"]))

    async def _handle_live_audio(self, audio_bytes: bytes):
        """处理演练中前端传来的每块音频"""
        # 1. 声学 VAD 检测（是否在说话）
        is_speech = self.acoustic_analyzer.process_chunk(audio_bytes)
        
        if is_speech:
            # 2. 【模拟流式 ASR】实际生产中应在此处调用 Whisper API 得到增量文本
            # 假定我们拿到了当前这一句的 ASR 转写结果
            mock_incremental_text = "呃...然后我们这个项目...嗯...非常厉害...啊..." 
            self.context["session_buffer"] += mock_incremental_text
            
            # 3. 计算即时语速 (TPM) 与语气词数量
            tpm, filler_count = self.acoustic_analyzer.analyze_semantics(mock_incremental_text)
            
            # 4. 节奏异常监控：判断是否需要改变前端数字人 Avatar 表情
            alert_signal = self.acoustic_analyzer.check_alert_threshold(tpm, filler_count)
            if alert_signal != "AVATAR_NORMAL":
                await self.ws.send_json({
                    "type": "UI_CONTROL",
                    "payload": {"target": "avatar", "animation": alert_signal, "reason": "节奏异常"}
                })
                
            # 5. 把实时字幕同步回前端显示
            await self.ws.send_json({
                "type": "ASR_TRANSCRIPT",
                "payload": {"text": mock_incremental_text, "is_final": True}
            })

    async def _transition_to_reflection(self):
        """进入导师反思状态"""
        self.state = State.REFLECTION
        if self.timer_task:
            self.timer_task.cancel() # 取消演练倒计时
            
        await self.ws.send_json({
            "type": "STATE_CHANGE",
            "payload": {"new_state": self.state.value, "message": "演练结束。正在对比大纲进行语义漏洞分析..."}
        })
        
        # 1. 【语义比对 Semantic Diff】
        # 实际开发中，这里将原始的 context["outline_text"] 和用户讲完的 context["session_buffer"] 
        # 送给 LLM，找出用户漏掉的、或者没讲透的知识点。
        print(f"[LLM Diff] 对比大纲中... 发现论据缺陷。")
        
        # 2. 模拟生成一段 60-90 秒的中文导师补充说明文本
        tutor_feedback = "我是你的AI演讲导师。你在第二部分‘核心技术方法’中语速过快，且遗漏了关于‘数据安全隐患’的关键论据。整体语气词较多，建议加强逻辑连贯性。"
        
        # 3. 强制使用中文音色通过 TTS 输出给前端播放
        # 模拟流式下发音频数据 (AUDIO_STREAM_DOWN)
        await self.ws.send_json({
            "type": "AUDIO_STREAM_DOWN",
            "payload": {"role": "Tutor", "audio_data": "BASE64_PCM_DATA_STREAM", "text_fallback": tutor_feedback}
        })
        
        # 4. 模拟 TTS 播放持续了 3 秒后结束
        await asyncio.sleep(3)
        await self.handle_event("TTS_FINISHED")

    async def _transition_to_challenge(self):
        """进入评委对抗质询状态"""
        self.state = State.CHALLENGE
        await self.ws.send_json({
            "type": "STATE_CHANGE",
            "payload": {"new_state": self.state.value, "message": "现在进入答辩评委提问环节，请做好准备。"}
        })
        
        # 初始化 RAG 提问组件（挂载本地学术/职场缺陷知识库）
        self.rag_generator = RAGQuestionGenerator(vector_db_dir="./chroma_db")
        
        # 模拟基于 RAG 和用户表达漏洞，生成 3 个由浅入深的问题
        # mock_questions = self.rag_generator.generate_questions(self.context["session_buffer"])
        mock_questions = [
            "评委问题 1（入门级）：你刚才提到系统架构能做到低延迟，你具体采用了什么协议来保证音视频流的稳定性？",
            "评委问题 2（进阶级）：在你的数据模型中，如果面对高并发短语音输入，你的 FSM 状态机如何防止死锁？",
            "评委问题 3（地狱级）：如果由于网络抖动导致大面积 ASR 丢包，你的多模态评估矩阵将完全失效，你有什么容灾机制吗？"
        ]
        
        # 循环执行 3 个问题的质询
        for i, question in enumerate(mock_questions):
            print(f"[Judge] 正在提问第 {i+1} 个问题...")
            
            # 播发评委问题（严肃评委音色）
            await self.ws.send_json({
                "type": "AUDIO_STREAM_DOWN",
                "payload": {"role": "StrictJudge", "audio_data": "BASE64_PCM_DATA_STREAM", "text_fallback": question}
            })
            
            # 开启 90 秒应答倒计时监听（此处用 sleep 模拟用户回答的时长）
            await asyncio.sleep(4) 
            # 实际开发中，这里会再次开启 ASR 收集用户对该问题的回答，并存入 context["qa_history"]
            self.context["qa_history"].append({"question": question, "answer": "用户的回答文本..."})
            
        # 3个问题循环结束后，触发报告事件
        await self.handle_event("REPORT_EVT")

    async def _countdown_timer(self, seconds: int):
        """演练总时间倒计时"""
        try:
            await asyncio.sleep(seconds)
            print("[Timer] 演讲时间到！强制切入复盘。")
            await self.handle_event("TIMEOUT_EVT")
        except asyncio.CancelledError:
            print("[Timer] 计时器已被提前关闭。")

    async def _generate_final_report(self):
        """生成最终的演练多维度评估报告"""
        print("[FSM] 正在汇聚全量数据，生成多模态演练报告...")
        # 整合 session_buffer, qa_history 以及声学统计数据，产出可视化报告
        await self.ws.send_json({
            "type": "SESSION_END",
            "payload": {
                "report_url": "https://analytics.ai-coach.com/report/12345",
                "summary": "演练完成！语速偏快，逻辑完整度 85%，答辩表现优秀。"
            }
        })