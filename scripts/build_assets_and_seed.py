# -*- coding: utf-8 -*-
"""
Otimização de mídias (ícones PWA, fotos históricas, retratos) e seed completo do SQLite.
Executável a partir da raiz do projeto BQ87 ou de BQ87/app.
"""

import json
import re
import sys
import unicodedata
from pathlib import Path
from PIL import Image, ImageOps

APP_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = APP_DIR.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from backend.config import DATABASE_PATH, now_br_iso
from backend.db import compute_stats, get_connection, init_db


def safe_ascii_filename(filename: str) -> str:
    """Converte nomes com acentos/espaços para slug ASCII seguro preservando extensão .jpg."""
    stem = Path(filename).stem
    decomposed = unicodedata.normalize("NFD", stem)
    ascii_stem = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    ascii_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_stem).strip("_").lower()
    return f"{ascii_stem or 'retrato'}.jpg"


def optimize_jpeg(src: Path, dst: Path, max_size: tuple[int, int], quality: int = 82) -> int:
    """Redimensiona mantendo proporção e salva JPEG otimizado."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        img.save(dst, format="JPEG", quality=quality, optimize=True, progressive=True)
    return dst.stat().st_size


def build_icons(icons_dir: Path) -> list[str]:
    """Gera ícones PWA (192, 512, favicon) e bolacha.jpg otimizada."""
    candidates = [
        PROJECT_ROOT / "04_entregaveis" / "bolacha.jpg",
        PROJECT_ROOT / "material_drive" / "Bolachas" / "bolacha.jpg",
    ]
    source = next((c for c in candidates if c.is_file()), None)
    if not source:
        raise FileNotFoundError("Arquivo bolacha.jpg não encontrado para gerar ícones PWA.")

    icons_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []

    bolacha_dst = icons_dir / "bolacha.jpg"
    optimize_jpeg(source, bolacha_dst, (512, 512), quality=88)
    created.append(bolacha_dst.name)

    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img).convert("RGBA")
        # Recorte quadrado central para ícone PWA perfeito
        w, h = img.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        square = img.crop((left, top, left + side, top + side))

        for name, dim in (("icon-192.png", 192), ("icon-512.png", 512), ("favicon.png", 64)):
            resized = square.resize((dim, dim), Image.Resampling.LANCZOS)
            out_path = icons_dir / name
            resized.save(out_path, format="PNG", optimize=True)
            created.append(name)

    return created


def optimize_png_rgba(src: Path, dst: Path, max_size: tuple[int, int]) -> int:
    """Redimensiona mantendo proporção e canal alfa em PNG otimizado."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        img = ImageOps.exif_transpose(img).convert("RGBA")
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        img.save(dst, format="PNG", optimize=True)
    return dst.stat().st_size


