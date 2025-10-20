import json
import sys
import pandas as pd
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import re
import unicodedata
from urllib.parse import quote


def slugify(s: str) -> str:
    if not s:
        return ''
    s = str(s).strip().lower()
    # remove accents
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    # remove invalid chars
    s = re.sub(r'[^a-z0-9\s-]', '', s)
    # spaces to hyphens
    s = re.sub(r'\s+', '-', s)
    s = re.sub(r'-+', '-', s)
    return s


def normalize_text(s: str) -> str:
    if not s:
        return ''
    s = str(s).strip().lower()
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    return s

BODY_TYPE_CODES = {
    normalize_text('Hatch'): '479344',
    normalize_text('Sedã'): '452758',
    normalize_text('Sedan'): '452758',
    normalize_text('SUV'): '452759',
    normalize_text('Pick-Up'): '452756',
    normalize_text('Pickup'): '452756',
    normalize_text('Pick Up'): '452756',
    normalize_text('Minivan'): '452753',
    normalize_text('Monovolume'): '452752',
    normalize_text('Furgão'): '452750',
    normalize_text('Furgao'): '452750',
    normalize_text('Van'): '452755',
    normalize_text('Off-Road'): '452754',
    normalize_text('Off Road'): '452754',
}


def format_int_br(value: int) -> str:
    return f"{value:,}".replace(',', '.')


# Variáveis globais
parar_scraping = False
dados_carros = []

def criar_driver_headless():
    options = Options()
    options.headless = True  # Modo invisível

    # Adicionar argumentos para melhor compatibilidade
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('--window-size=1920,1080')

    # Configurações específicas para Windows
    options.set_preference("dom.webdriver.enabled", False)
    options.set_preference('useAutomationExtension', False)

    try:
        service = Service()  # Deixa o Selenium encontrar o geckodriver automaticamente
        driver = webdriver.Firefox(service=service, options=options)
        return driver
    except Exception as e:
        logar(f"❌ Erro ao criar driver Firefox: {e}")
        logar("💡 Verifique se Firefox e GeckoDriver estão instalados")
        raise

def logar(mensagem):
    # Remover emojis para compatibilidade Windows CP1252
    mensagem_limpa = mensagem.encode('ascii', 'ignore').decode('ascii')
    print(f"[SCRAPER] {mensagem_limpa}")

def should_stop():
    return parar_scraping

def add_dado(dado):
    dados_carros.append(dado)
    try:
        # Emite evento incremental para streaming em tempo real
        print("EVENT_JSON:" + json.dumps(dado, ensure_ascii=False))
        sys.stdout.flush()
    except Exception:
        pass

