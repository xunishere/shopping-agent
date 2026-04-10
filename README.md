# Shopping Agent

一个面向“智能导购与知识检索”场景的后端原型项目。

当前阶段目标是先搭建一个可持续演进的后端骨架，逐步实现以下最小闭环：

1. 用户输入感兴趣的商品类型
2. Agent 分轮追问 2~3 个关键需求
3. 基于已确认需求调用商品检索工具
4. 返回结构化商品推荐结果与推荐理由

## 当前技术方案

- 后端框架：FastAPI
- 模型接入：DeepSeek（OpenAI-compatible）
- 会话存储：SQLite
- 缓存：Redis
- 知识源：本地 Markdown
- 商品检索：Mock / 伪实时接口层
- 输出协议：Structured SSE Events

## 目录结构

```text
shopping-agent/
├── README.md
├── .env.example
├── .gitignore
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── api/
│   └── core/
└── data/
```

## 当前已完成模块

- `app/core/event_protocol.py`
  - 定义结构化 SSE 事件协议
- `app/core/config.py`
  - 统一读取运行配置
- `app/main.py`
  - FastAPI 启动入口与基础路由注册
- `app/api/health.py`
  - 健康检查接口

## 启动说明

当前项目仍在增量搭建中。待基础模块补齐后，将使用以下方式启动：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## 后续计划

- 完成聊天流式 API
- 完成会话服务
- 完成需求收集 Agent
- 完成商品检索 Tool
- 接入本地 Markdown 检索
- 输出结构化推荐结果
