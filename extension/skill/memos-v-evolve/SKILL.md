---
name: memos-v-evolve
description: "触发 EvoMap Evolver 自进化引擎，分析 MemOS 记忆、生成进化策略。提供 B时间窗口+A Results Hash+C 内容指纹 三层防重复机制。"
metadata:
  openclaw:
    requires:
      bins:
        - node
        - python
        - pip
      anyBins:
        - curl
      env:
        - OPENCLAW_STATE_DIR
        - OPENCLAW_CONFIG_PATH
      config:
        - ~/.openclaw/openclaw.json
    install:
      - kind: python
        package: memos2evolver
        path: py/
    emoji: "🔄"
    homepage: https://github.com/charlenchen/memos2evolver-py
---

# MemOS ↔ Evolver Bridge Skill

当局长要求触发 Evolver 进化时使用此技能。

## 架构

```
MemOS Local (记忆中枢)
    ↓ write-signal
~/.openclaw/extensions/memos2evolver/signals/inbound/
    ↓ copy_to_evolver_inbox
~/.openclaw/extensions/evolver/memory/inbox/
    ↓ node evolver/index.js
~/.openclaw/extensions/evolver/memory/evolution/memory_graph.jsonl
    ↓ memos2evolver sync
MemOS Tasks (资产沉淀)
```

## 防重复机制

| 机制 | 作用 | CLI 参数 |
|------|------|----------|
| **B: 时间窗口** | 限定搜索范围 | `--time-window 6` |
| **A: Results Hash** | 检测进化是否发生 | `--no-dedup` 禁用 |
| **C: 内容指纹** | 深度相似度检测 | `--enable-fingerprint` |

## 执行步骤

### 1. 写入信号（MemOS → Bridge）

```bash
# 方式 A: 使用真实 MemOS 搜索
memos2evolver write-signal --real --text "SyntaxError" --time-window 6

# 方式 B: 使用模拟搜索（测试用）
memos2evolver write-signal --text "TypeError" --simulate
```

### 2. 触发 Evolver 运行

```bash
# 单次运行
node ~/.openclaw/extensions/evolver/index.js

# 循环运行（守护进程）
node ~/.openclaw/extensions/evolver/index.js --loop
```

### 3. 同步 Capsule（Bridge → MemOS）

```bash
# 读取新事件并创建 MemOS Tasks
memos2evolver sync
```

## 完整工作流示例

```
局长: "触发一次 Evolver 进化，关键词是 memory_missing"
    ↓
Agent 执行:
1. memos2evolver write-signal --real --text "memory_missing" --time-window 6
2. node evolver/index.js
3. memos2evolver sync
    ↓
结果:
- Signals written to signals/inbound/
- Evolver processed signals
- New Tasks created in MemOS
```

## 配置

在 `openclaw.json` 中配置：

```json
{
  "plugins": {
    "slots": {
      "bridge": "memos-v-evolver"
    }
  },
  "memos-v-evolver": {
    "timeWindowHours": 6,
    "enableADedup": true,
    "enableCFingerprint": false,
    "evolverPath": "~/.openclaw/extensions/evolver",
    "syncIntervalSeconds": 3600
  }
}
```

## CLI 帮助

```bash
memos2evolver write-signal --help
memos2evolver read-capsules --help
memos2evolver sync --help
memos2evolver status
```
