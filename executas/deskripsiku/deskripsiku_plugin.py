"""DeskripsiKu Executa plugin (Python, stdio JSON-RPC 2.0).

Generates ready-to-paste Bahasa Indonesia product descriptions for
Indonesian online sellers (Tokopedia / Shopee / TikTok Shop / WhatsApp).

Generation flow (platform-native):
  1. The Anna assistant (chat) or the app UI calls the
     `generate_descriptions` tool via `invoke`.
  2. The plugin asks Anna's own LLM for the copy through the sampling
     reverse-RPC (`sampling/createMessage`, protocol v2) — no API key,
     no external service; Anna picks the model and bills the user.
  3. If sampling is unavailable (v1 host, no sampling token, local dev
     without a PAT, model error, unparseable output), the plugin falls
     back to a built-in deterministic template generator so the tool
     always returns useful, structured output.

Run locally:
    anna-app executa dev --describe
    anna-app executa dev --invoke generate_descriptions --args '{...}'
    anna-app executa dev --invoke generate_descriptions \
        --mock-sampling ../../tests/sampling-fixture.jsonl
"""

from __future__ import annotations

import json
import re
import sys
import uuid
from typing import Any

MANIFEST: dict[str, Any] = {
    "name": "tool-dev-deskripsiku",
    "display_name": "DeskripsiKu",
    "version": "0.2.0",
    "description": (
        "Generates ready-to-paste Bahasa Indonesia product descriptions "
        "(short, medium and long variants), selling-point bullets and "
        "hashtags for Indonesian online sellers on Tokopedia, Shopee, "
        "TikTok Shop and WhatsApp."
    ),
    "category": "productivity",
    # Informational for the registry; `capabilities.sampling` in the
    # initialize response is what actually unlocks reverse-RPC sampling.
    "host_capabilities": ["llm.sample"],
    "tools": [
        {
            "name": "ping",
            "description": "Smoke-test method.",
            "parameters": [],
        },
        {
            "name": "generate_descriptions",
            "description": (
                "Generate Indonesian e-commerce product descriptions for a "
                "seller's product. Returns three copy-ready variants "
                "(short, medium, long), a bullet list of selling points, "
                "and suggested hashtags. Call this whenever a user wants a "
                "product description, listing copy, or 'deskripsi produk' "
                "for Tokopedia, Shopee, TikTok Shop, or WhatsApp selling."
            ),
            "timeout": 120,
            "parameters": [
                {
                    "name": "product_name",
                    "type": "string",
                    "description": "Name of the product, e.g. 'Kopi Gayo Arabika 200g'.",
                    "required": True,
                },
                {
                    "name": "category",
                    "type": "string",
                    "description": "Product category, e.g. 'Makanan & Minuman'.",
                    "required": False,
                    "default": "Umum",
                },
                {
                    "name": "features",
                    "type": "array",
                    "items_type": "string",
                    "description": (
                        "Key features, materials, specs or advantages of the "
                        "product — one short phrase per item."
                    ),
                    "required": False,
                },
                {
                    "name": "price",
                    "type": "string",
                    "description": "Optional price as shown to buyers, e.g. 'Rp85.000'.",
                    "required": False,
                },
                {
                    "name": "marketplace",
                    "type": "string",
                    "description": "Target sales channel; the copy style adapts to it.",
                    "required": False,
                    "default": "Tokopedia",
                    "enum": ["Tokopedia", "Shopee", "TikTok Shop", "WhatsApp"],
                },
                {
                    "name": "tone",
                    "type": "string",
                    "description": "Writing tone: formal, santai (casual) or persuasif (persuasive).",
                    "required": False,
                    "default": "persuasif",
                    "enum": ["formal", "santai", "persuasif"],
                },
            ],
        },
    ],
}

MARKETPLACES = ("Tokopedia", "Shopee", "TikTok Shop", "WhatsApp")
TONES = ("formal", "santai", "persuasif")

# Set by the v2 `initialize` handshake; sampling is only attempted when
# the host negotiated it or injected a sampling token into the invoke
# context (production Nexus does the latter on every invoke).
_SAMPLING_NEGOTIATED = False
_CURRENT_CONTEXT: dict[str, Any] = {}


def _write(envelope: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(envelope) + "\n")
    sys.stdout.flush()


# ---------------------------------------------------------------------------
# Sampling reverse-RPC
# ---------------------------------------------------------------------------

def _request_sampling(params: dict[str, Any]) -> dict[str, Any]:
    """Issue a reverse-RPC `sampling/createMessage` and block until the
    host answers. Other host requests arriving meanwhile are dispatched
    inline (same pattern as the official Python template)."""
    rid = str(uuid.uuid4())
    _write({"jsonrpc": "2.0", "id": rid, "method": "sampling/createMessage", "params": params})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        env = json.loads(line)
        if env.get("id") == rid and "method" not in env:
            if "error" in env:
                raise RuntimeError(env["error"].get("message", "sampling failed"))
            return env.get("result", {})
        _dispatch(env)
    raise RuntimeError("stdin closed before sampling response arrived")


