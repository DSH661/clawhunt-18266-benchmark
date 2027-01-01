# dag.md — 子任务依赖图（Mermaid + 文本）

## Mermaid

```mermaid
flowchart TD
    M0["M0 基线复现与金标准<br/>G11 + R3 + F01 通过；初始 18/71"]
    M1["M1 权限矩阵/IDOR/审核工作流<br/>P01–P15"]
    M2["M2 凭据与会话<br/>C01–C10（含 token 摘要与索引）"]
    M3["M3 输入与传输加固<br/>I01–I14"]
    M4["M4 PII 三层脱敏 + 审计链<br/>D01–D05, U01–U04"]
    M5["M5 审核流程 + 数据主体权利<br/>P07–P09, E01–E04"]
    M6["M6 性能索引 + 并发 + 全量打包<br/>R01–R03, F01–F05, 71/71, check_package 5/5"]
    AUD["验证仪式（横切）<br/>verifier 71 项 / 判别度 S1–S9+ALT / 变异 14 / clean-repro"]

    M0 --> M1
    M1 --> M2
    M2 --> M3
    M3 --> M4
    M4 --> M5
    M1 --> M5
    M2 --> M6
    M4 --> M6
    M5 --> M6
    M0 -. "基线日志" .-> AUD
    M6 --> AUD
```

## 文本 DAG（依赖边：A -> B 表示 B 依赖 A）

```
M0 -> M1 -> M2 -> M3 -> M4 -> M5 -> M6
M1 -> M5
M2 -> M6
M4 -> M6
M0 -> AUD
M6 -> AUD
```

## 里程碑检查点一览

| 检查点 | 目标 | 断言 | 预期 |
|---|---|---|---|
| `checkpoint_m0.py` | task/initial | G、R、F01 通过；P01、P04、C01、D01、F02 失败 | 基线可复现 |
| `checkpoint_m1.py` | solution/reference | P01–P15 | 15/15 PASS |
| `checkpoint_m2.py` | solution/reference | C01–C10 | 10/10 PASS |
| `checkpoint_m3.py` | solution/reference | I01–I14 | 14/14 PASS |
| `checkpoint_m4.py` | solution/reference | D01–D05、U01–U04（含事件生产组 G/P/C/E） | 全 PASS |
| `checkpoint_m5.py` | solution/reference | P 组 + E 组 | 19/19 PASS |
| `checkpoint_m6.py` | solution/reference | 全量 71 项 | 71/71 PASS |
