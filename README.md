# WanFang Local Chronicles Crawler

万方地方志数据抓取工具，基于 gRPC-Web 协议，纯 Python 实现，无需浏览器自动化。

## 逆向分析

对 `fz.wanfangdata.com.cn` 前端 JS 进行逆向分析，发现其 API 通信采用以下技术栈：

| 项目 | 技术 |
|------|------|
| 前端框架 | Vue 2 + Vuex + Vue Router |
| 打包工具 | Webpack |
| 数据通信协议 | gRPC-Web |
| 序列化格式 | Protocol Buffers (protobuf) |
| 认证方式 | CAS 单点登录 Cookie (CASTGC) |

数据传输使用的是 gRPC-Web 协议 + Protobuf 二进制序列化，而非传统 REST API。

### gRPC 服务

| 服务 | 说明 |
|------|------|
| SearchService.Query | 搜索/列表查询 |
| SearchService.Facet | 聚合统计 |
| SearchService.Get | 单条详情 |
| InformationService.UidParsing | UID 解析 |
| InformationService.Configs | 配置获取 |

### SearchModule 枚举

| 值 | 说明 |
|------|------|
| SEARCH_NAVIGATE_NEW = 1 | 新志导航 |
| SEARCH_NAVIGATE_OLD = 2 | 旧志导航 |
| SEARCH_WHOLE = 3 | 整书搜索 |
| SEARCH_ITEM = 4 | 条目搜索 |
| SEARCH_FULL_TEXT = 8 | 全文搜索 |

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 编译 Proto 文件

```bash
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. wanfang.proto
```

这会生成 `wanfang_pb2.py` 和 `wanfang_pb2_grpc.py`。

### 3. 运行

```bash
python wanfang_crawler.py
```

交互式菜单：

```
[1] 获取聚类数据（各省份志书数量统计）
[2] 抓取指定省份的志书列表
[3] 搜索关键词
[4] 抓取全部新志（不分区，受6000条限制）
[5] 抓取全部新志（按省份分区，可抓全69000+条）
[6] 测试连接
```

### 4. 代码中调用

```python
from wanfang_crawler import search_new_books, search_all_by_province

# 搜索四川省新志，第1页
result = search_new_books(province="四川省", page=1, size=30)
print(f"共 {result['totalCount']} 条")
for book in result['dataList']:
    print(book['title'])

# 按省份分区抓取全部数据（推荐）
all_books = search_all_by_province(
    page_size=100,
    output_file="new_books.json"
)
```

## 深分页限制

服务端有约 6000 条的深分页限制（底层大概率是 Elasticsearch 的 `max_result_window`），直接翻页最多只能抓到 6030 条左右。

解决方案：使用 `search_all_by_province` 按省份分区抓取，每个省份的数据量都在限制以内，最后合并去重。

| 策略 | 可抓取量 |
|------|---------|
| 直接翻页 | ~6,000 条 |
| 按省份分区 | 全部 69,000+ 条 |

## 项目结构

```
├── wanfang.proto          # 从 JS 逆向提取的 Protobuf 定义
├── wanfang_pb2.py         # 编译生成（gitignore）
├── wanfang_pb2_grpc.py    # 编译生成（gitignore）
├── wanfang_crawler.py     # 主抓取脚本
├── requirements.txt       # Python 依赖
└── .gitignore
```

## HTTP 请求/响应格式

请求使用 `application/grpc-web-text`（Base64 编码），响应使用 `application/grpc-web+proto`（原始二进制）。

帧格式：
```
[1字节标志 0x00] [4字节消息长度 大端序] [Protobuf 消息体]
```

## License

MIT
