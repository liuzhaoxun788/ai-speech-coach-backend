import os
from typing import List

# 建议安装最新标准的 LangChain 相关扩展包：
# pip install langchain-openai langchain-community chromadb
try:
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
    from langchain_community.vectorstores import Chroma
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_core.output_parsers import StrOutputParser
except ImportError:
    ChatOpenAI = None
    Chroma = None

class RAGQuestionGenerator:
    def __init__(self, vector_db_dir: str = "./chroma_db"):
        """
        初始化 RAG 质询组件
        :param vector_db_dir: 本地向量数据库（Chroma）的存放路径
        """
        self.vector_db_dir = vector_db_dir
        
        # 1. 安全检查：确保环境变量中有 API Key
        # os.environ["OPENAI_API_KEY"] = "你的实际 API Key"
        
        if ChatOpenAI and Chroma:
            # 2. 初始化大模型与嵌入模型
            self.llm = ChatOpenAI(temperature=0.7, model_name="gpt-4-turbo")
            self.embeddings = OpenAIEmbeddings()
            
            # 3. 挂载本地向量数据库（内含行业经典提问、学术答辩硬伤、尖锐审稿意见等知识）
            if os.path.exists(vector_db_dir):
                self.vector_db = Chroma(persist_directory=vector_db_dir, embedding_function=self.embeddings)
            else:
                print(f"[RAG] 警告: 未找到路径 {vector_db_dir}，系统将自动创建空的临时向量库。")
                self.vector_db = Chroma.from_texts(
                    texts=["学术论文常见漏洞：样本量不足、缺乏对照组、未讨论局限性、系统吞吐量压测不完备。"],
                    embedding=self.embeddings
                )
        else:
            print("[Warning] LangChain 相关库未完全安装，RAG 组件将进入降级 Mock 模式。")
            self.llm = None
            self.vector_db = None

    def _retrieve_context(self, query: str, k: int = 3) -> str:
        """从本地缺陷知识库中检索相关的尖锐质询切片"""
        if not self.vector_db:
            return "【降级上下文】默认关注系统架构的健壮性、数据合理性与边界安全性。"
            
        # 执行相似度检索
        docs = self.vector_db.similarity_search(query, k=k)
        context = "\n".join([f"- {doc.page_content}" for doc in docs])
        return context

    def generate_questions(self, user_presentation_text: str) -> List[str]:
        """
        基于用户演讲的全量文本，生成三个梯度递进的质询问题
        :param user_presentation_text: 用户整个演讲的 ASR 转写全量内容
        :return: 包含 3 个中文学术/职场质询问题的列表
        """
        if not user_presentation_text.strip():
            user_presentation_text = "用户进行了一场关于多模态 AI 系统的汇报，但未录入有效文本。"

        # 1. 知识检索 (Retrieve)
        # 将用户的发言作为 Query，去知识库里找“针锋相对”的审稿人意见
        context = self._retrieve_context(query=user_presentation_text, k=3)

        # 2. 编写 Prompt (Augment)
        # 显式规定 3 个问题的难度梯度：破冰级、致命级、地狱级
        prompt = ChatPromptTemplate.from_messages([
            ("system", """你现在是一位经验丰富、作风严厉的答辩委员会主席。
你的任务是根据用户的【演讲文本】和【评委核心知识库】，找出用户发言中的逻辑盲区、方法论漏洞或未解释清楚的假设。

请严格生成 3 个由浅入深、梯度递进的中文质询问题：
- 问题 1（破冰级/事实核对）：针对演讲中提到的具体数据、技术栈或定义，要求用户做进一步合理解释。
- 问题 2（致命级/逻辑严密性）：切入核心方法论，指出其大纲或论据中推导不严密的地方，逼迫用户自证。
- 问题 3（地狱级/边界与极端情况）：挑战其架构或结论的上限。例如在高并发、极端边缘case、或者成本限制下，该方案为什么会失效。

【特殊要求】：
1. 语气必须严肃、专业，直击要害，绝不要说“谢谢你的汇报”、“听了你的分享”等任何客套话。
2. 请直接输出问题本身，每个问题一行，用数字 1., 2., 3. 开头，不要有任何多余的解释。"""),
            ("human", "【评委核心知识库】：\n{context}\n\n【用户的演讲文本】：\n{user_presentation}")
        ])

        # 3. 调用 LLM 生成 (Generate)
        if self.llm:
            try:
                chain = prompt | self.llm | StrOutputParser()
                response_text = chain.invoke({
                    "context": context,
                    "user_presentation": user_presentation_text
                })
                
                # 将返回的文本按行解析成 List
                questions = [q.strip() for q in response_text.strip().split("\n") if q.strip()]
                
                # 确保刚好返回 3 个问题，防止大模型抽风
                if len(questions) >= 3:
                    return questions[:3]
            except Exception as e:
                print(f"[RAG] 大模型调用失败: {str(e)}")

        # 4. 最终兜底策略 (Fallback Mock)
        return [
            "1. 针对你提到的核心方案，你如何证明当前技术路线的选型具有不可替代性？",
            "2. 你的大纲中未提及竞品对比与核心性能指标衰退问题，请问你如何保证系统长期运行的鲁棒性？",
            "3. 假如核心多模态数据源发生严重延迟或格式大面积污染，你的整个有限状态机设计该如何避免雪崩？"
        ]