def scraping_olx(filtros):
    try:
        options = Options()
        options.headless = True
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')

        driver = webdriver.Firefox(service=Service(), options=options)

        # Gerar URL da OLX baseada nos filtros
        cidade = (filtros.get("cidade") or "belo-horizonte").strip().lower().replace(" ", "-")
        # limpar caracteres especiais para slug
        cidade = ''.join(ch for ch in cidade if ch.isalnum() or ch == '-')
        sub_cidade = f"/grande-belo-horizonte/{cidade}" if cidade and cidade != "belo-horizonte" else ""

        base = f"https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/estado-mg/belo-horizonte-e-regiao{sub_cidade}"
        filtros_url = []

        modelo_slug = slugify(filtros.get("modelo") or '')
        carroceria_slug = slugify(filtros.get("carroceria") or '')

        # If no brand provided but carroceria is, use /carroceria/ path
        if not filtros.get("marca") and carroceria_slug:
            base = f"https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/{carroceria_slug}/estado-mg/belo-horizonte-e-regiao{sub_cidade}"
        elif filtros.get("marca"):
            marca_slug = slugify(filtros.get("marca"))
            # Support /marca/modelo/carroceria, /marca/modelo, /marca/carroceria, /marca
            if modelo_slug and carroceria_slug:
                base = f"https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/{marca_slug}/{modelo_slug}/{carroceria_slug}/estado-mg/belo-horizonte-e-regiao{sub_cidade}"
            elif modelo_slug:
                base = f"https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/{marca_slug}/{modelo_slug}/estado-mg/belo-horizonte-e-regiao{sub_cidade}"
            elif carroceria_slug:
                # Some OLX URLs use body type as the second segment (e.g. /honda/pick-up/)
                base = f"https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/{marca_slug}/{carroceria_slug}/estado-mg/belo-horizonte-e-regiao{sub_cidade}"
            else:
                base = f"https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/{marca_slug}/estado-mg/belo-horizonte-e-regiao{sub_cidade}"

        if filtros.get("precoMin") or filtros.get("preco_min"):
            filtros_url.append(f"ps={filtros.get('precoMin', filtros.get('preco_min'))}")
        if filtros.get("precoMax") or filtros.get("preco_max"):
            filtros_url.append(f"pe={filtros.get('precoMax', filtros.get('preco_max'))}")
        if filtros.get("anoMin") or filtros.get("ano_min"):
            filtros_url.append(f"rs={filtros.get('anoMin', filtros.get('ano_min'))}")
        if filtros.get("anoMax") or filtros.get("ano_max"):
            filtros_url.append(f"re={filtros.get('anoMax', filtros.get('ano_max'))}")
        # KM filters: OLX uses 'mi' (min) and 'me' (max) in querystring
        if filtros.get('kmMin') or filtros.get('km_min'):
            filtros_url.append(f"mi={filtros.get('kmMin', filtros.get('km_min'))}")
        if filtros.get('kmMax') or filtros.get('km_max'):
            filtros_url.append(f"me={filtros.get('kmMax', filtros.get('km_max'))}")

        url = base
        if filtros_url:
            url += "?" + "&".join(filtros_url)

        logar(f"[OLX] Acessando: {url}")
        driver.get(url)

        pagina = 1
        while not should_stop() and pagina <= 5:  # Limitar a 5 páginas para não demorar muito
            logar(f"[OLX] Pagina {pagina}")
            try:
                # wait for any ad-like element to appear
                WebDriverWait(driver, 15).until(EC.presence_of_element_located((By.CSS_SELECTOR, 'section.olx-adcard, li[data-lurker-listitemid], a[data-testid="ad-card"], .sc-1fcmfeb-2')))
            except:
                logar("[OLX] Nenhum anuncio encontrado ou pagina nao carregou (fallback check). Tentando seletores alternativos.")

            # Try multiple possible selectors to find ads (fallbacks for markup changes)
            anuncios = []
            try:
                anuncios = driver.find_elements(By.CSS_SELECTOR, 'section.olx-adcard')
            except:
                anuncios = []
            if not anuncios:
                try:
                    anuncios = driver.find_elements(By.CSS_SELECTOR, 'li[data-lurker-listitemid], a[data-testid="ad-card"], .sc-1fcmfeb-2, div.sc-1fcmfeb-2')
                except:
                    anuncios = []

            # Final fallback: any anchor inside main list that looks like an ad
            if not anuncios:
                try:
                    anchors = driver.find_elements(By.CSS_SELECTOR, 'a[href^="https://www.olx.com.br/ans/"], a[href*="/anuncio/"]')
                    anuncios = anchors[:30]
                except:
                    anuncios = []

            if not anuncios:
                logar("[OLX] Nenhum anuncio detectado com seletores conhecidos. Salvando snapshot para analise.")
                try:
                    with open('olx_page_snapshot.html', 'w', encoding='utf-8') as f:
                        f.write(driver.page_source[:100000])
                except:
                    pass
                break

            for anuncio in anuncios:
                if should_stop():
                    break
                try:
                    # Attempt to extract name/value/image from ad container or anchor
                    nome = ""
                    try:
                        nome = anuncio.find_element(By.CSS_SELECTOR, 'h2').text.strip()
                    except:
                        try:
                            nome = anuncio.text.split('\n')[0].strip()
                        except:
                            nome = ''
                    imagem = ''
                    try:
                        img_el = anuncio.find_element(By.CSS_SELECTOR, 'picture img')
                        imagem = img_el.get_attribute('src')
                    except:
                        try:
                            img_el = anuncio.find_element(By.CSS_SELECTOR, 'img')
                            imagem = img_el.get_attribute('src')
                        except:
                            imagem = ''
                    valor = ''
                    price_selectors = [
                        'span[data-testid="ad-price"]',
                        'div[data-testid="ad-price"]',
                        'span[data-testid="listing-card-price"]',
                        '.olx-adcard__price',
                        '.sc-1fcmfeb-4',
                        '.ad-card__price',
                        '.price',
                    ]
                    for selector in price_selectors:
                        try:
                            price_el = anuncio.find_element(By.CSS_SELECTOR, selector)
                            text = price_el.text.strip()
                            if text:
                                valor = text
                                break
                        except Exception:
                            continue
                    if not valor:
                        try:
                            raw_text = anuncio.text
                            if raw_text:
                                for line in [line.strip() for line in raw_text.splitlines() if line.strip()]:
                                    cleaned = line.replace('\u00a0', ' ')
                                    if 'R$' in cleaned:
                                        valor = cleaned
                                        break
                        except Exception:
                            valor = ''
                    km = ''
                    try:
                        detalhes = anuncio.find_elements(By.CSS_SELECTOR, '.olx-adcard__detail')
                        km = detalhes[0].get_attribute('aria-label') if detalhes else ''
                    except:
                        km = ''
                    local = ''
                    try:
                        local = anuncio.find_element(By.CSS_SELECTOR, '.olx-adcard__location').text.strip()
                    except:
                        local = ''
                    link = ''
                    try:
                        link = anuncio.get_attribute('href') or anuncio.find_element(By.CSS_SELECTOR, 'a').get_attribute('href')
                    except:
                        link = ''

                    # Aplicar filtros adicionais locais (modelo, km, carroceria) usando normalização
                    modelo = normalize_text(filtros.get('modelo') or '')
                    nome_norm = normalize_text(nome)
                    if modelo and modelo not in nome_norm:
                        continue
                    carroceria = normalize_text(filtros.get('carroceria') or '')
                    if carroceria and carroceria not in nome_norm:
                        continue
                    try:
                        km_numbers = ''.join(ch for ch in km if ch.isdigit())
                        if km_numbers:
                            vkm = int(km_numbers)
                            kmin = int(filtros.get('kmMin') or filtros.get('km_min') or 0)
                            kmax = int(filtros.get('kmMax') or filtros.get('km_max') or 0) or 10**9
                            if vkm < kmin or vkm > kmax:
                                continue
                    except Exception:
                        pass

                    add_dado({
                        "Nome do Carro": nome,
                        "Valor": valor,
                        "KM": km,
                        "Localização": local,
                        "Imagem": imagem,
                        "Link": link,
                        "Portal": "OLX"
                    })

                    logar(f"[OK] OLX - {nome}")
                except Exception:
                    continue

            # Próxima página: try rel=next or aria-label/title fallbacks
            try:
                next_link = None
                advanced = False

                # Prefer anchors with rel="next"
                try:
                    el = driver.find_element(By.CSS_SELECTOR, 'a[rel="next"]')
                    href = el.get_attribute('href')
                    if href:
                        next_link = href
                        advanced = True
                except Exception:
                    pass

                # aria-label / title fallbacks
                if not advanced:
                    try:
                        el = driver.find_element(By.CSS_SELECTOR, 'a[aria-label*="Próxima"], a[title*="Próxima"], a[aria-label*="Avançar"], a[title*="Avançar"]')
                        href = el.get_attribute('href')
                        if href:
                            next_link = href
                            advanced = True
                    except Exception:
                        pass

                # Inspect anchors by text content
                if not advanced:
                    try:
                        anchors = driver.find_elements(By.TAG_NAME, 'a')
                        for anchor in anchors:
                            label = normalize_text(anchor.text or '')
                            if not label:
                                continue
                            if 'proxima' in label or 'proxima pagina' in label or 'avancar' in label or 'next' in label:
                                href = anchor.get_attribute('href')
                                if href:
                                    next_link = href
                                    advanced = True
                                    break
                    except Exception:
                        pass

                # Button element wrapping the next-page anchor
                if not advanced:
                    try:
                        button = driver.find_element(By.XPATH, "//button[contains(@class,'olx-core-button')][descendant::a]")
                        anchor = button.find_element(By.TAG_NAME, 'a')
                        label = normalize_text(anchor.text or '')
                        if label and ('proxima' in label or 'proxima pagina' in label or 'avancar' in label or 'next' in label):
                            href = anchor.get_attribute('href')
                            if href:
                                next_link = href
                                advanced = True
                    except Exception:
                        pass

                if advanced and next_link:
                    driver.get(next_link)
                    pagina += 1
                    time.sleep(2)
                else:
                    break
            except Exception:
                break

        driver.quit()

    except Exception as e:
        logar(f"[ERRO] OLX - Erro: {str(e)}")

