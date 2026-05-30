# 面向学术与职场演练的多模态互动演讲教练 (Backend Core)

## 📌 项目简介
本项目是一款专为学术答辩、职场高管汇报演练打造的**专用型智能体（AI Agent）系统原型**。系统核心采用**有限状态机（FSM）**管辖演练的全生命周期，支持 WebSocket 低延迟流式音频交互。在演练过程中，系统能够进行多模态节奏监控并驱动数字人表情；在演练结束时，通过语义比对技术进行要点补缺，并能一键切换至“严肃评委”状态进行高压对抗性质询（Q&A）。

---

## 🚀 核心亮点
1. **全生命周期有限状态机 (FSM)**：严格划分初始化、演练倾听、导师反思、评委质询四个阶段，逻辑状态解耦，保障长连接交互的鲁棒性。
2. **实时声学特征感知**：利用轻量化 WebRTC VAD（语音活动检测）过滤静音，并基于 Token 计数与增量文本秒级计算语速（TPM）与语气词高频预警，实时下发前端 UI 控制信号。
3. **高压 RAG 质询生成流**：结合用户演练全量文本，检索本地“学术痛点与审稿意见知识库”，由浅入深自动生成 3 个梯度递进的尖锐中文质询问题，模拟真实答辩压迫感。

---

## 📂 项目目录结构
```text
ai-speech-coach/
├── app/
│   ├── __init__.py             # 包初始化，优雅暴露核心组件
│   ├── main.py                 # FastAPI 网关主入口（维系 WebSocket 管道）
│   ├── fsm.py                  # FSM 核心状态机调度引擎
│   └── components/             # 核心多模态与大模型插件
│       ├── __init__.py
│       ├── acoustic.py         # AcousticAnalyzer（声学感知与节奏监控）
│       └── rag_generator.py    # RAGQuestionGenerator（高压质询问题生成）
├── .gitignore                  # Git 忽略文件（已配置隐私与缓存隔离）
├── README.md                   # 本说明文档
└── requirements.txt            # 项目依赖包列表
```

---

## 🛠️ 环境准备与本地运行

### 1. 克隆项目并进入目录
```bash
git clone [https://github.com/你的用户名/你的仓库名.git](https://github.com/你的用户名/你的仓库名.git)
cd ai-speech-coach
```

### 2. 创建并激活虚拟环境
```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# Mac / Linux
python3 -m venv .venv
source .venv/bin/activate
```

### 3. 安装依赖包
```bash
pip install fastapi uvicorn webrtcvad langchain-openai langchain-community chromadb
```
*(注：Windows 环境安装 webrtcvad 若报错，可能需要先安装 Visual Studio C++ 构建工具)*

### 4. 配置环境变量
在项目根目录下创建一个 `.env` 文件，并填入你的大模型密钥：
```env
OPENAI_API_KEY=your_actual_openai_api_key_here
```

### 5. 启动后端服务
```bash
python app/main.py
```
服务启动后，本地后端将运行在 `http://1270.0.1:8000`，WebSocket 通信地址为 `ws://127.0.0.1:8000/ws/coach`。

---

## 🔄 WebSocket 通信协议简述

### 上行控制指令 (Client -> Server)
```json
{
  "type": "CLIENT_COMMAND",
  "action": "START_EVT",
  "payload": { "t_max": 600, "strictness": "high", "outline_text": "..." }
}
```

### 下行 UI 控制信号 (Server -> Client)
```json
{
  "type": "UI_CONTROL",
  "payload": { "target": "avatar", "animation": "AVATAR_CONFUSED", "reason": "语速过快" }
}
```
*(更多详细协议字段请参阅 `app/main.py` 内注释)*