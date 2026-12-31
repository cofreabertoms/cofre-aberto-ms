#!/usr/bin/env python3
"""
Cofre Aberto MS — imagem de compartilhamento (og:image) de cada página: 1200×630, com o nome, o número principal e,
quando houver, a foto. É a imagem que aparece quando alguém manda o link no WhatsApp, no Facebook ou no X.

Uso (pelos geradores de página):  url = cartao("vereador-papy", "Papy", "Vereador(a) de Campo Grande · PSDB",
                                              "R$ 123,4 mil", "em verba de gabinete em 2026", foto="/fotos/p/vereador-papy.jpg")
Grava em cartoes/<nome>.jpg só quando a imagem muda. Fonte: Inter (licença OFL, em fonts/).
"""

import io, re
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError:  # sem Pillow: as páginas saem sem cartão (usam a imagem padrão do site)
    Image = None

ROOT = Path(__file__).parent.parent
PASTA = ROOT / "cartoes"
FONTES = ROOT / "fonts"
W, H = 1200, 630
OURO, OURO2, FUNDO, TINTA, CINZA = (245, 200, 66), (232, 160, 32), (11, 13, 20), (240, 243, 250), (150, 160, 182)
_cache = {}


def fonte(peso, tam):
    k = (peso, tam)
    if k not in _cache:
        nome = {"x": "Inter-ExtraBold.otf", "s": "Inter-SemiBold.otf", "r": "Inter-Regular.otf"}[peso]
        try:
            _cache[k] = ImageFont.truetype(str(FONTES / nome), tam)
        except OSError:
            _cache[k] = ImageFont.load_default(size=tam)
    return _cache[k]


def quebra(d, txt, f, largura, max_linhas):
    pal, linhas, atual = (txt or "").split(), [], ""
    for p in pal:
        t = (atual + " " + p).strip()
        if d.textlength(t, font=f) <= largura:
            atual = t
        else:
            if atual:
                linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    if len(linhas) > max_linhas:
        linhas = linhas[:max_linhas]
        while linhas[-1] and d.textlength(linhas[-1] + "…", font=f) > largura:
            linhas[-1] = linhas[-1][:-1]
        linhas[-1] = linhas[-1].rstrip() + "…"
    return linhas


def cadeado(d, x, y, s):
    """cadeado aberto, como no logo (s = altura do corpo)"""
    w = s * 1.57
    lw = max(3, int(s * 0.2))
    d.arc([x + s * 0.3, y - s * 0.72, x + w * 0.8, y + s * 0.38], 180, 330, fill=OURO, width=lw)
    d.line([x + s * 0.3 + lw / 2, y - s * 0.17, x + s * 0.3 + lw / 2, y + s * 0.15], fill=OURO, width=lw)
    d.rounded_rectangle([x, y, x + w, y + s], radius=s * 0.25, fill=OURO)
    cx, cy = x + w / 2, y + s * 0.4
    d.ellipse([cx - s * 0.16, cy - s * 0.16, cx + s * 0.16, cy + s * 0.16], fill=FUNDO)
    d.rounded_rectangle([cx - s * 0.07, cy, cx + s * 0.07, cy + s * 0.34], radius=s * 0.06, fill=FUNDO)


