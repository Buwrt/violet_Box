#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
紫罗兰Box 模块清单扩充器（可复现、不编造、不灌水）。

收录口径（与仓库现有 module_repo.json 一致，遵循「不要格机」要求）：
  * 必须是在 GitHub 上真实存在、公开可读的源码仓库；
  * 必须有公开 Release，且 release 里真的挂着对应后缀的产物
    （zip -> .zip / lsp -> .apk / kpm -> .kpm），保证点进去不会 404；
  * 排除「格机 / 擦除 / 格式化 / 恢复出厂 / 变砖」类项目；
  * 与内置清单按 (host, owner, repo) 去重；
  * 不收无源码的重打包 / 破解包 / 来源不明的二进制分发。

两种数据源：
  --source web （默认）
      走 GitHub topic 页 + releases.atom + releases/expanded_assets/<tag> 网页端点，
      不消耗 REST API 配额、不需要 token，适合在受限环境里批量核验真实增量。
  --source api
      走 GitHub REST /search/repositories + /releases；可带 GITHUB_TOKEN 全量跑
      （5000 req/h），不带 token 也能跑但受匿名 10/min + 60/h 限制。

凭据：只从环境变量 GITHUB_TOKEN 读取，绝不硬编码、绝不打印、绝不写入产物。
  本地全量扩充示例：
      GITHUB_TOKEN=xxx python3 tools/expand_catalog.py --source api --per-type 400 --apply

用法：
  python3 tools/expand_catalog.py --max-per-type 120 --apply   # 采集并写回清单
  python3 tools/expand_catalog.py --max-per-type 120           # dry-run，只看候选