def scraping_webmotors(filtros):
    try:
        options = Options()
        options.headless = True
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')

        driver = webdriver.Firefox(service=Service(), options=options)

        cidade_uf = filtros.get("cidadeUf", filtros.get("cidade_uf", "mg-belo-horizonte"))
        ano_min = filtros.get("anoMin", filtros.get("ano_min", 2014))
        preco_max = filtros.get("precoMax", filtros.get("preco_max", 20000))
        km_max = filtros.get("kmMax", filtros.get("km_max", 60000))
        marca_slug = slugify(filtros.get('marca') or '')
        modelo_slug = slugify(filtros.get('modelo') or '')
        carroceria_slug = filtros.get('carroceria') or filtros.get('carroceria')

        def humanize(s: str) -> str:
            try:
                return re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", str(s))).strip().title()
            except Exception:
                return s

        def derive_from_link(href: str) -> tuple[str, str|None]:
            if not href:
                return ("", None)
            try:
                from urllib.parse import urlparse
                u = urlparse(href)
                segs = [seg for seg in u.path.split('/') if seg]
                # common pattern: /carros/{cidade}/{marca}/{modelo}/{versao}/.../{ano}/id
                if 'carros' in segs:
                    i = segs.index('carros')
                    parts = segs[i+1:]
                else:
                    parts = segs
                brand = humanize(parts[1]) if len(parts) > 1 else ''
                model = humanize(parts[2]) if len(parts) > 2 else ''
                version = ''
                year = None
                for p in parts:
                    if re.match(r"^(19|20)\d{2}(-\d{4})?$", p):
                        year = p.replace('-', '/')
                    elif not version and p not in {cidade_uf, brand.lower(), model.lower()} and not re.match(r"^[0-9]+$", p):
                        # rough version pick
                        version = humanize(p)
                pieces = [brand, model, version, year or '']
                name = " ".join([p for p in pieces if p]).strip()
                return (name, year)
            except Exception:
                return ("", None)

        # Build path: include marca/modelo after city if provided
        path_prefix = f"https://www.webmotors.com.br/carros/{cidade_uf}"
        if marca_slug and modelo_slug:
            path_prefix += f"/{marca_slug}/{modelo_slug}"
        elif marca_slug:
            path_prefix += f"/{marca_slug}"

        base = f"{path_prefix}/de.{ano_min}?"
        params = [
            "lkid=1022",
            "tipoveiculo=carros",
            f"estadocidade={cidade_uf.replace('-', ' ').title().replace(' ', '%20')}",
            f"anode={ano_min}",
            f"precoate={preco_max}",
            f"kmate={km_max}",
            "page=1"
        ]
        if carroceria_slug:
            params.append(f"carroceria={carroceria_slug}")
        if filtros.get('marca'):
            params.append(f"marca1={slugify(filtros.get('marca')).upper()}")
        if filtros.get('modelo'):
            params.append(f"modelo1={slugify(filtros.get('modelo')).upper()}")

        url = base + "&".join(params)

        logar(f"[WEBMOTORS] Acessando: {url}")
        driver.get(url)
        time.sleep(3)

        pagina = 1
        total_emitidos = 0
        while not should_stop():
            # Try multiple card selectors (site changes often)
            card_selectors = [
                '[data-testid="vehicle_card_oem_container"]',
                '[data-testid^="vehicle_card_"]',
                '[data-qa="vehicle-card"]',
                '[class*="VehicleCard"]',
                'a[href*="/comprar/"]',
                'div a[href*="/comprar/"]'
            ]
            carros = []
            for sel in card_selectors:
                try:
                    elems = driver.find_elements(By.CSS_SELECTOR, sel)
                    if elems and len(elems) > len(carros):
                        carros = elems
                except Exception:
                    continue

            if not carros and pagina == 1:
                logar("[WEBMOTORS] Nenhum card encontrado com seletores padrao. Salvando snapshot.")
                try:
                    with open('webmotors_page_snapshot.html', 'w', encoding='utf-8') as f:
                        f.write(driver.page_source[:250000])
                except Exception:
                    pass

            for carro in carros:
                if should_stop():
                    break
                try:
                    # Titulo
                    nome = ''
                    for sel in [
                        '[data-testid="vehicle_card_oem_title"]',
                        '[data-testid*="title"]',
                        '.vehicle-card__title',
                        '[class*="VehicleCard__Title"]',
                        'h2, h3'
                    ]:
                        try:
                            el = carro.find_element(By.CSS_SELECTOR, sel)
                            t = el.text.strip()
                            if t:
                                nome = t
                                break
                        except Exception:
                            continue

                    # Preco
                    preco = ''
                    for sel in [
                        '[data-testid="vehicle_card_oem_price"]',
                        '[data-testid*="price"]',
                        '.vehicle-card__price',
                        '[class*="Price"]',
                        'strong',
                        'span'
                    ]:
                        try:
                            el = carro.find_element(By.CSS_SELECTOR, sel)
                            t = el.text.strip()
                            if t:
                                preco = t
                                break
                        except Exception:
                            continue
                    if not preco:
                        try:
                            txt = carro.text
                            m = re.search(r"R\$\s?[\d\.,]+", txt)
                            if m:
                                preco = m.group(0)
                        except Exception:
                            pass

                    # KM
                    km = ''
                    for sel in [
                        '[data-testid="vehicle_card_oem_odometer"]',
                        '[data-testid*="odometer"]',
                        '[class*="Odometer"]',
                        'li, span'
                    ]:
                        try:
                            el = carro.find_element(By.CSS_SELECTOR, sel)
                            t = el.text.strip()
                            if 'km' in t.lower() or re.search(r"\b\d{1,3}(?:\.\d{3})*\b", t):
                                km = t
                                break
                        except Exception:
                            continue
                    if not km:
                        try:
                            txt = carro.text
                            m = re.search(r"\b\d{1,3}(?:\.\d{3})*\b\s?km", txt, re.IGNORECASE)
                            if m:
                                km = m.group(0)
                        except Exception:
                            pass

                    # Local
                    local = ''
                    for sel in [
                        '[data-testid*="location"]',
                        '.vehicle-card__location',
                        '[class*="Location"]'
                    ]:
                        try:
                            el = carro.find_element(By.CSS_SELECTOR, sel)
                            t = el.text.strip()
                            if t:
                                local = t
                                break
                        except Exception:
                            continue
                    if not local:
                        try:
                            lines = [l.strip() for l in carro.text.split('\n') if l.strip()]
                            if lines:
                                local = lines[-1]
                        except Exception:
                            pass

                    # Imagem
                    imagem = ''
                    try:
                        img = None
                        for sel in ['picture img', 'img']:
                            imgs = carro.find_elements(By.CSS_SELECTOR, sel)
                            if imgs:
                                img = imgs[0]
                                break
                        if img:
                            imagem = img.get_attribute('src') or img.get_attribute('data-src') or ''
                    except Exception:
                        pass

                    # Link
                    link = ''
                    try:
                        a = carro.find_element(By.TAG_NAME, 'a')
                        link = a.get_attribute('href') or ''
                    except Exception:
                        pass

                    if (not nome or nome.lower() in {"", "carro"}) and link:
                        derived_nome, _year = derive_from_link(link)
                        if derived_nome:
                            nome = derived_nome

                    # defaults to avoid empty fields
                    if not nome and link:
                        nome = humanize(slugify(link).replace('-', ' '))
                    if not preco:
                        preco = 'Preço não informado'
                    if not km:
                        km = 'N/A'
                    if not local:
                        local = cidade_uf.replace('-', ' ').title()

                    add_dado({
                        "Nome do Carro": nome,
                        "Valor": preco,
                        "KM": km,
                        "Localização": local,
                        "Imagem": imagem,
                        "Link": link,
                        "Portal": "Webmotors"
                    })
                    total_emitidos += 1
                except Exception:
                    continue

            # Proxima pagina (button or anchor)
            try:
                next_btn = None
                try:
                    next_btn = driver.find_element(By.CSS_SELECTOR, 'button[data-testid="next-page"]')
                except Exception:
                    pass
                if next_btn and next_btn.is_enabled():
                    driver.execute_script("arguments[0].scrollIntoView(true);", next_btn)
                    time.sleep(0.8)
                    next_btn.click()
                    pagina += 1
                    time.sleep(2)
                else:
                    # try anchor fallback
                    try:
                        a = driver.find_element(By.CSS_SELECTOR, 'a[rel="next"]')
                        href = a.get_attribute('href')
                        if href:
                            driver.get(href)
                            pagina += 1
                            time.sleep(2)
                        else:
                            # fallback: scan anchors by text
                            anchors = driver.find_elements(By.TAG_NAME, 'a')
                            moved = False
                            for an in anchors:
                                try:
                                    t = (an.text or '').strip().lower()
                                    if t in {'próxima', 'proxima', 'avançar', 'avancar', 'next'}:
                                        href2 = an.get_attribute('href')
                                        if href2:
                                            driver.get(href2)
                                            pagina += 1
                                            time.sleep(2)
                                            moved = True
                                            break
                                except Exception:
                                    continue
                            if not moved:
                                break
                    except Exception:
                        break
            except Exception:
                break

        if total_emitidos == 0:
            try:
                with open('webmotors_page_snapshot.html', 'w', encoding='utf-8') as f:
                    f.write(driver.page_source[:250000])
            except Exception:
                pass

        driver.quit()

    except Exception as e:
        logar(f"[ERRO] Webmotors - Erro: {str(e)}")

