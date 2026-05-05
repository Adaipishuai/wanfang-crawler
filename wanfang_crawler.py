"""
万方地方志数据抓取工具
基于 gRPC-Web 协议，无需浏览器自动化

使用方法:
  1. 先在浏览器中登录 fz.wanfangdata.com.cn
  2. 从浏览器 DevTools -> Application -> Cookies 中复制 CASTGC 和 CASTGCSpecial 的值
  3. 填入下方 COOKIE 变量
  4. 运行脚本: python wanfang_crawler.py
"""

import struct
import base64
import requests
import json
import time

from wanfang_pb2 import (
    QueryRequest, FacetRequest, Restriction, Sort, FacetField,
    QueryResponse, FacetResponse,
)

BASE_URL = "https://fz.wanfangdata.com.cn"

COOKIE = {
    "CASTGC": "在这里粘贴你的CASTGC cookie值",
    "CASTGCSpecial": "在这里粘贴你的CASTGCSpecial cookie值",
}

HEADERS = {
    "Content-Type": "application/grpc-web-text",
    "X-User-Agent": "grpc-web-javascript/0.1",
    "X-Grpc-Web": "1",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Origin": BASE_URL,
    "Referer": f"{BASE_URL}/category/tlcnew",
}


def build_grpc_web_frame(serialized_msg: bytes) -> bytes:
    """
    构造 gRPC-Web 帧:
    1字节标志(0x00 = 数据帧) + 4字节消息长度(大端序) + protobuf消息体
    """
    length = len(serialized_msg)
    return struct.pack(">BI", 0x00, length) + serialized_msg


def encode_grpc_web_text(frame: bytes) -> str:
    """gRPC-Web-Text 编码: Base64"""
    return base64.b64encode(frame).decode("ascii")


def decode_grpc_web_text(body: str) -> bytes:
    """gRPC-Web-Text 解码: Base64"""
    return base64.b64decode(body)


def parse_grpc_frames(data: bytes) -> list[bytes]:
    """解析 gRPC-Web 响应帧，提取消息体"""
    messages = []
    pos = 0
    while pos < len(data):
        if pos + 5 > len(data):
            break
        flags = data[pos]
        msg_len = struct.unpack(">I", data[pos + 1:pos + 5])[0]
        pos += 5
        if pos + msg_len > len(data):
            break
        if flags == 0x00:
            messages.append(data[pos:pos + msg_len])
        pos += msg_len
    return messages


def grpc_web_call(service_path: str, request_msg) -> bytes:
    """
    发送 gRPC-Web 请求 (text 格式)
    service_path: 如 /SearchService/Query
    request_msg: protobuf 消息对象
    """
    cookie_str = "; ".join(f"{k}={v}" for k, v in COOKIE.items() if v and "在这里" not in v)
    headers = {**HEADERS, "Cookie": cookie_str}

    serialized = request_msg.SerializeToString()
    frame = build_grpc_web_frame(serialized)
    encoded_body = encode_grpc_web_text(frame)

    url = f"{BASE_URL}{service_path}"
    resp = requests.post(url, data=encoded_body, headers=headers, timeout=30)

    if resp.status_code != 200:
        raise Exception(f"HTTP {resp.status_code}: {resp.text[:500]}")

    ct = resp.headers.get("content-type", "")
    if "grpc-web-text" in ct:
        grpc_data = base64.b64decode(resp.text)
    else:
        grpc_data = resp.content
    frames = parse_grpc_frames(grpc_data)

    if not frames:
        trailers_text = grpc_data.decode("utf-8", errors="replace")
        raise Exception(f"No data frames. Trailers: {trailers_text}")

    return frames[0]


def get_cookies_from_browser():
    """
    指导用户如何获取 Cookie:
    1. 在 Chrome 中打开 https://fz.wanfangdata.com.cn
    2. 登录账号
    3. F12 -> Application -> Cookies -> fz.wanfangdata.com.cn
    4. 找到 CASTGC 和 CASTGCSpecial，复制值
    """
    print("=" * 60)
    print("Cookie 获取方法:")
    print("1. 在 Chrome 中打开 https://fz.wanfangdata.com.cn 并登录")
    print("2. 按 F12 打开开发者工具")
    print("3. 点击 Application -> Cookies -> fz.wanfangdata.com.cn")
    print("4. 找到 CASTGC 和 CASTGCSpecial，复制它们的值")
    print("5. 粘贴到本脚本的 COOKIE 变量中")
    print("=" * 60)


# ==================== 业务接口 ====================

