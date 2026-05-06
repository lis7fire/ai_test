# MCP Order Demo

这个目录是一个无第三方依赖的 MCP 学习 demo，用销售订单助手来串起 MCP 的关键流程。

## 场景

AI 应用想帮销售同事回复客户，但它不应该把 CRM、折扣规则、订单状态都硬编码进模型提示词里。更好的做法是：

1. MCP Server 暴露业务能力和上下文。
2. MCP Client 连接 server，发现可用工具、读取资源、拿到提示词模板。
3. Host/AI 应用再决定什么时候把这些上下文交给模型，什么时候调用工具。

本例里：

- `server.py` 是 MCP server，提供订单数据、销售 playbook、3 个工具和 1 个 prompt。
- `client.py` 是 MCP client，启动 server 子进程，通过 stdio 发送 JSON-RPC 消息。

## 运行

```powershell
.\.venv\Scripts\python.exe .\mcp_order_demo\client.py
```

你会看到每一步的原始消息：

- `initialize` 协商协议版本和能力。
- `tools/list` 发现 server 暴露了哪些工具。
- `resources/read` 读取应用上下文。
- `prompts/get` 获取提示词模板。
- `tools/call` 调用工具完成业务动作。

## 迁移到真实项目

这个 demo 手写了 JSON-RPC，是为了看清 MCP 的线缆层。生产项目通常会使用官方 SDK，然后把 `find_order`、`calculate_discount`、`suggest_followup` 这类函数接到真实数据库、HTTP API 或企业内部系统上。