def scraping_mercado_livre(filtros):
    try:
        options = Options()
        options.headless = True
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')

        driver = webdriver.Firefox(service=Service(), options=options)

        # Build location slug: prefer cidadeMl, fallback to cidade
        localizacao_raw = filtros.get("cidadeMl") or filtros.get("cidade") or filtros.get("cidade_ml") or "belo-horizonte-minas-gerais"
        localizacao = slugify(localizacao_raw)

        def parse_int_filter(value, default=0):
            try:
                if value is None:
                    return default
                text = str(value).strip()
                if not text:
                    return default
                cleaned = re.sub(r"[^0-9]", "", text)
                return int(cleaned) if cleaned else default
            except Exception:
                return default

        ano_min = parse_int_filter(filtros.get("anoMin") or filtros.get("ano_min"), 0)
        preco_min = parse_int_filter(filtros.get("precoMin") or filtros.get("preco_min"), 0)
        preco_max = parse_int_filter(filtros.get("precoMax") or filtros.get("preco_max"), 0)
        km_min = parse_int_filter(filtros.get("kmMin") or filtros.get("km_min"), 0)
        km_max = parse_int_filter(filtros.get("kmMax") or filtros.get("km_max"), 0)

        base_url = "https://lista.mercadolivre.com.br/veiculos/"

        marca_slug = slugify(filtros.get('marca') or '')
        modelo_slug = slugify(filtros.get('modelo') or '')

        if marca_slug and modelo_slug:
            # /carros-caminhonetes/{marca}/{modelo}-em-{localizacao}/
            base_url += f"carros-caminhonetes/{marca_slug}/{modelo_slug}-em-{localizacao}/"
        elif modelo_slug and not marca_slug:
            # /{modelo}-em-{localizacao}/ (e.g. /civic-em-belo-horizonte/)
            base_url += f"{modelo_slug}-em-{localizacao}/"
        elif marca_slug:
            base_url += f"carros-caminhonetes/{marca_slug}-em-{localizacao}/"
        elif localizacao:
            base_url += f"carros-caminhonetes-em-{localizacao}/"
        else:
            base_url += "carros-caminhonetes/"

        filtros_path: list[str] = []
        if preco_min or preco_max:
            price_min_val = preco_min if preco_min else 0
            price_max_val = preco_max if preco_max else price_min_val or 0
            if price_max_val and price_min_val and price_min_val > price_max_val:
                price_min_val, price_max_val = price_max_val, price_min_val
            filtros_path.append(f"_PriceRange_{price_min_val}-{price_max_val}")
        if km_min or km_max:
            km_min_val = km_min if km_min else 0
            km_max_val = km_max if km_max else 999999
            if km_max_val and km_min_val and km_min_val > km_max_val:
                km_min_val, km_max_val = km_max_val, km_min_val
            filtros_path.append(f"_KILOMETERS_{km_min_val}km-{km_max_val}km")
        if ano_min:
            filtros_path.append(f"_YearRange_{ano_min}-0")

        carroceria_raw = filtros.get('carroceria') or ''
        carroceria_code = None
        if carroceria_raw:
            carroceria_code = BODY_TYPE_CODES.get(normalize_text(carroceria_raw))
            if carroceria_code:
                filtros_path.append("_NoIndex_True")
                filtros_path.append(f"_VEHICLE*BODY*TYPE_{carroceria_code}")

        url = base_url + ''.join(filtros_path) + "?new_categories_landing=false"

        anchor_params = []
        if km_min or km_max:
            km_min_val = km_min if km_min else 0
            km_max_val = km_max if km_max else 999999
            km_label = f"{format_int_br(km_min_val)} a {format_int_br(km_max_val)} km".replace(' ', '+') if km_min or km_max else ''
            anchor_params.extend([
                "applied_filter_id=KILOMETERS",
                "applied_filter_name=Quilômetros",
                "applied_filter_order=7",
                f"applied_value_id=[{km_min_val}km-{km_max_val}km]",
                f"applied_value_name={km_label}",
                "applied_value_order=0",
                "applied_value_results=0",
                "is_custom=false",
            ])
        if carroceria_code and carroceria_raw:
            carroceria_label_display = carroceria_raw.strip().replace(' ', '+') if carroceria_raw else ''
            anchor_params.extend([
                "applied_filter_id=VEHICLE_BODY_TYPE",
                "applied_filter_name=Tipo+de+carroceria",
                "applied_filter_order=14",
                f"applied_value_id={carroceria_code}",
                f"applied_value_name={carroceria_label_display}",
                "applied_value_order=0",
                "applied_value_results=0",
                "is_custom=false",
            ])

        anchor = ""
        if anchor_params:
            anchor = "#" + quote("&".join(anchor_params), safe='+')

        final_url = url + anchor

        logar(f"[MERCADO_LIVRE] Acessando: {final_url}")
        driver.get(final_url)
        time.sleep(2)

        carroceria_aplicada_via_url = bool(carroceria_code)

        # If a carroceria filter was provided but not mapped, try to click it in the sidebar filters
        if carroceria_raw and not carroceria_aplicada_via_url:
            try:
                desired = normalize_text(carroceria_raw)
                sections = driver.find_elements(By.CSS_SELECTOR, 'div.ui-search-filter-dl')
                for sec in sections:
                    try:
                        h3 = sec.find_element(By.CSS_SELECTOR, 'h3.ui-search-filter-dt-title')
                        if 'carroceria' in normalize_text(h3.text) or 'tipo de carroceria' in normalize_text(h3.text):
                            links = sec.find_elements(By.CSS_SELECTOR, 'a.ui-search-link')
                            for a in links:
                                try:
                                    name_el = a.find_element(By.CSS_SELECTOR, '.ui-search-filter-name')
                                    name = normalize_text(name_el.text)
                                    if desired in name:
                                        href = a.get_attribute('href')
                                        if href:
                                            logar(f"[MERCADO_LIVRE] Aplicando filtro carroceria clicando: {name}")
                                            driver.get(href)
                                            time.sleep(2)
                                            raise StopIteration
                                except Exception:
                                    continue
                    except Exception:
                        continue
            except StopIteration:
                pass
            except Exception as e:
                logar(f"[MERCADO_LIVRE] Falha ao aplicar filtro carroceria: {e}")

        pagina = 1
        while not should_stop():
            cards = driver.find_elements(By.CSS_SELECTOR, ".ui-search-result__wrapper, .ui-search-result, .ui-search-item")
            for card in cards:
                if should_stop():
                    break
                try:
                    # Nome
                    nome = ""
                    els = card.find_elements(By.CLASS_NAME, "poly-component__title")
                    if not els:
                        els = card.find_elements(By.CSS_SELECTOR, ".ui-search-item__title, .ui-search-item__title-label")
                    if els:
                        nome = els[0].text.strip()

                    # Imagem
                    imagem = ""
                    img_el = None
                    img_candidates = card.find_elements(By.CLASS_NAME, "poly-component__picture")
                    if not img_candidates or not img_candidates[0].get_attribute('src'):
                        img_candidates = card.find_elements(By.CSS_SELECTOR, ".ui-search-result__image img, img")
                    if img_candidates:
                        img_el = img_candidates[0]
                        imagem = img_el.get_attribute('src') or img_el.get_attribute('data-src') or ""

                    # Preco
                    valor = ""
                    p = card.find_elements(By.CLASS_NAME, "andes-money-amount__fraction")
                    if not p:
                        p = card.find_elements(By.CLASS_NAME, "price-tag-fraction")
                    if p:
                        valor = p[0].text

                    # Localizacao
                    local = ""
                    l = card.find_elements(By.CLASS_NAME, "poly-component__location")
                    if l:
                        local = l[0].text.strip()

                    # KM
                    km = "N/A"
                    try:
                        km_el = card.find_element(By.XPATH, ".//li[contains(text(),'Km')]")
                        km = km_el.text
                    except Exception:
                        pass

                    # Link
                    link = ""
                    a = card.find_elements(By.TAG_NAME, "a")
                    if a:
                        link = a[0].get_attribute("href") or ""

                    if nome:
                        add_dado({
                            "Nome do Carro": nome,
                            "Valor": f"R$ {valor}" if valor else "Preço não informado",
                            "KM": km,
                            "Localização": local or localizacao.replace('-', ' ').title(),
                            "Imagem": imagem,
                            "Link": link,
                            "Portal": "Mercado Livre"
                        })
                except Exception:
                    continue

            try:
                btn = driver.find_element(By.CSS_SELECTOR, "li.andes-pagination__button--next a")
                href = btn.get_attribute("href")
                if not href:
                    break
                driver.get(href)
                pagina += 1
                time.sleep(1.2)
            except Exception:
                break

        driver.quit()

    except Exception as e:
        logar(f"[ERRO] Mercado Livre - Erro: {str(e)}")

