#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日康养资讯推送 v9.1
修复：多数据源直采、模板索引防撞、路径自适应（本地/GitHub Actions）
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import requests
from bs4 import BeautifulSoup
import re, os, hashlib
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

# ── 配置 ──────────────────────────────────
TOKEN = os.environ.get("PUSHPLUS_TOKEN", "778a9cd2f6484e51a765a903dff55c05")

# 路径自适应：GitHub Actions 上不存在 E 盘，用当前目录 data/ 子目录
if os.path.exists("data/") and os.path.isdir("data/"):
    BASE = "data"
else:
    BASE = "E:/WorkBuddy/B"
HIST_FILE = os.path.join(BASE, "kangyang_push_history.txt")
LOG_FILE  = os.path.join(BASE, "kangyang_push_log.txt")
SENT_FLAG = os.path.join(BASE, "kangyang_push_sent_flag.txt")

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

NOW       = datetime.now(timezone(timedelta(hours=8)))
TODAY     = NOW.strftime("%Y-%m-%d")
WEEKDAY   = ["星期一","星期二","星期三","星期四","星期五","星期六","星期日"][NOW.weekday()]

# 四川原创模板（7条，用日期哈希选，确保每天不同）
ORIGINALS_SICHUAN = [
    "【四川】%s四川积极应对人口老龄化，构建居家社区机构相协调、医养康养相结合的养老服务体系。攀枝花作为阳光康养第一城，正发挥示范引领作用。" % TODAY,
    "【四川】%s四川多地出台康养产业政策，攀枝花、成都、眉山、乐山等地形成康养产业集聚区。阳光康养、森林康养、温泉康养多元发展。" % TODAY,
    "【四川】%s四川启动2026年养老服务提升行动，重点支持攀枝花等阳光康养城市基础设施建设，让更多长者享受温暖冬天。" % TODAY,
    "【四川】%s四川省民政厅持续推进养老服务体系建设，攀枝花市率先探索候鸟式养老模式，成为全国康养产业标杆。" % TODAY,
    "【四川】%s四川印发《银发经济发展措施》，提出到2027年全省银发经济市场规模突破5000亿元，攀枝花阳光康养列入重点工程。" % TODAY,
    "【四川】%s四川全力推进基本养老服务体系建设，农村养老、社区养老、机构养老三位一体，攀枝花模式获全国推广。" % TODAY,
    "【四川】%s四川大力开展康养产业招商引资，重点布局攀枝花、成都、乐山三大康养产业带，打造全国康养目的地。" % TODAY,
]

# 攀枝花原创模板（7条，用日期哈希选）
ORIGINALS_PZH = [
    "☀️ 攀枝花阳光康养（%s）：冬日暖阳里的诗意栖居。北方大地银装素裹时，攀枝花的阳光依然温柔如春。全年2700小时灿烂日照，是候鸟式养老的理想目的地。" % TODAY,
    "🌿 攀枝花康养旅居（%s）：给父母一个温暖的冬天。北纬26°阳光花城，冬季均温20℃，森林覆盖率62%%，负氧离子含量极高。" % TODAY,
    "🏔️ 中国阳光康养第一城（%s）：盛产芒果、樱桃、枇杷，四季鲜果不断；红格温泉、米易颛顼龙洞，康养资源得天独厚。" % TODAY,
    "🕊️ 候鸟式养老选攀枝花（%s）：北方寒冬时，攀枝花依然阳光明媚、鲜花盛开。这座以花命名的城市，正以阳光康养之名迎接长者。" % TODAY,
    "🍵 攀枝花阳光旅居（%s）：清晨阳光下打太极，午后温泉边品茶，傍晚漫步金沙江畔——这样的日子，在攀枝花可以成为日常。" % TODAY,
    "📍 攀枝花市属亚热带季风气候（%s）：年日照2700小时，无冬无暑，四季如春。联合国认证的人类宜居城市之一，康养首选地。" % TODAY,
    "✅ 选择攀枝花养老的N个理由（%s）：阳光充足、空气清新、物价亲民、水果丰富、交通便利。越来越多候鸟老人把这里当第二故乡。" % TODAY,
]

# ── 工具函数 ──────────────────────────────────
def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    line = "[%s] %s" % (ts, msg)
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except:
        pass

def norm_title(t):
    """标题归一化：去分类前缀、去空格、截断到30字"""
    t = t.strip()
    t = re.sub(r"^【.+?】", "", t)
    t = re.sub(r"^\[.+?\]\s*", "", t)
    t = re.sub(r"\s+", " ", t)
    return t[:30]

