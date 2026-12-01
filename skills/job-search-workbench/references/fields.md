# 账本与导出字段契约

本文件是可选工具（Level 3）的字段契约，不是新的数据库。只有启用/刷新总表、校验账本或处理历史任务时才需要读。

## 账本结构

`registry.md` 内必须且只能有一个 ```json 代码块，包含三个数组：

```json
{
  "jobs": [],
  "follows": [],
  "reviews": []
}
```

`jobs` 的必填字段：`id`（`J0001` 起，`J` + 至少 4 位数字）、`company`、`title`、`source_ref`（账本内位置说明）。其余字段未知就留空或写「未知」，不猜。

## 导出快照（由 workbench.py 自动生成）

```json
{
  "schema": "hw-workbench-1",
  "mode": "live",
  "complete": true,
  "source_sha256": "<registry.md 原始字节的 SHA256>",
  "source_job_ids": ["J0001"],
  "jobs": [{
    "id": "J0001", "company": "示例公司", "title": "示例职位", "source_ref": "示例账本位置",
    "platform_keys": ["示例平台:示例职位ID"], "url": "https://example.com/job/1",
    "location": "示例市", "industry": "示例行业", "salary": "示例月薪表述",
    "salary_min_k": null, "salary_max_k": null, "grade": "未知", "action": "待核实",
    "evidence_level": "E1", "recruitment_status": "待确认", "open_checked": "",
    "open_evidence": "", "stage": "未知", "intent": "未知", "favorite": "未知",
    "ever_recommended": "未知", "recommended_on": "", "first_seen": "",
    "weekends": "未知", "match": "未知", "risk_level": "未知", "risk": "未知",
    "reputation": "未查", "next_step": "待核实", "due_date": "", "evidence_ref": ""
  }],
  "follows": [],
  "reviews": []
}
```

以上仅为结构示例，`示例市` / `示例公司` 均为虚构占位，不写入真实账本。

## 字段规则

- 无真实 URL 可留空，但不能进入「导出时可投」。
- `platform_keys` 未知则为空数组；同一平台职位 ID 不得重复出现。
- 收藏可选 `favorite_on`（真实日期）、`favorite_reason`（说明）。
- `salary_min_k` / `salary_max_k` 仅在明确可比、同币种同计薪方式时才填数字，否则 `null`；不从年薪、奖金或不明确区间推定。
- 日期为 `YYYY-MM-DD` 或空；除 `due_date` 外不得晚于导出日。
- 单字段文本长度上限 32000 字符（Excel 单元格限制）。

## 枚举

- `grade`：A / B / C / D / 未知
- `action`：优先投 / 先联系 / 挑战投递 / 暂缓 / 待核实 / 不推荐 / 已关闭 / 未知
- `evidence_level`：E0 / E1 / E2 / 未知
- `recruitment_status`：开放已核实 / 待确认 / 历史待补 / 疑似下架 / 关闭 / 未知
- `stage`：未投递 / 已联系 / 已投递 / 等待回复 / 已约面试 / 面试后等待 / 收到Offer / 已拒绝 / 已接受 / 放弃 / 归档 / 未知
- `intent`：感兴趣 / 暂缓 / 不感兴趣 / 未知
- `favorite`、`ever_recommended`：是 / 否 / 未知
- `risk_level`：无已知硬冲突 / 未知 / 疑点 / 争议 / 较高风险 / 已确认硬冲突

`follows` 每条：`company`、`location`、`focus`、`status`（关注 / 已取消）、`reason`、`date`、`source_ref`。
`reviews` 每条：`company`、`location`、`department`、`author_type`、`event_date`、`post_date`、`checked_date`、`status`、`risk`、`summary`、`url`、`source_ref`。

只存必要证据，不存联系方式、凭据或完整个人资料。

## 工作区目录

```
job-search-data/
  profile.md     本人确认的求职条件
  registry.md    唯一账本
  evidence/      JD 与开放状态证据
  backups/       账本备份
  views/         导出结果（Excel / CSV）
```