def scraping_seminovos(filtros):
    try:
        options = Options()
        options.headless = True
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')

        driver = webdriver.Firefox(service=Service(), options=options)

        # Build seminovos URL using provided filters
        marca_slug = slugify(filtros.get('marca') or '')
        modelo_slug = slugify(filtros.get('modelo') or '')

        def _num(key_variants):
            for k in key_variants:
                v = filtros.get(k)
                if v is not None and v != "":
                    try:
                        return int(v)
                    except Exception:
                        try:
                            return int(str(v).replace('.', '').replace(',', ''))
                        except Exception:
                            return None
            return None

        ano_min = _num(['anoMin', 'ano_min', 'anoMin'])
        ano_max = _num(['anoMax', 'ano_max', 'anoMax'])
        preco_min = _num(['precoMin', 'preco_min', 'precoMin'])
        preco_max = _num(['precoMax', 'preco_max', 'precoMax'])
        km_min = _num(['kmMin', 'km_min', 'kmMin'])
        km_max = _num(['kmMax', 'km_max', 'kmMax'])

        # cidade can be an id (numeric) or a slug/name
        cidade_raw = filtros.get('cidade') or filtros.get('cidade_id') or filtros.get('cidadeId') or ''
        cidade_segment = ''
        if cidade_raw:
            # prefer explicit numeric city id when provided
            if str(cidade_raw).isdigit():
                cidade_segment = f"cidade[]-{int(cidade_raw)}"
            else:
                # Some sites expect numeric city ids (e.g., Belo Horizonte => 2700).
                # Provide a small, maintainable mapping for common cities; fallback to slug.
                city_name_to_id = {
                    slugify('belo horizonte'): 2700,
                    'bh': 2700,
                    'contagem': 2922,
                    'ibirite': 3148,
                    'betim': 2707,
                    'nova-lima': 3422,
                    'sabará': 3666,
                    'sabara': 3666,
                    'santa-luzia': 3691,
                    'joao-monlevade': 3246,
                    'joão-monlevade': 3246,
                    'joao monlevade': 3246
                }
                slug = slugify(cidade_raw)
                if slug in city_name_to_id:
                    cidade_segment = f"cidade[]-{city_name_to_id[slug]}"
                else:
                    cidade_segment = f"cidade-{slug}"

        path_parts = []
        if marca_slug or modelo_slug:
            path_parts.append('carro')
            if marca_slug:
                path_parts.append(marca_slug)
            if modelo_slug:
                path_parts.append(modelo_slug)
        else:
            path_parts.append('carros')

        if cidade_segment:
            path_parts.append(cidade_segment)

        if ano_min is not None or ano_max is not None:
            amin = '' if ano_min is None else str(ano_min)
            amax = '' if ano_max is None else str(ano_max)
            path_parts.append(f"ano-{amin}-{amax}")

        if preco_min is not None or preco_max is not None:
            pmin = '' if preco_min is None else str(preco_min)
            pmax = '' if preco_max is None else str(preco_max)
            path_parts.append(f"preco-{pmin}-{pmax}")

        if km_min is not None or km_max is not None:
            kmin = '' if km_min is None else str(km_min)
            kmax = '' if km_max is None else str(km_max)
            path_parts.append(f"km-{kmin}-{kmax}")

        base_url = "https://seminovos.com.br"
        url_path = "/".join([p for p in path_parts if p])
        url = f"{base_url}/{url_path}" if url_path else f"{base_url}/carros"

        logar(f"[SEMINOVOS] Acessando: {url}")
        driver.get(url)
        time.sleep(2)

        # Scroll para carregar anuncios
        for _ in range(10):
            if should_stop():
                break
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(0.8)

        anuncios = driver.find_elements(By.CLASS_NAME, "anuncio-container")
        if not anuncios:
            logar("[SEMINOVOS] Nenhum anuncio encontrado.")
        dados = []
        for anuncio in anuncios:
            if should_stop():
                break
            try:
                script = anuncio.find_element(By.TAG_NAME, "script").get_attribute("innerHTML")
                json_data = json.loads(script)

                nome = json_data.get("name", "")
                imagem = json_data.get("image", "")
                preco = json_data.get("offers", {}).get("price", "")
                km = json_data.get("mileageFromOdometer", {}).get("value", "")
                link = json_data.get("url", "")

                try:
                    localizacao_el = anuncio.find_element(By.CLASS_NAME, "localizacao")
                    local = localizacao_el.text.strip()
                except Exception:
                    local = (cidade_raw.replace('-', ' ').title() if cidade_raw else "")

                # filtros locais (opcional): validate by ano/preco/km if provided
                if ano_min is not None:
                    try:
                        import re
                        m = re.search(r"\b(19|20)\d{2}\b", nome)
                        if m and int(m.group(0)) < int(ano_min):
                            continue
                    except Exception:
                        pass
                if ano_max is not None:
                    try:
                        import re
                        m = re.search(r"\b(19|20)\d{2}\b", nome)
                        if m and int(m.group(0)) > int(ano_max):
                            continue
                    except Exception:
                        pass
                if preco_max is not None:
                    try:
                        if preco and int(str(preco).replace(".", "").replace(",", "")) > int(preco_max):
                            continue
                    except Exception:
                        pass
                if preco_min is not None:
                    try:
                        if preco and int(str(preco).replace(".", "").replace(",", "")) < int(preco_min):
                            continue
                    except Exception:
                        pass
                if km_max is not None or km_min is not None:
                    try:
                        if km:
                            vkm = int(''.join(ch for ch in str(km) if ch.isdigit()))
                            if km_min is not None and vkm < km_min:
                                continue
                            if km_max is not None and vkm > km_max:
                                continue
                    except Exception:
                        pass

                add_dado({
                    "Nome do Carro": nome,
                    "Valor": f"R$ {preco}" if str(preco) else "Preço não informado",
                    "KM": f"{km} km" if str(km) else "N/A",
                    "Localização": local,
                    "Imagem": imagem,
                    "Link": link,
                    "Portal": "Seminovos"
                })
            except Exception:
                continue

        driver.quit()

    except Exception as e:
        logar(f"[ERRO] Seminovos - Erro: {str(e)}")