def build_media(media_dir: Path) -> list[str]:
    """Copia e otimiza fotos históricas da revista, comandantes, bolacha 1993 e encontros."""
    media_dir.mkdir(parents=True, exist_ok=True)
    fotos_2026_dir = PROJECT_ROOT / "material_drive" / "materiais_web_2026" / "fotos"
    sources: list[tuple[Path, str]] = [
        (PROJECT_ROOT / "material_drive" / "slides_texto" / "frame_20m57s.jpg", "frame_20m57s.jpg"),
        (PROJECT_ROOT / "material_drive" / "slides_texto" / "frame_06m19s.jpg", "frame_06m19s.jpg"),
        (PROJECT_ROOT / "material_drive" / "frames_guma" / "frame_26m36s.jpg", "frame_26m36s.jpg"),
        (PROJECT_ROOT / "material_drive" / "Pasta_2_fT8" / "20171118_121306.jpg", "20171118_121306.jpg"),
        (PROJECT_ROOT / "material_drive" / "Pasta_2_fT8" / "IMG-20171118-WA0117.jpg", "IMG-20171118-WA0117.jpg"),
        (PROJECT_ROOT / "material_drive" / "Pasta_2_fT8" / "IMG-20171118-WA0120.jpg", "IMG-20171118-WA0120.jpg"),
        (PROJECT_ROOT / "material_drive" / "fotos_atuais" / "87_027_lester_abreu_faria.jpg", "87_027_lester_abreu_faria.jpg"),
        (fotos_2026_dir / "Capa_Revista_Esquadrilha_1993_Pegasus.jpg", "capa_esquadrilha_1993.jpg"),
        (fotos_2026_dir / "Cmdt_EPCAR_1986-1987_Brig_Mario_Lott_Guimaraes.jpg", "cmdt_epcar_1986_mario_lott.jpg"),
        (fotos_2026_dir / "Cmdt_EPCAR_1987-1990_Brig_Joao_Felipe_Lacerda_Jr.jpg", "cmdt_epcar_1987_joao_felipe.jpg"),
        (fotos_2026_dir / "Cmdt_EPCAR_2021-2024_Brig_Daniel_Cavalcanti_Mendonca.jpg", "cmdt_epcar_2021_daniel_cavalcanti.jpg"),
        (fotos_2026_dir / "Posse_EPCAR_2021_Daniel_CSC_0482.jpg", "posse_epcar_2021_daniel_01.jpg"),
        (fotos_2026_dir / "Posse_EPCAR_2021_Daniel_CSC_0492.jpg", "posse_epcar_2021_daniel_02.jpg"),
    ]

    encontros_dir = PROJECT_ROOT / "material_drive" / "fotos_encontros"
    if encontros_dir.is_dir():
        for img_path in sorted(encontros_dir.iterdir()):
            if img_path.is_file() and img_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                sources.append((img_path, img_path.name))

    saved_names: list[str] = []
    missing: list[str] = []

    bolacha_pegasus_src = fotos_2026_dir / "Bolacha_Turma_Pegasus_90_AFA_1993_p90_transparente.png"
    if bolacha_pegasus_src.is_file():
        optimize_png_rgba(bolacha_pegasus_src, media_dir / "bolacha_pegasus_90.png", (512, 512))
        saved_names.append("bolacha_pegasus_90.png")
    else:
        missing.append(str(bolacha_pegasus_src))

    for src, target_name in sources:
        if not src.is_file():
            missing.append(str(src))
            continue
        dst = media_dir / target_name
        optimize_jpeg(src, dst, (1280, 1280), quality=82)
        saved_names.append(target_name)

    if missing:
        raise FileNotFoundError(f"Mídias obrigatórias não encontradas: {missing}")
    return saved_names


def sanitize_posto_atual(num: str, status: str, posto_atual: str) -> str:
    """Remove texto residual de 'In Memoriam' em integrantes ativos (ex.: 87/026)."""
    clean = (posto_atual or "").strip()
    if "falecido" not in (status or "").lower() and "in memoriam" in clean.lower():
        if num == "87/026":
            return "Aluno da Turma de 1987 (BQ) — Rio de Janeiro"
        clean = re.sub(r"\s*-\s*in memoriam", "", clean, flags=re.IGNORECASE).strip()
        clean = re.sub(r"\bin memoriam\b", "", clean, flags=re.IGNORECASE).strip(" -—")
    return clean


def resolve_portrait_source(raw_foto: str) -> Path | None:
    """Normaliza caminho relativo da foto no JSON e localiza o arquivo real."""
    if not raw_foto:
        return None
    norm = raw_foto.replace("\\", "/").lstrip("./")
    while norm.startswith("../"):
        norm = norm[3:]
    candidate = PROJECT_ROOT / norm
    if candidate.is_file():
        return candidate
    return None


