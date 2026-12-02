import os
import shutil
import zipfile
import subprocess
import struct
import tkinter as tk
from tkinter import messagebox, scrolledtext
import webbrowser
import re
import traceback
import threading

# Importação da biblioteca de Drag & Drop
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    print("ERRO: Você precisa instalar a biblioteca tkinterdnd2.")
    print("Execute: pip install tkinterdnd2")
    exit()

# Importação do Motor FFmpeg Embutido (Vídeo e Imagens)
try:
    import imageio_ffmpeg
    TEM_FFMPEG = True
except ImportError:
    TEM_FFMPEG = False

# Importação do Renderizador de Vetores SVG
try:
    import resvg_py
    TEM_RESVG = True
except ImportError:
    TEM_RESVG = False

# Importação da biblioteca para API
try:
    import requests
    TEM_REQUESTS = True
except ImportError:
    TEM_REQUESTS = False

# =========================================================
# CONFIGURAÇÃO DA API (iLoveAPI) e REGRAS DE DIMENSÃO
# =========================================================
PUBLIC_KEY = "project_public_959a38b6d7cbc3c79b8b79aa176ffa15_Xb49ef5dcd6babfec61fbcf2eda40794a3cee"
LARGURA_MAXIMA_PX = 1500


class AutomacaoApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Organizador Web Pro - FFmpeg & Resvg")
        self.root.geometry("500x850")

        self.root.drop_target_register(DND_FILES)
        self.root.dnd_bind('<<Drop>>', self.soltar_arquivo)

        self.fila_arquivos = []
        self.processando = False
        self.threads_ativas = []

        self.label_instrucao = tk.Label(
            root,
            text="ARRASTE UM OU VÁRIOS ARQUIVOS ZIP AQUI",
            font=("Arial", 18, "bold"),
            fg="#333",
            bg="#e0e0e0",
            pady=20
        )
        self.label_instrucao.pack(fill=tk.X, pady=10)

        frame_opcoes = tk.Frame(root)
        frame_opcoes.pack(pady=5)

        tk.Label(frame_opcoes, text="Método de Compressão de Imagens:", font=("Arial", 10, "bold")).pack(anchor="w")

        self.metodo_compressao = tk.StringVar(value="nenhuma" if not TEM_REQUESTS else "api")

        rb_nenhuma = tk.Radiobutton(
            frame_opcoes,
            text="Nenhuma (Apenas organizar e aplicar limite de 1500px)",
            variable=self.metodo_compressao,
            value="nenhuma"
        )
        rb_nenhuma.pack(anchor="w")

        rb_api = tk.Radiobutton(
            frame_opcoes,
            text="Avançada na Nuvem (iLoveAPI) - Com Status e %",
            variable=self.metodo_compressao,
            value="api"
        )
        rb_api.pack(anchor="w")

        if not TEM_REQUESTS:
            rb_api.config(state=tk.DISABLED, text="Avançada na Nuvem (Requer 'pip install requests')")

        self.log_area = scrolledtext.ScrolledText(root, width=120, height=30, state='disabled', font=("Consolas", 10))
        self.log_area.pack(pady=15, padx=15)

        self.log_area.tag_config('error', background='black', foreground='#FF5555', font=("Consolas", 11, "bold"))
        self.log_area.tag_config('warning', background='#FFFACD', foreground='#D2691E', font=("Consolas", 10, "bold"))
        self.log_area.tag_config('success', foreground='#2E8B57', font=("Consolas", 10, "bold"))
        self.log_area.tag_config('alert_format', background='#FFD700', foreground='#B22222', font=("Consolas", 12, "bold"))
        self.log_area.tag_config('api_info', foreground='#0000FF', font=("Consolas", 10, "italic"))
        self.log_area.tag_config('fila', background='#E0F7FA', foreground='#006064', font=("Consolas", 11, "bold"))
        self.log_area.tag_config('video', background='#4B0082', foreground='#00FFFF', font=("Consolas", 11, "bold"))

        self.log("Sistema pronto. Arraste vários projetos ZIP para adicionar à fila.")
        if not TEM_FFMPEG:
            self.log("A biblioteca 'imageio-ffmpeg' não foi encontrada. Instale com: pip install imageio-ffmpeg", "warning")
        if not TEM_RESVG:
            self.log("A biblioteca 'resvg-py' não foi encontrada. Instale com: pip install resvg-py", "warning")

    def log(self, mensagem, level='normal'):
        self.log_area.config(state='normal')
        if level == 'error':
            self.log_area.insert(tk.END, f"\n[ !!! ERRO !!! ] {mensagem}\n", 'error')
        elif level == 'warning':
            self.log_area.insert(tk.END, f"[ AVISO ] {mensagem}\n", 'warning')
        elif level == 'success':
            self.log_area.insert(tk.END, f"[ OK ] {mensagem}\n", 'success')
        elif level == 'alert_format':
            self.log_area.insert(tk.END, f"\n{mensagem}\n", 'alert_format')
        elif level == 'api_info':
            self.log_area.insert(tk.END, f"       {mensagem}\n", 'api_info')
        elif level == 'fila':
            self.log_area.insert(tk.END, f"\n{mensagem}\n", 'fila')
        elif level == 'video':
            self.log_area.insert(tk.END, f"{mensagem}\n", 'video')
        else:
            self.log_area.insert(tk.END, mensagem + "\n")
        self.log_area.see(tk.END)
        self.log_area.config(state='disabled')
        self.root.update()

    # =========================================================
    # 1. MOTOR DO FFMPEG EMBUTIDO (SUBPROCESS + NO_WINDOW)
    # =========================================================
    def obter_ffmpeg_exe(self):
        """Retorna o caminho do executável FFmpeg embutido pelo imageio-ffmpeg."""
        if not TEM_FFMPEG:
            raise RuntimeError("A biblioteca 'imageio-ffmpeg' não está instalada. Execute: pip install imageio-ffmpeg")
        return imageio_ffmpeg.get_ffmpeg_exe()

    def executar_ffmpeg(self, argumentos):
        """Executa comandos do FFmpeg em segundo plano ocultando a janela no Windows."""
        ffmpeg_exe = self.obter_ffmpeg_exe()
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        comando = [ffmpeg_exe] + argumentos

        return subprocess.run(
            comando,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            errors='replace',
            creationflags=creationflags
        )

    # =========================================================
    # 2. CONVERSÃO DE VÍDEO (.MP4 -> .WEBM COM VP9 E OPUS)
    # =========================================================
    def converter_mp4_para_webm(self, arquivo_entrada, arquivo_saida):
        """Converte vídeo .mp4 para .webm usando libvpx-vp9 (-crf 30 -b:v 0) e libopus."""
        if not os.path.exists(arquivo_entrada):
            self.root.after(0, self.log, f"Arquivo de vídeo não encontrado: {arquivo_entrada}", 'error')
            return False

        if not TEM_FFMPEG:
            self.root.after(0, self.log, "Biblioteca 'imageio-ffmpeg' ausente para converter vídeo.", 'error')
            return False

        argumentos = [
            "-y",
            "-i", arquivo_entrada,
            "-c:v", "libvpx-vp9",
            "-crf", "30",
            "-b:v", "0",
            "-c:a", "libopus",
            arquivo_saida
        ]

        resultado = self.executar_ffmpeg(argumentos)
        if resultado.returncode == 0 and os.path.exists(arquivo_saida):
            return True

        detalhe_erro = resultado.stderr.strip().splitlines()[-1] if resultado.stderr else "Falha desconhecida no FFmpeg."
        self.root.after(0, self.log, f"Erro ao converter '{os.path.basename(arquivo_entrada)}': {detalhe_erro}", 'error')
        return False

    def converter_mp4_para_webm_bg(self, arquivo_entrada, arquivo_saida, nome_original, nome_novo):
        """Wrapper assíncrono para rodar a conversão de vídeo em thread dedicada."""
        sucesso = self.converter_mp4_para_webm(arquivo_entrada, arquivo_saida)
        if sucesso:
            try:
                os.remove(arquivo_entrada)
            except OSError:
                pass
            self.root.after(0, self.log, f"   [VÍDEO] Sucesso! '{nome_original}' convertido para img/{nome_novo}", 'success')

    # =========================================================
    # 3. CONVERSÃO E REDIMENSIONAMENTO DE VETOR (.SVG -> .PNG)
    # =========================================================
    def converter_svg_para_png(self, caminho_svg, caminho_png, largura=None, altura=None):
        """
        Renderiza um vetor .svg para .png com resvg_py aplicando largura/altura opcionais
        diretamente na renderização vetorial.
        """
        if not TEM_RESVG:
            self.log("Biblioteca 'resvg-py' ausente. Instale com: pip install resvg-py", 'error')
            return False

        try:
            caminho_svg_abs = os.path.abspath(caminho_svg)

            # Se apenas uma dimensão foi informada, calcula a outra proporcionalmente a partir do vetor original
            if (largura is not None) ^ (altura is not None):
                bytes_base = resvg_py.svg_to_bytes(svg_path=caminho_svg_abs, width=None, height=None)
                larg_nat, alt_nat = struct.unpack('>II', bytes_base[16:24])
                if largura is not None and larg_nat > 0:
                    altura = max(1, round(alt_nat * (largura / larg_nat)))
                elif altura is not None and alt_nat > 0:
                    largura = max(1, round(larg_nat * (altura / alt_nat)))

            png_bytes = resvg_py.svg_to_bytes(
                svg_path=caminho_svg_abs,
                width=int(largura) if largura is not None else None,
                height=int(altura) if altura is not None else None
            )

            with open(caminho_png, "wb") as f_out:
                f_out.write(png_bytes)

            return True
        except Exception as e:
            self.log(f"Erro ao converter SVG '{os.path.basename(caminho_svg)}': {e}", 'error')
            return False

    # =========================================================
    # 4. REDIMENSIONAMENTO DE IMAGENS COMUNS (.PNG, .JPG, .WEBP)
    # =========================================================
    def obter_dimensoes_imagem(self, caminho_imagem):
        """Obtém (largura, altura) da imagem inspecionando os metadados via FFmpeg."""
        if not TEM_FFMPEG or not os.path.exists(caminho_imagem):
            return None, None

        resultado = self.executar_ffmpeg(["-hide_banner", "-i", caminho_imagem])
        saida_meta = resultado.stderr or ""

        match = re.search(r'Stream #[^\n]*Video:[^\n]*?,\s*(\d+)x(\d+)(?:[\s,]|$)', saida_meta)
        if match:
            return int(match.group(1)), int(match.group(2))
        return None, None

    def redimensionar_imagem(self, caminho_entrada, caminho_saida=None, largura=None, altura=None):
        """
        Redimensiona imagens comuns (.png, .jpg, .jpeg, .webp) usando FFmpeg (-vf scale=largura:altura).
        Usa -1 automaticamente na dimensão omitida para preservar a proporção original.
        """
        if largura is None and altura is None:
            return False

        if not TEM_FFMPEG:
            self.log("Biblioteca 'imageio-ffmpeg' ausente para redimensionar imagens.", 'error')
            return False

        escala_w = int(largura) if largura is not None else -1
        escala_h = int(altura) if altura is not None else -1

        mesmo_arquivo = (caminho_saida is None) or (os.path.abspath(caminho_entrada) == os.path.abspath(caminho_saida))
        if mesmo_arquivo:
            pasta = os.path.dirname(caminho_entrada)
            nome, ext = os.path.splitext(os.path.basename(caminho_entrada))
            alvo_render = os.path.join(pasta, f"__tmp_scale_{nome}{ext}")
        else:
            alvo_render = caminho_saida
            ext = os.path.splitext(caminho_saida)[1]

        ext_lower = ext.lower()
        argumentos = [
            "-y",
            "-i", caminho_entrada,
            "-vf", f"scale={escala_w}:{escala_h}",
            "-frames:v", "1"
        ]

        # Preserva fidelidade visual de saída conforme o formato
        if ext_lower in ['.jpg', '.jpeg']:
            argumentos += ["-q:v", "2"]
        elif ext_lower == '.webp':
            argumentos += ["-quality", "90"]

        argumentos.append(alvo_render)

        resultado = self.executar_ffmpeg(argumentos)
        if resultado.returncode == 0 and os.path.exists(alvo_render):
            if mesmo_arquivo:
                os.replace(alvo_render, caminho_entrada)
            return True

        if mesmo_arquivo and os.path.exists(alvo_render):
            try:
                os.remove(alvo_render)
            except OSError:
                pass

        detalhe_erro = resultado.stderr.strip().splitlines()[-1] if resultado.stderr else "Erro desconhecido."
        self.log(f"Falha ao redimensionar '{os.path.basename(caminho_entrada)}': {detalhe_erro}", 'error')
        return False

    def verificar_e_redimensionar_imagens(self, pasta_img='img', largura_max=LARGURA_MAXIMA_PX):
        """
        Regra de dimensão: redimensiona para largura_max mantendo a proporção apenas
        imagens com largura superior ao limite; imagens menores ou iguais não são alteradas.
        """
        if not os.path.exists(pasta_img) or not TEM_FFMPEG:
            return

        self.log(f"\n>> Verificando dimensões das imagens (Limite máximo: {largura_max}px)...")
        extensoes_comuns = ('.png', '.jpg', '.jpeg', '.webp')
        redimensionadas = 0

        for file in os.listdir(pasta_img):
            if not file.lower().endswith(extensoes_comuns):
                continue

            caminho = os.path.join(pasta_img, file)
            largura_atual, altura_atual = self.obter_dimensoes_imagem(caminho)

            if largura_atual is None:
                continue

            if largura_atual > largura_max:
                sucesso = self.redimensionar_imagem(caminho, largura=largura_max, altura=None)
                if sucesso:
                    nova_larg, nova_alt = self.obter_dimensoes_imagem(caminho)
                    self.log(
                        f"   [REDIMENSIONADA] '{file}': {largura_atual}x{altura_atual}px -> {nova_larg}x{nova_alt}px",
                        'success'
                    )
                    redimensionadas += 1
            else:
                self.log(f"   [MANTIDA] '{file}': {largura_atual}x{altura_atual}px (dentro do limite de {largura_max}px)")

        if redimensionadas == 0:
            self.log(f"   Nenhuma imagem excedeu {largura_max}px.")

    # =========================================================
    # FLUXO DE FILA E ORGANIZAÇÃO DO PROJETO
    # =========================================================
    def soltar_arquivo(self, event):
        arquivos_arrastados = self.root.tk.splitlist(event.data)
        adicionados = 0
        for caminho in arquivos_arrastados:
            if caminho.lower().endswith('.zip'):
                self.fila_arquivos.append(caminho)
                adicionados += 1
                self.log(f"   + Adicionado à fila: {os.path.basename(caminho)}")
            else:
                self.log(f"Arquivo ignorado (não é .zip): {os.path.basename(caminho)}", 'warning')

        if adicionados > 0:
            self.log(f"Total na fila agora: {len(self.fila_arquivos)} arquivo(s).", 'fila')

        if not self.processando and self.fila_arquivos:
            self.processar_proximo_da_fila()

    def processar_proximo_da_fila(self):
        if not self.fila_arquivos:
            self.processando = False
            self.log("\n" + "=" * 80)
            self.log("TODAS AS TAREFAS DA FILA FORAM CONCLUÍDAS COM SUCESSO!", 'fila')
            self.log("=" * 80 + "\n")
            return

        self.processando = True
        caminho_zip = self.fila_arquivos.pop(0)

        restantes = len(self.fila_arquivos)
        self.log("\n" + "=" * 80)
        self.log(f"PROCESSANDO AGORA: {os.path.basename(caminho_zip)} (Faltam {restantes} na fila)")
        self.log("=" * 80)

        try:
            html_abs, nome_zip = self.processar_zip(caminho_zip)
            self.aguardar_threads_e_proximo(html_abs, nome_zip)
        except Exception as e:
            self.log(f"Erro crítico no arquivo {os.path.basename(caminho_zip)}: {str(e)}", 'error')
            traceback.print_exc()
            self.root.after(500, self.processar_proximo_da_fila)

    def aguardar_threads_e_proximo(self, html_abs, nome_zip):
        self.threads_ativas = [t for t in self.threads_ativas if t.is_alive()]

        if self.threads_ativas:
            self.root.after(1000, self.aguardar_threads_e_proximo, html_abs, nome_zip)
        else:
            self.log(f"\nProjeto '{nome_zip}' 100% finalizado!", 'success')
            if html_abs and os.path.exists(html_abs):
                webbrowser.open('file://' + html_abs)
            self.root.after(500, self.processar_proximo_da_fila)

    def processar_zip(self, caminho_zip):
        diretorio_base = os.path.dirname(caminho_zip)
        cwd_original = os.getcwd()
        caminho_html_abs = None
        nome_zip_sem_extensao = os.path.splitext(os.path.basename(caminho_zip))[0]

        try:
            path_projeto = os.path.join(diretorio_base, nome_zip_sem_extensao)
            if not os.path.exists(path_projeto):
                os.makedirs(path_projeto)

            self.log(f"\n>> Extraindo arquivos para a nova pasta: '{nome_zip_sem_extensao}'...")
            with zipfile.ZipFile(caminho_zip, 'r') as zip_ref:
                zip_ref.extractall(path_projeto)

            os.chdir(path_projeto)

            html_principal = self.organizar_html_raiz()
            if html_principal:
                caminho_html_abs = os.path.abspath(html_principal)

            mapa_mudancas, videos_convertidos, svgs_convertidos = self.padronizar_pastas_raiz()

            # Verifica dimensões e redimensiona imagens maiores que 1500px
            self.verificar_e_redimensionar_imagens(pasta_img='img', largura_max=LARGURA_MAXIMA_PX)

            # Compressão opcional na nuvem
            if self.metodo_compressao.get() == "api":
                self.otimizar_imagens_api()
            else:
                self.log("\n>> Compressão na nuvem ignorada (Opção 'Nenhuma' selecionada).", "warning")

            if html_principal:
                self.corrigir_caminhos_html(html_principal, videos_convertidos, svgs_convertidos)

            self.corrigir_caminhos_css(svgs_convertidos)
            self.limpar_pastas_vazias_total()

        finally:
            os.chdir(cwd_original)

        return caminho_html_abs, nome_zip_sem_extensao

    def organizar_html_raiz(self):
        html_encontrado = None
        for root, dirs, files in os.walk('.'):
            for file in files:
                if file.lower().endswith('.html'):
                    caminho_atual = os.path.join(root, file)
                    destino = 'index.html'
                    if os.path.abspath(caminho_atual) != os.path.abspath(destino):
                        self.mover_sobrescrever(caminho_atual, destino)
                    html_encontrado = destino
                    break
            if html_encontrado:
                break
        return html_encontrado

    def padronizar_pastas_raiz(self):
        self.log("\n>> Organizando Pastas e Analisando Formatos...")
        regras = {
            'css': ['.css'],
            'js': ['.js'],
            'img': ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif', '.ico', '.bmp', '.mp4', '.webm'],
            'font': ['.ttf', '.otf', '.woff', '.woff2', '.eot']
        }

        mapa = {}
        videos_convertidos = {}
        svgs_convertidos = {}

        for pasta in regras:
            if not os.path.exists(pasta):
                os.makedirs(pasta)

        for root, dirs, files in os.walk('.', topdown=False):
            for file in files:
                nome_base, ext_orig = os.path.splitext(file)
                ext = ext_orig.lower()

                if ext in ['.avi', '.mov', '.wmv', '.mkv']:
                    self.log(f"[ ALERTA ] Arquivo de vídeo inválido '{file}'. Converta manualmente para .webm", 'alert_format')
                elif ext in ['.gif', '.bmp', '.ico', '.tiff']:
                    self.log(f"[ ALERTA ] FORMATO DE IMAGEM INVÁLIDO: '{file}'. Converta para .png, .jpg ou .webp", 'alert_format')

                pasta_alvo = next((p for p, exts in regras.items() if ext in exts), None)

                if pasta_alvo:
                    origem = os.path.join(root, file)
                    relativo_origem = os.path.relpath(origem, '.').replace('\\', '/')
                    destino = os.path.join(pasta_alvo, file)

                    # Regra 1: Pergunta se deseja converter vídeo .mp4 para .webm
                    if ext == '.mp4':
                        resposta_mp4 = messagebox.askyesno(
                            "Conversão Assíncrona de Vídeo",
                            f"Encontramos o vídeo '{file}'.\n\nDeseja convertê-lo para .webm em segundo plano?"
                        )
                        if resposta_mp4:
                            nome_webm = f"{nome_base}.webm"
                            destino_webm = os.path.join(pasta_alvo, nome_webm)

                            origem_abs = os.path.abspath(origem)
                            destino_webm_abs = os.path.abspath(destino_webm)

                            self.log(f"   [VÍDEO] Iniciando conversão de '{file}' em SEGUNDO PLANO (VP9/Opus)...", 'video')

                            thread_video = threading.Thread(
                                target=self.converter_mp4_para_webm_bg,
                                args=(origem_abs, destino_webm_abs, file, nome_webm)
                            )
                            thread_video.daemon = True
                            self.threads_ativas.append(thread_video)
                            thread_video.start()

                            videos_convertidos[file] = nome_webm
                            mapa[relativo_origem] = f"{pasta_alvo}/{nome_webm}"
                            continue
                        else:
                            self.log(f"[ ALERTA ] ATENÇÃO: O vídeo '{file}' foi mantido como .mp4.", 'alert_format')

                    # Regra 2: Pergunta se deseja converter vetor .svg para .png na pasta img/
                    elif ext == '.svg':
                        resposta_svg = messagebox.askyesno(
                            "Conversão de Imagem Vetorial (.svg)",
                            f"Encontramos a imagem '{file}'.\n\nDeseja convertê-la de .svg para .png e salvá-la na pasta img?"
                        )
                        if resposta_svg:
                            nome_png = f"{nome_base}.png"
                            destino_png = os.path.join(pasta_alvo, nome_png)

                            # Renderiza primeiro na resolução nativa do vetor e aplica o teto de 1500px se exceder
                            sucesso_svg = self.converter_svg_para_png(origem, destino_png)
                            if sucesso_svg:
                                with open(destino_png, "rb") as f_png:
                                    cabecalho = f_png.read(24)
                                if len(cabecalho) >= 24:
                                    larg_svg, alt_svg = struct.unpack('>II', cabecalho[16:24])
                                    if larg_svg > LARGURA_MAXIMA_PX:
                                        self.converter_svg_para_png(origem, destino_png, largura=LARGURA_MAXIMA_PX)
                                        self.log(
                                            f"   [SVG -> PNG] '{file}' renderizado em {LARGURA_MAXIMA_PX}px (era {larg_svg}x{alt_svg}px) -> img/{nome_png}",
                                            'success'
                                        )
                                    else:
                                        self.log(f"   [SVG -> PNG] '{file}' convertido ({larg_svg}x{alt_svg}px) -> img/{nome_png}", 'success')

                                svgs_convertidos[file] = nome_png
                                mapa[relativo_origem] = f"{pasta_alvo}/{nome_png}"

                                if os.path.abspath(origem) != os.path.abspath(destino_png):
                                    try:
                                        os.remove(origem)
                                    except OSError:
                                        pass
                                continue
                        else:
                            self.log(f"[ ALERTA ] FORMATO DE IMAGEM INVÁLIDO: '{file}'. Mantido como .svg.", 'alert_format')

                    if os.path.abspath(origem) != os.path.abspath(destino):
                        self.mover_sobrescrever(origem, destino)
                        mapa[relativo_origem] = f"{pasta_alvo}/{file}"

        return mapa, videos_convertidos, svgs_convertidos

    def otimizar_imagens_api(self):
        path_img = 'img'
        if not os.path.exists(path_img):
            return

        arquivos_img = [f for f in os.listdir(path_img) if f.lower().endswith(('.jpg', '.jpeg', '.png', '.gif'))]
        if not arquivos_img:
            return

        self.log(f"\n>> Otimizando {len(arquivos_img)} imagens (NUVEM/iLoveAPI)...")
        tamanho_original_total = sum(os.path.getsize(os.path.join(path_img, f)) for f in arquivos_img)

        try:
            session = requests.Session()
            base_url = "https://api.ilovepdf.com/v1"

            self.log("   -> Autenticando na API...")
            auth_resp = session.post(f"{base_url}/auth", data={"public_key": PUBLIC_KEY})
            self.log(f"Status Resposta: {auth_resp.status_code}", "api_info")
            if auth_resp.status_code != 200:
                return

            token = auth_resp.json()["token"]
            session.headers.update({"Authorization": f"Bearer {token}"})

            start_resp = session.get(f"{base_url}/start/compressimage")
            if start_resp.status_code != 200:
                return

            start_data = start_resp.json()
            server_url = f"https://{start_data['server']}/v1"
            task_id = start_data['task']

            self.log("   -> Fazendo upload das imagens...")
            arquivos_servidor = []

            for file in arquivos_img:
                caminho = os.path.join(path_img, file)
                with open(caminho, "rb") as f:
                    files = {"file": (file, f)}
                    data = {"task": task_id}
                    up_resp = session.post(f"{server_url}/upload", data=data, files=files)

                    if up_resp.status_code == 200:
                        arquivos_servidor.append({
                            "server_filename": up_resp.json()["server_filename"],
                            "filename": file
                        })
            if not arquivos_servidor:
                return

            self.log("   -> Processando compressão...")
            process_payload = {"task": task_id, "tool": "compressimage", "files": arquivos_servidor}
            process_resp = session.post(f"{server_url}/process", json=process_payload)
            if process_resp.status_code != 200:
                return

            self.log("   -> Baixando imagens otimizadas...")
            download_resp = session.get(f"{server_url}/download/{task_id}")

            if download_resp.status_code == 200:
                if len(arquivos_servidor) > 1:
                    caminho_zip_api = os.path.join(path_img, "compressed_api.zip")
                    with open(caminho_zip_api, "wb") as f_out:
                        f_out.write(download_resp.content)
                    with zipfile.ZipFile(caminho_zip_api, 'r') as zip_ref:
                        zip_ref.extractall(path_img)
                    os.remove(caminho_zip_api)
                else:
                    with open(os.path.join(path_img, arquivos_servidor[0]["filename"]), "wb") as f_out:
                        f_out.write(download_resp.content)

                tamanho_novo_total = sum(os.path.getsize(os.path.join(path_img, f)) for f in arquivos_img)
                economia_bytes = tamanho_original_total - tamanho_novo_total

                self.log("\n   Processo de nuvem concluído!", 'success')
                if economia_bytes > 0:
                    self.log(
                        f"   [RESULTADO] Economia: {economia_bytes / 1024:.2f} KB ({(economia_bytes / tamanho_original_total) * 100:.2f}%)",
                        'success'
                    )

        except Exception as e:
            self.log(f"   Erro API: {e}", 'error')

    def corrigir_caminhos_html(self, html_file, videos_convertidos, svgs_convertidos):
        self.log("\n>> Corrigindo caminhos e atributos no HTML (src, href, srcset)...")
        with open(html_file, 'r', encoding='utf-8', errors='ignore') as f:
            conteudo = f.read()

        # 1. Atualiza nomes de vídeos (.mp4 -> .webm) e vetores (.svg -> .png) respeitando fronteiras do nome
        conversoes_nomes = {**videos_convertidos, **svgs_convertidos}
        for nome_antigo, nome_novo in conversoes_nomes.items():
            padrao_nome = rf'(?<![\w\-]){re.escape(nome_antigo)}(?![\w\-])'
            novo_conteudo = re.sub(padrao_nome, nome_novo, conteudo)
            if novo_conteudo != conteudo:
                conteudo = novo_conteudo
                self.log(f"   [HTML CONVERSÃO] Referência atualizada: '{nome_antigo}' -> '{nome_novo}'")

        # 2. Atualiza type="video/mp4" quando houve conversão de vídeo
        if videos_convertidos and 'video/mp4' in conteudo:
            conteudo = conteudo.replace('type="video/mp4"', 'type="video/webm"')
            conteudo = conteudo.replace("type='video/mp4'", "type='video/webm'")

        # 3. Padroniza a estrutura attr="pasta/arquivo.ext"
        def padronizar_caminho(match):
            atributo = match.group(1)
            caminho_completo = match.group(2)

            if atributo == 'srcset':
                partes = caminho_completo.split(',')
                novas_partes = []
                for parte in partes:
                    parte_limpa = parte.strip()
                    if not parte_limpa:
                        continue

                    sub_partes = parte_limpa.split(' ', 1)
                    url_original = sub_partes[0]
                    descritor = f" {sub_partes[1]}" if len(sub_partes) > 1 else ""

                    nome_arquivo = os.path.basename(url_original)
                    ext = os.path.splitext(nome_arquivo)[1].lower()

                    if ext in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif', '.ico', '.bmp']:
                        novas_partes.append(f"img/{nome_arquivo}{descritor}")
                    else:
                        novas_partes.append(parte_limpa)

                novo_caminho = f'{atributo}="{", ".join(novas_partes)}"'
                if match.group(0) != novo_caminho:
                    self.log("   [HTML FIX] srcset atualizado.")
                return novo_caminho

            nome_arquivo = os.path.basename(caminho_completo)
            ext = os.path.splitext(nome_arquivo)[1].lower()

            pasta_correta = None
            if ext in ['.css']:
                pasta_correta = 'css'
            elif ext in ['.js']:
                pasta_correta = 'js'
            elif ext in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif', '.ico', '.bmp', '.mp4', '.webm']:
                pasta_correta = 'img'
            elif ext in ['.ttf', '.otf', '.woff', '.woff2', '.eot']:
                pasta_correta = 'font'

            if pasta_correta:
                novo_caminho = f'{atributo}="{pasta_correta}/{nome_arquivo}"'
                if match.group(0) != novo_caminho:
                    self.log(f"   [HTML FIX] Limpado: {match.group(0)} -> {novo_caminho}")
                return novo_caminho

            return match.group(0)

        regex_paths = r'(href|src|srcset)=["\'](?!http|#|data:|mailto:)([^"\']+)["\']'
        conteudo = re.sub(regex_paths, padronizar_caminho, conteudo)

        with open(html_file, 'w', encoding='utf-8') as f:
            f.write(conteudo)

    def corrigir_caminhos_css(self, svgs_convertidos):
        path_css = 'css'
        if not os.path.exists(path_css):
            return

        for file in os.listdir(path_css):
            if file.endswith('.css'):
                caminho = os.path.join(path_css, file)
                with open(caminho, 'r', encoding='utf-8', errors='ignore') as f:
                    conteudo = f.read()

                def fix_css_url(match):
                    url = match.group(1).strip("'\"")
                    if url.startswith(('http', 'data:')):
                        return match.group(0)
                    nome = os.path.basename(url)
                    if nome in svgs_convertidos:
                        nome = svgs_convertidos[nome]
                    ext = os.path.splitext(nome)[1].lower()
                    if ext in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif', '.ico', '.bmp', '.mp4', '.webm']:
                        return f"url('../img/{nome}')"
                    if ext in ['.ttf', '.otf', '.woff', '.woff2', '.eot']:
                        return f"url('../font/{nome}')"
                    return match.group(0)

                novo_conteudo = re.sub(r'url\((.*?)\)', fix_css_url, conteudo)
                with open(caminho, 'w', encoding='utf-8') as f:
                    f.write(novo_conteudo)

    def limpar_pastas_vazias_total(self):
        for root, dirs, files in os.walk('.', topdown=False):
            for d in dirs:
                path = os.path.join(root, d)
                try:
                    if not os.listdir(path):
                        os.rmdir(path)
                except OSError:
                    pass

    def mover_sobrescrever(self, origem, destino):
        if os.path.exists(destino):
            if os.path.isdir(destino):
                shutil.rmtree(destino)
            else:
                os.remove(destino)
        shutil.move(origem, destino)


if __name__ == "__main__":
    root = TkinterDnD.Tk()
    app = AutomacaoApp(root)
    root.mainloop()