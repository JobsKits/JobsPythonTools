"""Offline topology report rendering; deliberately contains no remote assets.

Network names and packet metadata are untrusted.  Data reaches the browser through
a JSON script element with HTML-sensitive characters escaped, then through
``textContent`` or SVG attributes rather than executable markup.
"""

from __future__ import annotations

import csv
from functools import lru_cache
from importlib import resources
import io
import json
import os
import tempfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


CSV_HEADERS = (
    "IP 地址", "MAC 地址", "主机名", "角色", "状态", "网卡", "ICMP RTT (ms)",
    "已响应 TCP 端口", "发现依据", "显示名称", "设备类型", "类型来源",
    "类型说明", "报告生成时间", "数据性质",
)
_TYPE_LABELS = {
    "unknown": "未知设备", "laptop": "笔记本电脑", "desktop": "台式电脑",
    "phone": "手机", "tablet": "平板电脑", "router": "路由器 / 网关",
    "switch": "交换机", "server": "服务器", "nas": "网络存储 NAS",
    "printer": "打印机", "tv": "电视 / 播放设备", "camera": "摄像头",
    "iot": "智能设备", "segment": "逻辑网段（非交换机）",
}
_TYPE_SOURCES = {"manual": "用户标注", "demo": "演示预设", "inferred": "根据名称推测",
                 "configured": "配置角色", "unknown": "未识别"}
_ROLE_TYPES = {"local": "laptop", "gateway": "router", "segment": "segment"}
_ROLE_REASONS = {
    "local": "本机电脑图标表示运行角色，未验证具体硬件型号。",
    "gateway": "根据配置网关角色展示，未验证硬件型号。",
    "segment": "仅按 IP 前缀组织地址，不代表交换机或物理网线。",
}


# Keep display annotations separate from raw hostnames and discovery evidence.
def _presentation(device: dict[str, Any]) -> dict[str, str]:
    kind = device.get("kind")
    device_type = device.get("display_type")
    if kind == "segment":
        device_type = "segment"
    elif device_type not in _TYPE_LABELS or device_type == "segment":
        device_type = _ROLE_TYPES.get(kind, "unknown")
    source = device.get("type_source")
    if source not in _TYPE_SOURCES:
        source = "configured" if kind in _ROLE_TYPES else "unknown"
    name = device.get("display_name") or device.get("hostname") or device.get("label")
    return {"name": str(name or _TYPE_LABELS[device_type]), "type": device_type,
            "source": source, "reason": str(device.get("type_reason") or _ROLE_REASONS.get(
                kind, "现有证据不足以可靠识别设备类别；可手动指定图标。"))}


# Preserve whether a row comes from a saved report, capture file or fictional demo.
def _report_nature(report: dict[str, Any]) -> str:
    if report.get("mode") == "demo":
        return ("历史报告 · " if report.get("historical") else "") + "演示数据（虚构）"
    if report.get("mode") == "pcap":
        return "历史抓包（文件内观察，非当前在线状态）"
    if report.get("historical"):
        return "历史报告（非当前在线状态）"
    return "生成时网络快照（非持续监控）"


@lru_cache(maxsize=1)
def _icon_definitions() -> str:
    """Embed bundled vector icons without importing Qt or fetching remote assets."""
    symbols = []
    root = resources.files("netscope").joinpath("assets", "icons")
    for device_type in _TYPE_LABELS:
        filename = ("network" if device_type == "segment" else device_type) + ".svg"
        try:
            icon = ElementTree.fromstring(root.joinpath(filename).read_text(encoding="utf-8"))
        except (OSError, ElementTree.ParseError) as exc:
            raise RuntimeError(f"拓扑图标资源缺失或损坏：assets/icons/{filename}") from exc
        for element in icon.iter():
            element.tag = element.tag.rsplit("}", 1)[-1]
        viewbox = icon.attrib.get("viewBox", "0 0 80 80")
        icon.tag, icon.attrib = "symbol", {"id": "jobs-icon-" + device_type, "viewBox": viewbox}
        symbols.append(ElementTree.tostring(icon, encoding="unicode"))
    return "".join(symbols)


def _csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formulas, including whitespace-prefixed formulas."""
    text = "" if value is None else str(value)
    if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def render_csv(report: dict[str, Any]) -> str:
    """Return CSV text with a UTF-8 BOM for Excel's default CSV opening path."""
    stream = io.StringIO(newline="")
    stream.write("\ufeff")
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow(CSV_HEADERS)
    for device in report.get("devices", []):
        display = _presentation(device)
        evidence = "; ".join(
            f"{item.get('source', '')}: {item.get('detail', '')}"
            for item in device.get("evidence", [])
            if isinstance(item, dict)
        )
        writer.writerow([
            _csv_cell(value) for value in (
                device.get("ip"), device.get("mac"), device.get("hostname"),
                device.get("kind"), device.get("status"), device.get("interface"),
                device.get("rtt_ms"), ",".join(map(str, device.get("open_ports") or [])),
                evidence, display["name"], display["type"], display["source"], display["reason"],
                report.get("generated_at"), _report_nature(report),
            )
        ])
    return stream.getvalue()