def scraping_localiza(filtros):
    try:
        options = Options()
        options.headless = True
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')

        driver = webdriver.Firefox(service=Service(), options=options)

        # Cidade padrao: mg-belo-horizonte
        cidade_uf = filtros.get("cidadeUf", filtros.get("cidade_uf", "mg-belo-horizonte")).lower()
        page = 1
        encontrados_total = 0

        while not should_stop():
            extra = []
            ano_min = filtros.get("anoMin", filtros.get("ano_min", None))
            ano_max = filtros.get("anoMax", filtros.get("ano_max", None))
            preco_min = filtros.get("precoMin", filtros.get("preco_min", None))
            preco_max = filtros.get("precoMax", filtros.get("preco_max", None))
            marca_slug = slugify(filtros.get('marca') or '')
            modelo_slug = slugify(filtros.get('modelo') or '')
            carroceria_slug = slugify(filtros.get('carroceria') or '')
            km_max = filtros.get('kmMax') or filtros.get('km_max') or None
            if ano_min: extra.append(f"anoDe={ano_min}")
            if ano_max: extra.append(f"anoAte={ano_max}")
            if preco_min: extra.append(f"PrecoDe={preco_min}")
            if preco_max: extra.append(f"PrecoAte={preco_max}")
            if carroceria_slug: extra.append(f"categorias={carroceria_slug}")
            if km_max: extra.append(f"kmAte={km_max}")
            q = ("&"+"&".join(extra)) if extra else ""

            path_suffix = ''
            if marca_slug and modelo_slug:
                path_suffix = f"/{marca_slug}/{modelo_slug}"
            elif marca_slug:
                path_suffix = f"/{marca_slug}"

            url = f"https://seminovos.localiza.com/carros/{cidade_uf}{path_suffix}?page={page}{q}"
            logar(f"[LOCALIZA] Acessando: {url}")
            driver.get(url)
            time.sleep(3)

            cards = driver.find_elements(By.CSS_SELECTOR, '[data-testid="product-card-standard"], .mui-1fobd63, .product-card')
            if not cards:
                logar("[LOCALIZA] Nenhum card encontrado. Encerrando.")
                break

            for card in cards:
                if should_stop():
                    break
                try:
                    # Nome
                    nome = ""
                    nome_el = None
                    for sel in ["h2", "[data-testid='product-card-title']", ".name-vehicle", ".title"]:
                        els = card.find_elements(By.CSS_SELECTOR, sel)
                        if els:
                            nome_el = els[0]
                            break
                    if nome_el:
                        nome = nome_el.text.replace("\n", " ").strip()

                    # Imagem
                    imagem = ""
                    img_el = None
                    for sel in ["img", "picture img"]:
                        els = card.find_elements(By.CSS_SELECTOR, sel)
                        if els:
                            img_el = els[0]
                            break
                    if img_el:
                        imagem = img_el.get_attribute("src") or img_el.get_attribute("data-src") or ""

                    # Valor
                    valor = ""
                    preco_el = None
                    for sel in ["h3", "[data-testid='product-card-price']", ".price-vehicle"]:
                        els = card.find_elements(By.CSS_SELECTOR, sel)
                        if els:
                            preco_el = els[0]
                            break
                    if preco_el:
                        valor = preco_el.text.split("\n")[0].strip()

                    # KM
                    km = "N/A"
                    detalhes = card.find_elements(By.CSS_SELECTOR, ".mui-rsig1c, .details, [class*='km'], li")
                    if detalhes:
                        try:
                            km = detalhes[0].text.strip()
                        except:
                            pass

                    # Local
                    local = ""
                    local_el = None
                    for sel in [".mui-12ksvqc", "[class*='location']", ".details"]:
                        els = card.find_elements(By.CSS_SELECTOR, sel)
                        if els:
                            local_el = els[0]
                            break
                    if local_el:
                        local = local_el.text.strip()

                    # Link
                    link = ""
                    a_el = None
                    for sel in ["a", "[data-testid='product-card-anchor']"]:
                        els = card.find_elements(By.CSS_SELECTOR, sel)
                        if els:
                            a_el = els[0]
                            break
                    if a_el:
                        href = a_el.get_attribute("href") or a_el.get_attribute("data-href") or ""
                        if href and href.startswith("/"):
                            href = "https://seminovos.localiza.com" + href
                        link = href

                    if nome:
                        add_dado({
                            "Nome do Carro": nome,
                            "Valor": valor,
                            "KM": km,
                            "Localização": local,
                            "Imagem": imagem,
                            "Link": link,
                            "Portal": "Localiza"
                        })
                        encontrados_total += 1
                except Exception:
                    continue

            # Tentativa de proxima pagina
            page += 1
            if page > 20:
                break

        logar(f"[LOCALIZA] Coletados {encontrados_total} itens.")
        driver.quit()
    except Exception as e:
        logar(f"[ERRO] Localiza - Erro: {str(e)}")


