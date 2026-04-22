# MemOS ↔ Evolver Bridge

OpenClaw Extension for bridging MemOS Local and EvoMap Evolver.

## 功能

- **双向闭环**: MemOS 记忆 → Evolver 进化 → MemOS Task 沉淀
- **B 时间窗口**: 限定 MemOS 搜索范围，提高性能
- **A Results Hash**: 检测进化是否真的发生
- **C 内容指纹**: 深度内容相似度检测

## 安装

```bash
# 克隆到 extensions 目录
git clone https://github.com/charlenchen/memos2evolver-py.git ~/.openclaw/extensions/memos2evolver

# 安装 Python 依赖
pip install -e ~/.openclaw/extensions/memos2evolver/py/
```

## 配置

在 `~/.openclaw/openclaw.json` 中添加：

```json
{
  "plugins": {
    "slots": {
      "bridge": "memos-v-evolver"
    }
  }
}
```

## 使用

### CLI

```bash
# 写入信号
memos2evolver write-signal --real --text "SyntaxError" --time-window 6

# 触发 Evolver
node ~/.openclaw/extensions/evolver/index.js

# 同步结果
memos2evolver sync
```

### Skill

局长可通过 `memos-v-evolve` skill 手动触发进化。

## 架构

```
MemOS Local
    ↓ write-signal
signals/inbound/
    ↓
Evolver (node index.js)
    ↓
memory_graph.jsonl
    ↓ memos2evolver sync
MemOS Tasks
```

## License

MIT
