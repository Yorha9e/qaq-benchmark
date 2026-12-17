# G2 Phase 1 运行事故（2026-12-04）

> 状态：**`invalid_upstream_unavailable`**  
> 处置：Phase 1 六组运行不作结果分析；不跑 judge-v3，不进入 Phase 2。

## 现象

- `phase1-fuse-205`：18 行中 5 行 error。
- `phase1-status-205`：18/18 error，token_sum=0。
- `phase1-domain-205`：18/18 error，token_sum=0。
- `phase1-fuse-gov` / `phase1-status-gov` / `phase1-domain-gov`：各 6/6 error，token_sum=0。
- 错误包括 DNS lookup failed、TLS handshake timeout、EOF、HTTP 502。

## 单题恢复探测

- 配置：`config-step-128k-sse.toml`，并发 1。
- 结果：`dial tcp 127.0.0.1:51142: connectex: No connection could be made because the target machine actively refused it.`
- qaqd 8096/8098 健康检查正常；故障点在本地 LLM 兼容网关。

## 下一步

1. 用户恢复 `127.0.0.1:51142` 上游。
2. 保留本次六组产物为 invalid，不覆盖。
3. 上游恢复后重跑六组 Phase 1，再校验数据卫生与证据不变量。
4. 只有 `error=0`、`length=0`、`judge missing=0` 才进入 judge-v3 复评。