def scraping_unidas(filtros):
    try:
        options = Options()
        options.headless = True
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')

        driver = webdriver.Firefox(service=Service(), options=options)

        page = 1
        encontrados_total = 0

        # Build filter path according to provided filters
        marca_slug = slugify(filtros.get('marca') or '')
        modelo_slug = slugify(filtros.get('modelo') or '')
        carroceria_slug = slugify(filtros.get('carroceria') or '')

        # Normalize numeric filters (try several possible keys)
        def _num(key_variants, default=None):
            for k in key_variants:
                v = filtros.get(k)
                if v is not None and v != "":
                    try:
                        return int(v)
                    except Exception:
                        try:
                            return int(str(v).replace('.', '').replace(',', ''))
                        except Exception:
                            return None
            return default

        price_min = _num(['precoMin', 'preco_min', 'precoMin'])
        price_max = _num(['precoMax', 'preco_max', 'precoMax'])
        km_min = _num(['kmMin', 'km_min', 'kmMin'])
        km_max = _num(['kmMax', 'km_max', 'kmMax'])
        ano_min = _num(['anoMin', 'ano_min', 'anoMin'])
        ano_max = _num(['anoMax', 'ano_max', 'anoMax'])

        # Start building the path after /veiculos/
        path_parts = []
        if marca_slug:
            path_parts.append(marca_slug)
        if modelo_slug:
            path_parts.append(modelo_slug)

        # Location mapping for Unidas: prefer specific store slugs for Belo Horizonte
        cidade_raw = filtros.get('cidade') or filtros.get('cidade_id') or filtros.get('cidadeId') or ''
        if cidade_raw:
            slug_cidade = slugify(cidade_raw)
            # mapping for known cities to Unidas location path segment(s)
            city_unidas_mapping = {
                'belo-horizonte': 'belo-horizonte-pampulha-belo-horizonte-mg_belo-horizonte-mario-werneck-belo-horizonte-mg',
                'belo horizonte': 'belo-horizonte-pampulha-belo-horizonte-mg_belo-horizonte-mario-werneck-belo-horizonte-mg',
                'bh': 'belo-horizonte-pampulha-belo-horizonte-mg_belo-horizonte-mario-werneck-belo-horizonte-mg',
                'contagem': 'contagem-contagem-mg',
                'contagem-mg': 'contagem-contagem-mg',
                'betim': 'betim-betim-mg',
                'betim-mg': 'betim-betim-mg'
            }
            if slug_cidade in city_unidas_mapping:
                path_parts.append(city_unidas_mapping[slug_cidade])
            else:
                # fallback: append city slug as-is
                path_parts.append(slug_cidade)

        # Prices: include both lower and upper if provided
        if price_min is not None:
            path_parts.append(f"valorini-{price_min}")
        if price_max is not None:
            path_parts.append(f"valorfim-{price_max}")

        # KM: include min and/or max using kmini/kmfim patterns if available
        if km_min is not None:
            path_parts.append(f"kmini-{km_min}")
        if km_max is not None:
            path_parts.append(f"kmfim-{km_max}")

        # Year: include anoini/anofim when provided (site example uses anofim)
        if ano_min is not None:
            path_parts.append(f"anoini-{ano_min}")
        if ano_max is not None:
            path_parts.append(f"anofim-{ano_max}")

        if carroceria_slug:
            path_parts.append(f"categoria-{carroceria_slug}")

        base_path = "/".join(path_parts)
        if base_path:
            base_prefix = f"https://seminovos.unidas.com.br/veiculos/{base_path}"
        else:
            base_prefix = "https://seminovos.unidas.com.br/veiculos"

        # Ensure base_prefix does not end with a trailing slash (so query params start with ?)
        if base_prefix.endswith('/'):
            base_prefix = base_prefix.rstrip('/')

        while not should_stop():
            url = f"{base_prefix}?page={page}&perpage=24&order=destaque:desc&layout=grid"
            logar(f"[UNIDAS] Acessando: {url}")
            driver.get(url)
            time.sleep(3)

            # Fecha possiveis modais de geolocalizacao
            try:
                modals = driver.find_elements(By.CLASS_NAME, "geo-modal-close")
                for modal in modals:
                    try:
                        driver.execute_script("arguments[0].scrollIntoView(true);", modal)
                        time.sleep(0.5)
                        modal.click()
                        time.sleep(0.5)
                    except Exception:
                        try:
                            driver.execute_script("arguments[0].click();", modal)
                        except Exception:
                            pass
            except Exception:
                pass

            # Apply location filter by opening the geo modal and typing city (if provided)
            cidade_raw = filtros.get('cidade') or filtros.get('cidade_id') or filtros.get('cidadeId') or ''
            if cidade_raw:
                try:
                    # click the location input to open modal
                    clicked = False
                    for sel in ['.location-input', '.location-content', '.container-input-geo', '.location-selected']:
                        try:
                            el = driver.find_element(By.CSS_SELECTOR, sel)
                            driver.execute_script("arguments[0].scrollIntoView(true);", el)
                            time.sleep(0.3)
                            el.click()
                            clicked = True
                            time.sleep(0.6)
                            break
                        except Exception:
                            continue

                    # If modal opened, find the input and type city, then confirm
                    if clicked:
                        try:
                            # normalize city text for typing
                            city_to_type = str(cidade_raw)
                            inp = WebDriverWait(driver, 3).until(EC.presence_of_element_located((By.ID, 'geo-city-select')))
                            driver.execute_script("arguments[0].value = ''; arguments[0].dispatchEvent(new Event('input'))", inp)
                            time.sleep(0.2)
                            inp.send_keys(city_to_type)
                            time.sleep(1.0)
                            # trigger input event via JS to notify frameworks
                            driver.execute_script("var e = new Event('input', {bubbles:true}); document.getElementById('geo-city-select').dispatchEvent(e);")
                            time.sleep(1.0)

                            # Try to select first suggestion if appears
                            try:
                                first_sugg = driver.find_element(By.CSS_SELECTOR, '.geo-modal-list li, .suggestion-item, .vue-geo-suggestion')
                                driver.execute_script("arguments[0].scrollIntoView(true);", first_sugg)
                                time.sleep(0.2)
                                first_sugg.click()
                                time.sleep(0.4)
                            except Exception:
                                # fallback: press Enter
                                try:
                                    inp.send_keys('\n')
                                    time.sleep(0.5)
                                except Exception:
                                    pass

                            # click confirm button if enabled
                            try:
                                confirm = driver.find_element(By.CSS_SELECTOR, '.geo-modal-button-confirm')
                                if confirm and confirm.is_enabled():
                                    driver.execute_script("arguments[0].click();", confirm)
                                    time.sleep(0.8)
                            except Exception:
                                pass
                        except Exception:
                            pass
                except Exception:
                    pass

            # Track count before processing page to detect no-new-results condition
            before_count = encontrados_total

            cards = driver.find_elements(By.CSS_SELECTOR, ".new-card, .card, [class*='vehicle-card']")
            if not cards:
                logar("[UNIDAS] Nenhum card encontrado nesta página. Encerrando.")
                break

            for card in cards:
                if should_stop():
                    break
                try:
                    # Nome (junta nome + info)
                    nome = ""
                    nome_parts = []
                    for sel in [".name-vehicle", ".info-vehicle", "h2", "h3", ".title", ".vehicle-name"]:
                        for el in card.find_elements(By.CSS_SELECTOR, sel):
                            t = el.text.strip()
                            if t and t not in nome_parts:
                                nome_parts.append(t)
                    nome = (" ".join(nome_parts)).strip()

                    # Imagem
                    imagem = ""
                    img_el = None
                    for sel in [".card-image", "img", "picture img"]:
                        els = card.find_elements(By.CSS_SELECTOR, sel)
                        if els:
                            img_el = els[0]
                            break
                    if img_el:
                        imagem = img_el.get_attribute("src") or img_el.get_attribute("data-src") or ""

                    # Valor
                    valor = ""
                    preco_el = None
                    for sel in [".price-vehicle", "[class*='price']", "h3", "strong.price"]:
                        els = card.find_elements(By.CSS_SELECTOR, sel)
                        if els:
                            preco_el = els[0]
                            break
                    if preco_el:
                        valor = preco_el.text.strip()

                    # KM e Local
                    km = "N/A"
                    local = ""
                    details = card.find_elements(By.CSS_SELECTOR, ".details, li, [class*='km'], [class*='local']")
                    if details:
                        try:
                            if len(details) > 1:
                                km = details[1].text.strip() or km
                                local = details[0].text.strip() or local
                            else:
                                for d in details:
                                    txt = d.text.lower()
                                    if 'km' in txt:
                                        km = d.text.strip()
                                    if any(k in txt for k in ['bh', 'belo', 'mg']):
                                        local = d.text.strip()
                        except:
                            pass

                    # Link
                    link = ""
                    a_el = None
                    for sel in ["a", "[data-testid='card-link']"]:
                        els = card.find_elements(By.CSS_SELECTOR, sel)
                        if els:
                            a_el = els[0]
                            break
                    if a_el:
                        link = a_el.get_attribute("href") or ""

                    if nome:
                        add_dado({
                            "Nome do Carro": nome,
                            "Valor": valor,
                            "KM": km,
                            "Localização": local,
                            "Imagem": imagem,
                            "Link": link,
                            "Portal": "Unidas"
                        })
                        encontrados_total += 1
                except Exception:
                    continue

            # If this page did not add any new items, stop to avoid infinite loops
            if encontrados_total == before_count:
                logar("[UNIDAS] Nenhum novo anúncio coletado nesta página. Encerrando.")
                break

            page += 1
            if page > 40:
                break

        logar(f"[UNIDAS] Coletados {encontrados_total} itens.")
        driver.quit()
    except Exception as e:
        logar(f"[ERRO] Unidas - Erro: {str(e)}")