"""
from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, "app", "src", "main", "assets", "module_repo.json")
REPORT = os.path.join(ROOT, "tools", "expand_report.json")

API = "https://api.github.com"
GH = "https://github.com"
SUFFIX = {"zip": ".zip", "lsp": ".apk", "kpm": ".kpm"}
DEFAULT_GROUP = {"zip": "系统增强", "lsp": "LSP · 通用模块", "kpm": "内核模块 KPM"}

TOPICS = {
    "zip": ["magisk-module", "kernelsu-module", "apatch-module", "magisk-modules",
            "zygisk-module", "magisk"],
    "lsp": ["lsposed", "xposed-module", "xposed", "xposed-framework", "lsposed-module"],
    "kpm": ["kpm", "kernelpatch", "apatch", "kernelsu", "kpm-module",
            "android-kernel-module", "kernel-module", "ksu"],
}
API_QUERIES = {
    "zip": ["topic:magisk-module", "topic:kernelsu-module", "Magisk module in:name,description",
            "APatch module in:name,description"],
    "lsp": ["topic:lsposed", "topic:xposed-module", "org:Xposed-Modules-Repo",
            "LSPosed module in:name,description"],
    "kpm": ["KernelPatch kpm in:name,description", "topic:kpm", "APatch KPM in:name,description"],
}

# 格机 / 擦除 / 破坏性项目排除词（词组为主，避免误杀正常模块）
BLOCK = [
    "wipe data", "format data", "factory reset", "erase userdata",
    "format /data", "wipe /data", "rm -rf /data", "dd if=/dev/zero",
    "brick", "bootloop", "destroy data", "erase all", "wipe all",
    "格机", "清除数据", "清空数据", "格式化data", "格式化 data",
    "恢复出厂", "擦除分区", "格式化分区", "变砖", "破坏系统", "清空手机", "一键格机",
]
# 产物名里出现这些词，说明不是可刷/可装的模块本体，而是调试包、符号包、
# 模板、管理器或重打包产物 —— 不收，避免「数量上去了但点进去没用」。
ASSET_BLOCK = ["symbols", "debug", "beta", "patched", "emulator", "template",
               "manager", "test", "demo", "sample", "sources", "javadoc",
               "mapping", "metadata", "checksum", "sha256", "signature", "proguard",
               "uninstaller"]


def asset_ok(name: str) -> bool:
    n = (name or "").lower()
    return not any(b in n for b in ASSET_BLOCK)


LINK_SKIP = {"topics", "sponsors", "explore", "orgs", "settings", "marketplace",
             "collections", "features", "about", "pricing", "login", "join", "apps",
             "site", "security", "contact", "readme", "notifications", "codespaces",
             "new", "search", "trending", "events", "discussions", "issues", "pulls",
             "apps", "account", "organizations", "user", "dashboard"}

TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
UA = "Mozilla/5.0 (compatible; violetbox-catalog-expander/2.0)"


def fetch(url: str, tries: int = 3, raw: bool = False):
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json" if "/api." in url
               else "text/html,application/xhtml+xml,application/atom+xml"}
    if TOKEN and url.startswith(API):
        headers["Authorization"] = "Bearer " + TOKEN
    for n in range(tries):
        try:
            r = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(r, timeout=20) as resp:
                b = resp.read().decode("utf-8", "ignore")
                return b if raw else json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                if n == tries - 1:
                    return None
                time.sleep(3 * (n + 1))
                continue
            if e.code == 404:
                return None
            if n == tries - 1:
                return None
            time.sleep(1.2 * (n + 1))
        except Exception:
            if n == tries - 1:
                return None
            time.sleep(1.2 * (n + 1))
    return None


def blocked(text: str) -> bool:
    t = (text or "").lower()
    return any(b.lower() in t for b in BLOCK)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (s or "").lower()).strip("_")


def load_catalog():
    with open(CATALOG, encoding="utf-8") as f:
        return json.load(f)


def existing_keys(doc):
    return {(str(m.get("host", "github")).lower(), str(m.get("owner", "")).lower(),
             str(m.get("repo", "")).lower()) for m in doc.get("modules", [])}


# ----------------------------------------------------------------- web 源
def topic_candidates(kind: str, pages: int, cap: int):
    out, seen = [], set()
    for topic in TOPICS[kind]:
        for page in range(1, pages + 1):
            url = f"{GH}/topics/{topic}?page={page}"
            body = fetch(url, raw=True)
            if not body:
                continue
            for m in re.finditer(r'href="/([A-Za-z0-9][A-Za-z0-9_.-]*)/([A-Za-z0-9][A-Za-z0-9_.-]*)"', body):
                owner, repo = m.group(1), m.group(2)
                if owner.lower() in LINK_SKIP or repo.lower().startswith("."):
                    continue
                full = f"{owner}/{repo}"
                if full.lower() in seen:
                    continue
                seen.add(full.lower())
                if blocked(full):
                    continue
                out.append({"owner": owner, "repo": repo, "topic": topic})
            time.sleep(0.25)
        if len(out) >= cap:
            break
    return out[:cap]


def web_verify(c, kind):
    """核验 release 与真实产物名；返回 (tag, asset, desc) 或 None。不消耗 API 配额。"""
    owner, repo = c["owner"], c["repo"]
    atom = fetch(f"{GH}/{owner}/{repo}/releases.atom", raw=True)
    if not atom:
        return None
    m = re.search(r"/releases/tag/([^\"<]+)", atom)
    if not m:
        return None
    tag = urllib.parse.unquote(html.unescape(m.group(1)))
    if blocked(atom[:6000]) or blocked(tag):
        return None
    page = fetch(f"{GH}/{owner}/{repo}/releases/expanded_assets/{urllib.parse.quote(tag, safe='')}", raw=True)
    if not page:
        return None
    suffix = SUFFIX[kind]
    assets = re.findall(r'/releases/download/[^"<>]+?/([^"<>/\s]+)', page)
    picked = [a for a in assets
              if html.unescape(a).lower().endswith(suffix) and asset_ok(html.unescape(a))]
    if not picked:
        return None
    # 从 atom 里取一个简短描述（release 标题/正文首段）
    titles = re.findall(r"<title>([^<]*)</title>", atom)
    desc = " ".join(titles[1:3]).strip()[:180] if len(titles) > 1 else ""
    return tag, html.unescape(picked[0]), desc


# ----------------------------------------------------------------- api 源
def api_candidates(kind: str, cap: int):
    out, seen = [], set()
    for q in API_QUERIES[kind]:
        url = API + "/search/repositories?" + urllib.parse.urlencode({
            "q": q + " archived:false", "sort": "stars", "order": "desc", "per_page": 100})
        data = fetch(url)
        if not data or "items" not in data:
            continue
        for it in data["items"]:
            full = it.get("full_name", "")
            if not full or full.lower() in seen:
                continue
            seen.add(full.lower())
            blob = " ".join([it.get("name", ""), it.get("description") or "",
                             " ".join(it.get("topics") or [])])
            if blocked(blob):
                continue
            out.append({"owner": it.get("owner", {}).get("login", ""), "repo": it.get("name", ""),
                        "desc": (it.get("description") or "").replace("\n", " ").strip()[:180],
                        "fork": bool(it.get("fork")), "stars": it.get("stargazers_count", 0)})
        time.sleep(6.5 if not TOKEN else 0.4)
        if len(out) >= cap:
            break
    return sorted(out, key=lambda x: -x.get("stars", 0))[:cap]


def api_verify(c, kind):
    data = fetch(f"{API}/repos/{urllib.parse.quote(c['owner'])}/{urllib.parse.quote(c['repo'])}/releases?per_page=1")
    if not isinstance(data, list) or not data:
        return None
    suffix = SUFFIX[kind]
    for a in data[0].get("assets", []) or []:
        if (a.get("name") or "").lower().endswith(suffix):
            return data[0].get("tag_name", ""), a.get("name", ""), c.get("desc", "")
    return None


# ----------------------------------------------------------------- 公共
def make_entry(owner, repo, kind, tag, asset, desc, used_ids, fork=False, stars=0):
    base = slug(owner + "_" + repo)
    eid, i = base, 2
    while eid in used_ids:
        eid, i = base + "_" + str(i), i + 1
    used_ids.add(eid)
    return {
        "id": eid, "name": repo, "type": kind, "group": DEFAULT_GROUP[kind],
        "owner": owner, "repo": repo, "assetSuffix": SUFFIX[kind], "assetKeyword": "",
        "author": owner, "desc": desc or f"{repo}（{tag}）",
        "official": not fork, "upstream": "", "host": "github",
        "_verified_tag": tag, "_verified_asset": asset, "_stars": stars,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["web", "api"], default="web")
    ap.add_argument("--pages", type=int, default=3, help="web: 每个 topic 抓几页")
    ap.add_argument("--max-per-type", type=int, default=120, help="每类最多核验多少个仓库")
    ap.add_argument("--per-type", type=int, default=15, help="api 模式别名")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--only", choices=["zip", "lsp", "kpm"], help="只扩一类（KPM 生态小，可专项深挖）")
    ap.add_argument("--apply", action="store_true", help="写回 module_repo.json（默认 dry-run）")
    args = ap.parse_args()
    cap = args.max_per_type if args.source == "web" else args.per_type
    kinds = (args.only,) if args.only else ("zip", "lsp", "kpm")

    doc = load_catalog()
    keys = existing_keys(doc)
    used_ids = {str(m.get("id", "")) for m in doc.get("modules", [])}
    before = len(doc.get("modules", []))
    print(f"内置清单 {before} 条 | 源={args.source} | 是否带 token={bool(TOKEN)} | 每类上限={cap}")

    added, stats = [], {"dup": 0, "no_release_or_asset": 0, "blocked": 0}
    for kind in kinds:
        print(f"\n[{kind}] 收集候选 ...", flush=True)
        cands = topic_candidates(kind, args.pages, cap) if args.source == "web" else api_candidates(kind, cap)
        todo = []
        for c in cands:
            k = ("github", c["owner"].lower(), c["repo"].lower())
            if k in keys:
                stats["dup"] += 1
            else:
                todo.append(c)
        print(f"  候选 {len(cands)}，去重后待核验 {len(todo)}", flush=True)

        verify = web_verify if args.source == "web" else api_verify
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(verify, c, kind): c for c in todo}
            for fu in concurrent.futures.as_completed(futs):
                c = futs[fu]
                done += 1
                try:
                    hit = fu.result()
                except Exception:
                    hit = None
                if not hit:
                    stats["no_release_or_asset"] += 1
                    continue
                tag, asset, desc = hit
                if blocked(desc) or blocked(asset):
                    stats["blocked"] += 1
                    continue
                e = make_entry(c["owner"], c["repo"], kind, tag, asset, desc,
                               used_ids, c.get("fork", False), c.get("stars", 0))
                added.append(e)
                keys.add(("github", c["owner"].lower(), c["repo"].lower()))
                print(f"  + {e['owner']}/{e['repo']}  {tag}  {asset}", flush=True)
                if args.source == "api":
                    time.sleep(1.0)
        print(f"  [{kind}] 核验完成 {done}，新增累计 {len(added)}", flush=True)

    clean = [{k: v for k, v in e.items() if not k.startswith("_")} for e in added]
    by_type = {t: sum(1 for e in clean if e["type"] == t) for t in SUFFIX}
    print(f"\n真实可核验新增：{len(clean)} 条  {by_type}")
    print(f"跳过：{stats}")

    report = {
        "generated": datetime.now(timezone.utc).isoformat(),
        "source": args.source, "authenticated": bool(TOKEN),
        "max_per_type": cap, "catalog_before": before,
        "catalog_after": before + len(clean), "added_by_type": by_type,
        "skipped": stats, "added": added,
        "note": "每条都经 GitHub 核验：仓库公开存在、有 release、且 release 里真的挂着对应后缀产物；已排除格机/擦除/破坏性项目并与内置清单去重。desc 来自 release 标题，未编造。",
    }
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    if args.apply and clean:
        doc["modules"] = doc.get("modules", []) + clean
        doc["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with open(CATALOG, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
        print(f"\n已写回 {CATALOG}：{before} -> {len(doc['modules'])} 条")
    elif args.apply:
        print("\n新增为 0，清单未改动（不灌水）。")
    else:
        print("\n[dry-run] 清单未改动；加 --apply 写回。")


if __name__ == "__main__":
    main()
