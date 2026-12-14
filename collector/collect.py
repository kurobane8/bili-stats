#!/usr/bin/env python3
"""
抓取一次 B 站账号数据，写入 docs/data/*.json（供 GitHub Pages 网页读取）。
由 GitHub Actions 每小时自动运行；只用 Python 标准库。
"""
import gzip
import hashlib
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
MIXIN_TABLE = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
               33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40, 61,
               26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36,
               20, 34, 44, 52]
DM_PARAMS = {
    "dm_img_list": "[]",
    "dm_img_str": "V2ViR0wgMS4wIChPcGVuR0wgRVMgMi4wIENocm9taXVtKQ",
    "dm_cover_img_str": "QU5HTEUgKE5WSURJQSwgTlZJRElBIEdlRm9yY2UgR1RYIDE2NTAgKDB4MDAwMDFGOTEpIERpcmVjdDNEMTEgdnNfNV8wIHBzXzVfMCwgRDNEMTEpR29vZ2xlIEluYy4gKE5WSURJQS",
    "dm_img_inter": '{"ds":[],"wh":[0,0,0],"of":[0,0,0]}',
}
VCOLS = ["view", "danmaku", "reply", "likes", "coin", "favorite", "share"]
DCOLS = ["likes", "comment", "forward"]
HOURLY_KEEP = 14 * 86400   # 最近 14 天保留每小时数据，更早的每天保留一个点


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ───────────── B 站 API ─────────────
class BiliError(Exception):
    pass


