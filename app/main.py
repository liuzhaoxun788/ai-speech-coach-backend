import json
import base64
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.fsm import PresentationCoachFSM, State

# 1. 初始化 FastAPI 应用
app = FastAPI(
    title="面向学术与职场演练的多模态互动演讲教练",
    description="后端核心调度网关，支持 WebSocket 流式交互与 FSM 状态管理",
    version="1.0.0"
)

# 2. 配置跨域（允许前端本地开发时顺畅访问）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境建议指定具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# 阶段一：HTTP 接口 - 初始化配置与文件解析
# ==========================================
@app.post("/api/init")
async def initialize_presentation(
    t_max: int = Form(600, description="限定时长（秒）"),
    strictness: str = Form("medium", description="评委严格度: low, medium, high"),
    file: UploadFile = File(..., description="上传的 .pptx 或 .docx 文件")
):
    """
    接收用户配置并解析上传的文档大纲
    对应 FSM 的 STATE_INIT 状态准备工作
    """
    try:
        # 模拟文件解析插件逻辑（实际开发中这里调用 python-pptx 或 docx 库）
        file_content = await file.read()
        filename = file.filename
        
        # 伪造一个解析后的大纲文本
        mock_outline = f"【从文件 {filename} 中解析的大纲】\n1. 研究背景与痛点\n2. 核心技术方法\n3. 实验数据与对比\n4. 总结展望"
        
        # 返回给前端，以便前端在建立 WebSocket 时把这些初始化参数带过去
        return {
            "status": "success",
            "message": "文档解析成功，配置已就绪",
            "config": {
                "t_max": t_max,
                "strictness": strictness,
                "outline_text": mock_outline
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件解析失败: {str(e)}")


# ==========================================
# 阶段二：WebSocket 接口 - 演练长连接双向流
# ==========================================
@app.websocket("/ws/coach")
async def websocket_coach_endpoint(websocket: WebSocket):
    """
    演讲演练的核心全双工通信管道
    """
    # 建立连接
    await websocket.accept()
    print("[Gateway] 新客户端已连接（WebSocket）")
    
    # 实例化当前连接专属的有限状态机 (FSM)
    fsm = PresentationCoachFSM(websocket_connection=websocket)
    
    try:
        while True:
            # 持续监听前端发来的 JSON 消息
            message_str = await websocket.receive_text()
            message = json.loads(message_str)
            
            msg_type = message.get("type")
            action = message.get("action")
            payload = message.get("payload", {})
            
            # 路由一：如果是指令类消息（如开始、结束）
            if msg_type == "CLIENT_COMMAND":
                print(f"[Gateway] 收到控制指令: {action}")
                await fsm.handle_event(event_type=action, payload=payload)
                
            # 路由二：如果是音频流数据
            elif msg_type == "AUDIO_STREAM_UP":
                # 解码 Base64 音频
                audio_b64 = payload.get("audio_data", "")
                if audio_b64:
                    audio_bytes = base64.b64decode(audio_b64)
                    
                    # 将音频和相关上下文打包投递给状态机
                    await fsm.handle_event(
                        event_type="AUDIO_CHUNK", 
                        payload={"audio_bytes": audio_bytes}
                    )
            
            else:
                # 无法识别的消息类型
                await websocket.send_json({
                    "type": "ERROR", 
                    "payload": {"msg": f"Unsupported message type: {msg_type}"}
                })

    except WebSocketDisconnect:
        print("[Gateway] 客户端主动断开连接")
        # 善后处理：如果计时器还在跑，记得销毁
        if fsm.timer_task and not fsm.timer_task.done():
            fsm.timer_task.cancel()
            
    except Exception as e:
        print(f"[Gateway] 异常中断: {str(e)}")
        if fsm.timer_task and not fsm.timer_task.done():
            fsm.timer_task.cancel()


# 3. 调试运行入口（在本地执行 python app/main.py 时触发）
if __name__ == "__main__":
    import uvicorn
    # 启动本地服务器，监听 8000 端口
    uvicorn.run("main.py:app", host="0.0.0.0", port=8000, reload=True)