def _safe_json(report: Any) -> str:
    return (
        json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_html(report: dict[str, Any]) -> str:
    """Render a self-contained report that works directly from a local file."""
    presentation = {"types": _TYPE_LABELS, "sources": _TYPE_SOURCES,
                    "roles": _ROLE_TYPES, "reasons": _ROLE_REASONS,
                    "csv_headers": CSV_HEADERS}
    # Insert user-controlled JSON last so literal placeholder names remain data.
    template = _HTML.replace("__NETSCOPE_ICON_DEFS__", _icon_definitions())
    template = template.replace("__NETSCOPE_PRESENTATION__", _safe_json(presentation))
    return template.replace("__NETSCOPE_REPORT_DATA__", _safe_json(report))


def _atomic_text(path: Path, content: str) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def write_reports(report: dict[str, Any], output_dir: Path) -> dict[str, Path]:
    """Write human-readable HTML and machine-readable JSON/CSV side by side."""
    output_dir = Path(output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "html": output_dir / "topology.html",
        "json": output_dir / "network.json",
        "csv": output_dir / "devices.csv",
    }
    rendered = {
        "html": render_html(report),
        "json": json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        "csv": render_csv(report),
    }
    for name, path in paths.items():
        _atomic_text(path, rendered[name])
    return paths


_HTML = r'''<!doctype html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>JobsNetScoper · 网络拓扑报告</title>
<style>
:root{color-scheme:light;--bg:#f4f6f8;--panel:#fff;--soft:#f7f9fb;--ink:#182935;--muted:#647582;--border:#dde5e9;--line:#c6d3dc;--accent:#157c7a;--accent-soft:#e9f6f3;--blue:#2866a0;--blue-soft:#eaf2fa;--purple:#7650ad;--purple-soft:#f3edf9;--amber:#9a6718;--amber-soft:#fff6e5;--shadow:0 5px 22px #15304406;--grid:#dce5ea;--error:#bd4a4a;--node-shadow:#21344a0b}
html[data-theme="dark"]{color-scheme:dark;--bg:#101820;--panel:#16222c;--soft:#1b2934;--ink:#e7eff4;--muted:#9baebd;--border:#2d414e;--line:#48616f;--accent:#72d3c1;--accent-soft:#1e393a;--blue:#86b8f3;--blue-soft:#213647;--purple:#bc9ae5;--purple-soft:#342b46;--amber:#edc17d;--amber-soft:#3a3123;--shadow:0 5px 22px #00000016;--grid:#30424e;--error:#ec9292;--node-shadow:#00000020}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei","PingFang SC",Arial,sans-serif}button,input,select{font:inherit}button,select{cursor:pointer}button{color:var(--ink)}button:focus-visible,input:focus-visible,select:focus-visible,a:focus-visible{outline:3px solid var(--accent);outline-offset:3px}button:disabled{cursor:default;opacity:.45}button{border:1px solid var(--border);border-radius:9px;background:var(--panel);padding:8px 13px;line-height:1.3;white-space:nowrap}button:hover{background:var(--soft);border-color:var(--line)}button.primary{background:var(--accent);color:var(--panel);border-color:var(--accent)}html[data-theme="dark"] button.primary{color:#102a28}.muted{color:var(--muted)}.mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.93em}.shell{max-width:1600px;margin:auto;padding:0 32px 30px}.topbar{display:flex;align-items:center;justify-content:space-between;min-height:84px;gap:20px;border-bottom:1px solid var(--border)}.brand{display:flex;gap:11px;align-items:center;font-size:22px;font-weight:760;letter-spacing:-.6px}.brand-mark{display:grid;place-items:center;width:34px;height:34px;background:var(--accent);color:var(--panel);border-radius:10px}.brand-mark svg{width:23px;height:23px}.brand small{font-size:11px;font-weight:600;letter-spacing:1.4px;color:var(--muted);margin-left:10px}.top-actions,.actions,.toolbar{display:flex;align-items:center;gap:9px;flex-wrap:wrap}.local-pill{font-size:12px;color:var(--muted);margin-right:9px}.local-pill::before{content:"";display:inline-block;background:var(--accent);width:6px;height:6px;border-radius:50%;margin:0 7px 2px 0}.theme-control{display:flex;align-items:center;gap:7px;font-size:12px;color:var(--muted)}select{color:var(--ink);background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:7px 27px 7px 10px}.hero{display:flex;align-items:flex-end;justify-content:space-between;gap:24px;margin:31px 0 24px}.eyebrow{color:var(--accent);font-size:11px;font-weight:760;letter-spacing:1.6px;text-transform:uppercase;margin-bottom:8px}h1{font-size:30px;line-height:1.25;font-weight:730;letter-spacing:-1px;margin:0 0 9px}h2{font-size:16px;line-height:1.35;margin:0;font-weight:700}h3{font-size:14px;margin:0 0 14px}.subtitle{color:var(--muted);margin:0;font-size:13px}.meta{color:var(--muted);text-align:right;font-size:12px}.meta strong{font-weight:600;color:var(--ink)}.banner{border-radius:10px;padding:11px 15px;margin:0 0 20px;border:1px solid var(--border);font-size:13px;display:flex;gap:9px;align-items:baseline}.banner.demo{color:var(--amber);background:var(--amber-soft);border-color:var(--amber)}.banner[hidden]{display:none}.banner strong{white-space:nowrap}.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-bottom:23px}.stat{padding:17px 20px;background:var(--panel);border:1px solid var(--border);border-radius:12px;box-shadow:var(--shadow)}.stat-label{display:flex;align-items:center;justify-content:space-between;color:var(--muted);font-size:12px}.stat-icon{color:var(--accent);font-size:15px}.stat-value{font-size:30px;line-height:1.35;font-weight:720;letter-spacing:-.7px;margin-top:6px}.stat-note{font-size:11px;color:var(--muted);margin-top:3px}.main-grid{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:18px;align-items:start}.panel{background:var(--panel);border:1px solid var(--border);border-radius:13px;box-shadow:var(--shadow);overflow:hidden}.panel-header{padding:18px 20px;display:flex;align-items:center;justify-content:space-between;gap:12px;border-bottom:1px solid var(--border)}.panel-heading{display:flex;gap:10px;align-items:center}.tag{font-size:10px;color:var(--muted);padding:2px 7px;border:1px solid var(--border);border-radius:5px;letter-spacing:.3px}.panel-desc{font-size:12px;color:var(--muted);margin:4px 0 0}.graph-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 17px;border-bottom:1px solid var(--border);background:var(--soft)}.search-wrap{position:relative;flex:1;max-width:300px}.search-wrap span{position:absolute;left:11px;top:7px;color:var(--muted);font-size:17px}.search{width:100%;border:1px solid var(--border);border-radius:8px;background:var(--panel);padding:8px 12px 8px 34px;line-height:1.3;color:var(--ink);font-size:12px}.graph-toolbar button{padding:7px 10px;font-size:12px}.graph-wrap{position:relative;background-color:var(--panel);background-image:radial-gradient(var(--grid) .85px,transparent .85px);background-size:19px 19px;touch-action:none}.graph-wrap:active{cursor:grabbing}.graph-svg{display:block;width:100%;height:480px;user-select:none}.graph-notice{font-size:11px;color:var(--muted);padding:11px 20px;line-height:1.7;border-top:1px solid var(--border);background:var(--soft)}.legend{display:flex;flex-wrap:wrap;gap:9px 18px;padding:13px 20px;font-size:11px;color:var(--muted);border-top:1px solid var(--border)}.legend span{display:flex;align-items:center;gap:7px}.legend-line{display:inline-block;width:22px;height:0;border-top:2px solid var(--accent)}.legend-line.inferred{border-color:var(--line);border-top-style:dashed}.legend-line.configured{border-color:var(--blue)}.legend-line.advertised{border-color:var(--purple);border-top-style:dashed}.sidebar{display:grid;gap:16px}.side-content{padding:19px 19px 20px}.detail-empty{padding:14px 0 9px;font-size:12px;color:var(--muted)}.selected-title{font-size:20px;line-height:1.35;margin:0 0 4px;overflow-wrap:anywhere}.selected-kind{font-size:12px;color:var(--muted);margin-bottom:20px}.detail-list{display:grid;gap:13px;margin:0}.detail-list div{display:grid;grid-template-columns:67px minmax(0,1fr);gap:7px;font-size:12px}.detail-list dt{color:var(--muted)}.detail-list dd{margin:0;overflow-wrap:anywhere}.divider{height:1px;background:var(--border);margin:19px 0}.evidence-list{margin:0;padding:0;list-style:none}.evidence-list li{font-size:11px;line-height:1.75;padding:10px 0;border-bottom:1px solid var(--border);overflow-wrap:anywhere}.evidence-list li:first-child{padding-top:0}.evidence-list li:last-child{border-bottom:0;padding-bottom:0}.evidence-list strong{font-size:11px;font-weight:650;color:var(--accent);display:block;margin-bottom:3px}.evidence-list time{display:block;font-size:10px;color:var(--muted);margin-top:4px}.scope-card{background:var(--soft)}.scope-row{display:flex;gap:12px;align-items:baseline;justify-content:space-between;font-size:12px;padding:6px 0}.scope-row span:first-child{color:var(--muted)}.scope-row span:last-child{text-align:right;overflow-wrap:anywhere}.scope-note{font-size:11px;line-height:1.8;color:var(--muted);margin:12px 0 0}.table-section{margin-top:20px}.table-scroll{overflow:auto}.data-table{width:100%;border-collapse:collapse;text-align:left;white-space:nowrap;font-size:12px}.data-table th{background:var(--soft);padding:11px 18px;font-size:11px;font-weight:600;color:var(--muted);border-bottom:1px solid var(--border)}.data-table th button{border:0;border-radius:0;background:none;padding:0;color:inherit;font:inherit}.data-table td{padding:14px 18px;border-bottom:1px solid var(--border);vertical-align:middle;max-width:250px;overflow:hidden;text-overflow:ellipsis}.data-table tbody tr:last-child td{border-bottom:0}.data-table tbody tr[data-id]{cursor:pointer}.data-table tbody tr[data-id]:hover,.data-table tbody tr.selected{background:var(--accent-soft)}.data-table .primary-cell{font-weight:650}.device-dot{width:7px;height:7px;border-radius:50%;background:var(--line);display:inline-block;margin-right:8px}.device-dot.observed,.device-dot.responded,.device-dot.local{background:var(--accent)}.device-dot.configured{background:var(--blue)}.status{display:inline-block;font-size:10px;line-height:1.5;border:1px solid var(--border);border-radius:5px;padding:2px 6px;color:var(--muted);background:var(--soft)}.status.observed,.status.responded,.status.local{background:var(--accent-soft);color:var(--accent);border-color:transparent}.status.cached{background:var(--amber-soft);color:var(--amber);border-color:transparent}.status.configured{background:var(--blue-soft);color:var(--blue);border-color:transparent}.evidence-chip{font-size:10px;padding:2px 5px;margin-right:4px;background:var(--soft);border-radius:4px;color:var(--muted)}.table-footer{font-size:11px;color:var(--muted);padding:11px 18px;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:12px}.table-footer button{font-size:11px;padding:5px 9px}.empty-row{text-align:center;color:var(--muted);padding:24px!important}.warnings{margin-top:20px}.warnings summary{cursor:pointer;list-style:none;padding:15px 20px;font-size:12px;color:var(--muted)}.warnings summary::-webkit-details-marker{display:none}.warnings summary::before{content:"+";font-weight:bold;margin-right:10px;color:var(--amber)}.warnings[open] summary::before{content:"−"}.warnings ul{margin:0;padding:0 21px 18px 40px;color:var(--muted);font-size:12px}.warnings li{padding:4px 0;overflow-wrap:anywhere}.footer{display:flex;justify-content:space-between;gap:20px;color:var(--muted);font-size:10px;padding-top:24px}.footer .mono{font-size:10px}.pill-number{background:var(--soft);color:var(--muted);font-size:11px;border-radius:20px;padding:2px 8px;margin-left:7px}.flow-section[hidden]{display:none}.chart-empty{fill:var(--muted);font-size:16px}.graph-node{cursor:pointer}.graph-node:focus{outline:none}.graph-node:focus .node-card,.graph-node.selected .node-card{stroke:var(--accent);stroke-width:2.4}.graph-node .node-card{transition:stroke .1s}.graph-node:hover .node-card{stroke:var(--accent)}.graph-node.dimmed,.graph-edge.dimmed{opacity:.16}.node-title{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:12px;font-weight:650}.node-subtitle{font-size:10px}.edge-label{font-size:9px}.graph-node .node-title,.graph-node .node-subtitle,.graph-edge .edge-label{pointer-events:none}.selection-cue{font-size:10px;color:var(--muted)}.noscript{padding:20px;background:var(--amber-soft);color:var(--amber)}
.name-secondary{font-size:10px;color:var(--muted);margin-top:3px;white-space:normal;line-height:1.5}.type-badge{display:inline-block;font-size:10px;padding:1px 5px;border:1px solid var(--border);border-radius:5px;background:var(--soft);color:var(--muted);margin-top:3px}.type-badge.manual{color:var(--blue);background:var(--blue-soft);border-color:transparent}.type-badge.inferred,.type-badge.demo{color:var(--amber);background:var(--amber-soft);border-color:transparent}.table-device-name{font-weight:650}.device-icon{pointer-events:none}#detail{max-height:440px;overflow:auto;overscroll-behavior:contain}
@media(min-width:1350px){.graph-svg{height:535px}}
@media(max-width:1100px){.shell{padding:0 22px 25px}.main-grid{grid-template-columns:minmax(0,1fr) 270px}.stats{gap:10px}.stat{padding:16px}.graph-svg{height:460px}.data-table th,.data-table td{padding-left:14px;padding-right:14px}.brand small{display:none}}
@media(max-width:850px){.main-grid{grid-template-columns:1fr}.sidebar{grid-template-columns:1fr 1fr}.topbar{min-height:75px}.top-actions .local-pill{display:none}.hero{align-items:flex-start}.meta{display:none}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.graph-svg{height:480px}}
@media(max-width:550px){.shell{padding:0 13px 20px}.brand{font-size:19px}.topbar{gap:8px}.top-actions>button{display:none}.theme-control>span{display:none}.hero{margin-top:22px}h1{font-size:27px}.subtitle{font-size:12px}.sidebar{grid-template-columns:1fr}.stat{padding:13px}.stat-value{font-size:27px}.stat-note{font-size:10px}.panel-header{padding:15px}.graph-toolbar{flex-wrap:wrap;padding:10px}.search-wrap{max-width:none;flex-basis:100%}.graph-svg{height:440px}.legend{padding:11px 14px}.footer{display:block}.footer span{display:block;margin-bottom:5px}.banner{display:block}.banner strong{display:block}.table-footer{align-items:flex-start}.panel-header .selection-cue{display:none}}
@media print{.top-actions,.graph-toolbar,.actions,.table-footer button,.theme-control{display:none!important}.shell{padding:0;max-width:none}.main-grid{grid-template-columns:1fr 260px}.panel{break-inside:avoid;box-shadow:none}body{background:#fff}.graph-wrap{background-image:none}.graph-svg{height:430px}.table-scroll{overflow:visible}.data-table td{white-space:normal}.stats{grid-template-columns:repeat(4,1fr)}.table-section{break-inside:auto}}
</style>
</head>
<body>
<noscript><div class="noscript">此离线报告需要 JavaScript 显示拓扑。也可以直接打开同目录下的 network.json 或 devices.csv。</div></noscript>
<div class="shell">
<header class="topbar">
  <div class="brand"><span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M6 7l12 0M6 7l6 11M18 7l-6 11"/><circle cx="6" cy="7" r="3" fill="currentColor"/><circle cx="18" cy="7" r="3" fill="currentColor"/><circle cx="12" cy="18" r="3" fill="currentColor"/></svg></span>JobsNetScoper<small>NETWORK EXPLORER</small></div>
  <div class="top-actions"><span class="local-pill">离线报告 · 无外部请求</span><label class="theme-control"><span>外观</span><select id="theme" aria-label="选择报告外观"><option value="system">跟随系统</option><option value="light">白天</option><option value="dark">黑夜</option></select></label><button id="download-json">导出 JSON</button></div>
</header>
<main>
<section class="hero"><div><div class="eyebrow">LOCAL NETWORK / DISCOVERY</div><h1>看清你的局域网</h1><p class="subtitle" id="subtitle">设备、网段与通信证据，在一张图里。</p></div><div class="meta"><div id="generated-at"></div><div><strong id="mode-name"></strong><span id="duration"></span></div></div></section>
<div class="banner demo" id="demo-banner" hidden><strong>演示数据</strong><span>这份示例用于展示软件效果，不能代表你当前的网络。请在自己的电脑上运行探测。</span></div>
<div class="banner demo" id="pcap-banner" hidden><strong>历史抓包</strong><span>数据来自已有抓包文件；本机地址和网段来自你提供的参数，不代表当前网络在线状态。</span></div>
<div class="banner demo" id="history-banner" hidden><strong>历史报告</strong><span id="history-text"></span></div>
<div class="banner" id="partial-banner" hidden><strong>部分范围</strong><span id="partial-text"></span></div>
<section class="stats" aria-label="探测摘要">
 <div class="stat"><div class="stat-label">记录设备<span class="stat-icon">⌘</span></div><div class="stat-value" id="stat-devices">—</div><div class="stat-note">包含本机、配置与邻居记录</div></div>
 <div class="stat"><div class="stat-label"><span id="stat-observed-label">本次收到证据</span><span class="stat-icon">↗</span></div><div class="stat-value" id="stat-observed">—</div><div class="stat-note">探测响应或被动观察，不含本机</div></div>
 <div class="stat"><div class="stat-label">仅缓存 / 配置<span class="stat-icon">◷</span></div><div class="stat-value" id="stat-cached">—</div><div class="stat-note">未据此断定设备现在在线</div></div>
 <div class="stat"><div class="stat-label">已处理地址<span class="stat-icon">◎</span></div><div class="stat-value" id="stat-probed">—</div><div class="stat-note" id="stat-probed-note">仅探测选定网卡的本地网段</div></div>
</section>
<div class="main-grid">
 <section class="panel topology-panel">
  <header class="panel-header"><div><div class="panel-heading"><h2>网络拓扑</h2><span class="tag">逻辑视图</span></div><p class="panel-desc">连接表示已知关系；网段节点不代表真实交换机。</p></div><div class="actions"><button id="download-svg">导出 SVG</button></div></header>
  <div class="graph-toolbar"><label class="search-wrap"><span aria-hidden="true">⌕</span><input class="search" id="search" type="search" placeholder="搜索名称、类型、IP 或 MAC" aria-label="搜索设备"></label><label class="theme-control"><input type="checkbox" id="show-traffic" checked>通信连线</label><div class="toolbar"><button id="zoom-out" aria-label="缩小拓扑">−</button><button id="zoom-in" aria-label="放大拓扑">＋</button><button id="fit">适应画布</button></div></div>
  <div class="graph-wrap" id="graph-wrap"><svg class="graph-svg" id="graph" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="局域网逻辑拓扑，可点击节点查看证据"><defs id="device-icon-defs">__NETSCOPE_ICON_DEFS__</defs><g id="graph-content"></g></svg></div>
  <div class="legend"><span><i class="legend-line configured"></i>本机配置关系</span><span><i class="legend-line inferred"></i>网段归属推断</span><span><i class="legend-line"></i>实际通信观察</span><span><i class="legend-line advertised"></i>邻居协议通告</span></div>
  <div class="graph-notice" id="graph-notice">图标来源标为标注、推测或演示；未知设备不会按外观认定类别。点选查看依据，拖动平移，滚轮缩放。</div>
 </section>
 <aside class="sidebar">
  <section class="panel"><header class="panel-header"><h2>设备详情</h2><span class="selection-cue">点击节点查看</span></header><div class="side-content" id="detail"><p class="detail-empty">选择图中节点，查看地址、状态和发现依据。</p></div></section>
  <section class="panel scope-card"><div class="side-content"><h3>探测范围</h3><div id="scope-rows"></div><p class="scope-note">普通网卡仅能观察送达本机的流量与本链路广播。交换机端口、跨 VLAN 链路以及完整物理接线可能不可见。</p></div></section>
 </aside>
</div>
<section class="panel table-section"><header class="panel-header"><div class="panel-heading"><h2>设备清单</h2><span class="pill-number" id="device-count">0</span></div><div class="actions"><button id="download-csv">导出 CSV</button></div></header><div class="table-scroll"><table class="data-table" id="device-table"><thead><tr><th><button data-sort="ip">IP 地址 ↕</button></th><th><button data-sort="display_name">显示名称 ↕</button></th><th><button data-sort="display_type">类型 / 来源 ↕</button></th><th>MAC 地址</th><th><button data-sort="status">状态 ↕</button></th><th><button data-sort="rtt_ms">ICMP RTT ↕</button></th><th>发现依据</th></tr></thead><tbody id="device-body"></tbody></table></div><div class="table-footer"><span id="table-count"></span><div class="toolbar"><button id="page-prev">上一页</button><span id="page-number"></span><button id="page-next">下一页</button></div></div></section>
<section class="panel table-section flow-section" id="flow-section" hidden><header class="panel-header"><div><h2>观察到的通信</h2><p class="panel-desc">通信记录反映数据包经过本机网卡，不表示两端直接连接。</p></div><span class="tag" id="flow-count"></span></header><div class="table-scroll"><table class="data-table"><thead><tr><th>源地址</th><th>目的地址</th><th>协议</th><th>数据包</th><th>字节</th></tr></thead><tbody id="flow-body"></tbody></table></div><div class="table-footer" id="flow-note"></div></section>
<details class="panel warnings" id="warnings"><summary id="warnings-title">检测提示与可见性限制</summary><ul id="warnings-list"></ul></details>
</main>
<footer class="footer"><span id="footer-brand">JobsNetScoper · 本地网络发现</span><span>报告为生成时的快照；设备状态可能随后变化。</span></footer>
</div>
<script type="application/json" id="presentation-data">__NETSCOPE_PRESENTATION__</script>
<script type="application/json" id="report-data">__NETSCOPE_REPORT_DATA__</script>
<script>
"use strict";
(() => {
  const report = JSON.parse(document.getElementById("report-data").textContent);
  const presentationConfig = JSON.parse(document.getElementById("presentation-data").textContent);
  const $ = id => document.getElementById(id);
  const S = value => value === null || value === undefined || value === "" ? "—" : String(value);
  const list = value => Array.isArray(value) ? value : [];
  const devices = list(report.devices), nodes = list(report.nodes), edges = list(report.edges);
  const scope = report.scope || {};
  const typeLabels=presentationConfig.types,typeSources=presentationConfig.sources;
  const knownTypes=new Set(Object.keys(typeLabels)),knownSources=new Set(Object.keys(typeSources));
  const sourceShort={manual:"标注",demo:"演示",inferred:"推测",configured:"角色",unknown:"未知"};
  const historical=report.historical===true||report.mode==="pcap";
  function presentation(d){let type=d.display_type;if(d.kind==="segment")type="segment";else if(!knownTypes.has(type)||type==="segment")type=presentationConfig.roles[d.kind]||"unknown";const source=knownSources.has(d.type_source)?d.type_source:(Object.prototype.hasOwnProperty.call(presentationConfig.roles,d.kind)?"configured":"unknown");return {name:String(d.display_name||d.hostname||d.label||typeLabels[type]),type,source,reason:String(d.type_reason||presentationConfig.reasons[d.kind]||"现有证据不足以可靠识别设备类别；可手动指定图标。")};}
  function reportNature(){if(report.mode==="demo")return(report.historical?"历史报告 · ":"")+"演示数据（虚构）";if(report.mode==="pcap")return"历史抓包（文件内观察，非当前在线状态）";return report.historical?"历史报告（非当前在线状态）":"生成时网络快照（非持续监控）";}
  const kindLabels = {local:"本机",gateway:"默认网关",device:"局域网设备",neighbor:"协议通告邻居",segment:"逻辑网段"};
  const statusLabels = {local:"本机",responded:"本次响应",observed:"本次观察",cached:"邻居缓存",configured:"配置记录",unverified:"未验证"};
  const sourceLabels = {icmp:"ICMP",arp:"ARP","arp-cache":"邻居缓存","neighbor-cache":"邻居缓存","tcp-connect":"TCP",lldp:"LLDP","ip-source":"IP 发送者","local-config":"本机配置","default-route":"默认路由","route-table":"路由表","Get-NetNeighbor":"邻居缓存","ip-neigh":"邻居缓存","arp -an":"邻居缓存","/proc/net/arp":"邻居缓存","user-provided-context":"用户提供","tcp-rejected":"TCP 拒绝响应",route:"路由表",cache:"邻居缓存",config:"本机配置"};
  const confidenceLabels = {observed:"实际观察",configured:"系统配置",cached:"缓存记录",inferred:"推断关系"};
  let selected = null, query = "", sortKey = "ip", sortDirection = 1, page = 0, showTraffic = true;
  const PAGE_SIZE = 50;
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  let chosenTheme = "system";
  try {const saved = localStorage.getItem("netscope-theme"); if(["system","light","dark"].includes(saved)) chosenTheme=saved;} catch (_) {}
  const applyTheme = () => {document.documentElement.dataset.theme = chosenTheme === "system" ? (media.matches ? "dark" : "light") : chosenTheme; if (positions.size) drawGraph();};
  $("theme").value=chosenTheme;
  $("theme").addEventListener("change", () => {chosenTheme=$("theme").value;try{localStorage.setItem("netscope-theme",chosenTheme);}catch(_){}applyTheme();});
  const followSystem = () => {if(chosenTheme==="system")applyTheme();};
  if(media.addEventListener)media.addEventListener("change",followSystem);else if(media.addListener)media.addListener(followSystem);
  const number = value => Number.isFinite(Number(value)) ? Number(value).toLocaleString("zh-CN") : "—";
  function stamp(value){if(!value)return "时间未记录";const date=new Date(value);return Number.isNaN(date.getTime())?String(value):date.toLocaleString("zh-CN",{hour12:false});}
  $("generated-at").textContent="报告生成："+stamp(report.generated_at);
  $("mode-name").textContent=({scan:"主动发现",observe:"配置与缓存观察",sniff:"被动嗅探",combined:"发现 + 嗅探",demo:"演示模式",pcap:"离线抓包分析"})[report.mode] || S(report.mode);
  $("duration").textContent=Number.isFinite(report.duration_s)?" · "+Number(report.duration_s).toFixed(1)+" 秒":"";
  $("subtitle").textContent=[scope.interface,scope.cidr].filter(Boolean).join("  /  ") || "设备、网段与通信证据，在一张图里。";
  $("demo-banner").hidden=report.mode!=="demo";
  $("pcap-banner").hidden=report.mode!=="pcap";
  $("history-banner").hidden=!report.historical||report.mode==="pcap";
  $("history-text").textContent="原报告生成于 "+stamp(report.generated_at)+"。保留当时证据与标注，不能代表当前在线状态。";
  if(historical){Object.assign(statusLabels,{local:"当时本机",responded:"当时响应",observed:"当时观察",cached:"历史缓存",configured:"历史配置"});$("stat-observed-label").textContent="报告内已有证据";}
  if(report.mode==="pcap"){kindLabels.local="抓包时本机（用户提供）";statusLabels.local="分析基点";statusLabels.observed="文件内观察";}
  if(scope.partial || Number(scope.omitted_hosts)>0){$("partial-banner").hidden=false;$("partial-text").textContent="本次范围为 "+S(scope.cidr)+"；"+(Number(scope.omitted_hosts)>0?number(scope.omitted_hosts)+" 个地址未探测。":"结果未覆盖完整请求范围。")+"请结合下方提示判断覆盖情况。";}
  $("stat-devices").textContent=number(devices.length);
  $("stat-observed").textContent=number(devices.filter(d=>d.kind!=="local"&&["responded","observed"].includes(d.status)).length);
  $("stat-cached").textContent=number(devices.filter(d=>d.kind!=="local"&&!["responded","observed","local"].includes(d.status)).length);
  $("stat-probed").textContent=number(scope.probed_hosts ?? 0);
  if(["sniff","pcap"].includes(report.mode))$("stat-probed-note").textContent="被动模式不发送发现探测报文";
  else if(report.mode==="observe")$("stat-probed-note").textContent="仅读取本机配置与邻居缓存";
  $("footer-brand").textContent=S((report.tool||{}).name||"JobsNetScoper")+" "+S((report.tool||{}).version||"")+" · 本地网络发现";
  const el = (tag,cls,text) => {const item=document.createElement(tag);if(cls)item.className=cls;if(text!==undefined)item.textContent=text;return item;};
  [["网卡",scope.interface],["本机地址",scope.source_ip],["选定网段",scope.cidr],["默认网关",scope.gateway],["请求地址",scope.requested_hosts],["已处理",scope.probed_hosts],["报告生成",stamp(report.generated_at)],["数据性质",reportNature()]].forEach(([label,value])=>{const row=el("div","scope-row");row.append(el("span","",label),el("span","mono",S(value)));$("scope-rows").append(row);});
  const warnings=list(report.warnings);
  warnings.forEach(value=>$("warnings-list").append(el("li","",String(value))));
  if(!warnings.length)$("warnings-list").append(el("li","","未收到额外错误或警告。邻居缓存与网段归属本身不能证明物理接线，设备不响应也不等于离线。"));
  $("warnings-title").textContent="检测提示与可见性限制"+(warnings.length?" · "+warnings.length+" 条":"");

  const graph=$("graph"), group=$("graph-content");
  const NS="http://www.w3.org/2000/svg";
  const svgEl=(tag,attrs,text)=>{const item=document.createElementNS(NS,tag);Object.entries(attrs||{}).forEach(([key,value])=>item.setAttribute(key,String(value)));if(text!==undefined)item.textContent=String(text);return item;};
  const css=name=>getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const deviceById=new Map(devices.map(d=>[String(d.id||("host:"+d.ip)),d]));
  const byId=new Map(nodes.filter(n=>n&&n.id).map(n=>[String(n.id),{...(deviceById.get(String(n.id))||{}),...n}]));
  if(!byId.size)devices.forEach(d=>byId.set(String(d.id||("host:"+d.ip)),d));
  const positions=new Map();
  let fullView={x:0,y:0,w:1000,h:530},view={...fullView};
  const CARD_W=218,CARD_H=82;
  const graphLimit=300;
  let hiddenNodes=0;
  function makeLayout(){
    positions.clear();
    const all=[...byId.values()];
    const special=all.filter(n=>["local","gateway","segment","neighbor"].includes(n.kind));
    const ordinary=all.filter(n=>!["local","gateway","segment","neighbor"].includes(n.kind));
    const permitted=[...special.slice(0,graphLimit),...ordinary.slice(0,Math.max(0,graphLimit-special.length))];
    hiddenNodes=Math.max(0,all.length-permitted.length);
    const locals=permitted.filter(n=>n.kind==="local"),gateways=permitted.filter(n=>n.kind==="gateway"),segments=permitted.filter(n=>n.kind==="segment"),neighbors=permitted.filter(n=>n.kind==="neighbor"),clients=permitted.filter(n=>!["local","gateway","segment","neighbor"].includes(n.kind));
    const cols=Math.min(5,Math.max(2,Math.ceil(Math.sqrt(clients.length||1))));
    const width=Math.max(1050,cols*252+80,Math.min(5,special.length)*250);
    const row=(items,y,spread=250)=>{items.forEach((n,index)=>{const r=Math.floor(index/5),c=index%5;const inRow=Math.min(5,items.length-r*5);positions.set(String(n.id||("host:"+n.ip)),{x:width/2+(c-(inRow-1)/2)*spread,y:y+r*112});});return Math.ceil(items.length/5)*112;};
    let head=0;
    head=row([...gateways,...locals,...neighbors],95);
    const segmentY=Math.max(255,head+140);
    const segmentHeight=row(segments,segmentY,260);
    const clientY=segments.length?segmentY+Math.max(145,segmentHeight+55):Math.max(250,head+130);
    clients.forEach((n,index)=>{const r=Math.floor(index/cols),c=index%cols;const count=Math.min(cols,clients.length-r*cols);positions.set(String(n.id||("host:"+n.ip)),{x:width/2+(c-(count-1)/2)*252,y:clientY+r*112});});
    const height=Math.max(480,...[...positions.values()].map(p=>p.y+80));
    fullView={x:0,y:0,w:width,h:height};
    view={...fullView};
    updateView();
    if(hiddenNodes)$("graph-notice").textContent="为保持画布可读，仅绘制前 "+graphLimit+" 个节点，另有 "+hiddenNodes+" 个未绘制；完整数据见设备清单及 JSON。拖动平移，滚轮缩放。";
  }
  function updateView(){graph.setAttribute("viewBox",[view.x,view.y,view.w,view.h].join(" "));}
  function matches(n){if(!query)return true;const d=deviceById.get(String(n.id))||{},display=presentation({...d,...n});return [n.ip,n.mac,n.label,n.hostname,d.hostname,display.name,display.type,typeLabels[display.type],typeSources[display.source],kindLabels[n.kind],statusLabels[n.status]].filter(Boolean).join(" ").toLowerCase().includes(query);}
  function shortText(value,limit=21){let result="",width=0;for(const char of String(value)){width+=char.charCodeAt(0)>255?2:1;if(width>limit){result+="…";break;}result+=char;}return result;}
  function pathFor(a,b){const downward=b.y>=a.y;const ay=a.y+(downward?CARD_H/2:-CARD_H/2),by=b.y+(downward?-CARD_H/2:CARD_H/2);if(Math.abs(a.y-b.y)<40)return `M ${a.x+(b.x>a.x?CARD_W/2:-CARD_W/2)} ${a.y} L ${b.x+(b.x>a.x?-CARD_W/2:CARD_W/2)} ${b.y}`;const mid=(ay+by)/2;return `M ${a.x} ${ay} C ${a.x} ${mid}, ${b.x} ${mid}, ${b.x} ${by}`;}
  function drawGraph(){
    group.replaceChildren();
    const colors={ink:css("--ink"),muted:css("--muted"),panel:css("--panel"),border:css("--border"),line:css("--line"),accent:css("--accent"),blue:css("--blue"),purple:css("--purple"),soft:css("--soft"),accentSoft:css("--accent-soft"),blueSoft:css("--blue-soft"),purpleSoft:css("--purple-soft")};
    if(!positions.size){group.append(svgEl("text",{x:450,y:230,"text-anchor":"middle",fill:colors.muted,"font-size":16},"没有可绘制的节点，请检查探测提示。"));return;}
    const edgeGroup=svgEl("g",{"data-layer":"edges"});
    edges.forEach(edge=>{
      if(edge.kind==="observed-traffic"&&!showTraffic)return;
      const a=positions.get(String(edge.source)),b=positions.get(String(edge.target));if(!a||!b)return;
      const advertised=edge.kind==="lldp-advertisement",observed=edge.kind==="observed-traffic",configured=edge.confidence==="configured";
      const stroke=advertised?colors.purple:observed?colors.accent:configured?colors.blue:colors.line;
      const e=svgEl("g",{class:"graph-edge"+((query&&!matches(byId.get(String(edge.source))||{})&&!matches(byId.get(String(edge.target))||{}))?" dimmed":"")});
      e.append(svgEl("path",{d:pathFor(a,b),fill:"none",stroke,"stroke-width":observed?2:1.5,"stroke-dasharray":advertised?"4 4":(!configured&&!observed?"5 5":"none")}));
      e.append(svgEl("title",{},S(edge.label)+" · "+(confidenceLabels[edge.confidence]||S(edge.confidence))));
      if(edge.kind!=="subnet-membership"&&positions.size<=30){const x=(a.x+b.x)/2,y=(a.y+b.y)/2-7;const label=(edge.kind==="lldp-advertisement"?"LLDP 通告":edge.kind==="default-route"?"默认路由":edge.kind==="observed-traffic"?"通信观察":String(edge.label||"")).slice(0,22);const w=label.length*8+14;e.append(svgEl("rect",{x:x-w/2,y:y-10,width:w,height:16,rx:4,fill:colors.panel}));e.append(svgEl("text",{x,y:y+1,"text-anchor":"middle",fill:stroke,"font-size":9,class:"edge-label"},label));}
      edgeGroup.append(e);
    });
    group.append(edgeGroup);
    positions.forEach((pos,id)=>{
      const n=byId.get(id)||{},isSegment=n.kind==="segment",isLocal=n.kind==="local",isGateway=n.kind==="gateway",isNeighbor=n.kind==="neighbor";
      const display=presentation(n);
      const tone=isLocal?colors.accent:isGateway?colors.blue:isNeighbor?colors.purple:colors.muted;
      const fill=isLocal?colors.accentSoft:isGateway?colors.blueSoft:isNeighbor?colors.purpleSoft:colors.panel;
      const g=svgEl("g",{transform:`translate(${pos.x-CARD_W/2} ${pos.y-CARD_H/2})`,class:"graph-node"+(selected===id?" selected":"")+(!matches(n)?" dimmed":""),tabindex:0,role:"button","aria-label":display.name+"，"+typeLabels[display.type]+"，"+typeSources[display.source],"data-id":id,"data-device-type":display.type});
      g.append(svgEl("rect",{class:"node-card",x:0,y:0,width:CARD_W,height:CARD_H,rx:11,fill,stroke:selected===id?colors.accent:colors.border,"stroke-width":selected===id?2.4:1.3,"stroke-dasharray":isSegment?"4 3":"none"}));
      g.append(svgEl("use",{href:"#jobs-icon-"+display.type,x:8,y:16,width:45,height:45,class:"device-icon"}));
      const cidrMatch=String(n.label||"").match(/\b\d{1,3}(?:\.\d{1,3}){3}\/\d{1,2}\b/);
      const primary=isSegment?"逻辑网段":display.name;
      const address=isSegment?((cidrMatch&&cidrMatch[0])||scope.cidr||""):(n.ip||(isNeighbor?"LLDP · 未验证直连":"地址未记录"));
      const qualifier=isSegment?"按网段分组 · 非交换机":display.source==="unknown"?"未知设备 · 可手动标注":sourceShort[display.source]+" · "+typeLabels[display.type];
      g.append(svgEl("text",{class:"node-title",x:60,y:26,fill:colors.ink,"font-family":"-apple-system,BlinkMacSystemFont,Segoe UI,Microsoft YaHei,sans-serif","font-size":12,"font-weight":650},shortText(primary)));
      g.append(svgEl("text",{class:"node-subtitle",x:60,y:44,fill:colors.muted,"font-family":"ui-monospace,SFMono-Regular,Consolas,monospace","font-size":10},shortText(address,25)));
      g.append(svgEl("text",{class:"node-subtitle",x:60,y:63,fill:tone,"font-size":10},shortText(qualifier,27)));
      g.append(svgEl("title",{},display.name+"\n"+address+"\n"+typeLabels[display.type]+" · "+typeSources[display.source]+"\n"+display.reason));
      g.addEventListener("click",event=>{event.stopPropagation();selectNode(id);});
      g.addEventListener("keydown",event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();selectNode(id);}});
      group.append(g);
    });
  }
  function selectNode(id){
    selected=id;drawGraph();
    const n=byId.get(id)||deviceById.get(id)||{},d=deviceById.get(id)||n;
    const display=presentation({...n,...d});
    const box=$("detail");box.replaceChildren();
    box.append(el("h3","selected-title",display.name),el("div","selected-kind",S(d.ip||n.ip)+(n.kind==="segment"?"":" · "+(kindLabels[n.kind]||kindLabels[d.kind]||"设备"))));
    const details=el("dl","detail-list");
    const rows=n.kind==="segment"?[["类型","逻辑网段"],["含义","按网络前缀组织设备，不表示交换机或网线"]]:[["显示名称",display.name],["原主机名",d.hostname||n.hostname],["图标类别",typeLabels[display.type]],["类型来源",typeSources[display.source]],["类型说明",display.reason],["MAC",d.mac||n.mac],["状态",statusLabels[d.status]||d.status],["网卡",d.interface||scope.interface],["ICMP RTT",Number.isFinite(d.rtt_ms)?d.rtt_ms.toFixed(2)+" ms":null],["TCP 端口",list(d.open_ports).length?d.open_ports.join(", "):"未探测或未发现开放端口"],["最近证据",d.last_seen?stamp(d.last_seen):null],["MAC 冲突",list(d.mac_conflicts).length?d.mac_conflicts.join(" / "):null]];
    rows.forEach(([name,value])=>{const row=el("div");row.append(el("dt","",name),el("dd",["MAC","ICMP RTT"].includes(name)?"mono":"",S(value)));details.append(row);});box.append(details,el("div","divider"),el("h3","","发现依据"));
    const evidence=list(d.evidence||n.evidence);const ul=el("ul","evidence-list");
    evidence.forEach(item=>{const li=el("li");if(typeof item!=="object"||item===null){li.textContent=String(item);}else{li.append(el("strong","",(sourceLabels[item.source]||S(item.source))+" · "+(item.source==="user-provided-context"?"分析上下文":confidenceLabels[item.confidence]||S(item.confidence))),el("span","",S(item.detail)));if(item.timestamp)li.append(el("time","",stamp(item.timestamp)));}ul.append(li);});
    if(!evidence.length)ul.append(el("li","",n.kind==="segment"?"根据本机地址与掩码建立网段视图。":"未附加详细证据；不能仅凭该节点推断设备在线或物理直连。"));box.append(ul);
    document.querySelectorAll("#device-body tr[data-id]").forEach(row=>row.classList.toggle("selected",row.dataset.id===id));
  }
  function zoom(factor,cx=view.x+view.w/2,cy=view.y+view.h/2){const nextWidth=Math.min(fullView.w*3,Math.max(fullView.w/15,view.w*factor)),ratio=nextWidth/view.w;view={x:cx+(view.x-cx)*ratio,y:cy+(view.y-cy)*ratio,w:nextWidth,h:view.h*ratio};updateView();}
  $("show-traffic").addEventListener("change",()=>{showTraffic=$("show-traffic").checked;drawGraph();});
  $("zoom-in").addEventListener("click",()=>zoom(.8));$("zoom-out").addEventListener("click",()=>zoom(1.25));$("fit").addEventListener("click",()=>{view={...fullView};updateView();});
  graph.addEventListener("wheel",event=>{event.preventDefault();const point=graph.createSVGPoint();point.x=event.clientX;point.y=event.clientY;const matrix=graph.getScreenCTM();if(matrix){const p=point.matrixTransform(matrix.inverse());zoom(event.deltaY>0?1.12:1/1.12,p.x,p.y);}},{passive:false});
  let drag=null;
  graph.addEventListener("pointerdown",event=>{if(event.target.closest(".graph-node"))return;const matrix=graph.getScreenCTM();if(!matrix)return;drag={x:event.clientX,y:event.clientY,view:{...view},scale:matrix.a};graph.setPointerCapture(event.pointerId);});
  graph.addEventListener("pointermove",event=>{if(!drag)return;view.x=drag.view.x-(event.clientX-drag.x)/drag.scale;view.y=drag.view.y-(event.clientY-drag.y)/drag.scale;updateView();});
  const stopDrag=()=>{drag=null;};graph.addEventListener("pointerup",stopDrag);graph.addEventListener("pointercancel",stopDrag);
  $("search").addEventListener("input",()=>{query=$("search").value.toLowerCase().trim();page=0;renderTable();drawGraph();});
  function ipNumber(ip){const parts=String(ip||"").split(".");return parts.length===4&&parts.every(p=>/^\d+$/.test(p))?parts.reduce((n,p)=>n*256+Number(p),0):null;}
  function renderTable(){
    let items=devices.filter(d=>matches({...d,label:d.hostname}));
    items.sort((a,b)=>{let av=a[sortKey],bv=b[sortKey];if(sortKey==="display_name"){av=presentation(a).name;bv=presentation(b).name;}if(sortKey==="display_type"){av=presentation(a).type;bv=presentation(b).type;}if(sortKey==="ip"){const ai=ipNumber(av),bi=ipNumber(bv);if(ai!==null&&bi!==null)return(ai-bi)*sortDirection;}if(sortKey==="rtt_ms")return((Number.isFinite(av)?av:Infinity)-(Number.isFinite(bv)?bv:Infinity))*sortDirection;return String(av||"").localeCompare(String(bv||""),"zh-CN",{numeric:true})*sortDirection;});
    const totalPages=Math.max(1,Math.ceil(items.length/PAGE_SIZE));page=Math.min(page,totalPages-1);const body=$("device-body");body.replaceChildren();
    items.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE).forEach(d=>{const display=presentation(d),row=el("tr",selected===String(d.id)?"selected":"");row.dataset.id=String(d.id||("host:"+d.ip));row.tabIndex=0;row.addEventListener("click",()=>selectNode(row.dataset.id));row.addEventListener("keydown",event=>{if(event.key==="Enter")selectNode(row.dataset.id);});const ip=el("td","mono primary-cell");ip.append(el("span","device-dot "+String(d.status||"")),document.createTextNode(S(d.ip)));const label=el("td");label.append(el("div","table-device-name",display.name));if(d.hostname&&d.hostname!==display.name)label.append(el("div","name-secondary","原名："+d.hostname));label.title=display.name+(d.hostname?"\n原主机名："+d.hostname:"");const type=el("td");type.append(el("div","",typeLabels[display.type]),el("span","type-badge "+display.source,typeSources[display.source]));type.title=display.reason;const mac=el("td","mono",S(d.mac));const status=el("td");status.append(el("span","status "+String(d.status||""),statusLabels[d.status]||S(d.status)));const rtt=el("td","mono",Number.isFinite(d.rtt_ms)?d.rtt_ms.toFixed(1)+" ms":"—");const evidence=el("td");const sources=[...new Set(list(d.evidence).map(item=>item&&item.source).filter(Boolean))];sources.slice(0,3).forEach(source=>evidence.append(el("span","evidence-chip",sourceLabels[source]||source)));if(sources.length>3)evidence.append(el("span","evidence-chip","+"+(sources.length-3)));if(!sources.length)evidence.textContent="—";row.append(ip,label,type,mac,status,rtt,evidence);body.append(row);});
    if(!items.length){const row=el("tr"),cell=el("td","empty-row",query?"没有匹配的设备。":"暂未发现设备；请检查网卡与检测提示。");cell.colSpan=7;row.append(cell);body.append(row);}
    $("device-count").textContent=String(devices.length);$("table-count").textContent=(query?"匹配 "+items.length+" / ":"共 ")+devices.length+" 条地址记录 · 每页 "+PAGE_SIZE+" 条";$("page-number").textContent=(page+1)+" / "+totalPages;$("page-prev").disabled=page===0;$("page-next").disabled=page>=totalPages-1;
  }
  document.querySelectorAll("[data-sort]").forEach(button=>button.addEventListener("click",()=>{if(sortKey===button.dataset.sort)sortDirection*=-1;else{sortKey=button.dataset.sort;sortDirection=1;}page=0;renderTable();}));
  $("page-prev").addEventListener("click",()=>{if(page>0){page--;renderTable();}});$("page-next").addEventListener("click",()=>{page++;renderTable();});
  const flows=list(report.flows);
  if(flows.length){$("flow-section").hidden=false;$("flow-count").textContent=number(flows.length)+" 条聚合记录";const sorted=[...flows].sort((a,b)=>(Number(b.packets)||0)-(Number(a.packets)||0));sorted.slice(0,100).forEach(f=>{const row=el("tr");[f.source,f.target,f.protocol,number(f.packets),number(f.bytes)].forEach(value=>row.append(el("td","mono",S(value))));$("flow-body").append(row);});$("flow-note").textContent=flows.length>100?"按包数显示前 100 条；全部记录包含在 JSON 中。":"按包数排序；仅记录通信元数据，不包含应用层内容。";}
  function download(content,type,filename){const blob=new Blob([content],{type});const url=URL.createObjectURL(blob),link=document.createElement("a");link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);}
  $("download-json").addEventListener("click",()=>download(JSON.stringify(report,null,2)+"\n","application/json;charset=utf-8","network.json"));
  function csvCell(value){let text=value===null||value===undefined?"":String(value);if(/^[\t\r\n]/.test(text)||/^\s*[=+\-@]/.test(text))text="'"+text;return '"'+text.replace(/"/g,'""')+'"';}
  $("download-csv").addEventListener("click",()=>{const rows=[presentationConfig.csv_headers,...devices.map(d=>{const display=presentation(d);return[d.ip,d.mac,d.hostname,d.kind,d.status,d.interface,d.rtt_ms,list(d.open_ports).join(","),list(d.evidence).filter(e=>e&&typeof e==="object").map(e=>String(e.source||"")+": "+String(e.detail||"")).join("; "),display.name,display.type,display.source,display.reason,report.generated_at,reportNature()];})];download("\ufeff"+rows.map(row=>row.map(csvCell).join(",")).join("\r\n")+"\r\n","text/csv;charset=utf-8","devices.csv");});
  $("download-svg").addEventListener("click",()=>{const copy=graph.cloneNode(true);copy.setAttribute("xmlns",NS);copy.setAttribute("viewBox",[fullView.x,fullView.y-58,fullView.w,fullView.h+130].join(" "));copy.setAttribute("width",fullView.w);copy.setAttribute("height",fullView.h+130);copy.removeAttribute("class");copy.querySelectorAll("[tabindex]").forEach(n=>n.removeAttribute("tabindex"));copy.querySelectorAll(".dimmed").forEach(n=>n.classList.remove("dimmed"));copy.setAttribute("style","font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','Microsoft YaHei',sans-serif");const background=svgEl("rect",{x:fullView.x,y:fullView.y-58,width:fullView.w,height:fullView.h+130,fill:css("--panel")});copy.prepend(background);copy.append(svgEl("text",{x:26,y:fullView.y-25,fill:css("--ink"),"font-size":17,"font-weight":650},"JobsNetScoper · 局域网逻辑拓扑"+(report.mode==="demo"?" · 演示数据":"")+(historical?" · 历史记录":"")),svgEl("text",{x:26,y:fullView.h+23,fill:css("--muted"),"font-size":11},"报告生成："+stamp(report.generated_at)+" · "+reportNature()),svgEl("text",{x:26,y:fullView.h+44,fill:css("--muted"),"font-size":11},"网段不是交换机；虚线为网段归属推断 / 邻居通告。图标可能来自用户标注或名称推测。"+(hiddenNodes?"仅显示前 "+graphLimit+" 个节点。":"")));download('<?xml version="1.0" encoding="UTF-8"?>\n'+new XMLSerializer().serializeToString(copy),"image/svg+xml;charset=utf-8","topology.svg");});
  makeLayout();applyTheme();renderTable();
  const initial=[...byId.values()].find(n=>n.kind==="local")||[...byId.values()][0];
  if(initial)selectNode(String(initial.id||("host:"+initial.ip)));
})();
</script>
</body>
</html>
'''