class Bili:
    def __init__(self, cookie=""):
        self.cookies = {}
        for part in cookie.split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                self.cookies[k] = v
        self._mixin = None

    def _get(self, url, params=None, referer="https://www.bilibili.com/"):
        if params:
            url += "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        h = {"User-Agent": UA, "Referer": referer, "Origin": "https://space.bilibili.com",
             "Accept": "application/json, text/plain, */*", "Accept-Encoding": "gzip",
             "Accept-Language": "zh-CN,zh;q=0.9"}
        if self.cookies:
            h["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=20) as r:
            raw = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8"))

    def _ensure_buvid(self):
        if "buvid3" in self.cookies:
            return
        try:
            d = self._get("https://api.bilibili.com/x/frontend/finger/spi")["data"]
            self.cookies["buvid3"], self.cookies["buvid4"] = d["b_3"], d["b_4"]
        except Exception as e:
            print("获取 buvid 失败：", e)
        self.cookies.setdefault("b_nut", str(int(time.time())))

    def _mixin_key(self):
        if not self._mixin:
            d = self._get("https://api.bilibili.com/x/web-interface/nav")["data"]["wbi_img"]
            key = lambda u: u.rsplit("/", 1)[1].split(".")[0]
            orig = key(d["img_url"]) + key(d["sub_url"])
            self._mixin = "".join(orig[i] for i in MIXIN_TABLE)[:32]
        return self._mixin

    def _sign(self, params):
        p = dict(params)
        p["wts"] = int(time.time())
        p = {k: re.sub(r"[!'()*]", "", str(v)) for k, v in sorted(p.items())}
        q = urllib.parse.urlencode(p, quote_via=urllib.parse.quote)
        p["w_rid"] = hashlib.md5((q + self._mixin_key()).encode()).hexdigest()
        return p

    def api(self, url, params=None, wbi=False, referer="https://www.bilibili.com/"):
        self._ensure_buvid()
        p = self._sign(params or {}) if wbi else (params or {})
        j = self._get(url, p, referer)
        if j.get("code") != 0:
            raise BiliError(f"{url.rsplit('/', 1)[-1]} code={j.get('code')} {j.get('message')}")
        return j.get("data") or {}


def parse_dynamic(item):
    m = item.get("modules") or {}
    md = m.get("module_dynamic") or {}
    major = md.get("major") or {}
    stat = m.get("module_stat") or {}
    title, text, pic = "", ((md.get("desc") or {}).get("text") or ""), ""
    if major.get("archive"):
        a = major["archive"]
        title, pic = a.get("title", ""), a.get("cover", "")
        text = text or a.get("desc", "")
    if major.get("opus"):
        o = major["opus"]
        title = o.get("title") or title
        text = text or (o.get("summary") or {}).get("text", "")
        if o.get("pics"):
            pic = o["pics"][0].get("url", "")
    if major.get("draw"):
        items = major["draw"].get("items") or []
        if items:
            pic = items[0].get("src", "")
    if major.get("article"):
        a = major["article"]
        title = a.get("title", title)
        text = text or a.get("desc", "")
        if a.get("covers"):
            pic = a["covers"][0]
    if item.get("type") == "DYNAMIC_TYPE_FORWARD" and not text:
        text = "转发动态"
    return {"id": item.get("id_str"), "type": item.get("type", ""), "title": title,
            "text": text[:300], "pic": pic,
            "pub_ts": _int((m.get("module_author") or {}).get("pub_ts")),
            "likes": (stat.get("like") or {}).get("count"),
            "comment": (stat.get("comment") or {}).get("count"),
            "forward": (stat.get("forward") or {}).get("count")}


# ───────────── 抓取 ─────────────
def fetch_account(b, mid):
    d = b.api("https://api.bilibili.com/x/web-interface/card", {"mid": mid, "photo": "false"})
    card = d.get("card") or {}
    return {"name": card.get("name"), "face": card.get("face"), "sign": card.get("sign"),
            "level": (card.get("level_info") or {}).get("current_level"),
            "fans": _int(card.get("fans")) or _int(d.get("follower")),
            "following": _int(card.get("attention")), "likes": _int(d.get("like_num")),
            "archive_count": _int(d.get("archive_count"))}


def fetch_videos_wbi(b, mid, limit):
    out, pn = [], 1
    while len(out) < limit:
        d = b.api("https://api.bilibili.com/x/space/wbi/arc/search",
                  {"mid": mid, "ps": 30, "pn": pn, "order": "pubdate", "tid": 0, "keyword": "",
                   "platform": "web", **DM_PARAMS},
                  wbi=True, referer=f"https://space.bilibili.com/{mid}/video")
        vlist = ((d.get("list") or {}).get("vlist")) or []
        for v in vlist:
            out.append({"bvid": v["bvid"], "title": v.get("title", ""), "pic": v.get("pic", ""),
                        "created": v.get("created"), "length": v.get("length", ""),
                        "view": _int(v.get("play")), "danmaku": _int(v.get("video_review")),
                        "reply": _int(v.get("comment"))})
        if not vlist or pn * 30 >= (((d.get("page") or {}).get("count")) or 0):
            break
        pn += 1
        time.sleep(random.uniform(1, 2))
    return out[:limit]


def fetch_videos_fallback(b, mid, limit):
    """备用接口（不需要 WBI 签名），主接口被风控时用。"""
    out, pn = [], 1
    while len(out) < limit:
        d = b.api("https://api.bilibili.com/x/series/recArchivesByKeywords",
                  {"mid": mid, "keywords": "", "ps": 50, "pn": pn, "orderby": "pubdate"})
        arcs = d.get("archives") or []
        for a in arcs:
            dur = a.get("duration") or 0
            out.append({"bvid": a["bvid"], "title": a.get("title", ""), "pic": a.get("pic", ""),
                        "created": a.get("pubdate"), "length": f"{dur // 60}:{dur % 60:02d}",
                        "view": _int((a.get("stat") or {}).get("view")), "danmaku": None, "reply": None})
        if not arcs or pn * 50 >= (((d.get("page") or {}).get("total")) or 0):
            break
        pn += 1
        time.sleep(random.uniform(1, 2))
    return out[:limit]


def fetch_details(b, videos, n):
    for v in videos[:n]:
        try:
            s = b.api("https://api.bilibili.com/x/web-interface/view", {"bvid": v["bvid"]}).get("stat") or {}
            v.update(view=s.get("view", v["view"]), danmaku=s.get("danmaku", v.get("danmaku")),
                     reply=s.get("reply", v.get("reply")), likes=s.get("like"), coin=s.get("coin"),
                     favorite=s.get("favorite"), share=s.get("share"))
        except Exception as e:
            print("视频详情失败", v["bvid"], e)
        time.sleep(random.uniform(0.4, 0.9))


def fetch_dynamics(b, mid, pages):
    out, offset = [], ""
    for _ in range(pages):
        d = b.api("https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space",
                  {"host_mid": mid, "offset": offset, "timezone_offset": -480, "platform": "web",
                   "features": "itemOpusStyle,listOnlyfans,opusBigCover,onlyfansVote",
                   "web_location": "333.1387"},
                  wbi=True, referer=f"https://space.bilibili.com/{mid}/dynamic")
        out += [parse_dynamic(i) for i in d.get("items") or [] if i.get("id_str")]
        offset = d.get("offset") or ""
        if not d.get("has_more") or not offset:
            break
        time.sleep(random.uniform(1, 2))
    return out


# ───────────── 存储 ─────────────
def load(name, default):
    p = os.path.join(DATA, name)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def save(name, obj):
    with open(os.path.join(DATA, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def thin(rows, now):
    """rows: [[ts, ...], ...] 按时间排序。14 天前的只保留每天最后一个点。"""
    keep, seen = [], {}
    for r in rows:
        if r[0] >= now - HOURLY_KEEP:
            keep.append(r)
        else:
            seen[r[0] // 86400] = r
    return sorted(seen.values()) + keep


def base_point(rows, now):
    """约 24 小时前的那个点；不足 24 小时用第一个点。"""
    best = None
    for r in rows:
        if r[0] <= now - 86400:
            best = r
    return best or (rows[0] if rows else None)


def sub(a, b):
    return None if a is None or b is None else a - b


def main():
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    mid = cfg["mid"]
    os.makedirs(DATA, exist_ok=True)
    b = Bili(os.environ.get("BILI_COOKIE", "") or "")
    now = int(time.time())
    errors, notes = [], []

    meta = load("meta.json", {})
    account_hist = load("account.json", [])
    videos = load("videos.json", {})          # bvid -> info
    vhist = load("video_history.json", {})    # bvid -> [[ts, view, danmaku, reply, likes, coin, favorite, share]]
    dyns = load("dynamics.json", {})
    dhist = load("dynamic_history.json", {})  # id -> [[ts, likes, comment, forward]]

    # 账号
    account = None
    try:
        account = fetch_account(b, mid)
        meta["profile"] = account
    except Exception as e:
        errors.append(f"账号：{e}")

    # 视频
    vlist = []
    try:
        vlist = fetch_videos_wbi(b, mid, cfg["max_videos"])
    except Exception as e:
        try:
            vlist = fetch_videos_fallback(b, mid, cfg["max_videos"])
            notes.append(f"视频列表主接口失败（{e}），已改用备用接口")
        except Exception as e2:
            errors.append(f"视频：{e}；备用接口：{e2}")
    if vlist:
        fetch_details(b, vlist, cfg["detail_top_n"])
        for v in vlist:
            old = videos.get(v["bvid"], {})
            row = {**old, **{k: v[k] for k in ("bvid", "title", "pic", "created", "length")}}
            for k in VCOLS:  # 这次没抓到的字段保留上次的值
                row[k] = v.get(k) if v.get(k) is not None else old.get(k)
            row["updated"] = now
            videos[v["bvid"]] = row
            h = vhist.setdefault(v["bvid"], [])
            h.append([now] + [v.get(k) for k in VCOLS])
            vhist[v["bvid"]] = thin(h, now)

    # 动态
    try:
        for d in fetch_dynamics(b, mid, cfg["dynamic_pages"]):
            dyns[d["id"]] = {**d, "updated": now}
            h = dhist.setdefault(d["id"], [])
            h.append([now, d["likes"], d["comment"], d["forward"]])
            dhist[d["id"]] = thin(h, now)
    except Exception as e:
        errors.append(f"动态：{e}")

    # 24 小时增量（预先算好，网页直接用）
    for bvid, v in videos.items():
        h = vhist.get(bvid) or []
        bp = base_point(h, now)
        v["d24"] = {k: (sub(v.get(k), bp[i + 1]) if bp else None) for i, k in enumerate(VCOLS)}
    for did, d in dyns.items():
        h = dhist.get(did) or []
        bp = base_point(h, now)
        d["d24"] = {k: (sub(d.get(k), bp[i + 1]) if bp else None) for i, k in enumerate(DCOLS)}

    # 账号快照
    if account:
        tv = sum(v.get("view") or 0 for v in videos.values())
        tr = sum(v.get("reply") or 0 for v in videos.values())
        account_hist.append([now, account["fans"], account["following"], account["likes"],
                             account["archive_count"], tv, tr])
        account_hist = thin(account_hist, now)

    meta.update(mid=mid, last_run=now, last_errors=errors, notes=notes,
                interval_minutes=cfg.get("interval_minutes", 60))
    if not errors:
        meta["last_ok"] = now

    save("meta.json", meta)
    save("account.json", account_hist)
    save("videos.json", videos)
    save("video_history.json", vhist)
    save("dynamics.json", dyns)
    save("dynamic_history.json", dhist)
    print(f"完成：视频 {len(vlist)}，动态 {len(dyns)}，错误 {errors or '无'}")
    # 全部失败也不让 Actions 报红（否则 GitHub 会频繁发邮件），错误会显示在网页上
    return 0


if __name__ == "__main__":
    sys.exit(main())
