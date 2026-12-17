# 产运 Recall Benchmark 首轮分析

> **generated_at**：2026-12-05T14:38:27Z  
> **run**：`raw-recall-2026-12-05T14-38-10-059Z`  
> **范围**：35 题产运与对抗题，仅召回与 credit 离线重放；不包含 LLM 生成、judge、OCR/ASR 或真实企业数据

## 1. 结果

| 指标 | 结果 |
|---|---:|
| 题数 | 35 |
| 有 GT 文档题 | 17 |
| 无 GT 文档题 | 18 |
| GT recall@pool | 100.0% |
| GT recall@qualified | 100.0% |
| GT recall@RRF-top-k | 76.5% |
| GT recall@credit-top-k | 100.0% |
| full pool recall | 17/17 |
| full RRF-top-k recall | 12/17 |
| full credit-top-k recall | 17/17 |
| out-of-domain rate | 0.0% |
| stale admission rate | 0.0% |
| conflict dual recall | 100.0% |
| errors | 0 |

## 2. 通道表现

| 通道 | GT doc recall |
|---|---:|
| dense | 100.0% |
| bm25 | 100.0% |
| entity | 37.9% |
| title | 48.3% |
| time | 13.8% |

dense 与 BM25 已覆盖全部 GT；entity/title/time 当前不是主覆盖通道，但可作为补充信号保留。

## 3. 关键判断

1. **产运文档可以被现有召回体系找到。**  
   17 道有 GT 的题全部进入 fused pool 与 qualified 集合。

2. **RRF 原始 top-k 会漏掉部分 GT，但 credit 重放恢复了全部 GT。**  
   RRF top-k 为 76.5%，按现有 `credit-v1` 公式重排后为 100%。说明当前 credit 对产运语料有正向筛选作用。

3. **多项目隔离表现正常。**  
   本轮有项目域约束的题未出现跨项目证据。

4. **冲突双面召回正常。**  
   4 道冲突题的 GT 文档对均进入候选池。

5. **stale 准入为 0。**  
   当前语料中的 active/pending 条目没有触发 historical/deprecated 准入。

## 4. 边界

- 18 道无 GT 题只用于隔离/行为观察，不参与 recall 均值；
- 本轮没有运行 LLM，不评价答案正确率；
- 没有运行 judge，不评价 action 与内容支撑；
- credit 重放是离线参考实现，不等于架构侧 `KnowledgeProfileSnapshot` 已实现；
- 结果基于当前本机服务中的产运语料状态，不代表真实企业产运数据；
- OCR/ASR 转换质量不在本轮范围内。

## 5. 下一步

1. 保持 raw recall 基线不退化；
2. 在架构侧实现 `KnowledgeProfileSnapshot` 后，对同一 raw pool 做 engineering/product_ops 双 Profile 回放；
3. 比较 Profile 后 credit top-k、GT 挤出、stale 隔离和 conflict 保留；
4. 再决定是否进入 pi 端到端问答。
