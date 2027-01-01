# milestones/checkpoints — 可执行里程碑检查点

每个脚本真实调用 `verifier/run_verifier.py`（`--only` 子集断言），使用独立临时数据库，
不修改被测工作区。用法（在题包根目录）：

```
python milestones/checkpoints/checkpoint_m0.py                  # 初始基线（task/initial）
python milestones/checkpoints/checkpoint_m1.py                  # 参考解 P 组
python milestones/checkpoints/checkpoint_m1.py --target <dir>   # 任意候选工作区
python milestones/checkpoints/checkpoint_m6.py                  # 全量 71/71
```

- `_lib.py`：公共 `run_subset(default_target, default_ids, expect_pass, expect_fail, title)`；
  支持组字母（如 `"P"` 断言整组）或精确 ID（如 `"P07"`）。
- 通过时打印 `OK: all expected checks behaved as required` 并 exit 0；否则打印 `PROBLEMS:` 并 exit 1。
- 7 个检查点的真实运行输出记录在 `logs/milestones.log`（每行以 `OK: all expected checks behaved as required` 结尾的 7 条）。
