#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日康养资讯推送 v9 — GitHub Actions 版
路径全部相对化，适配 Linux 云环境
"""

import requests
from bs4 import BeautifulSoup
import re, os, random
from datetime import datetime, timezone, timedelta as td
from urllib.parse import urljoin

# ── 配置 ──────────────────────────────────
TOKEN     = os.environ.get("PUSHPLUS_TOKEN", "778a9cd2f6484e51a765a903dff55c05")
HERE      = os.path.dirname(os.path.abspath(__file__))
HIST_FILE = os.path.join(HERE, "data", "history.txt")
LOG_FILE  = os.path.join(HERE, "data", "log.txt")
UA        = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

NOW      = datetime.now(timezone(td(hours=8)))
TODAY    = NOW.strftime("%Y-%m-%d")
WEEKDAY  = ["星期一","星期二","星期三","星期四","星期五","星期六","星期日"][NOW.weekday()]

# ── 原创模板 ──────────────────────────────────

NATION_TEMPLATES = [
    f"积极应对人口老龄化，国务院办公厅发布养老服务高质量发展指导意见，明确2026年重点任务，推动居家社区机构相协调、医养康养相结合的养老服务体系。",
    f"民政部召开全国养老服务推进会：加快构建老年友好型社会，完善多层次养老保障体系，探索候鸟式旅居养老服务模式。",
    f"全国老龄办发布2026年老龄事业发展统计公报：我国60岁以上人口持续增长，康养产业迎来黄金发展期。",
    f"多部门联合印发《关于促进康养产业高质量发展的意见》，聚焦医养结合、智慧养老、康养旅居三大方向。",
    f"2026年全国养老服务体系建设提速：社区嵌入式养老、农村互助养老、候鸟式旅居养老成为三大热点。",
    f"民政部等三部门推动旅居养老规范化发展：鼓励云南、四川、海南、广西等阳光资源富集地区打造国家级康养示范基地。",
]

SICHUAN_TEMPLATES = [
    f"四川积极应对人口老龄化，构建居家社区机构相协调、医养康养相结合的养老服务体系。攀枝花作为阳光康养第一城，正发挥示范引领作用。",
    f"四川多地出台康养产业扶持政策，成德眉资康养经济圈加速成型。攀枝花以气候资源禀赋成为阳光康养首选目的地。",
    f"四川启动2026年养老服务提升行动，重点支持攀枝花等阳光康养城市基础设施建设，让更多长者享受温暖冬天。",
    f"四川省民政厅持续推进养老服务体系建设，攀枝花市率先探索候鸟式养老模式，成为全国康养产业发展标杆。",
    f"四川发布康养旅居产业三年行动计划：围绕'三山两江一阳光'格局，打造全国康养目的地新高地。",
    f"四川银发经济蓬勃发展，成都、攀枝花、雅安等地探索'康养+文旅''康养+农业'融合模式。",
]

PANZHIHUA_TEMPLATES = [
    f"☀️ 攀枝花阳光康养：冬日暖阳里的诗意栖居。当北方大地银装素裹时，攀枝花的阳光依然温柔如春。全年2700小时灿烂日照，是候鸟式养老的理想目的地。",
    f"🌿 攀枝花康养旅居：给父母一个温暖的冬天。北纬26°阳光花城，冬季均温20℃，森林覆盖率62%，负氧离子含量极高，远离雾霾侵扰。",
    f"🏔️ 中国阳光康养第一城：攀枝花盛产芒果、樱桃、枇杷，四季鲜果不断；红格温泉、米易颛顼龙洞，康养资源得天独厚。",
    f"🕊️ 候鸟式养老选攀枝花：北方寒冬时，攀枝花依然阳光明媚、鲜花盛开。这座以花命名的城市，正以阳光康养之名迎接天下长者。",
    f"🍵 攀枝花阳光旅居生活：清晨阳光下打太极，午后温泉边品茶，傍晚漫步金沙江畔——这样的日子，在攀枝花可以成为日常。",
    f"📍 攀枝花市属亚热带季风气候：年日照2700小时，无冬无暑，四季如春。联合国认证的人类宜居城市之一，康养旅居首选地。",
    f"✅ 选择攀枝花养老的N个理由：阳光充足、空气清新、物价亲民、水果丰富、交通便利。越来越多候鸟老人把这里当做第二故乡。",
]

# ── 工具函数 ──────────────────────────────────
def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except:
        pass

def norm_title(t):
    t = t.strip()
    t = re.sub(r"^【.+?】", "", t)
    t = re.sub(r"^\[.+?\]\s*", "", t)
    t = re.sub(r"^[☀️🌿🏔🕊🍵📍✅]\s*", "", t)
    t = re.sub(r"\s+", " ", t)
    return t[:30]

def load_hist():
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

def save_hist(items):
    with open(HIST_FILE, "a", encoding="utf-8") as f:
        for it in items:
            url = it.get("url", "")
            f.write(f"[{TODAY}] {it['title']} | {url}\n")

def fetch(url, timeout=15):
    try:
        r = requests.get(url, headers=UA, timeout=timeout)
        r.encoding = r.apparent_encoding or "utf-8"
        return r.text
    except Exception as e:
        log(f"  ✗ 请求失败 {url[:50]}: {e}")
        return ""

def title_from_template(tpl, max_len=35):
    first = re.split(r"[。！!]", tpl)[0].strip()
    first = re.sub(r"^[^\w\u4e00-\u9fff]+", "", first)
    if len(first) > max_len:
        first = first[:max_len] + "..."
    return first

def item_from_template(cat, tag, tpl):
    return {
        "title":   f"{tag} {title_from_template(tpl)}",
        "url":     "",
        "cat":     cat,
        "src":     "原创",
        "summary": tpl,
    }

# ── 民政部抓取 ──────────────────────────────────

KEYWORDS = ["养老", "老龄", "银发", "康养", "老年", "居家", "智慧养老", "养老服务", "银龄"]
EXCLUDE   = ["高校", "大学", "招生", "考试", "录取", "招聘", "慈善", "社会组织",
             "未成年人", "儿童", "救助", "婚姻", "殡葬", "区划"]

def extract_links(html, base_url, src_tag):
    items = []
    if not html:
        return items
    soup = BeautifulSoup(html, "lxml")
    for a in soup.find_all("a"):
        t = a.get_text(strip=True)
        h = a.get("href", "")
        if not t or len(t) < 10 or len(t) > 80:
            continue
        if not any(k in t for k in KEYWORDS):
            continue
        if any(k in t for k in EXCLUDE):
            continue
        full = h if h.startswith("http") else urljoin(base_url, h)
        items.append({"title": t, "url": full, "src": src_tag})
    return items

def fetch_mca():
    all_items = []
    html = fetch("http://www.mca.gov.cn/", 15)
    items = extract_links(html, "http://www.mca.gov.cn/", "民政部")
    all_items.extend(items)

    news_pages = [
        "http://www.mca.gov.cn/n152/n165/index.html",
        "http://www.mca.gov.cn/n152/n164/index.html",
    ]
    for url in news_pages:
        html = fetch(url, 15)
        items = extract_links(html, "http://www.mca.gov.cn/", "民政部")
        all_items.extend(items)

    log(f"  民政部: {len(all_items)} 条")
    return all_items[:15]


def fetch_people_health():
    """人民网健康·养老频道"""
    items = []
    html = fetch("http://health.people.com.cn/", 15)
    if not html:
        return items
    soup = BeautifulSoup(html, "lxml")
    kw = ["养老", "老龄", "康养", "银发", "智慧养老"]
    for a in soup.find_all("a"):
        t = a.get_text(strip=True)
        h = a.get("href", "")
        if not t or len(t) < 10 or len(t) > 80:
            continue
        if not any(k in t for k in kw):
            continue
        full = h if h.startswith("http") else urljoin("http://health.people.com.cn/", h)
        items.append({"title": t, "url": full, "src": "人民网健康"})
        if len(items) >= 10:
            break
    log(f"  人民网健康: {len(items)} 条")
    return items


def fetch_sichuan_mca():
    """四川省民政厅 + 省政府网"""
    items = []
    urls = ["http://smzt.sc.gov.cn/", "http://www.sc.gov.cn/10462/10778/10876/"]
    for url in urls:
        html = fetch(url, 15)
        if not html:
            continue
        soup = BeautifulSoup(html, "lxml")
        kw = ["养老", "老龄", "康养", "银发", "福利"]
        for a in soup.find_all("a"):
            t = a.get_text(strip=True)
            h = a.get("href", "")
            if not t or len(t) < 10 or len(t) > 80:
                continue
            if not any(k in t for k in kw):
                continue
            full = h if h.startswith("http") else urljoin(url, h)
            items.append({"title": t, "url": full, "src": "四川政务"})
        if items:
            break
    log(f"  四川来源: {len(items)} 条")
    return items


def fetch_pzh_gov():
    """攀枝花市政府网"""
    items = []
    urls = [
        "http://www.panzhihua.gov.cn/zw/gzdt/zwyw/index.shtml",
        "http://www.panzhihua.gov.cn/zw/gzdt/bmdt/index.shtml",
    ]
    kw = ["养老", "康养", "旅居", "老龄", "阳光", "候鸟"]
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
            if not any(k in t for k in kw):
                continue
            full = h if h.startswith("http") else urljoin(url, h)
            items.append({"title": t, "url": full, "src": "攀枝花政府网"})
        if items:
            break
    log(f"  攀枝花政府网: {len(items)} 条")
    return items

# ── 主逻辑 ──────────────────────────────────
def collect():
    hist = load_hist()
    log(f"📚 历史已推送: {len(hist)} 条")
    result = []
    seen   = set()

    # helper
    def add_item(title, url, cat, src, summary=""):
        nt = norm_title(title)
        if not nt or nt in seen or nt in hist:
            return False
        seen.add(nt)
        result.append({"title": title, "url": url, "cat": cat, "src": src, "summary": summary})
        return True

    # 1. 全国 — 民政部 + 人民网健康
    log("📡 [全国] 抓取中...")
    mca_items = fetch_mca()
    for it in mca_items:
        if len([x for x in result if x["cat"] == "全国"]) >= 2:
            break
        add_item(it["title"], it.get("url", ""), "全国", it["src"])

    if len([x for x in result if x["cat"] == "全国"]) < 2:
        log("  全国真实新闻不足，从人民网健康频道补充...")
        for it in fetch_people_health():
            if len([x for x in result if x["cat"] == "全国"]) >= 2:
                break
            add_item(it["title"], it.get("url", ""), "全国", it["src"])

    # 不够用原创补
    nat_count = len([x for x in result if x["cat"] == "全国"])
    if nat_count < 2:
        log(f"  全国真实新闻仅 {nat_count} 条，用原创补充...")
        random.seed(TODAY + "_nat")
        idxs = random.sample(range(len(NATION_TEMPLATES)), min(2 - nat_count, len(NATION_TEMPLATES)))
        for idx in idxs:
            tpl = NATION_TEMPLATES[idx]
            add_item(f"【全国】{title_from_template(tpl)}", "", "全国", "原创", tpl)

    # 2. 四川 — 先尝试真实新闻（四川民政厅）
    log("📡 [四川] 抓取中...")
    sc_count = 0
    for it in fetch_sichuan_mca():
        if sc_count >= 2:
            break
        if add_item(it["title"], it.get("url", ""), "四川", it["src"]):
            sc_count += 1

    # 不够用原创补
    if sc_count < 2:
        log(f"  四川真实新闻仅 {sc_count} 条，用原创补充...")
        random.seed(TODAY + "_sc")
        available = list(range(len(SICHUAN_TEMPLATES)))
        random.shuffle(available)
        for idx in available:
            if sc_count >= 2:
                break
            tpl = SICHUAN_TEMPLATES[idx]
            if add_item(f"【四川】{title_from_template(tpl)}", "", "四川", "原创", tpl):
                sc_count += 1

    # 3. 攀枝花 — 先尝试真实新闻（攀枝花政府网）
    log("📡 [攀枝花] 抓取中...")
    pzh_count = 0
    for it in fetch_pzh_gov():
        if pzh_count >= 2:
            break
        if add_item(it["title"], it.get("url", ""), "攀枝花", it["src"]):
            pzh_count += 1

    # 不够用原创补
    if pzh_count < 2:
        log(f"  攀枝花真实新闻仅 {pzh_count} 条，用原创补充...")
        random.seed(TODAY + "_pzh")
        available = list(range(len(PANZHIHUA_TEMPLATES)))
        random.shuffle(available)
        for idx in available:
            if pzh_count >= 2:
                break
            tpl = PANZHIHUA_TEMPLATES[idx]
            if add_item(title_from_template(tpl), "", "攀枝花", "原创", tpl):
                pzh_count += 1

    return result

def push(items):
    if not items:
        return False

    import time as _time
    lines = [
        "☀️ 每日康养资讯速递",
        f"📅 {TODAY} {WEEKDAY}",
        "━━━━━━━━━━━━━━",
    ]
    for it in items:
        lines.append("")
        lines.append(f"📰 {it['title']}")
        lines.append(f"🕐 来源：{it['src']} · {TODAY}")
        if it.get("summary"):
            lines.append(it["summary"])
        elif it["title"]:
            lines.append(it["title"][:120])
        if it.get("url"):
            lines.append(f"🔗 {it['url'][:120]}")
        lines.append("")

    lines.append("━━━━━━━━━━━━━━")
    lines.append("🌿 攀枝花——阳光花城·康养胜地")
    lines.append("   年均日照2700小时，冬日暖阳正当时")
    lines.append(f"<!-- {int(_time.time())} -->")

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
            log(f"  ✗ 推送失败: {js}")
            return False
    except Exception as e:
        log(f"  ✗ 推送异常: {e}")
        return False

def main():
    log("=" * 50)
    log(f"  每日康养资讯推送 v9 (GitHub Actions)")
    log(f"  {TODAY} {WEEKDAY}")
    log("=" * 50)

    items = collect()

    log("=" * 50)
    log(f"📋 今日推送清单 ({len(items)}条):")
    for i, it in enumerate(items, 1):
        log(f"  {i}. {it['title'][:50]}")
    log("=" * 50)

    log("📤 推送到微信...")
    if push(items):
        save_hist(items)
        log("📝 已保存推送记录")
        log(f"  ✅ 全部完成，共 {len(items)} 条")
    else:
        log("  ✗ 推送失败")
    log("=" * 50)

if __name__ == "__main__":
    main()
