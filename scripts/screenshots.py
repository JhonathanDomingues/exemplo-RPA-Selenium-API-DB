"""Gera as imagens do README a partir de uma execução real.

Pré-requisitos: a API rodando (API_URL) e populada pelo robô; e, para o GIF,
os screenshots que o próprio robô salvou em RPA_RECORD_DIR durante a coleta.

    API_URL=http://localhost:8000 RPA_RECORD_DIR=docs/rpa-frames python scripts/screenshots.py

Saídas em docs/:
    swagger.png  Swagger UI com GET /books expandido e uma resposta real
    stats.png    resposta formatada de GET /stats
    rpa.gif      o robô navegando (montado com Pillow a partir dos screenshots dele)

Requer: playwright (com Chromium) e pillow.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
API_URL = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
FRAMES = Path(os.environ.get("RPA_RECORD_DIR", DOCS / "rpa-frames"))
MAX_FRAMES = int(os.environ.get("GIF_MAX_FRAMES", "24"))


def get_json(path: str) -> dict:
    with urllib.request.urlopen(API_URL + path, timeout=10) as r:
        return json.load(r)


def swagger(page) -> None:
    page.set_viewport_size({"width": 1280, "height": 1000})
    page.goto(f"{API_URL}/docs", wait_until="networkidle")
    op = page.locator(".opblock-get", has=page.locator(".opblock-summary-path[data-path='/books']")).first
    op.locator(".opblock-summary").click()
    op.get_by_role("button", name="Try it out").click()
    op.locator("input[placeholder='categoria']").fill("Travel")
    op.locator("input[placeholder='page_size']").fill("3")
    op.get_by_role("button", name="Execute").click()
    op.locator(".responses-wrapper .live-responses-table .response-col_status").first.wait_for()
    page.wait_for_timeout(400)
    # Esconde a lista de parâmetros e as respostas documentadas para que a imagem mostre
    # o essencial: a rota, o curl gerado, a URL com os filtros e a resposta real do servidor.
    page.add_style_tag(
        content=".parameters-container, table.responses-table:not(.live-responses-table),"
        " .responses-wrapper .opblock-section-header ~ .responses-inner > div > h4 { display: none !important; }"
        " .highlight-code > .microlight { max-height: 420px !important; }"
    )
    page.wait_for_timeout(200)
    op.screenshot(path=str(DOCS / "swagger.png"))
    # Também uma visão geral dos endpoints (tags e rotas).
    page.goto(f"{API_URL}/docs", wait_until="networkidle")
    page.screenshot(path=str(DOCS / "swagger-overview.png"), full_page=False)


def highlight_json(data) -> str:
    raw = html.escape(json.dumps(data, indent=2, ensure_ascii=False))
    raw = re.sub(r"(&quot;[^&]*?&quot;)(\s*:)", r'<span class="k">\1</span>\2', raw)
    raw = re.sub(r":\s(&quot;.*?&quot;)", r': <span class="s">\1</span>', raw)
    raw = re.sub(r"(?<=[:\[,\s])(-?\d+(?:\.\d+)?)(?=[,\n\]])", r'<span class="n">\1</span>', raw)
    raw = re.sub(r"\b(null|true|false)\b", r'<span class="b">\1</span>', raw)
    return raw


def stats(page) -> None:
    data = get_json("/stats")
    doc = f"""<!doctype html><meta charset="utf-8"><style>
    body {{ margin:0; background:#0d1117; font:15px/1.45 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; color:#c9d1d9; }}
    .bar {{ background:#161b22; padding:10px 18px; border-bottom:1px solid #30363d; color:#8b949e; }}
    .bar b {{ color:#3fb950; }} pre {{ margin:0; padding:18px 22px; }}
    .k {{ color:#79c0ff; }} .s {{ color:#a5d6ff; }} .n {{ color:#ffa657; }} .b {{ color:#ff7b72; }}
    </style><div class="bar"><b>GET</b> {html.escape(API_URL)}/stats &nbsp;·&nbsp; 200 OK</div>
    <pre>{highlight_json(data)}</pre>"""
    page.set_viewport_size({"width": 860, "height": 600})
    page.set_content(doc)
    page.screenshot(path=str(DOCS / "stats.png"), full_page=True)


def gif() -> None:
    frames = sorted(FRAMES.glob("*.png"))
    if not frames:
        print(f"aviso: nenhum screenshot em {FRAMES}; GIF não gerado", file=sys.stderr)
        return
    # Home + listagens + primeiros detalhes (limita o tamanho do GIF).
    keep = [f for f in frames if not f.name.split("-", 1)[1].startswith("livro")]
    keep += [f for f in frames if f.name.split("-", 1)[1].startswith("livro")]
    keep = sorted(keep[:MAX_FRAMES])
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    images = []
    for i, f in enumerate(keep, 1):
        im = Image.open(f).convert("RGB")
        im = im.resize((960, round(im.height * 960 / im.width)), Image.LANCZOS)
        canvas = Image.new("RGB", (im.width, im.height + 34), "#111827")
        canvas.paste(im, (0, 34))
        label = f.stem.split("-", 1)[1].replace("-", " ")
        ImageDraw.Draw(canvas).text((12, 7), f"robô RPA  ·  {i}/{len(keep)}  ·  {label}", fill="#f9fafb", font=font)
        images.append(canvas.quantize(colors=128, method=Image.Quantize.MEDIANCUT))
    durations = [1400 if "livro" not in f.name else 700 for f in keep]
    images[0].save(DOCS / "rpa.gif", save_all=True, append_images=images[1:], duration=durations, loop=0, optimize=True)
    print(f"GIF com {len(images)} quadros salvo em docs/rpa.gif")


def main() -> int:
    DOCS.mkdir(exist_ok=True)
    gif()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(device_scale_factor=1)
        swagger(page)
        stats(page)
        browser.close()
    print("imagens salvas em docs/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
