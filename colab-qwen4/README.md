# Colab L4 一键启动 Qwen4-35B-A3B 工具包

直接从 Hugging Face 拉取 `unsloth/Qwen4-35B-A3B-GGUF`（`UD-IQ4_XS`，约 32 GB），在 Google Colab L4（24 GB 显存 + ~53 GB 内存）上启动 `llama-server`，并通过 `colab ssh --proxy-mode` 建立**本机加密 SSH 隧道**（不暴露任何公网 URL）。

## 常用命令

```bash
cd "./colab-qwen4"

# 1. 一键启动 Colab L4 + 拉取模型 + 建立本机加密隧道 (http://127.0.0.1:18080/v1)
./start_colab_qwen4.sh start

# 2. 在终端直接对话（流式输出）
./start_colab_qwen4.sh chat

# 3. 查看服务健康度与 Colab 计算单元余额
./start_colab_qwen4.sh status

# 4. 用完务必停止释放 VM（停止计费！）
./start_colab_qwen4.sh stop
```

## 分析本机 Apple 手记（纯内存解码，不落盘明文）

```bash
python3 ./analyze_journal.py \
  --url http://127.0.0.1:18080/v1 \
  --question "结合我的手记内容，分析一下我这个月可能构建了哪些项目，包括硬件啦、软件啦等等的。总结要点就行，不要太详细。"
```

## 文件说明

- `start_colab_qwen4.sh`：一键启动 / 对话 / 状态 / 停止主脚本
- `remote_setup_and_serve.py`：在 Colab L4 上执行的环境安装、HF 拉模型与 `llama-server` 启动脚本（含 `per_layer_token_embd=CPU` 卸载与 8-bit KV Cache）
- `chat_cli.py`：本机流式终端聊天客户端
- `analyze_journal.py`：只读解析 Apple 手记并在内存中分月/全量提交至模型分析的隐私脚本
