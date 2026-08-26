# 行为正例标签人工审计（2026-08-24，主线程逐张过 213 个正例拼图）

方法：fight 139 + harass 88 全部裁剪 crop 以 24 张/图拼图（`docs/vis/audit_*.jpg`），逐张目视。

## 结论
- **现场（site，4 个 session）标签质量好**：fight ~88 张几乎全为真对攻（头对头、螯交锁）；harass 的骑背/叠压判定符合客户定义。个别模糊/距离偏远的边界帧保留。
- **公开视频（sv_）错标集中**：
  - `e1TVJYBpBAk`（养殖场参观 vlog）：人手持虾"对峙"、网兜、桶中幼虾堆 —— 非水槽行为，fight/harass 两类共 ~20 张，全删
  - `k5AbGpVaeI0`、`mTcV6F6pmyg`、`WXQqs68f7pA`、`OKqLXTNq2ZE`：网兜/水下笼/单只/并排 —— 删
  - `_lw7Ke-zxpl` 520/529：单只无对手 —— 删
  - `qVwmJY5_Tjw` 320-323：前后接近未接触（透视）从 fight 删
  - `OP-B0`（矮螯虾）对峙触碰：边界，保留（增加物种多样性）
- **fight ↔ harass 边界**：缠斗过程中的压制帧两类连续过渡，Kj 视频 val harass 里 ~20 张属此类。9 个 fight→harass 的"混淆"部分不是真错。**建议部署侧把 fight+harass 合并为"异常行为"报警，细类作为附注**。

## 处理
- v3 数据集 `data/cls_behavior_v2/behavior_v3`：fight 删 9、harass 删 ~24（数字见重训报告），重训 behavior_cls_v3。
- VLM prompt 后续版本加规则：出现人手/网兜/容器搬运场景一律 none 或 quality=other。

## 第二轮：batch2 盲审与双模投票（2026-08-25）

- pi（kimi k3，能看图）盲审 23 张：VLM 标 none 的 10 张里 8 张实际有交互 → 触发全面复查。
- pi 全量盲审 166 张：fight 82 / harass 37 / none 30 / unsure 17；训练集 none 类抽审 60 张：疑似漏标 15%（fight 2 + harass 7）+ unsure 21.7%。
- 主线程 12 张校准目检（pi 阳性 ∧ VLM none）：确认 4、unsure 4、pi 误判 4 —— **pi 高召回低精度（把对峙/独处判成 fight），VLM 高精度低召回**。单模都不可靠。
- **定稿策略：双模投票**。双方一致 → 正例；单方阳性 → unsure 池（不参与训练，留人工/后续时序裁决）；双方 none → 负例。主线程人工裁决的 13 帧作为补充金标。
- behavior_v5：train none 移出 56 张（污染+存疑，含 batch1 抽审命中与 batch2 pi 非 none 的 crop），新增裁决正例 12 张。val 未清洗（保持对比口径；其 none 里可能有 ~5-15% 漏标，指标天花板受此影响，下轮统一清）。
- 对 VLM prompt 的启示（下一版 v8）：v7 的"透视重叠=none"规则矫枉过正，压掉了角落堆叠/贴壁压覆这类真 harass；需加"上下叠压优先判 harass，即使贴壁/在角落"。

## 第三轮：v8a 与事件级裁决终局（2026-08-25）
v8a（金标 12/15）全量重标后 harass 23→584 帧（25×）——"叠压优先"把贴近静止全收了；20 张抽检精度 25-50%；连续性过滤无效（静止贴近天然连续）。**终局流程：帧级 VLM 只做事件候选发现，行为真值一律人工事件级裁决**（67 事件 3 张网格 ~10 分钟）。产出 38 个有效事件 → temporal_v2（异常二分类序列级 recall 0.972 / precision 0.897）。