def _sampling_available() -> bool:
    return _SAMPLING_NEGOTIATED or bool(_CURRENT_CONTEXT.get("sampling_token"))


# ---------------------------------------------------------------------------
# Input normalisation
# ---------------------------------------------------------------------------

def _normalise_args(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("product_name") or "").strip()
    category = str(args.get("category") or "Umum").strip() or "Umum"

    raw_features = args.get("features")
    if raw_features is None:
        raw_features = args.get("features_text") or args.get("keunggulan") or []
    if isinstance(raw_features, str):
        features = [p.strip(" -\t") for p in re.split(r"[\n;]+", raw_features)]
    elif isinstance(raw_features, list):
        features = [str(p).strip() for p in raw_features]
    else:
        features = []
    features = [f for f in features if f][:12]

    price = str(args.get("price") or "").strip()

    marketplace = str(args.get("marketplace") or "Tokopedia").strip()
    if marketplace not in MARKETPLACES:
        marketplace = "Tokopedia"
    tone = str(args.get("tone") or "persuasif").strip().lower()
    if tone not in TONES:
        tone = "persuasif"

    return {
        "product_name": name,
        "category": category,
        "features": features,
        "price": price,
        "marketplace": marketplace,
        "tone": tone,
    }


# ---------------------------------------------------------------------------
# AI generation via host sampling
# ---------------------------------------------------------------------------

_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "variants": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["label", "text"],
                "additionalProperties": False,
            },
        },
        "selling_points": {"type": "array", "items": {"type": "string"}},
        "hashtags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["variants", "selling_points", "hashtags"],
    "additionalProperties": False,
}

_SYSTEM_PROMPT = (
    "Kamu adalah copywriter e-commerce Indonesia yang berpengalaman menulis "
    "deskripsi produk untuk Tokopedia, Shopee, TikTok Shop, dan penjualan "
    "via WhatsApp. Kamu menulis dalam Bahasa Indonesia yang natural, jelas, "
    "dan meyakinkan — tanpa klaim palsu, tanpa janji berlebihan, dan tanpa "
    "mengarang spesifikasi yang tidak diberikan penjual. Tugasmu: dari data "
    "produk yang diberikan, hasilkan TEPAT tiga varian deskripsi (urutan: "
    "Singkat ±40 kata, Sedang ±90 kata, Panjang ±180 kata dengan rincian "
    "keunggulan), daftar poin keunggulan (selling points), dan hashtag yang "
    "relevan. Sesuaikan gaya dengan marketplace dan nada yang diminta: "
    "formal = sopan dan rapi dengan sapaan 'Anda'; santai = akrab seperti "
    "menyapa 'Kak'; persuasif = menonjolkan manfaat dan ajakan bertindak. "
    "Jawab HANYA dengan objek JSON sesuai skema — tanpa teks lain."
)


def _build_user_prompt(p: dict[str, Any]) -> str:
    feats = "\n".join(f"- {f}" for f in p["features"]) or "- (tidak ada data keunggulan khusus)"
    price_line = f"Harga: {p['price']}\n" if p["price"] else ""
    return (
        "Buat deskripsi produk dengan data berikut:\n"
        f"Nama produk: {p['product_name']}\n"
        f"Kategori: {p['category']}\n"
        f"Keunggulan / bahan / spesifikasi:\n{feats}\n"
        f"{price_line}"
        f"Marketplace tujuan: {p['marketplace']}\n"
        f"Nada penulisan: {p['tone']}\n\n"
        "Kembalikan JSON object dengan struktur: "
        '{"variants": [{"label": "Singkat", "text": "..."}, '
        '{"label": "Sedang", "text": "..."}, '
        '{"label": "Panjang", "text": "..."}], '
        '"selling_points": ["...", ...], "hashtags": ["#...", ...]}. '
        "Setiap hashtag diawali tanda #. Semua teks dalam Bahasa Indonesia."
    )