def search_new_books(province: str = None, page: int = 1, size: int = 30,
                     sort_field: str = "", sort_order: str = "DESC") -> dict:
    """
    搜索新方志列表

    Args:
        province: 省份筛选，如 "四川省"，None 表示全部
        page: 页码，从1开始
        size: 每页条数
        sort_field: 排序字段
        sort_order: 排序方向 ASC/DESC

    Returns:
        包含 totalCount 和 dataList 的字典
    """
    req = QueryRequest()
    req.query_word = "资源类型:FZ_New"
    req.module = 1  # SEARCH_NAVIGATE_NEW
    req.page_num = page
    req.page_size = size

    if province:
        r = Restriction()
        r.field = "省"
        r.value = province
        req.restriction.append(r)

    if sort_field:
        sort = Sort()
        sort.field = sort_field
        sort.order = 1 if sort_order == "DESC" else 0
        req.sort.CopyFrom(sort)

    raw = grpc_web_call("/SearchService/Query", req)
    resp = QueryResponse()
    resp.ParseFromString(raw)

    result = {
        "status": resp.status,
        "totalCount": resp.result.total_count,
        "dataList": [],
    }

    for item in resp.result.data_list:
        book = {
            "type": item.type,
            "uid": item.uid,
        }
        if item.HasField("localchroniclenew"):
            tlc = item.localchroniclenew
            book.update({
                "id": tlc.id,
                "title": tlc.title,
                "content": tlc.content[:200] if tlc.content else "",
                "editorial": list(tlc.editorial),
                "editor": list(tlc.editor),
                "publisher": list(tlc.publisher),
                "date": tlc.date,
                "year": tlc.year,
                "timelimit": tlc.timelimit,
                "hasreference": tlc.hasreference,
                "province": tlc.province,
                "city": tlc.city,
                "county": tlc.county,
                "isbn": tlc.isbn,
                "dbid": tlc.dbid,
                "pagecount": tlc.pagecount,
                "categorylevel": tlc.categorylevel,
                "regionlevel": tlc.regionlevel,
                "albumcategory": list(tlc.albumcategory),
                "keyword": list(tlc.keyword),
            })
        elif item.HasField("localchronicleold"):
            tlc = item.localchronicleold
            book.update({
                "id": tlc.id,
                "title": tlc.title,
                "dbid": "FZ_Old" if not tlc.dbid else tlc.dbid,
            })
        elif item.HasField("localchroniclenewitem"):
            book["id"] = item.localchroniclenewitem.id
        elif item.HasField("localchronicleolditem"):
            book["id"] = item.localchronicleolditem.id

        result["dataList"].append(book)

    return result


def search_all_new_books(query_word: str = "资源类型:FZ_New",
                         province: str = None,
                         page_size: int = 30,
                         max_pages: int = None) -> list[dict]:
    """
    抓取所有新方志（自动翻页）
    注意: 服务端有深分页限制(约6000条), 建议配合省份筛选或使用 search_all_by_province

    Args:
        query_word: 查询词
        province: 省份筛选
        page_size: 每页条数
        max_pages: 最大页数，None 表示全部

    Returns:
        所有书籍列表
    """
    all_books = []
    page = 1

    while True:
        print(f"正在抓取第 {page} 页...")
        result = search_new_books(province=province, page=page, size=page_size)

        if result["status"] != 200:
            print(f"请求失败，状态码: {result['status']}")
            break

        books = result["dataList"]
        if not books:
            break

        all_books.extend(books)
        total = result["totalCount"]
        print(f"  本页 {len(books)} 条，累计 {len(all_books)}/{total} 条")

        if len(all_books) >= total:
            break
        if max_pages and page >= max_pages:
            break

        page += 1

    return all_books


ALL_PROVINCES = [
    "安徽省", "北京市", "福建省", "甘肃省", "广东省",
    "广西壮族自治区", "贵州省", "海南省", "河南省", "河北省",
    "黑龙江省", "湖北省", "湖南省", "吉林省", "江苏省",
    "江西省", "辽宁省", "内蒙古自治区", "宁夏回族自治区", "青海省",
    "山东省", "山西省", "陕西省", "上海市", "四川省",
    "天津市", "西藏自治区", "新疆维吾尔自治区", "云南省", "浙江省",
    "重庆市", "澳门特别行政区", "台湾省", "香港特别行政区",
    "全国范围",
]