def get_milestones_seed() -> list[dict]:
    return [
        {
            "ano": "1987",
            "badge": "INGRESSO NA EPCAR",
            "titulo": "16 de Março de 1987: Nasce o Esquadrão Cavaleiros do Ar",
            "descricao": (
                "Jovens de todo o Brasil cruzam os portões de Barbacena. A aula inaugural no Cinema "
                "da EPCAR, as marchas nos trilhos da ferrovia e o espírito dos parapeitos selam "
                "uma irmandade para toda a vida."
            ),
            "foto_url": "/assets/media/1987_aula_inaugural_cinema.jpg",
            "ordem": 1,
        },
        {
            "ano": "1997",
            "badge": "10 ANOS DE TURMA",
            "titulo": "O Primeiro Reencontro: 'Tutti Buona Gente'",
            "descricao": (
                "Celebração da primeira década reunindo pioneiros como Elton Vieira, Marcelo Dias, "
                "André Galdino, Gumae Carvalho, Alexander Ruas, Adelson e Machado. "
                "'Tínhamos mais cabelo em 97!'"
            ),
            "foto_url": "/assets/media/1997_encontro_10_anos_tutti.jpg",
            "ordem": 2,
        },
        {
            "ano": "2007",
            "badge": "20 ANOS DE TURMA",
            "titulo": "Duas Décadas de Fraternidade Inabalável",
            "descricao": (
                "Registrado por Domingos Cereja e Gumae Carvalho, o encontro de 20 anos marcou "
                "a maturidade da turma na caserna e na vida civil, com direito a histórias épicas "
                "lembradas por Carlos Leite."
            ),
            "foto_url": "/assets/media/2007_encontro_20_anos_cereja.jpg",
            "ordem": 3,
        },
        {
            "ano": "2011",
            "badge": "SAMPA & 7 DE SETEMBRO",
            "titulo": "Cantina em São Paulo e Churrasco da Independência",
            "descricao": (
                "Em maio/2011 na Cantina paulistana e no churrasco de 7 de setembro organizado por "
                "Roger Leonetti, bichos de 87 e veteranos de 85 (Calixto e Fucks) celebraram: "
                "'BQano é BQano!'"
            ),
            "foto_url": "/assets/media/encontro_sampa_2011_01.jpg",
            "ordem": 4,
        },
        {
            "ano": "2012",
            "badge": "JUBILEU DE PRATA (25 ANOS)",
            "titulo": "Barbacena & O Tradicional Churrasco no COEP",
            "descricao": (
                "Retorno histórico à EPCAR em outubro de 2012, foto oficial de 25 anos com mais de "
                "20 companheiros marcados e o churrasco no COEP com as camisas polo comemorativas "
                "da 'Turma do Apê'."
            ),
            "foto_url": "/assets/media/2012_churrasco_coep_25_anos.jpg",
            "ordem": 5,
        },
        {
            "ano": "2015",
            "badge": "O GRANDE ANO DA INTEGRAÇÃO",
            "titulo": "CPOR SJC, Butsirim Palace (RJ) e 25 Anos PQD na AFA",
            "descricao": (
                "Churrasco em São José dos Campos (Conde, Lalão, Landeira, Siqueira, Lester, "
                "Santaroni e Lucena), churrasco carioca com Ruas e Marcelo Dias, e a apoteose na "
                "AFA em Pirassununga: 'HS ZEROOO!!'"
            ),
            "foto_url": "/assets/media/encontro_sjc_2015_01.jpg",
            "ordem": 6,
        },
        {
            "ano": "2017",
            "badge": "JUBILEU DE PÉROLA (30 ANOS)",
            "titulo": "Barbacena: Desfile no Pátio, Corrida na Mata e Aluno Honorário",
            "descricao": (
                "48 veteranos em Barbacena (17–19/11/2017): desfile no Pátio das Bandeiras, "
                "corrida de orientação militar e a emocionante diplomação de Gilberto Santos como "
                "Aluno Honorário da Turma 87/90."
            ),
            "foto_url": "/assets/media/20171118_121306.jpg",
            "ordem": 7,
        },
        {
            "ano": "2018",
            "badge": "BAILE DO AVIADOR",
            "titulo": "Reencontro no Clube Atlético Monte Líbano (SP)",
            "descricao": (
                "Noite de gala comemorativa do Dia do Aviador em São Paulo (27/10/2018), organizada "
                "por Mauricio Conde Tresca com presença de colegas de turma e familiares."
            ),
            "foto_url": "/assets/media/encontro_sampa_2011_02.jpg",
            "ordem": 8,
        },
        {
            "ano": "2021",
            "badge": "COMANDO DA EPCAR",
            "titulo": "Brig. Ar Daniel Cavalcanti (87/072) assume o Comando da EPCAR",
            "descricao": (
                "Em momento histórico para a Turma de 1987, o Brigadeiro do Ar Daniel Cavalcanti "
                "de Mendonça (87/072) assumiu o comando da Nascente do Poder Aéreo (2021–2024), "
                "retornando a Barbacena como Comandante da Escola."
            ),
            "foto_url": "/assets/media/posse_epcar_2021_daniel_01.jpg",
            "ordem": 9,
        },
        {
            "ano": "2027",
            "badge": "RUMO AOS 40 ANOS",
            "titulo": "Jubileu de Esmeralda (1987 – 2027)",
            "descricao": (
                "Mobilização nacional e internacional da Turma EPCAR 1987 / AFA Pégasus 90 para "
                "celebrar quatro décadas de coragem, memória e fraternidade inquebrável."
            ),
            "foto_url": "/assets/media/2012_foto_oficial_25_anos.jpg",
            "ordem": 10,
        },
    ]


