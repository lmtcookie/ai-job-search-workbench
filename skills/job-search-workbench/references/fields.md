# 固定总表导出契约（可选工具，非新数据库）
只有启用/刷新总表或相关历史任务时使用。先实际读完整registry，按真实记录映射，不直接猜测旧Markdown结构。分批读取后对账全部不同稳定编号；生成前后校验原文件SHA256，确定源未变化。快照为临时派生JSON，内容包括：
```
{
  "schema": "hw-workbench-1",
  "mode": "live",
  "complete": true,
  "source_sha256": "<实际registry.md原字节SHA256>",
  "source_job_ids": ["J0001"],
  "jobs": [{"id":"J0001","company":"实际主体","title":"原职位名","source_ref":"账本内实际位置",
    "platform_keys":["平台:真实职位ID"],"url":"实际独立职位URL",
    "location":"深圳","industry":"实际行业","salary":"原薪资表述",
    "salary_min_k":null,"salary_max_k":null,"grade":"未知","action":"待核实",
    "evidence_level":"E1","recruitment_status":"待确认","open_checked":"",
    "open_evidence":"","stage":"未知","intent":"未知","favorite":"未知",
    "ever_recommended":"未知","recommended_on":"","first_seen":"",
    "weekends":"未知","match":"未知","risk_level":"未知","risk":"未知",
    "reputation":"未查","next_step":"待核实","due_date":"","evidence_ref":""}],
  "follows": [],
  "reviews": []
}
```
上面仅结构示例，不写入真实账本。jobs中的id/company/title/source_ref为必填，平台ID未知则platform_keys为空数组；无真实URL可留空但不能进入导出时可投。收藏可选favorite_on（实际日期）/favorite_reason（说明）；其他文本未知留空/未知；salary_min_k、salary_max_k仅明确可比人民币税前月薪(千元)才填数字，否则null；不从含糊的年薪、奖金、区间冲突推定。日期YYYY-MM-DD或空，实际开放证据日期与导出日独立。
枚举：
- grade A/B/C/D/未知；action 优先投/先联系/挑战投递/暂缓/待核实/不推荐/已关闭/未知；E0/E1/E2/未知。
- recruitment_status 开放已核实/待确认/历史待补/疑似下架/关闭/未知。
- stage 未投递/已联系/已投递/等待回复/已约面试/面试后等待/收到Offer/已拒绝/已接受/放弃/归档/未知；intent 感兴趣/暂缓/不感兴趣/未知；favorite及ever_recommended 是/否/未知。映射实际旧同义词；不把无记录当未投。
- risk_level 无已知硬冲突/未知/疑点/争议/较高风险/已确认硬冲突。口碑查阅状态保留原意，具体风险单独记录。
- follows每条 company/location/focus/status（关注/已取消）/reason/date/source_ref，实际用户确认才纳入；reviews每条 company/location/department/author_type/event_date/post_date/checked_date/status/risk/summary/url/source_ref，缺值明确未知。只存必要证据，不存联系方式、凭据或完整个人资料。

新版使用 registry.md 唯一 JSON 代码块，包含 jobs/follows/reviews；其余快照字段由 workbench.py 自动生成。旧账本不得直接覆盖或自动迁移。