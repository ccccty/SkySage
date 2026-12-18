# 天网情报采集与入库流水线

用于把 i.utenet.cn（天网·实时防务情报）的情报拉下来、清洗成中文、并进天穹谋断情报库。

## 何时用

- 需要补充防务情报条目、扩充情报中心
- 已有库里的条目出现外文未汉化
- 新采集的条目没进库（采集写 jsonl、导入只读 details，中间缺一环）

## 关键事实（踩过的坑）

1. 敏感接口需要 requestId + sign 两个头，sign 由 /situation/assets/index-BrKEq8Fh.wasm 的 encode_str 计算。纯 JS 的 base64 伪造会被判业务异常（001000），必须调用 wasm 本体。
2. 鉴权：POST /server-api/api/auth/jwt/token，body 固定 guest 账号密文，返回 JWT；以 Cookie: Authorization=<JWT> 携带。
3. 游客配额：任何查询接口单次只返回 4 条，翻页无效。靠「关键词 × 栏目」切片逐片取满再按 articleId 去重。
4. 响应 object 字段是 zlib+base64（eJz 开头），需 inflate。
5. 高频请求会触发 IP 级 TCP 封禁（连首页都打不开）。恢复手段是 3 分钟轮询探测 + 1.8 秒/请求慢速续跑；全量 732 片需分多轮。

## 脚本（都在 破甲\_scripts\）

| 脚本 | 作用 |
|---|---|
| api2.mjs | 客户端：guest 登录 + wasm 签名 + 响应解压 |
| glue.mjs | wasm-bindgen 胶水，离线生成 sign |
| intel_pull3.mjs | 切片采集（写 data/intel/*.jsonl，带断点） |
| mini_pull.mjs / mini_pull2.mjs | 小批量增量采集 |
| ingest_new.py | 扫 jsonl 与 details 差集，补详情（这一步最容易被漏掉） |
| tianwang_import.py | 导入 documents/document_versions/intel_imports（按 url 幂等） |
| localize.py | 天网来源 + 研报的中文化 |
| localize2.py | 全库情报中文化（含摘要补翻） |
| fix_summary2.py | 研报摘要去目录噪音重算 |

## 标准流程

1. 采集：node intel_pull3.mjs（或 mini_pull*），产物落 破甲\data\intel
2. 补详情：python ingest_new.py —— 不做这步，导入新增恒为 0
3. 入库：python tianwang_import.py
4. 中文化：python localize.py --scope all --workers 8，再 python localize2.py --workers 8
5. 摘要：python fix_summary2.py
6. 一键：python tools\refresh_intel.py --stage all --workers 8（串起 采集→补详情→入库→中文化→全库中文化→摘要）

## 语言判定口径

中文占比 < 25% 且拉丁字母占比 > 45% 判英文；假名或谚文占比 > 6% 判日文/韩文（日文汉字不算中文，这是平台早期漏翻日文条目的根因）。长 URL 会拉低中文占比，校验时应先剔除 http(s) 链接再判定。

## 验收

- documents(kind='intel') 正文语种 100% zh
- 研报中心 manuscripts(kind='intelligence') 标题与正文 100% zh
- 抽样：任取一条，正文可读、术语通顺、型号与机构名保留原形