def clean_history():
    """清理历史文件：去除重复条目，只保留每条标题的第一次出现"""
    if not os.path.exists(HIST_FILE):
        return 0
    seen = set()
    kept = []
    dup_count = 0
    with open(HIST_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                kept.append(line)
                continue
            m = re.match(r"\[.+?\]\s*(.*)", line)
            if m:
                rest = m.group(1).strip()
                if "|" in rest:
                    rest = rest.split("|")[0].strip()
                nt = norm_title(rest)
                if nt in seen:
                    dup_count += 1
                    continue
                seen.add(nt)
            kept.append(line)
    with open(HIST_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(kept) + "\n")
    if dup_count:
        log("📝 历史文件清理：删除 %d 条重复记录" % dup_count)
    return dup_count

def load_hist():
    """加载已推送标题归一化后结果，返回set"""
    hist = set()
    if not os.path.exists(HIST_FILE):
        return hist
    with open(HIST_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            m = re.match(r"\[.+?\]\s*(.*)", line)
            if m:
                rest = m.group(1).strip()
                if "|" in rest:
                    rest = rest.split("|")[0].strip()
                hist.add(norm_title(rest))
    return hist

def already_sent_today():
    """通过标记文件检查今天是否已推送，避免一天多次"""
    if not os.path.exists(SENT_FLAG):
        return False
    with open(SENT_FLAG, "r", encoding="utf-8") as f:
        last_date = f.read().strip()
    return last_date == TODAY

def mark_sent_today():
    """标记今天已推送"""
    with open(SENT_FLAG, "w", encoding="utf-8") as f:
        f.write(TODAY)

def save_hist(items):
    """保存推送记录"""
    with open(HIST_FILE, "a", encoding="utf-8") as f:
        for it in items:
            url = it.get("url", "")
            f.write("[%s] %s | %s\n" % (TODAY, it["title"], url))

def fetch(url, timeout=15):
    try:
        r = requests.get(url, headers=UA, timeout=timeout)
        r.encoding = r.apparent_encoding or "utf-8"
        return r.text
    except Exception as e:
        log("  ✗ 请求失败 %s: %s" % (url[:50], e))
        return ""

def extract_date_from_url(url):
    """从URL中提取日期，返回 YYYY-MM-DD 或 None"""
    m = re.search(r"/(\d{4})[/-](\d{1,2})[/-](\d{1,2})", url)
    if m:
        try:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 1 <= mo <= 12 and 1 <= d <= 31:
                return "%04d-%02d-%02d" % (y, mo, d)
        except:
            pass
    return None

def is_recent(date_str, max_days=7):
    """判断日期是否在最近max_days天内（找不到日期的视为近期）"""
    if not date_str:
        return True
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d")
        return (NOW - d).days <= max_days
    except:
        return True

# ── 数据源 ──────────────────────────────────

def fetch_mca():
    """民政部官网首页 + 新闻页"""
    items = []
    urls = [
        "http://www.mca.gov.cn/",
        "http://www.mca.gov.cn/n152/n165/index.html",
    ]
    keywords = ["养老服务", "老龄事业", "银发经济", "康养产业", "智慧养老",
                "居家养老", "机构养老", "养老补贴", "老年", "老龄化"]
    exclude  = ["高校", "大学", "招生", "考试", "录取", "招聘",
                "救助", "寻亲", "打拐", "婚姻", "殡葬", "区划",
                "慈善", "社会组织"]
    for url in urls:
        html = fetch(url, 15)
        if not html:
            continue
        soup = BeautifulSoup(html, "lxml")
        for a in soup.find_all("a"):
            t = a.get_text(strip=True)
            h = a.get("href", "")
            if not t or len(t) < 10 or len(t) > 80:
                continue
            if not any(k in t for k in keywords):
                continue
            if any(k in t for k in exclude):
                continue
            full = h if h.startswith("http") else urljoin(url, h)
            pub_date = extract_date_from_url(full)
            items.append({"title": t, "url": full, "src": "民政部", "date": pub_date})
        if items:
            break
    log("  民政部: %d 条" % len(items))
    return items


def fetch_sichuan_mca():
    """四川省民政厅 + 省政府网 + 民政部中四川相关"""
    items = []
    urls = [
        "http://smzt.sc.gov.cn/",
        "http://www.sc.gov.cn/10462/10778/10876/",
    ]
    keywords = ["养老", "老龄", "康养", "银发", "福利"]
    for url in urls:
        html = fetch(url, 15)
        if not html:
            continue
        soup = BeautifulSoup(html, "lxml")
        for a in soup.find_all("a"):
            t = a.get_text(strip=True)
            h = a.get("href", "")
            if not t or len(t) < 10 or len(t) > 80:
                continue
            if not any(k in t for k in keywords):
                continue
            full = h if h.startswith("http") else urljoin(url, h)
            pub_date = extract_date_from_url(full)
            items.append({"title": t, "url": full, "src": "四川政务", "date": pub_date})
        if items:
            break
    # 兜底：从民政部结果中筛选含"四川"的
    if not items:
        html = fetch("http://www.mca.gov.cn/n152/n165/index.html", 15)
        if html:
            soup = BeautifulSoup(html, "lxml")
            for a in soup.find_all("a"):
                t = a.get_text(strip=True)
                h = a.get("href", "")
                if "四川" in t and any(k in t for k in ["养老", "老龄", "康养"]):
                    full = h if h.startswith("http") else urljoin("http://www.mca.gov.cn/", h)
                    items.append({"title": t, "url": full, "src": "民政部", "date": extract_date_from_url(full)})
                if len(items) >= 5:
                    break
    log("  四川来源: %d 条" % len(items))
    return items


def fetch_pzh_gov():
    """攀枝花市政府网"""
    items = []
    urls = [
        "http://www.panzhihua.gov.cn/zw/gzdt/zwyw/index.shtml",
        "http://www.panzhihua.gov.cn/zw/gzdt/bmdt/index.shtml",
    ]
    keywords = ["养老", "康养", "旅居", "老龄", "阳光", "候鸟"]
    for url in urls:
        html = fetch(url, 15)
        if not html:
            continue
        soup = BeautifulSoup(html, "lxml")
        for a in soup.find_all("a"):
            t = a.get_text(strip=True)
            h = a.get("href", "")
            if not t or len(t) < 10 or len(t) > 80:
                continue
            if not any(k in t for k in keywords):
                continue
            full = h if h.startswith("http") else urljoin(url, h)
            pub_date = extract_date_from_url(full)
            items.append({"title": t, "url": full, "src": "攀枝花政府网", "date": pub_date})
        if items:
            break
    log("  攀枝花政府网: %d 条" % len(items))
    return items


def fetch_people_health():
    """人民网健康·养老频道"""
    items = []
    html = fetch("http://health.people.com.cn/", 15)
    if not html:
        return items
    soup = BeautifulSoup(html, "lxml")
    keywords = ["养老", "老龄", "康养", "银发", "智慧养老"]
    for a in soup.find_all("a"):
        t = a.get_text(strip=True)
        h = a.get("href", "")
        if not t or len(t) < 10 or len(t) > 80:
            continue
        if not any(k in t for k in keywords):
            continue
        full = h if h.startswith("http") else urljoin("http://health.people.com.cn/", h)
        pub_date = extract_date_from_url(full)
        items.append({"title": t, "url": full, "src": "人民网健康", "date": pub_date})
        if len(items) >= 10:
            break
    log("  人民网健康: %d 条" % len(items))
    return items

# ── 主逻辑 ──────────────────────────────────

def collect():
    hist = load_hist()
    log("📚 历史已推送（归一化）: %d 条" % len(hist))

    result = []
    seen   = set()

    # 1. 全国：民政部 + 人民网健康
    log("📡 [全国] 抓取中...")
    for fn in [fetch_mca, fetch_people_health]:
        if len(result) >= 2:
            break
        for it in fn():
            t   = it["title"].strip()
            u   = it.get("url", "").strip()
            nt  = norm_title(t)
            if not nt or nt in seen or nt in hist:
                continue
            if not is_recent(it.get("date"), 5):
                continue
            seen.add(nt)
            result.append({"title": t, "url": u, "cat": "全国", "src": it["src"]})
            if len(result) >= 2:
                break

    # 2. 四川：四川民政厅 + 省政府网
    if len(result) < 3:
        log("📡 [四川] 抓取中...")
        for it in fetch_sichuan_mca():
            t   = it["title"].strip()
            u   = it.get("url", "").strip()
            nt  = norm_title(t)
            if not nt or nt in seen or nt in hist:
                continue
            if not is_recent(it.get("date"), 5):
                continue
            seen.add(nt)
            result.append({"title": t, "url": u, "cat": "四川", "src": it["src"]})
            if len(result) >= 3:
                break

    # 3. 攀枝花：攀枝花市政府网
    if len(result) < 4:
        log("📡 [攀枝花] 抓取中...")
        for it in fetch_pzh_gov():
            t   = it["title"].strip()
            u   = it.get("url", "").strip()
            nt  = norm_title(t)
            if not nt or nt in seen or nt in hist:
                continue
            if not is_recent(it.get("date"), 5):
                continue
            seen.add(nt)
            result.append({"title": t, "url": u, "cat": "攀枝花", "src": it["src"]})
            if len(result) >= 4:
                break

    # 4. 原创内容补充（日期哈希选模板，四川/攀枝花色子不同，确保不撞车）
    if len(result) < 3:
        log("📝 [四川] 生成原创内容...")
        h   = int(hashlib.md5((TODAY + "_sc_v9").encode("utf-8")).hexdigest(), 16)
        idx = h % len(ORIGINALS_SICHUAN)
        template = ORIGINALS_SICHUAN[idx]
        result.append({
            "title":   "【四川】%s四川康养动态" % TODAY,
            "url":     "",
            "cat":     "四川",
            "src":     "原创",
            "summary": template,
        })
        log("  ✎ 四川原创（索引%d，共%d条模板）" % (idx, len(ORIGINALS_SICHUAN)))

    if len(result) < 4:
        log("📝 [攀枝花] 生成原创内容...")
        # 攀枝花用不同哈希种子，并确保与四川索引不重复
        h   = int(hashlib.md5((TODAY + "_pzh_v9").encode("utf-8")).hexdigest(), 16)
        idx = h % len(ORIGINALS_PZH)
        # 如果恰好和四川选了同号（都7条模板，概率1/7），错开一位
        if idx == (int(hashlib.md5((TODAY + "_sc_v9").encode("utf-8")).hexdigest(), 16) % 7):
            idx = (idx + 3) % len(ORIGINALS_PZH)
        template = ORIGINALS_PZH[idx]
        result.append({
            "title":   "攀枝花阳光康养推荐（%s）" % TODAY,
            "url":     "",
            "cat":     "攀枝花",
            "src":     "原创",
            "summary": template,
        })
        log("  ✎ 攀枝花原创（索引%d，共%d条模板）" % (idx, len(ORIGINALS_PZH)))

    return result


def push(items):
    if not items:
        return False
    lines = [
        "☀️ 每日康养资讯速递",
        "%s %s" % (TODAY, WEEKDAY),
        "━━━━━━━━━━━━━━",
    ]
    for it in items:
        lines.append("")
        lines.append("📰 %s" % it["title"])
        pub = it.get("date") or TODAY
        lines.append("🕐 来源：%s · %s" % (it["src"], pub))
        if it.get("summary"):
            lines.append("")
            lines.append(it["summary"])
            lines.append("")
        elif it["title"]:
            lines.append(it["title"][:80] + ("..." if len(it["title"]) > 80 else ""))
        if it.get("url"):
            lines.append("🔗 %s" % it["url"][:100])
        lines.append("")

    lines.append("━━━━━━━━━━━━━━")
    lines.append("🌿 攀枝花——阳光花城·康养胜地")
    lines.append("   年均日照2700小时，冬日暖阳正当时")
    import time
    lines.append("<!-- %d -->" % int(time.time()))

    payload = {
        "token":   TOKEN,
        "title":   "☀️ 每日康养资讯速递",
        "content": "<br>".join(lines),
        "template": "html",
    }
    try:
        r  = requests.post("http://www.pushplus.plus/send", json=payload, timeout=20)
        js = r.json()
        if js.get("code") == 200:
            log("  ✅ 推送成功")
            return True
        else:
            log("  ✗ 推送失败: %s" % js)
            return False
    except Exception as e:
        log("  ✗ 推送异常: %s" % e)
        return False


def main():
    import sys as _sys
    force = "--force" in _sys.argv

    log("=" * 54)
    log("  每日康养资讯推送 v9  %s %s%s" % (TODAY, WEEKDAY, "  [强制模式]" if force else ""))
    log("=" * 54)

    # 清理历史文件重复记录
    clean_history()

    # 幂等检查：今天已推送则直接退出（强制模式跳过）
    if not force and already_sent_today():
        log("⚠️  今天已经推送过（标记文件存在），跳过")
        log("   （如需强制重推，加 --force 参数）")
        log("=" * 54)
        return

    items = collect()

    if not items:
        log("⚠️  没有新内容可推送")
        log("=" * 54)
        return

    log("=" * 54)
    log("📋 今日推送清单 (%d条):" % len(items))
    for i, it in enumerate(items, 1):
        log("  %d. [%s] %s" % (i, it["src"], it["title"][:45]))
    log("=" * 54)

    log("📤 推送到微信...")
    if push(items):
        save_hist(items)
        mark_sent_today()
        log("📝 已保存推送记录 + 标记今天已推送")
        log("  ✅ 全部完成，共 %d 条" % len(items))
    else:
        log("  ✗ 推送失败，未保存历史（以便明天重试）")
        log("  （标记文件未写入，今天可重试）")
    log("=" * 54)


if __name__ == "__main__":
    main()
