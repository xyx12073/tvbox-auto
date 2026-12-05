#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import re
import sys
import urllib.request
import concurrent.futures
import hashlib
from datetime import datetime, timezone
from pathlib import Path

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
BASE_URL = "https://120733.xyz" 
OUTPUT_DIR = Path("tvbox")
MULTI_CONFIG_FILE = "tvbox.json" 
SUPER_CONFIG_FILE = "super.json" # 新增：超级单仓文件

def log(msg):
    print(f"[{datetime.now(timezone.utc).isoformat()}] {msg}", flush=True)

def strip_jsonc_comments(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    lines = []
    for line in text.splitlines():
        if line.lstrip().startswith("//"):
            continue
        lines.append(line)
    return "\n".join(lines)

def fetch_content(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        if raw.startswith(b"\xef\xbb\xbf"):
            raw = raw[3:]
        return raw.decode("utf-8", "ignore")
    except Exception as e:
        raise Exception(f"Fetch error: {e}")

def load_sources_config(path="config/sources.json"):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def get_short_hash(text):
    return hashlib.md5(text.encode('utf-8')).hexdigest()[:6]

def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    categories = load_sources_config()
    multi_config = {"urls": []}
    
    # 用于汇总所有影视源的超级单仓
    super_config = {
        "sites": [],
        "lives": [],
        "parses": [],
        "flags": [],
        "rules": []
    }
    
    tasks = []
    for cat_name, sources in categories.items():
        for src in sources:
            tasks.append((cat_name, src["name"], src["url"]))

    log(f"开始抓取 {len(tasks)} 个上游源...")

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        fut_map = {}
        for cat, name, url in tasks:
            fut = executor.submit(fetch_content, url)
            fut_map[fut] = (cat, name, url)

        for fut in concurrent.futures.as_completed(fut_map):
            cat, name, url = fut_map[fut]
            try:
                content = fut.result()
                safe_name = re.sub(r'[\\/*?:"<>|]', "", name)
                cat_dir = OUTPUT_DIR / cat
                cat_dir.mkdir(exist_ok=True)
                unique_suffix = get_short_hash(url)
                
                ext = ".json"
                if ".js" in url.lower(): ext = ".js"
                elif ".md5" in url.lower(): ext = ".js.md5"
                elif ".txt" in url.lower(): ext = ".txt"
                elif ".m3u" in url.lower(): ext = ".m3u"

                # 如果是影视(JSON)源，顺便合并到超级单仓里
                if ext == ".json" and cat in ["video", "multi_repo"]:
                    try:
                        text = strip_jsonc_comments(content)
                        json_data = json.loads(text)
                        # 提取 sites
                        if "sites" in json_data and isinstance(json_data["sites"], list):
                            super_config["sites"].extend(json_data["sites"])
                        # 提取 lives
                        if "lives" in json_data and isinstance(json_data["lives"], list):
                            super_config["lives"].extend(json_data["lives"])
                        # 提取 parses
                        if "parses" in json_data and isinstance(json_data["parses"], list):
                            super_config["parses"].extend(json_data["parses"])
                        # 提取 flags (字典形式)
                        if "flags" in json_data and isinstance(json_data["flags"], list):
                            super_config["flags"].extend(json_data["flags"])
                    except Exception as e:
                        pass # 解析失败不影响主流程

                # 如果是 JSON 格式化保存
                if ext == ".json":
                    try:
                        text = strip_jsonc_comments(content)
                        json_data = json.loads(text)
                        content = json.dumps(json_data, ensure_ascii=False, indent=2)
                    except: pass

                file_name = f"{safe_name}_{unique_suffix}{ext}"
                file_path = cat_dir / file_name
                
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(content)
                
                multi_config["urls"].append({
                    "name": f"[{cat}] {name}",
                    "url": f"{BASE_URL}/tvbox/{cat}/{file_name}"
                })
                log(f"OK  [{cat}] {name}")
            except Exception as e:
                log(f"FAIL [{cat}] {name} ({e})")

    # 1. 写入多仓文件
    if multi_config["urls"]:
        multi_config["name"] = "私人聚合多仓"
        with open(MULTI_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(multi_config, f, ensure_ascii=False, indent=2)
        log(f"多仓主入口 {MULTI_CONFIG_FILE} 已生成！")

    # 2. 写入超级单仓文件
    if super_config["sites"]:
        # 简单去重（根据 key 或 name）
        unique_sites = {}
        for site in super_config["sites"]:
            key = site.get("key") or site.get("name")
            if key:
                unique_sites[key] = site
        super_config["sites"] = list(unique_sites.values())

        super_config["name"] = "私人超级单仓"
        with open(SUPER_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(super_config, f, ensure_ascii=False, indent=2)
        log(f"超级单仓 {SUPER_CONFIG_FILE} 已生成，共包含 {len(super_config['sites'])} 个影视源！")
    else:
        sys.exit(1)

if __name__ == "__main__":
    main()