def _parse_ai_output(text: str) -> dict[str, Any] | None:
    """Parse + validate the model's JSON text. Returns None if unusable."""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?|```$", "", cleaned).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None
    variants = data.get("variants")
    if not isinstance(variants, list) or not variants:
        return None
    texts = []
    for v in variants:
        if isinstance(v, dict) and str(v.get("text") or "").strip():
            texts.append(str(v["text"]).strip())
    if not texts:
        return None
    points = [str(s).strip() for s in data.get("selling_points") or [] if str(s).strip()]
    tags = []
    for t in data.get("hashtags") or []:
        t = str(t).strip()
        if t:
            tags.append(t if t.startswith("#") else f"#{t}")
    return {"texts": texts[:3], "selling_points": points, "hashtags": tags}


def _generate_with_ai(p: dict[str, Any]) -> dict[str, Any] | None:
    params: dict[str, Any] = {
        "messages": [
            {"role": "user", "content": {"type": "text", "text": _build_user_prompt(p)}}
        ],
        "systemPrompt": _SYSTEM_PROMPT,
        "maxTokens": 2048,
        "temperature": 0.7,
        "responseFormat": {
            "type": "json_schema",
            "json_schema": {
                "name": "deskripsiku_output",
                "strict": True,
                "schema": _OUTPUT_SCHEMA,
            },
        },
        "onUnsupported": "json_object",
    }
    invoke_id = _CURRENT_CONTEXT.get("invoke_id")
    if invoke_id:
        params["metadata"] = {"executa_invoke_id": invoke_id}
    result = _request_sampling(params)
    parsed = _parse_ai_output(result.get("content", {}).get("text", ""))
    if parsed is None:
        return None
    parsed["model"] = result.get("model")
    return parsed


# ---------------------------------------------------------------------------
# Deterministic template fallback (used when host sampling is unavailable)
# ---------------------------------------------------------------------------

def _slug_tag(text: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", text)
    return "".join(w[:1].upper() + w[1:] for w in words[:3])


def _template_generate(p: dict[str, Any]) -> dict[str, Any]:
    name = p["product_name"]
    feats = p["features"]
    price = p["price"]
    mp = p["marketplace"]
    tone = p["tone"]

    if tone == "formal":
        opener = f"Perkenalkan {name}, pilihan tepat untuk kebutuhan Anda."
        cta = {
            "Tokopedia": "Dapatkan sekarang di toko kami di Tokopedia — proses cepat dan pengiriman aman ke seluruh Indonesia.",
            "Shopee": "Segera pesan melalui Shopee dan nikmati kemudahan transaksi yang aman.",
            "TikTok Shop": "Pesan sekarang melalui TikTok Shop sebelum stok habis.",
            "WhatsApp": "Untuk pemesanan dan informasi lebih lanjut, silakan hubungi kami melalui WhatsApp.",
        }[mp]
        closing = "Terima kasih atas kepercayaan Anda."
    elif tone == "santai":
        opener = f"Halo Kak! Kenalin, ini {name} yang lagi banyak dicari."
        cta = {
            "Tokopedia": "Yuk, langsung checkout di Tokopedia — kirim cepat, packing aman!",
            "Shopee": "Yuk checkout sekarang di Shopee, jangan lupa klaim voucher tokonya ya Kak!",
            "TikTok Shop": "Tap keranjang kuningnya sekarang ya Kak, stok terbatas!",
            "WhatsApp": "Mau order atau tanya-tanya dulu? Chat kami di WhatsApp, fast respon!",
        }[mp]
        closing = "Ditunggu orderannya, Kak!"
    else:  # persuasif
        opener = f"Cari yang terbaik di kelasnya? {name} jawabannya."
        cta = {
            "Tokopedia": "Klik beli sekarang di Tokopedia — stok terbatas dan permintaan terus naik setiap hari.",
            "Shopee": "Checkout sekarang di Shopee sebelum kehabisan — yang cepat, yang dapat!",
            "TikTok Shop": "Tap keranjang kuning sekarang juga dan amankan stokmu hari ini!",
            "WhatsApp": "Chat WhatsApp kami sekarang untuk mengamankan stokmu — siapa cepat, dia dapat!",
        }[mp]
        closing = "Kepuasanmu adalah prioritas kami."

    feat_sentence = ""
    if feats:
        feat_sentence = "Dilengkapi " + ", ".join(feats[:3]) + "."
    price_sentence = f" Harga spesial {price}." if price else ""

    short = f"{opener} {feat_sentence}{price_sentence} {cta}".replace("  ", " ").strip()

    points = list(feats) if feats else [
        "Kualitas terjaga dan dicek sebelum dikirim",
        "Dikemas rapi dan aman untuk pengiriman",
        "Admin fast respon, siap membantu setiap hari",
    ]

    medium_parts = [opener]
    if feats:
        medium_parts.append(
            "Kenapa harus produk ini? " + "; ".join(feats) + "."
        )
    medium_parts.append(
        f"Termasuk kategori {p['category']}, produk ini siap dipakai untuk kebutuhan harianmu tanpa ribet."
    )
    if price:
        medium_parts.append(f"Harga: {price} — sebanding dengan kualitas yang kamu dapatkan.")
    medium_parts.append(cta)
    medium = " ".join(medium_parts)

    long_lines = [name.upper(), "", opener, ""]
    if feats:
        long_lines.append("KEUNGGULAN PRODUK:")
        long_lines += [f"✔ {f}" for f in feats]
        long_lines.append("")
    long_lines.append(
        f"Produk kategori {p['category']} ini dipilih dan dicek langsung oleh tim kami "
        "sebelum dikirim, sehingga kamu menerima barang dalam kondisi terbaik. "
        "Setiap pesanan dikemas dengan rapi dan aman agar sampai ke tanganmu tanpa kendala."
    )
    if price:
        long_lines.append("")
        long_lines.append(f"HARGA: {price}")
    long_lines += ["", cta, closing]
    long_text = "\n".join(long_lines)

    tags = {"#JualOnline", "#ProdukLokal", "#BelanjaOnline"}
    cat_tag = _slug_tag(p["category"])
    if cat_tag:
        tags.add(f"#{cat_tag}")
    name_tag = _slug_tag(name)
    if name_tag:
        tags.add(f"#{name_tag}")
    tags.add({"Tokopedia": "#Tokopedia", "Shopee": "#Shopee", "TikTok Shop": "#TikTokShop", "WhatsApp": "#JualanOnline"}[mp])
    if feats:
        feat_tag = _slug_tag(feats[0])
        if feat_tag:
            tags.add(f"#{feat_tag}")

    return {
        "texts": [short, medium, long_text],
        "selling_points": points,
        "hashtags": sorted(tags)[:10],
        "model": None,
    }


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

_VARIANT_LABELS = [("short", "Singkat"), ("medium", "Sedang"), ("long", "Panjang")]


def _shape_result(p: dict[str, Any], gen: dict[str, Any], source: str) -> dict[str, Any]:
    texts = list(gen["texts"])
    # Pad from the template generator if the model returned < 3 variants.
    if len(texts) < 3:
        fallback_texts = _template_generate(p)["texts"]
        texts += fallback_texts[len(texts) : 3]
    variants = [
        {"key": key, "label": label, "text": texts[i]}
        for i, (key, label) in enumerate(_VARIANT_LABELS)
    ]
    data: dict[str, Any] = {
        "product_name": p["product_name"],
        "category": p["category"],
        "marketplace": p["marketplace"],
        "tone": p["tone"],
        "variants": variants,
        "selling_points": gen["selling_points"],
        "hashtags": gen["hashtags"],
        "source": source,
    }
    if gen.get("model"):
        data["model"] = gen["model"]
    return data


def invoke(method: str, args: dict[str, Any]) -> dict[str, Any]:
    # Tool methods MUST return the dispatcher contract envelope:
    #   {"success": True,  "data":  <payload-dict>}
    #   {"success": False, "error": "<reason>"}
    if method == "ping":
        return {"success": True, "data": {"pong": True}}
    if method == "generate_descriptions":
        p = _normalise_args(args or {})
        if not p["product_name"]:
            return {"success": False, "error": "product_name is required"}
        gen: dict[str, Any] | None = None
        source = "template"
        if _sampling_available():
            try:
                gen = _generate_with_ai(p)
                if gen is not None:
                    source = "ai"
            except Exception:  # noqa: BLE001 — any sampling failure falls back
                gen = None
        if gen is None:
            gen = _template_generate(p)
            source = "template"
        return {"success": True, "data": _shape_result(p, gen, source)}
    return {"success": False, "error": f"unknown method: {method}"}


def _dispatch(env: dict[str, Any]) -> None:
    global _SAMPLING_NEGOTIATED, _CURRENT_CONTEXT
    method = env.get("method")
    rid = env.get("id")
    try:
        if method == "initialize":
            _SAMPLING_NEGOTIATED = True
            result = {
                "protocolVersion": "2.0",
                "server_info": {
                    "name": MANIFEST["display_name"],
                    "version": MANIFEST["version"],
                },
                "capabilities": {"sampling": {}},
            }
        elif method == "describe":
            result = MANIFEST
        elif method == "health":
            result = {"status": "ready"}
        elif method == "invoke":
            params = env.get("params", {})
            _CURRENT_CONTEXT = params.get("context") or {}
            try:
                result = invoke(params.get("tool", ""), params.get("arguments", {}))
            finally:
                _CURRENT_CONTEXT = {}
        else:
            raise ValueError(f"unknown rpc: {method}")
        _write({"jsonrpc": "2.0", "id": rid, "result": result})
    except Exception as e:  # noqa: BLE001
        _write(
            {
                "jsonrpc": "2.0",
                "id": rid,
                "error": {"code": -32601, "message": str(e)},
            }
        )


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            env = json.loads(line)
        except json.JSONDecodeError:
            continue
        # Responses to our own reverse RPCs are consumed inside
        # _request_sampling; a stray one here is ignored.
        if "method" not in env:
            continue
        _dispatch(env)


if __name__ == "__main__":
    main()