def get_stories_seed() -> list[dict]:
    return [
        {
            "titulo": "16 de Março de 1987 / 16 de Dezembro de 1989 / 13 de Outubro de 2012",
            "badge": "CRÔNICA DOS 25 ANOS",
            "autor": "Gumae Carvalho (87/088)",
            "periodo": "EPCAR • Barbacena",
            "conteudo": (
                "Do primeiro toque da alvorada no 'aloginásio' ao som do despertador do Nogueira e "
                "do bater seco dos cadeados nos armários, às instruções do Cap. Olney no cinema "
                "('Diaaaabo, menino!'), à madrugada com pó de guaraná, à 'Sopa de Conan', ao "
                "'Feijão Perdido no Espaço', ao 'Passa-Passa Baruel' e ao exemplo eterno do "
                "Maj. Dilzon Prudente Filho: 'Não tem xi-xi, minha nega... O exemplo é uma pregação silenciosa.'"
            ),
            "citacao": (
                "A sensação que tenho, no fundo de meu coração, é a de que, o que foi realidade um dia, "
                "há 25 anos, hoje é para mim um sonho que promete durar a vida toda."
            ),
            "tag": "Memória Histórica • 25 Anos",
            "ordem": 1,
        },
        {
            "titulo": "O Encontro com um Desconhecido no Metrô de São Paulo",
            "badge": "CAUSO DE CASERNA",
            "autor": "Alexandre Calixto (Turma 85)",
            "periodo": "Abril de 2011 • São Paulo",
            "conteudo": (
                "Passados 23 anos sem contato, no vagão lotado da Linha Azul rumo ao Jabaquara, "
                "Calixto reconheceu pelo 'HD cerebral de Barbacena' o ex-bicho Edgardo Facin em missão "
                "em SP. O abraço no metrô provou que o laço da Nascente do Poder Aéreo resiste ao tempo."
            ),
            "citacao": "BQano é BQano — com a devida extensão aos irmãos da AFA que se juntaram às nossas asas.",
            "tag": "Irmandade BQ85 & BQ87",
            "ordem": 2,
        },
        {
            "titulo": "Qual o Bizu, Mestre? (Prof. F. Victor)",
            "badge": "TRADIÇÃO DE ENSINO",
            "autor": "Gumae Carvalho (87/088)",
            "periodo": "Aula Inaugural de 1987 • Cinema EPCAR",
            "conteudo": (
                "Na solenidade de abertura no Cinema da EPCAR, sobressaiu a figura inesquecível do "
                "professor de História Geral F. Victor, a 'Patativa da Mantiqueira'. Às vésperas das "
                "provas, diante do coro 'Qual o bizu, mestre?', indicava sutilmente as páginas nobres do saber."
            ),
            "citacao": "",
            "tag": "Cinema EPCAR • Mestres de 1987",
            "ordem": 3,
        },
        {
            "titulo": "O Chamado e a Irmandade 87/90",
            "badge": "VOCAÇÃO & AMIZADE",
            "autor": "Cel. Av. Rodrigo Guastini",
            "periodo": "29 Anos de Força Aérea",
            "conteudo": (
                "Reflexão emocionante sobre quase três décadas de voo na FAB — instrução na AFA, "
                "comando de esquadrão e missões em mais de 60 países — e o profundo respeito pelos "
                "amigos que seguiram novos horizontes fora da caserna."
            ),
            "citacao": (
                "Ver um amigo indo embora da caserna era o dia mais difícil para mim... "
                "Mas a nossa fraternidade jamais teve fim."
            ),
            "tag": "AFA 90 • Cavaleiros do Ar",
            "ordem": 4,
        },
        {
            "titulo": "Wong, In Memoriam...",
            "badge": "TRIBUTO FRATERNO",
            "autor": "Mauro Rogério & Elton Vieira",
            "periodo": "Junho de 2015",
            "conteudo": (
                "Homenagem comovente ao saudoso Major Wilson ('Wong' / 'China'), relembrando a "
                "'Liga da Justiça' em Barbacena, os gibis, a Esquadrilha Áquila, o apartamento "
                "na AFA, a recepção em Manaus (1997) e o convívio no CCEM (2011)."
            ),
            "citacao": "Que cuidemos uns dos outros e mantenhamos vivo o entusiasmo pela vida e pela turma.",
            "tag": "In Memoriam • Maj. Wong",
            "ordem": 5,
        },
        {
            "titulo": "Diplomação Solene de Aluno Honorário",
            "badge": "JUBILEU DE PÉROLA",
            "autor": "Gilberto Santos (com William Robert Eckert)",
            "periodo": "Novembro de 2017 • Barbacena",
            "conteudo": (
                "Em um dos momentos mais marcantes dos 30 Anos em Barbacena, a turma diplomou "
                "Gilberto Santos como Aluno Honorário em tributo ao seu saudoso irmão integrante do "
                "Esquadrão 87/90."
            ),
            "citacao": (
                "Sinto-me totalmente honrado pela melhor homenagem que poderiam ter prestado à memória "
                "de meu saudoso irmão e à minha pessoa. BQ — Non Multa, Sed Multum!"
            ),
            "tag": "Barbacena • 30 Anos",
            "ordem": 6,
        },
    ]