def search_all_by_province(page_size: int = 100,
                           province_list: list = None,
                           output_file: str = None) -> list[dict]:
    """
    按省份分区抓取全部新志, 绕过服务端深分页限制(约6000条)

    策略: 逐省抓取 -> 每省内部翻页 -> 合并去重
    大部分省份的数据量在 500~4000 之间, 远低于 6000 的限制

    Args:
        page_size: 每页条数, 建议100以减少请求次数
        province_list: 省份列表, None表示全部省份
        output_file: 边抓边存的输出文件路径, None表示不实时保存

    Returns:
        所有书籍列表
    """
    if province_list is None:
        province_list = ALL_PROVINCES

    all_books = []
    seen_ids = set()
    total_provinces = len(province_list)

    for idx, province in enumerate(province_list, 1):
        print(f"\n[{idx}/{total_provinces}] 正在抓取: {province}")

        page = 1
        province_count = 0
        province_total = None

        while True:
            result = search_new_books(province=province, page=page, size=page_size)

            if result["status"] != 200:
                print(f"  请求失败，状态码: {result['status']}")
                break

            books = result["dataList"]
            if not books:
                break

            if province_total is None:
                province_total = result["totalCount"]
                print(f"  共 {province_total} 条")

            new_count = 0
            for book in books:
                book_id = book.get("id") or book.get("uid")
                if book_id and book_id not in seen_ids:
                    seen_ids.add(book_id)
                    all_books.append(book)
                    new_count += 1

            province_count += len(books)
            print(f"  第{page}页: {len(books)}条 (新增{new_count}, 省内累计{province_count}, 总计{len(all_books)})")

            if province_count >= (province_total or 0):
                break

            page += 1
            time.sleep(0.3)

        if output_file and all_books:
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(all_books, f, ensure_ascii=False, indent=2)

    print(f"\n抓取完成! 共 {len(all_books)} 条 (去重后)")
    return all_books


def get_facet_data(province: str = None) -> dict:
    """
    获取聚类/分类数据（省份、专辑等维度的统计）

    Args:
        province: 省份筛选

    Returns:
        聚类结果字典
    """
    req = FacetRequest()
    req.query_word = "资源类型:FZ_New"
    req.module = 1  # SEARCH_NAVIGATE_NEW

    if province:
        r = Restriction()
        r.field = "省"
        r.value = province
        req.restriction.append(r)

    f_province = FacetField()
    f_province.field = "省"
    f_province.sort.field = "count"
    f_province.sort.order = 1  # DESC
    f_province.page_num = 1
    f_province.page_size = 100

    f_province_sub = FacetField()
    f_province_sub.field = "市"
    f_province_sub.sort.field = "count"
    f_province_sub.sort.order = 1
    f_province_sub.page_num = 1
    f_province_sub.page_size = 100
    f_province.sub_facets.append(f_province_sub)
    req.facet_field.append(f_province)

    f_album = FacetField()
    f_album.field = "专辑"
    f_album.sort.field = "count"
    f_album.sort.order = 1
    f_album.page_num = 1
    f_album.page_size = 100
    req.facet_field.append(f_album)

    raw = grpc_web_call("/SearchService/Facet", req)
    resp = FacetResponse()
    resp.ParseFromString(raw)

    result = {"status": resp.status, "totalCount": resp.total_count, "facets": {}}

    for key, facet_result in resp.result.items():
        buckets = []
        for b in facet_result.buckets:
            bucket = {"val": b.val, "text": b.text, "count": b.count}
            if b.sub_facet_results:
                sub = []
                for sub_key, sub_result in b.sub_facet_results.items():
                    for sb in sub_result.buckets:
                        sub.append({"val": sb.val, "text": sb.text, "count": sb.count})
                bucket["sub"] = sub
            buckets.append(bucket)
        result["facets"][key] = buckets

    return result


def search_books(query: str, source: str = "all",
                 page: int = 1, size: int = 10) -> dict:
    """
    整书搜索（对应页面的搜索框）

    Args:
        query: 搜索关键词
        source: 来源筛选 - "all"(全部), "FZ_New"(新志), "FZ_Old"(旧志)
        page: 页码
        size: 每页条数

    Returns:
        搜索结果字典
    """
    req = QueryRequest()
    req.module = 3  # SEARCH_WHOLE
    req.page_num = page
    req.page_size = size

    if source == "all":
        req.query_word = query
    else:
        req.query_word = f"资源类型:{source}"

    raw = grpc_web_call("/SearchService/Query", req)
    resp = QueryResponse()
    resp.ParseFromString(raw)

    result = {
        "status": resp.status,
        "totalCount": resp.result.total_count if resp.result else 0,
        "dataList": [],
    }

    if resp.result:
        for item in resp.result.data_list:
            book = {"type": item.type, "uid": item.uid}
            if item.HasField("localchroniclenew"):
                tlc = item.localchroniclenew
                book.update({
                    "id": tlc.id,
                    "title": tlc.title,
                    "content": tlc.content[:200] if tlc.content else "",
                    "editorial": list(tlc.editorial),
                    "date": tlc.date,
                    "province": tlc.province,
                    "city": tlc.city,
                    "isbn": tlc.isbn,
                })
            elif item.HasField("localchronicleold"):
                book.update({"id": item.localchronicleold.id, "title": item.localchronicleold.title})
            elif item.HasField("localchroniclenewitem"):
                book.update({"id": item.localchroniclenewitem.id})
            elif item.HasField("localchronicleolditem"):
                book.update({"id": item.localchronicleolditem.id})
            result["dataList"].append(book)

    return result