def cartao(nome, titulo, sub, numero=None, rotulo=None, foto=None):
    if Image is None:
        return None
    img = Image.new("RGB", (W, H), FUNDO)
    d = ImageDraw.Draw(img)
    for i in range(H):  # leve degradê
        c = int(6 * i / H)
        d.line([(0, i), (W, i)], fill=(FUNDO[0] + c, FUNDO[1] + c, FUNDO[2] + c + 4))
    d.rectangle([0, 0, 14, H], fill=OURO)
    # marca
    cadeado(d, 70, 62, 34)
    d.text((136, 52), "COFRE", font=fonte("x", 34), fill=OURO)
    d.text((136 + d.textlength("COFRE ", font=fonte("x", 34)), 52), "ABERTO MS", font=fonte("x", 34), fill=TINTA)
    # foto (círculo, à direita)
    larg_txt = 1060
    if foto:
        p = ROOT / foto.lstrip("/")
        if p.exists():
            try:
                f = ImageOps.fit(Image.open(p).convert("RGB"), (300, 300), centering=(0.5, 0.3))
                m = Image.new("L", (300, 300), 0)
                ImageDraw.Draw(m).ellipse([0, 0, 299, 299], fill=255)
                d.ellipse([W - 400, 150, W - 80, 470], fill=OURO)
                img.paste(f, (W - 390, 160), m)
                larg_txt = W - 70 - 440
            except Exception:
                pass
    y = 150
    for ln in quebra(d, titulo, fonte("x", 64), larg_txt, 2):
        d.text((70, y), ln, font=fonte("x", 64), fill=TINTA)
        y += 76
    if sub:
        for ln in quebra(d, sub, fonte("r", 30), larg_txt, 2):
            d.text((70, y + 4), ln, font=fonte("r", 30), fill=CINZA)
            y += 40
    if numero:
        y = max(y + 30, 330)
        tam = 92
        while d.textlength(numero, font=fonte("x", tam)) > larg_txt and tam > 50:
            tam -= 4
        d.text((70, y), numero, font=fonte("x", tam), fill=OURO)
        y += tam + 14
        for ln in quebra(d, rotulo or "", fonte("s", 32), larg_txt, 2):
            d.text((70, y), ln, font=fonte("s", 32), fill=TINTA)
            y += 42
    d.line([(70, H - 78), (W - 70, H - 78)], fill=(40, 45, 60), width=2)
    d.text((70, H - 62), "cofreabertoms.com.br", font=fonte("s", 26), fill=OURO)
    t = "dados oficiais, atualizados todo dia"
    d.text((W - 70 - d.textlength(t, font=fonte("r", 26)), H - 62), t, font=fonte("r", 26), fill=CINZA)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=74, optimize=True, progressive=True, subsampling=2)
    nome = re.sub(r"[^a-z0-9-]+", "-", nome.lower()).strip("-")
    PASTA.mkdir(exist_ok=True)
    arq = PASTA / f"{nome}.jpg"
    if not arq.exists() or arq.read_bytes() != buf.getvalue():
        arq.write_bytes(buf.getvalue())
    return f"/cartoes/{nome}.jpg"


VW, VH = 1080, 1350
# Selo do ICP da base (exibição aprovada pelo dono em 27/12/2026; nunca a nota) — mesmas cores do site
COR_SELO = {"conferido": (76, 214, 143), "parcial": (163, 169, 179), "divergencia": (255, 122, 122)}


def largura_selo(d, selo, tam=26):
    return d.textlength(_texto_selo(selo), font=fonte("s", tam)) + tam + 44 if selo else 0


def _texto_selo(selo):
    dt = selo.get("data") or ""
    return selo["rotulo"] + (f" · {dt[8:10]}/{dt[5:7]}/{dt[:4]}" if len(dt) >= 10 else "")


def desenhar_selo(d, x, y, selo, tam=26):
    """Pílula com a cor do selo (verde/cinza/vermelho), o rótulo e a data da última conferência. Devolve a largura."""
    if not selo or selo.get("tipo") not in COR_SELO:
        return 0
    cor, txt = COR_SELO[selo["tipo"]], _texto_selo(selo)
    w = largura_selo(d, selo, tam)
    h = tam + 22
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, outline=cor, width=3, fill=(18, 22, 32))
    r = tam // 3
    cx, cy = x + 18 + r, y + h // 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=cor)
    d.text((x + 26 + 2 * r, y + 9), txt, font=fonte("s", tam), fill=cor)
    return w

VERMELHO = (255, 122, 122)