def main() -> int:
    json_path = PROJECT_ROOT / "03_preenchidos" / "integrantes_enriquecidos.json"
    if not json_path.is_file():
        raise FileNotFoundError(f"Base JSON não encontrada: {json_path}")

    with json_path.open("r", encoding="utf-8") as f:
        raw_members = json.load(f)

    icons_created = build_icons(APP_DIR / "frontend" / "assets" / "icons")
    media_created = build_media(APP_DIR / "frontend" / "assets" / "media")

    portraits_dir = APP_DIR / "frontend" / "assets" / "portraits"
    portraits_dir.mkdir(parents=True, exist_ok=True)
    portraits_1989_dir = APP_DIR / "frontend" / "assets" / "portraits_1989"
    portraits_1989_dir.mkdir(parents=True, exist_ok=True)

    # Limpa retratos antigos antes de reotimizar para evitar sobras obsoletas
    for old_file in portraits_dir.glob("*.jpg"):
        old_file.unlink()
    for old_file in portraits_1989_dir.glob("*.jpg"):
        old_file.unlink()

    init_db(DATABASE_PATH)
    now_iso = now_br_iso()

    portraits_count = 0
    portraits_1989_count = 0
    prepared_members: list[dict] = []

    for m in raw_members:
        num = str(m.get("num", "")).strip()
        guerra = str(m.get("guerra", "")).strip()
        status = str(m.get("status", "civil")).strip() or "civil"
        posto_atual = sanitize_posto_atual(num, status, str(m.get("posto_atual", "")))

        src_portrait = resolve_portrait_source(str(m.get("foto", "")))
        foto_url = ""
        if src_portrait is not None:
            out_name = safe_ascii_filename(src_portrait.name)
            dst_portrait = portraits_dir / out_name
            optimize_jpeg(src_portrait, dst_portrait, (280, 280), quality=82)
            foto_url = f"/assets/portraits/{out_name}"
            portraits_count += 1

        src_portrait_1989 = resolve_portrait_source(str(m.get("foto_1989", "")))
        foto_1989_url = ""
        if src_portrait_1989 is not None:
            out_name_89 = safe_ascii_filename(src_portrait_1989.name)
            dst_portrait_89 = portraits_1989_dir / out_name_89
            optimize_jpeg(src_portrait_1989, dst_portrait_89, (280, 280), quality=80)
            foto_1989_url = f"/assets/portraits_1989/{out_name_89}"
            portraits_1989_count += 1

        prepared_members.append(
            {
                "num": num,
                "guerra": guerra,
                "apelido": str(m.get("apelido", "")).strip(),
                "nome": str(m.get("nome", "")).strip(),
                "origem": str(m.get("origem", "BQ")).strip() or "BQ",
                "status": status,
                "posto_original": str(m.get("posto_original", "")).strip(),
                "posto_atual": posto_atual,
                "posto": str(m.get("posto", "")).strip(),
                "local": str(m.get("local", "")).strip(),
                "localidade": str(m.get("localidade", "")).strip(),
                "destaque": str(m.get("destaque", "")).strip(),
                "resumo_profissional": str(m.get("resumo_profissional", "")).strip(),
                "linkedin": str(m.get("linkedin", "")).strip(),
                "foto_url": foto_url,
                "foto_1989_url": foto_1989_url,
                "cidade_origem_1989": str(m.get("cidade_origem_1989") or "").strip(),
                "data_falecimento": str(m.get("data_falecimento") or "").strip(),
                "local_falecimento": str(m.get("local_falecimento") or "").strip(),
                "updated_at": now_iso,
            }
        )

    milestones = get_milestones_seed()
    stories = get_stories_seed()

    with get_connection(DATABASE_PATH) as conn:
        conn.execute("DELETE FROM members")
        conn.executemany(
            """
            INSERT INTO members (
                num, guerra, apelido, nome, origem, status, posto_original,
                posto_atual, posto, local, localidade, destaque,
                resumo_profissional, linkedin, foto_url, foto_1989_url,
                cidade_origem_1989, data_falecimento, local_falecimento, updated_at
            ) VALUES (
                :num, :guerra, :apelido, :nome, :origem, :status, :posto_original,
                :posto_atual, :posto, :local, :localidade, :destaque,
                :resumo_profissional, :linkedin, :foto_url, :foto_1989_url,
                :cidade_origem_1989, :data_falecimento, :local_falecimento, :updated_at
            )
            """,
            prepared_members,
        )

        conn.execute("DELETE FROM milestones")
        conn.executemany(
            """
            INSERT INTO milestones (ano, badge, titulo, descricao, foto_url, ordem)
            VALUES (:ano, :badge, :titulo, :descricao, :foto_url, :ordem)
            """,
            milestones,
        )

        conn.execute("DELETE FROM stories")
        conn.executemany(
            """
            INSERT INTO stories (titulo, badge, autor, periodo, conteudo, citacao, tag, ordem)
            VALUES (:titulo, :badge, :autor, :periodo, :conteudo, :citacao, :tag, :ordem)
            """,
            stories,
        )

    assets_root = APP_DIR / "frontend" / "assets"
    total_assets_bytes = sum(
        p.stat().st_size for p in assets_root.rglob("*") if p.is_file()
    )
    stats = compute_stats(prepared_members)

    print("=== RELATORIO DE BUILD DE ASSETS E SEED SQLITE ===")
    print(f"Integrantes populados: {len(prepared_members)}")
    print(f"Estatísticas: {json.dumps(stats, ensure_ascii=False)}")
    print(f"Ícones PWA gerados ({len(icons_created)}): {', '.join(icons_created)}")
    print(f"Mídias otimizadas ({len(media_created)} arquivos)")
    print(f"Retratos atuais otimizados: {portraits_count}")
    print(f"Retratos 1989 otimizados: {portraits_1989_count}")
    print(f"Tamanho total de app/frontend/assets/: {total_assets_bytes / (1024 * 1024):.2f} MB")
    print(f"Banco SQLite gravado em: {DATABASE_PATH} ({DATABASE_PATH.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
