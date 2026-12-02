import os
import sys
import json
import shutil
import zipfile
import subprocess
import struct
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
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
# CAMINHO DE CONFIGURAÇÃO PERSISTENTE (Compatível com .py e .exe)
# =========================================================
if getattr(sys, 'frozen', False):
    PASTA_APP = os.path.dirname(sys.executable)
else:
    PASTA_APP = os.path.dirname(os.path.abspath(__file__))

ARQUIVO_CONFIG_API = os.path.join(PASTA_APP, "iloveapi_keys.json")
LARGURA_MAXIMA_PX = 1500


class AutomacaoApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Organizador Web Pro")
        self.root.geometry("500x850")
        self.root.minsize(480, 700)

        # Estado de processamento
        self.fila_arquivos = []
        self.processando = False
        self.threads_ativas = []

        # Estado das chaves de API
        self.api_ativa = ""
        self.apis_salvas = []
        self.placeholder_ativo = False
        self.carregar_config_apis()

        # Configurar Drag and Drop na janela
        self.root.drop_target_register(DND_FILES)
        self.root.dnd_bind('<<Drop>>', self.soltar_arquivo)

        # =========================================================
        # SISTEMA DE ABAS (Subir Conteúdo | API)
        # =========================================================
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.aba_conteudo = tk.Frame(self.notebook)
        self.aba_api = tk.Frame(self.notebook)

        self.notebook.add(self.aba_conteudo, text="  Subir Conteúdo  ")
        self.notebook.add(self.aba_api, text="  API  ")

        self.construir_aba_conteudo()
        self.construir_aba_api()

        self.log("Sistema pronto. Arraste projetos ZIP para iniciar.")
        if self.api_ativa:
            self.log(f"Chave iLoveAPI carregada ({len(self.apis_salvas)} salva(s)).", "api_info")
        else:
            self.log("Nenhuma chave iLoveAPI cadastrada. Acesse a aba 'API' para inserir.", "warning")

        if not TEM_FFMPEG:
            self.log("Biblioteca 'imageio-ffmpeg' ausente (pip install imageio-ffmpeg).", "warning")
        if not TEM_RESVG:
            self.log("Biblioteca 'resvg-py' ausente (pip install resvg-py).", "warning")

    # =========================================================
    # CONSTRUÇÃO DAS ABAS DA INTERFACE (500x850)
    # =========================================================
    def construir_aba_conteudo(self):
        self.label_instrucao = tk.Label(
            self.aba_conteudo,
            text="ARRASTE UM OU VÁRIOS\nARQUIVOS ZIP AQUI",
            font=("Arial", 14, "bold"),
            fg="#333",
            bg="#e0e0e0",
            pady=18,
            justify="center"
        )
        self.label_instrucao.pack(fill=tk.X, padx=6, pady=(8, 10))

        frame_opcoes = tk.LabelFrame(
            self.aba_conteudo,
            text="Compressão de Imagens",
            font=("Arial", 10, "bold"),
            padx=10,
            pady=8
        )
        frame_opcoes.pack(fill=tk.X, padx=6, pady=4)

        valor_padrao = "api" if (TEM_REQUESTS and self.api_ativa) else "nenhuma"
        self.metodo_compressao = tk.StringVar(value=valor_padrao)

        rb_nenhuma = tk.Radiobutton(
            frame_opcoes,
            text="Nenhuma (Organizar + limite 1500px)",
            variable=self.metodo_compressao,
            value="nenhuma"
        )
        rb_nenhuma.pack(anchor="w")

        self.rb_api = tk.Radiobutton(
            frame_opcoes,
            text="Nuvem (iLoveAPI) - Com Status e %",
            variable=self.metodo_compressao,
            value="api"
        )
        self.rb_api.pack(anchor="w")

        if not TEM_REQUESTS:
            self.rb_api.config(state=tk.DISABLED, text="Nuvem (Requer 'pip install requests')")

        self.lbl_api_status = tk.Label(
            frame_opcoes,
            text=self.obter_resumo_api_ativa(),
            font=("Consolas", 8),
            fg="#555"
        )
        self.lbl_api_status.pack(anchor="w", pady=(4, 0))

        # Área de Log responsiva para 500x850
        self.log_area = scrolledtext.ScrolledText(
            self.aba_conteudo,
            state='disabled',
            font=("Consolas", 9),
            wrap=tk.WORD
        )
        self.log_area.pack(fill=tk.BOTH, expand=True, padx=6, pady=10)

        self.log_area.tag_config('error', background='black', foreground='#FF5555', font=("Consolas", 9, "bold"))
        self.log_area.tag_config('warning', background='#FFFACD', foreground='#D2691E', font=("Consolas", 9, "bold"))
        self.log_area.tag_config('success', foreground='#2E8B57', font=("Consolas", 9, "bold"))
        self.log_area.tag_config('alert_format', background='#FFD700', foreground='#B22222', font=("Consolas", 10, "bold"))
        self.log_area.tag_config('api_info', foreground='#0044CC', font=("Consolas", 9, "italic"))
        self.log_area.tag_config('fila', background='#E0F7FA', foreground='#006064', font=("Consolas", 9, "bold"))
        self.log_area.tag_config('video', background='#4B0082', foreground='#00FFFF', font=("Consolas", 9, "bold"))

    def construir_aba_api(self):
        container = tk.Frame(self.aba_api, padx=14, pady=16)
        container.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            container,
            text="Configuração iLoveAPI",
            font=("Arial", 13, "bold"),
            fg="#222"
        ).pack(anchor="w", pady=(0, 6))

        tk.Label(
            container,
            text="Insira sua Public Key abaixo. Após salvar, ela ficará fixa como placeholder e todas as chaves adicionadas continuarão salvas para uso futuro.",
            font=("Arial", 9),
            fg="#555",
            wraplength=440,
            justify="left"
        ).pack(anchor="w", pady=(0, 14))

        tk.Label(container, text="Nova Public Key (ou chave ativa):", font=("Arial", 10, "bold")).pack(anchor="w")

        self.entry_api = tk.Entry(container, font=("Consolas", 10))
        self.entry_api.pack(fill=tk.X, ipady=6, pady=(4, 10))
        self.entry_api.bind("<FocusIn>", self.ao_focar_entry_api)
        self.entry_api.bind("<FocusOut>", self.ao_desfocar_entry_api)
        self.entry_api.bind("<Return>", lambda e: self.salvar_nova_api())

        btn_salvar = tk.Button(
            container,
            text="Salvar API e Voltar para Subir Conteúdo",
            font=("Arial", 10, "bold"),
            bg="#2E8B57",
            fg="white",
            activebackground="#246B43",
            activeforeground="white",
            pady=8,
            cursor="hand2",
            command=self.salvar_nova_api
        )
        btn_salvar.pack(fill=tk.X, pady=(0, 20))

        # Histórico de múltiplas APIs salvas
        tk.Label(
            container,
            text="APIs Salvas (duplo clique para ativar e voltar):",
            font=("Arial", 10, "bold")
        ).pack(anchor="w", pady=(0, 4))

        frame_lista = tk.Frame(container)
        frame_lista.pack(fill=tk.BOTH, expand=True)

        scrollbar = tk.Scrollbar(frame_lista)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.listbox_apis = tk.Listbox(
            frame_lista,
            font=("Consolas", 9),
            yscrollcommand=scrollbar.set,
            activestyle="none",
            selectbackground="#006064",
            selectforeground="white"
        )
        self.listbox_apis.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.listbox_apis.yview)
        self.listbox_apis.bind("<Double-Button-1>", lambda e: self.usar_api_selecionada())

        frame_botoes_lista = tk.Frame(container)
        frame_botoes_lista.pack(fill=tk.X, pady=(10, 0))

        tk.Button(
            frame_botoes_lista,
            text="Usar Selecionada",
            font=("Arial", 9, "bold"),
            pady=5,
            command=self.usar_api_selecionada
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        tk.Button(
            frame_botoes_lista,
            text="Remover Selecionada",
            font=("Arial", 9),
            fg="#B22222",
            pady=5,
            command=self.remover_api_selecionada
        ).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(4, 0))

        self.atualizar_placeholder_api()
        self.atualizar_lista_visual_apis()

    # =========================================================
    # GERENCIAMENTO E PERSISTÊNCIA DE MÚLTIPLAS APIS
    # =========================================================
    def carregar_config_apis(self):
        if os.path.exists(ARQUIVO_CONFIG_API):
            try:
                with open(ARQUIVO_CONFIG_API, "r", encoding="utf-8") as f:
                    dados = json.load(f)
                self.apis_salvas = [k.strip() for k in dados.get("apis_salvas", []) if k.strip()]
                self.api_ativa = dados.get("api_ativa", "").strip()
                if self.api_ativa and self.api_ativa not in self.apis_salvas:
                    self.apis_salvas.insert(0, self.api_ativa)
                elif not self.api_ativa and self.apis_salvas:
                    self.api_ativa = self.apis_salvas[0]
            except Exception:
                self.api_ativa = ""
                self.apis_salvas = []

    def salvar_config_apis(self):
        dados = {
            "api_ativa": self.api_ativa,
            "apis_salvas": self.apis_salvas
        }
        try:
            with open(ARQUIVO_CONFIG_API, "w", encoding="utf-8") as f:
                json.dump(dados, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.log(f"Não foi possível salvar o arquivo de APIs: {e}", "error")

    def obter_resumo_api_ativa(self):
        if not self.api_ativa:
            return "API Ativa: Nenhuma configurada (clique na aba API)"
        resumo = f"{self.api_ativa[:22]}...{self.api_ativa[-8:]}" if len(self.api_ativa) > 34 else self.api_ativa
        return f"API Ativa: {resumo} ({len(self.apis_salvas)} salva(s))"

    def atualizar_placeholder_api(self):
        self.entry_api.delete(0, tk.END)
        texto_placeholder = self.api_ativa if self.api_ativa else "Cole sua project_public_... aqui"
        self.entry_api.insert(0, texto_placeholder)
        self.entry_api.config(fg="#888888")
        self.placeholder_ativo = True

    def ao_focar_entry_api(self, event=None):
        if self.placeholder_ativo:
            self.entry_api.delete(0, tk.END)
            self.entry_api.config(fg="#000000")
            self.placeholder_ativo = False

    def ao_desfocar_entry_api(self, event=None):
        if not self.entry_api.get().strip():
            self.atualizar_placeholder_api()

    def atualizar_lista_visual_apis(self):
        self.listbox_apis.delete(0, tk.END)
        for idx, chave in enumerate(self.apis_salvas):
            marcador = "[ATIVA] " if chave == self.api_ativa else "        "
            self.listbox_apis.insert(tk.END, f"{marcador}{chave}")
            if chave == self.api_ativa:
                self.listbox_apis.itemconfig(idx, {'fg': '#2E8B57'})
        if hasattr(self, 'lbl_api_status'):
            self.lbl_api_status.config(text=self.obter_resumo_api_ativa())

    def salvar_nova_api(self):
        valor_digitado = "" if self.placeholder_ativo else self.entry_api.get().strip()

        if not valor_digitado:
            if self.api_ativa:
                self.notebook.select(self.aba_conteudo)
                return
            messagebox.showwarning("Campo Vazio", "Insira uma chave Public Key da iLoveAPI antes de salvar.")
            return

        novas_chaves = [c.strip() for c in re.split(r'[\n,;]+', valor_digitado) if c.strip()]
        for chave in novas_chaves:
            if chave not in self.apis_salvas:
                self.apis_salvas.append(chave)

        self.api_ativa = novas_chaves[-1]
        self.salvar_config_apis()

        if TEM_REQUESTS:
            self.metodo_compressao.set("api")

        self.root.focus_set()
        self.atualizar_placeholder_api()
        self.atualizar_lista_visual_apis()

        self.log(f"API salva e ativada! Total de chaves salvas: {len(self.apis_salvas)}", "success")
        self.notebook.select(self.aba_conteudo)

    def usar_api_selecionada(self):
        selecao = self.listbox_apis.curselection()
        if not selecao:
            messagebox.showinfo("Seleção", "Selecione uma API na lista primeiro.")
            return

        indice = selecao[0]
        self.api_ativa = self.apis_salvas[indice]
        self.salvar_config_apis()

        if TEM_REQUESTS:
            self.metodo_compressao.set("api")

        self.atualizar_placeholder_api()
        self.atualizar_lista_visual_apis()
        self.log("Chave API alternada pelo histórico salvo.", "api_info")
        self.notebook.select(self.aba_conteudo)

    def remover_api_selecionada(self):
        selecao = self.listbox_apis.curselection()
        if not selecao:
            return

        indice = selecao[0]
        removida = self.apis_salvas.pop(indice)

        if removida == self.api_ativa:
            self.api_ativa = self.apis_salvas[0] if self.apis_salvas else ""

        self.salvar_config_apis()
        self.atualizar_placeholder_api()
        self.atualizar_lista_visual_apis()

    # =========================================================
    # LOGS DA INTERFACE
    # =========================================================
    def log(self, mensagem, level='normal'):
        self.log_area.config(state='normal')
        if level == 'error':
            self.log_area.insert(tk.END, f"\n[ERRO] {mensagem}\n", 'error')
        elif level == 'warning':
            self.log_area.insert(tk.END, f"[AVISO] {mensagem}\n", 'warning')
        elif level == 'success':
            self.log_area.insert(tk.END, f"[OK] {mensagem}\n", 'success')
        elif level == 'alert_format':
            self.log_area.insert(tk.END, f"\n{mensagem}\n", 'alert_format')
        elif level == 'api_info':
            self.log_area.insert(tk.END, f"   {mensagem}\n", 'api_info')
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
        if not TEM_FFMPEG:
            raise RuntimeError("A biblioteca 'imageio-ffmpeg' não está instalada.")
        return imageio_ffmpeg.get_ffmpeg_exe()

    def executar_ffmpeg(self, argumentos):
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
        if not os.path.exists(arquivo_entrada) or not TEM_FFMPEG:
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

        detalhe_erro = resultado.stderr.strip().splitlines()[-1] if resultado.stderr else "Falha no FFmpeg."
        self.root.after(0, self.log, f"Erro ao converter '{os.path.basename(arquivo_entrada)}': {detalhe_erro}", 'error')
        return False

    def converter_mp4_para_webm_bg(self, arquivo_entrada, arquivo_saida, nome_original, nome_novo):
        sucesso = self.converter_mp4_para_webm(arquivo_entrada, arquivo_saida)
        if sucesso:
            try:
                os.remove(arquivo_entrada)
            except OSError:
                pass
            self.root.after(0, self.log, f"[VÍDEO] '{nome_original}' -> img/{nome_novo}", 'success')

    # =========================================================
    # 3. CONVERSÃO E REDIMENSIONAMENTO DE VETOR (.SVG -> .PNG)
    # =========================================================
    def converter_svg_para_png(self, caminho_svg, caminho_png, largura=None, altura=None):
        if not TEM_RESVG:
            self.log("Biblioteca 'resvg-py' ausente.", 'error')
            return False

        try:
            caminho_svg_abs = os.path.abspath(caminho_svg)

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
        if not TEM_FFMPEG or not os.path.exists(caminho_imagem):
            return None, None

        resultado = self.executar_ffmpeg(["-hide_banner", "-i", caminho_imagem])
        saida_meta = resultado.stderr or ""

        match = re.search(r'Stream #[^\n]*Video:[^\n]*?,\s*(\d+)x(\d+)(?:[\s,]|$)', saida_meta)
        if match:
            return int(match.group(1)), int(match.group(2))
        return None, None

    def redimensionar_imagem(self, caminho_entrada, caminho_saida=None, largura=None, altura=None):
        if (largura is None and altura is None) or not TEM_FFMPEG:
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
        return False

    def verificar_e_redimensionar_imagens(self, pasta_img='img', largura_max=LARGURA_MAXIMA_PX):
        if not os.path.exists(pasta_img) or not TEM_FFMPEG:
            return

        self.log(f"\n>> Verificando dimensões (Máx: {largura_max}px)...")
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
                if self.redimensionar_imagem(caminho, largura=largura_max, altura=None):
                    nova_larg, nova_alt = self.obter_dimensoes_imagem(caminho)
                    self.log(f"   [1500px] '{file}': {largura_atual}x{altura_atual} -> {nova_larg}x{nova_alt}", 'success')
                    redimensionadas += 1

        if redimensionadas == 0:
            self.log(f"   Nenhuma imagem ultrapassou {largura_max}px.")

    # =========================================================
    # FLUXO DE FILA E ORGANIZAÇÃO DO PROJETO
    # =========================================================
    def soltar_arquivo(self, event):
        self.notebook.select(self.aba_conteudo)

        arquivos_arrastados = self.root.tk.splitlist(event.data)
        adicionados = 0
        for caminho in arquivos_arrastados:
            if caminho.lower().endswith('.zip'):
                self.fila_arquivos.append(caminho)
                adicionados += 1
                self.log(f"+ Fila: {os.path.basename(caminho)}")
            else:
                self.log(f"Ignorado (não é .zip): {os.path.basename(caminho)}", 'warning')

        if adicionados > 0:
            self.log(f"Total na fila: {len(self.fila_arquivos)} arquivo(s).", 'fila')

        if not self.processando and self.fila_arquivos:
            self.processar_proximo_da_fila()

    def processar_proximo_da_fila(self):
        if not self.fila_arquivos:
            self.processando = False
            self.log("=" * 48)
            self.log("FILA CONCLUÍDA COM SUCESSO!", 'fila')
            self.log("=" * 48)
            return

        self.processando = True
        caminho_zip = self.fila_arquivos.pop(0)
        restantes = len(self.fila_arquivos)

        self.log("\n" + "=" * 48)
        self.log(f"PROCESSANDO: {os.path.basename(caminho_zip)} (Restam {restantes})")
        self.log("=" * 48)

        try:
            html_abs, nome_zip = self.processar_zip(caminho_zip)
            self.aguardar_threads_e_proximo(html_abs, nome_zip)
        except Exception as e:
            self.log(f"Erro em {os.path.basename(caminho_zip)}: {str(e)}", 'error')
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

            self.log(f"\n>> Extraindo para '{nome_zip_sem_extensao}'...")
            with zipfile.ZipFile(caminho_zip, 'r') as zip_ref:
                zip_ref.extractall(path_projeto)

            os.chdir(path_projeto)

            html_principal = self.organizar_html_raiz()
            if html_principal:
                caminho_html_abs = os.path.abspath(html_principal)

            mapa_mudancas, videos_convertidos, svgs_convertidos = self.padronizar_pastas_raiz()

            self.verificar_e_redimensionar_imagens(pasta_img='img', largura_max=LARGURA_MAXIMA_PX)

            if self.metodo_compressao.get() == "api":
                self.otimizar_imagens_api()
            else:
                self.log("\n>> Compressão ignorada (Opção 'Nenhuma').", "warning")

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
        self.log("\n>> Organizando pastas e formatos...")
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
                    self.log(f"[ALERTA] Vídeo inválido '{file}'. Converta para .webm", 'alert_format')
                elif ext in ['.gif', '.bmp', '.ico', '.tiff']:
                    self.log(f"[ALERTA] Formato inválido: '{file}'.", 'alert_format')

                pasta_alvo = next((p for p, exts in regras.items() if ext in exts), None)

                if pasta_alvo:
                    origem = os.path.join(root, file)
                    relativo_origem = os.path.relpath(origem, '.').replace('\\', '/')
                    destino = os.path.join(pasta_alvo, file)

                    if ext == '.mp4':
                        resposta_mp4 = messagebox.askyesno(
                            "Conversão de Vídeo",
                            f"Encontramos o vídeo '{file}'.\n\nDeseja convertê-lo para .webm em segundo plano?"
                        )
                        if resposta_mp4:
                            nome_webm = f"{nome_base}.webm"
                            destino_webm = os.path.join(pasta_alvo, nome_webm)

                            origem_abs = os.path.abspath(origem)
                            destino_webm_abs = os.path.abspath(destino_webm)

                            self.log(f"[VÍDEO] Convertendo '{file}' em 2º plano...", 'video')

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
                            self.log(f"[ALERTA] Vídeo '{file}' mantido como .mp4.", 'alert_format')

                    elif ext == '.svg':
                        resposta_svg = messagebox.askyesno(
                            "Conversão de SVG",
                            f"Encontramos '{file}'.\n\nDeseja converter de .svg para .png na pasta img?"
                        )
                        if resposta_svg:
                            nome_png = f"{nome_base}.png"
                            destino_png = os.path.join(pasta_alvo, nome_png)

                            if self.converter_svg_para_png(origem, destino_png):
                                with open(destino_png, "rb") as f_png:
                                    cabecalho = f_png.read(24)
                                if len(cabecalho) >= 24:
                                    larg_svg, alt_svg = struct.unpack('>II', cabecalho[16:24])
                                    if larg_svg > LARGURA_MAXIMA_PX:
                                        self.converter_svg_para_png(origem, destino_png, largura=LARGURA_MAXIMA_PX)
                                        self.log(f"[SVG->PNG] '{file}' limitado a {LARGURA_MAXIMA_PX}px -> img/{nome_png}", 'success')
                                    else:
                                        self.log(f"[SVG->PNG] '{file}' -> img/{nome_png}", 'success')

                                svgs_convertidos[file] = nome_png
                                mapa[relativo_origem] = f"{pasta_alvo}/{nome_png}"

                                if os.path.abspath(origem) != os.path.abspath(destino_png):
                                    try:
                                        os.remove(origem)
                                    except OSError:
                                        pass
                                continue
                        else:
                            self.log(f"[ALERTA] '{file}' mantido como .svg.", 'alert_format')

                    if os.path.abspath(origem) != os.path.abspath(destino):
                        self.mover_sobrescrever(origem, destino)
                        mapa[relativo_origem] = f"{pasta_alvo}/{file}"

        return mapa, videos_convertidos, svgs_convertidos

    # =========================================================
    # COMPRESSÃO NA NUVEM COM SUPORTE ÀS APIS SALVAS
    # =========================================================
    def autenticar_iloveapi(self, session, base_url):
        chaves_para_tentar = []
        if self.api_ativa:
            chaves_para_tentar.append(self.api_ativa)
        for k in self.apis_salvas:
            if k not in chaves_para_tentar:
                chaves_para_tentar.append(k)

        for idx, chave in enumerate(chaves_para_tentar):
            auth_resp = session.post(f"{base_url}/auth", data={"public_key": chave})
            self.log(f"Auth Status: {auth_resp.status_code}", "api_info")
            if auth_resp.status_code == 200:
                if chave != self.api_ativa:
                    self.api_ativa = chave
                    self.salvar_config_apis()
                    self.root.after(0, self.atualizar_placeholder_api)
                    self.root.after(0, self.atualizar_lista_visual_apis)
                    self.log("Chave secundária salva assumiu automaticamente!", "api_info")
                return auth_resp.json().get("token")
            elif idx < len(chaves_para_tentar) - 1:
                self.log("Chave atual recusada, tentando próxima API salva...", "warning")

        return None

    def otimizar_imagens_api(self):
        if not self.api_ativa and not self.apis_salvas:
            self.log("Nenhuma API configurada! Cadastre sua chave na aba 'API'.", "error")
            self.notebook.select(self.aba_api)
            return

        path_img = 'img'
        if not os.path.exists(path_img):
            return

        arquivos_img = [f for f in os.listdir(path_img) if f.lower().endswith(('.jpg', '.jpeg', '.png', '.gif'))]
        if not arquivos_img:
            return

        self.log(f"\n>> Otimizando {len(arquivos_img)} imagens (iLoveAPI)...")
        tamanho_original_total = sum(os.path.getsize(os.path.join(path_img, f)) for f in arquivos_img)

        try:
            session = requests.Session()
            base_url = "https://api.ilovepdf.com/v1"

            token = self.autenticar_iloveapi(session, base_url)
            if not token:
                self.log("Falha na autenticação de todas as chaves iLoveAPI salvas.", "error")
                return

            session.headers.update({"Authorization": f"Bearer {token}"})

            start_resp = session.get(f"{base_url}/start/compressimage")
            self.log(f"Start Status: {start_resp.status_code}", "api_info")
            if start_resp.status_code != 200:
                self.log("Limite atingido ou erro ao iniciar tarefa na iLoveAPI.", "error")
                return

            start_data = start_resp.json()
            server_url = f"https://{start_data['server']}/v1"
            task_id = start_data['task']

            self.log("-> Enviando imagens...")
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
                self.log("Falha no upload das imagens.", "error")
                return

            self.log("-> Comprimindo na nuvem...")
            process_payload = {"task": task_id, "tool": "compressimage", "files": arquivos_servidor}
            process_resp = session.post(f"{server_url}/process", json=process_payload)
            self.log(f"Process Status: {process_resp.status_code}", "api_info")
            if process_resp.status_code != 200:
                return

            self.log("-> Baixando imagens otimizadas...")
            download_resp = session.get(f"{server_url}/download/{task_id}")
            self.log(f"Download Status: {download_resp.status_code}", "api_info")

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

                if economia_bytes > 0:
                    perc = (economia_bytes / tamanho_original_total) * 100
                    self.log(f"Economia: {economia_bytes / 1024:.2f} KB ({perc:.2f}%)", 'success')
                else:
                    self.log("Imagens já estavam no tamanho mínimo.", 'success')

        except Exception as e:
            self.log(f"Erro API: {e}", 'error')

    # =========================================================
    # VALIDAÇÃO DE DOCTYPE E META TAGS ESSENCIAIS DO HTML
    # =========================================================
    def validar_estrutura_html(self, conteudo):
        self.log("\n>> Verificando DOCTYPE, charset e viewport no HTML...")
         conteudo_limpo = conteudo.lstrip('\ufeff')

        # 1. Garante <!DOCTYPE html> na primeira linha
        if not re.search(r'<!doctype\s+html\b', conteudo_limpo, re.IGNORECASE):
            conteudo_limpo = f"<!DOCTYPE html>\n{conteudo_limpo.lstrip()}"
            self.log("   [HTML] Inserido <!DOCTYPE html> na primeira linha.", "success")

        # 2. Verifica existência de charset e viewport
        tem_charset = bool(re.search(r'<meta\b[^>]*\bcharset\s*=', conteudo_limpo, re.IGNORECASE))
        tem_viewport = bool(re.search(r'<meta\b[^>]*\bname\s*=\s*["\']viewport["\']', conteudo_limpo, re.IGNORECASE))

        tags_faltantes = []
        if not tem_charset:
            tags_faltantes.append('<meta charset="UTF-8">')
            self.log('   [HTML] Meta charset ausente -> inserindo <meta charset="UTF-8">.', "success")
        if not tem_viewport:
            tags_faltantes.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
            self.log('   [HTML] Meta viewport ausente -> inserindo meta viewport.', "success")

        # 3. Insere dentro de <head> (se existir) ou logo abaixo de <!DOCTYPE html> (se não houver <head>)
        if tags_faltantes:
            match_head = re.search(r'<head\b[^>]*>', conteudo_limpo, re.IGNORECASE)
            if match_head:
                bloco = "\n    " + "\n    ".join(tags_faltantes)
                pos = match_head.end()
                conteudo_limpo = conteudo_limpo[:pos] + bloco + conteudo_limpo[pos:]
                self.log("   [HTML] Meta tags adicionadas dentro de <head>.", "normal")
            else:
                match_doctype = re.search(r'<!doctype\s+html[^>]*>', conteudo_limpo, re.IGNORECASE)
                bloco = "\n" + "\n".join(tags_faltantes)
                if match_doctype:
                    pos = match_doctype.end()
                    conteudo_limpo = conteudo_limpo[:pos] + bloco + conteudo_limpo[pos:]
                else:
                    conteudo_limpo = "\n".join(tags_faltantes) + "\n" + conteudo_limpo
                self.log("   [HTML] Tag <head> ausente: meta tags inseridas logo abaixo do DOCTYPE.", "warning")
        else:
            self.log("   [HTML] DOCTYPE, charset e viewport já estão presentes.")

        return conteudo_limpo

    # =========================================================
    # ATUALIZAÇÃO DE CAMINHOS NO HTML E CSS
    # =========================================================
    def corrigir_caminhos_html(self, html_file, videos_convertidos, svgs_convertidos):
        with open(html_file, 'r', encoding='utf-8', errors='ignore') as f:
            conteudo = f.read()

        # Valida e injeta DOCTYPE, charset e viewport antes de padronizar os caminhos
        conteudo = self.validar_estrutura_html(conteudo)

        self.log("\n>> Padronizando HTML (src, href, srcset)...")

        conversoes_nomes = {**videos_convertidos, **svgs_convertidos}
        for nome_antigo, nome_novo in conversoes_nomes.items():
            padrao_nome = rf'(?<![\w\-]){re.escape(nome_antigo)}(?![\w\-])'
            novo_conteudo = re.sub(padrao_nome, nome_novo, conteudo)
            if novo_conteudo != conteudo:
                conteudo = novo_conteudo
                self.log(f"   [HTML] '{nome_antigo}' -> '{nome_novo}'")

        if videos_convertidos and 'video/mp4' in conteudo:
            conteudo = conteudo.replace('type="video/mp4"', 'type="video/webm"')
            conteudo = conteudo.replace("type='video/mp4'", "type='video/webm'")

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

                return f'{atributo}="{", ".join(novas_partes)}"'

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
                return f'{atributo}="{pasta_correta}/{nome_arquivo}"'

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