# ==================== 主程序 ====================

if __name__ == "__main__":
    get_cookies_from_browser()

    print("\n" + "=" * 60)
    print("万方地方志数据抓取工具")
    print("=" * 60)

    print("\n[1] 获取聚类数据（各省份志书数量统计）")
    print("[2] 抓取指定省份的志书列表")
    print("[3] 搜索关键词")
    print("[4] 抓取全部新志（不分区，受6000条限制）")
    print("[5] 抓取全部新志（按省份分区，可抓全69000+条）")
    print("[6] 测试连接")

    choice = input("\n请选择功能 (1-6): ").strip()

    if choice == "1":
        print("\n正在获取聚类数据...")
        facet_data = get_facet_data()
        if facet_data["status"] == 200:
            print(f"\n总志书数: {facet_data['totalCount']}")
            for field_name, buckets in facet_data["facets"].items():
                print(f"\n--- {field_name} ---")
                for b in buckets[:20]:
                    sub_info = ""
                    if "sub" in b and b["sub"]:
                        sub_items = ", ".join(f"{s['val']}({s['count']})" for s in b["sub"][:5])
                        sub_info = f"  [{sub_items}]"
                    print(f"  {b['val']}: {b['count']}{sub_info}")
        else:
            print(f"请求失败: {facet_data}")

    elif choice == "2":
        province = input("请输入省份名 (如 四川省): ").strip()
        if not province:
            province = None
        page_size = input("每页条数 (默认30): ").strip()
        page_size = int(page_size) if page_size else 30

        print(f"\n正在抓取{'全部' if not province else province}新志...")
        result = search_new_books(province=province, page=1, size=page_size)
        if result["status"] == 200:
            print(f"共 {result['totalCount']} 条结果:")
            for i, book in enumerate(result["dataList"][:20], 1):
                print(f"  {i}. [{book.get('province', '')}] {book.get('title', book.get('id', ''))}")
                if book.get('editorial'):
                    print(f"     编纂: {'; '.join(book['editorial'][:3])}")
                if book.get('date'):
                    print(f"     出版: {book['date']}")
        else:
            print(f"请求失败: {result}")

    elif choice == "3":
        query = input("请输入搜索关键词: ").strip()
        source = input("来源 (all/FZ_New/FZ_Old, 默认all): ").strip() or "all"
        print(f"\n正在搜索: {query}")
        result = search_books(query, source=source)
        if result["status"] == 200:
            print(f"共 {result['totalCount']} 条结果:")
            for i, book in enumerate(result["dataList"], 1):
                print(f"  {i}. {book.get('title', book.get('id', ''))}")
        else:
            print(f"请求失败: {result}")

    elif choice == "4":
        output_file = input("输出文件名 (默认 new_books.json): ").strip() or "new_books.json"
        max_pages = input("最大页数 (默认全部): ").strip()
        max_pages = int(max_pages) if max_pages else None

        print(f"\n开始抓取全部新志...")
        all_books = search_all_new_books(max_pages=max_pages)
        print(f"\n共抓取 {len(all_books)} 条")

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(all_books, f, ensure_ascii=False, indent=2)
        print(f"已保存到 {output_file}")

    elif choice == "5":
        output_file = input("输出文件名 (默认 new_books.json): ").strip() or "new_books.json"
        page_size = input("每页条数 (默认100): ").strip()
        page_size = int(page_size) if page_size else 100

        print(f"\n开始按省份分区抓取全部新志...")
        print(f"策略: 逐省抓取 -> 每省内部翻页 -> 合并去重")
        print(f"预计可抓取全部 69000+ 条数据\n")

        all_books = search_all_by_province(
            page_size=page_size,
            output_file=output_file
        )
        print(f"\n共抓取 {len(all_books)} 条")
        print(f"已保存到 {output_file}")

    elif choice == "6":
        print("\n正在测试连接...")
        try:
            result = search_new_books(page=1, size=1)
            if result["status"] == 200:
                print(f"连接成功! 总共 {result['totalCount']} 条新志数据")
                if result["dataList"]:
                    book = result["dataList"][0]
                    print(f"第一条: {book.get('title', 'N/A')}")
            else:
                print(f"服务器返回异常状态码: {result['status']}")
                print("可能需要检查 Cookie 是否有效")
        except Exception as e:
            print(f"连接失败: {e}")
            print("\n常见原因:")
            print("  1. Cookie 未填写或已过期 -> 重新登录并复制 Cookie")
            print("  2. 网络问题 -> 检查网络连接")
            print("  3. 服务器拒绝 -> 可能需要机构IP或VPN")

    else:
        print("无效选择")