def executar_scraping(filtros_json):
    global dados_carros, parar_scraping
    dados_carros = []
    parar_scraping = False

    try:
        logar(f"[DEBUG] JSON recebido: {repr(filtros_json)}")
        logar(f"[DEBUG] Tamanho: {len(filtros_json)} caracteres")

        if not filtros_json or filtros_json.strip() == '':
            logar("[ERRO] JSON vazio recebido")
            return json.dumps([])

        filtros = json.loads(filtros_json)

        logar("[INICIO] Iniciando scraping de carros...")

        allowed = set()
        portals = filtros.get('portals')
        if isinstance(portals, list) and portals:
            try:
                allowed = set([str(p) for p in portals])
            except Exception:
                allowed = set()

        def can(p: str) -> bool:
            return (len(allowed) == 0) or (p in allowed)

        if can('OLX'):
            scraping_olx(filtros)
        if can('Webmotors'):
            scraping_webmotors(filtros)
        if can('Mercado Livre'):
            scraping_mercado_livre(filtros)
        if can('Seminovos'):
            scraping_seminovos(filtros)
        if can('Localiza'):
            scraping_localiza(filtros)
        if can('Unidas'):
            scraping_unidas(filtros)

        if dados_carros:
            df = pd.DataFrame(dados_carros)
            df.to_excel("anuncios_carros.xlsx", index=False)
            logar(f"[OK] Planilha 'anuncios_carros.xlsx' gerada com {len(dados_carros)} carros.")
            try:
                print("EVENT_EXCEL_SAVED:anuncios_carros.xlsx")
                sys.stdout.flush()
            except Exception:
                pass

            return json.dumps(dados_carros, ensure_ascii=False)
        else:
            logar("[AVISO] Nenhum carro encontrado.")
            return json.dumps([])

    except Exception as e:
        logar(f"[ERRO] Erro geral: {str(e)}")
        return json.dumps([])

if __name__ == "__main__":
    if len(sys.argv) > 1:
        filtros_json = sys.argv[1]
        resultado = executar_scraping(filtros_json)
        print("RESULTADO_JSON:" + resultado)
    else:
        logar("[ERRO] Uso: python car_scraper.py '{\"ano_min\": 2014, \"preco_max\": 20000}'")