def cartao_vertical(nome, titulo, sub, numeros, data_fonte, link, foto=None, selo=None, selo_icp=None):
    """Cartão para compartilhar no WhatsApp/Instagram, 1080×1350 (melhorias de layout aprovadas pelo dono em 27/12/2026).
    numeros: até 4 (valor, rótulo, comparação com a média). selo: texto em vermelho (só "sinal de atenção").
    Sem CPF, sem nome de servidor, sem matrícula: recebe só o que o gerador já publica na página. Grava em cartoes/v/<nome>.jpg."""
    if Image is None:
        return None
    img = Image.new("RGB", (VW, VH), FUNDO)
    d = ImageDraw.Draw(img)
    for i in range(VH):
        c = int(8 * i / VH)
        d.line([(0, i), (VW, i)], fill=(FUNDO[0] + c, FUNDO[1] + c, FUNDO[2] + c + 5))
    d.rectangle([0, 0, VW, 12], fill=OURO)
    cadeado(d, 64, 70, 34)
    d.text((130, 60), "COFRE", font=fonte("x", 34), fill=OURO)
    d.text((130 + d.textlength("COFRE ", font=fonte("x", 34)), 60), "ABERTO MS", font=fonte("x", 34), fill=TINTA)
    if selo_icp:  # selo do ICP da base no canto de cima (sem a nota)
        desenhar_selo(d, VW - 64 - largura_selo(d, selo_icp, 24), 58, selo_icp, 24)
    y, larg = 150, VW - 128
    if foto:
        p = ROOT / foto.lstrip("/")
        if p.exists():
            try:
                f = ImageOps.fit(Image.open(p).convert("RGB"), (190, 190), centering=(0.5, 0.3))
                m = Image.new("L", (190, 190), 0)
                ImageDraw.Draw(m).ellipse([0, 0, 189, 189], fill=255)
                d.ellipse([VW - 64 - 200, y - 5, VW - 64 + 5 - 10, y + 195], fill=OURO)
                img.paste(f, (VW - 64 - 195, y), m)
                larg = VW - 128 - 230
            except Exception:
                pass
    if selo:
        d.text((64, y), selo.upper(), font=fonte("x", 30), fill=VERMELHO)
        y += 48
    for ln in quebra(d, titulo, fonte("x", 66), larg, 2):
        d.text((64, y), ln, font=fonte("x", 66), fill=TINTA)
        y += 78
    for ln in quebra(d, sub or "", fonte("r", 32), larg, 3):
        d.text((64, y + 4), ln, font=fonte("r", 32), fill=CINZA)
        y += 42
    y = max(y + 36, 400)
    nums = (numeros or [])[:4]
    # 28/12/2026 (erro nosso): com 4 números o último quadro invadia o rodapé; a altura se ajusta ao espaço até a linha do rodapé
    h_q = min(196, int((VH - 166 - y - 18 * (len(nums) - 1)) / max(1, len(nums))))
    for val, rot, comp in nums:
        d.rounded_rectangle([64, y, VW - 64, y + h_q], radius=22, fill=(20, 24, 34), outline=(44, 50, 68), width=2)
        tam = 70 if h_q >= 190 else 60
        while d.textlength(val, font=fonte("x", tam)) > VW - 200 and tam > 40:
            tam -= 4
        topo = 22 if h_q >= 190 else 16
        d.text((96, y + topo), val, font=fonte("x", tam), fill=OURO)
        yy = y + topo + tam + 8
        for ln in quebra(d, rot, fonte("s", 30), VW - 200, 1):
            d.text((96, yy), ln, font=fonte("s", 30), fill=TINTA)
            yy += 38
        for ln in quebra(d, comp or "", fonte("r", 26), VW - 200, 1):
            d.text((96, yy), ln, font=fonte("r", 26), fill=CINZA)
        y += h_q + (20 if h_q >= 190 else 18)
    d.line([(64, VH - 150), (VW - 64, VH - 150)], fill=(40, 45, 60), width=2)
    for k, ln in enumerate(quebra(d, data_fonte, fonte("r", 26), VW - 128, 2)):
        d.text((64, VH - 130 + k * 34), ln, font=fonte("r", 26), fill=CINZA)
    d.text((64, VH - 58), link, font=fonte("s", 30), fill=OURO)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80, optimize=True, progressive=True, subsampling=2)
    nome = re.sub(r"[^a-z0-9-]+", "-", nome.lower()).strip("-")
    (PASTA / "v").mkdir(parents=True, exist_ok=True)
    arq = PASTA / "v" / f"{nome}.jpg"
    if not arq.exists() or arq.read_bytes() != buf.getvalue():
        arq.write_bytes(buf.getvalue())
    return f"/cartoes/v/{nome}.jpg"


VERDE = (76, 214, 143)


def cartao_ranking(nome, titulo, sub, linhas, data_fonte, link, foto=None):
    """Imagem 1080×1350 do ranking de atividade e custo (pedido do dono de 31/12/2026): uma linha por critério com ✓ (verde,
    dado conferido) ou ? (cinza, não verificado), valor e posição — todas as posições, boas e ruins, sem coroa nem "melhor".
    linhas: (ok, critério, valor, posição ou motivo). Grava em cartoes/v/<nome>.jpg."""
    if Image is None:
        return None
    img = Image.new("RGB", (VW, VH), FUNDO)
    d = ImageDraw.Draw(img)
    for i in range(VH):
        c = int(8 * i / VH)
        d.line([(0, i), (VW, i)], fill=(FUNDO[0] + c, FUNDO[1] + c, FUNDO[2] + c + 5))
    d.rectangle([0, 0, VW, 12], fill=OURO)
    cadeado(d, 64, 70, 34)
    d.text((130, 60), "COFRE", font=fonte("x", 34), fill=OURO)
    d.text((130 + d.textlength("COFRE ", font=fonte("x", 34)), 60), "ABERTO MS", font=fonte("x", 34), fill=TINTA)
    y, larg = 150, VW - 128
    if foto:
        p = ROOT / foto.lstrip("/")
        if p.exists():
            try:
                f = ImageOps.fit(Image.open(p).convert("RGB"), (150, 150), centering=(0.5, 0.3))
                m = Image.new("L", (150, 150), 0)
                ImageDraw.Draw(m).ellipse([0, 0, 149, 149], fill=255)
                d.ellipse([VW - 64 - 158, y - 4, VW - 64 + 4 - 8, y + 154], fill=OURO)
                img.paste(f, (VW - 64 - 154, y), m)
                larg = VW - 128 - 185
            except Exception:
                pass
    for ln in quebra(d, titulo, fonte("x", 52), larg, 3):
        d.text((64, y), ln, font=fonte("x", 52), fill=TINTA)
        y += 62
    for ln in quebra(d, sub or "", fonte("r", 28), larg, 2):
        d.text((64, y + 4), ln, font=fonte("r", 28), fill=CINZA)
        y += 38
    y = max(y + 26, 345)
    n = max(1, len(linhas))
    h = min(118, int((VH - 170 - y - 10 * (n - 1)) / n))
    for ok, crit, val, pos in linhas:
        d.rounded_rectangle([64, y, VW - 64, y + h], radius=18, fill=(20, 24, 34), outline=(44, 50, 68), width=2)
        cx, cy, r = 104, y + h // 2, 20
        if ok:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=VERDE, width=4)
            d.line([(cx - 9, cy + 1), (cx - 2, cy + 8), (cx + 10, cy - 7)], fill=VERDE, width=5)
        else:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=CINZA, width=3)
            q = fonte("x", 26)
            d.text((cx - d.textlength("?", font=q) / 2, cy - 16), "?", font=q, fill=CINZA)
        d.text((146, y + 14), crit, font=fonte("s", 28), fill=TINTA)
        cor = OURO if ok else CINZA
        tv = fonte("x", 34) if ok else fonte("r", 27)
        principal, _, nota = val.partition(" (")
        d.text((146, y + 52), principal, font=tv, fill=cor)
        if nota and ok:   # nota curta ao lado do número, menor e cinza (não invade a coluna da posição)
            fn = fonte("r", 22)
            x0 = 146 + d.textlength(principal + "  ", font=tv)
            for k2, ln in enumerate(quebra(d, "(" + nota, fn, VW - 96 - 300 - x0, 2)):
                d.text((x0, y + 50 + k2 * 26), ln, font=fn, fill=CINZA)
        tp = fonte("x", 34) if ok else fonte("r", 24)
        for k, ln in enumerate(quebra(d, pos or "", tp, 330, 2)):
            d.text((VW - 96 - d.textlength(ln, font=tp), y + (h - 40) // 2 + (k * 30 if not ok else 0) - (12 if not ok else 0)), ln, font=tp,
                   fill=TINTA if ok else CINZA)
        y += h + 10
    d.line([(64, VH - 150), (VW - 64, VH - 150)], fill=(40, 45, 60), width=2)
    for k, ln in enumerate(quebra(d, data_fonte, fonte("r", 24), VW - 128, 3)):
        d.text((64, VH - 136 + k * 30), ln, font=fonte("r", 24), fill=CINZA)
    d.text((64, VH - 50), link, font=fonte("s", 28), fill=OURO)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82, optimize=True, progressive=True, subsampling=2)
    nome = re.sub(r"[^a-z0-9-]+", "-", nome.lower()).strip("-")
    (PASTA / "v").mkdir(parents=True, exist_ok=True)
    arq = PASTA / "v" / f"{nome}.jpg"
    if not arq.exists() or arq.read_bytes() != buf.getvalue():
        arq.write_bytes(buf.getvalue())
    return f"/cartoes/v/{nome}.jpg"


if __name__ == "__main__":
    print(cartao("teste", "Papy", "Vereador(a) de Campo Grande · PSDB", "R$ 123.456", "em verba indenizatória em 2026", "/fotos/p/vereador-papy.jpg"))
