"""
aegis_gui.py — Interface clássica do AEGIS (CustomTkinter), v2.2

Desde a v2.2 toda a lógica (microfone, transcrição, cérebro, fala) mora em
aegis_nucleo.py. Esta janela só desenha os eventos do núcleo. A interface nova,
estilo J.A.R.V.I.S., é a aegis_web.py; esta continua como alternativa leve.
"""
import os
import sys
import queue
import subprocess

import customtkinter as ctk

from aegis_nucleo import Nucleo

# ---------- Tema ----------
BG_COR = "#1a1c29"
PANEL_COR = "#23273a"
BORDA_COR = "#3b4259"
TEXTO_COR = "#e2e8f0"
DESTAQUE = "#00ffcc"
ALERTA = "#ff3366"
SUCESSO = "#33ff99"
AMARELO = "#f59e0b"
AZUL = "#3b82f6"
CINZA = "#94a3b8"

TEXTOS_MIC = {
    "iniciando": ("🟡 [INICIALIZANDO...]", AMARELO),
    "ouvindo": ("🔴 [OUVINDO COMANDO...]", ALERTA),
    "pensando": ("🟡 [PROCESSANDO...]", AMARELO),
    "falando": ("🔵 [FALANDO...]", AZUL),
    "dormindo": ("🎤 MICROFONE ATIVO (Aguardando 'Sócrates')", SUCESSO),
}
CORES_NIVEL = {"info": TEXTO_COR, "ok": SUCESSO, "aviso": AMARELO, "erro": ALERTA,
               "sistema": DESTAQUE, "detalhe": CINZA}


class AegisGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("AEGIS OS — Terminal de Comando")
        self.geometry("950x650")
        self.configure(fg_color=BG_COR)

        self.encerrando = False
        self.ui_q = queue.Queue()  # eventos do núcleo -> thread da interface
        self._tw_id = 0

        self.setup_ui()
        self.protocol("WM_DELETE_WINDOW", self.encerrar)
        self.after(30, self._pump_ui)

        self.nucleo = Nucleo(self.ui_q.put)
        self.nucleo.iniciar()

    # ==========================================================
    # EVENTOS DO NÚCLEO (aplicados só na thread principal)
    # ==========================================================
    def _pump_ui(self):
        try:
            while True:
                self._aplicar(self.ui_q.get_nowait())
        except queue.Empty:
            pass
        if not self.encerrando:
            self.after(30, self._pump_ui)

    def _aplicar(self, ev):
        try:
            tipo = ev.get("tipo")
            if tipo == "log":
                self._add_log(ev["texto"], CORES_NIVEL.get(ev.get("nivel"), TEXTO_COR))
            elif tipo == "status":
                texto, cor = TEXTOS_MIC.get(ev["estado"], (ev["estado"], TEXTO_COR))
                self.lbl_mic.configure(text=texto, text_color=cor)
            elif tipo == "voce":
                self._add_log(f"Você: {ev['texto']}", TEXTO_COR)
            elif tipo == "fala":
                self._add_log(f"AEGIS: {ev['texto']}", DESTAQUE)
                self._typewriter(ev["texto"])
        except Exception as e:
            print(f"[UI] erro: {e}")

    # ==========================================================
    # CONSTRUÇÃO DA INTERFACE
    # ==========================================================
    def setup_ui(self):
        self.fonte_titulo = ctk.CTkFont(family="Consolas", size=20, weight="bold")
        self.fonte_texto = ctk.CTkFont(family="Consolas", size=14)
        self.fonte_log = ctk.CTkFont(family="Consolas", size=12)

        self.frame_log = ctk.CTkFrame(self, fg_color=PANEL_COR, border_color=BORDA_COR,
                                      border_width=2, corner_radius=0)
        self.frame_log.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        ctk.CTkLabel(self.frame_log, text="[ HISTÓRICO DE AÇÕES ]", font=self.fonte_titulo,
                     text_color=DESTAQUE).pack(pady=10)
        self.caixa_log = ctk.CTkTextbox(self.frame_log, fg_color=BG_COR, text_color=TEXTO_COR,
                                        font=self.fonte_log, wrap="word")
        self.caixa_log.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.caixa_log.configure(state="disabled")

        self.frame_principal = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_principal.pack(side="right", fill="both", expand=True, padx=10, pady=10)

        texto, cor = TEXTOS_MIC["iniciando"]
        self.lbl_mic = ctk.CTkLabel(self.frame_principal, text=texto,
                                    font=self.fonte_texto, text_color=cor)
        self.lbl_mic.pack(fill="x", pady=(0, 10))

        self.frame_botoes = ctk.CTkFrame(self.frame_principal, fg_color="transparent")
        self.frame_botoes.pack(fill="x", side="bottom", pady=(10, 0))
        for texto, cor_fundo, cor_texto, hover, cmd in (
            ("🗣️ OUVIR AGORA", DESTAQUE, BG_COR, "#00ccaa", self.forcar_escuta),
            ("⏹️ PARAR MÚSICA", ALERTA, TEXTO_COR, "#cc0033", self.parar_musica_manual),
            ("🔄 REINICIAR", BORDA_COR, TEXTO_COR, "#2a2e45", self.reiniciar_programa),
        ):
            ctk.CTkButton(self.frame_botoes, text=texto, font=self.fonte_texto, fg_color=cor_fundo,
                          text_color=cor_texto, hover_color=hover, corner_radius=0, height=45,
                          command=cmd).pack(side="left", expand=True, padx=5)

        self.frame_fala = ctk.CTkFrame(self.frame_principal, fg_color=PANEL_COR,
                                       border_color=DESTAQUE, border_width=2, corner_radius=10)
        self.frame_fala.pack(fill="both", expand=True, pady=10)
        self.caixa_fala = ctk.CTkTextbox(self.frame_fala, fg_color=PANEL_COR, text_color=TEXTO_COR,
                                         font=self.fonte_texto, wrap="word")
        self.caixa_fala.pack(fill="both", expand=True, padx=5, pady=5)
        self.caixa_fala.insert("0.0", "Inicializando sistemas...")
        self.caixa_fala.configure(state="disabled")

        self.frame_avatar = ctk.CTkFrame(self.frame_principal, fg_color=PANEL_COR,
                                         border_color=BORDA_COR, border_width=2,
                                         corner_radius=15, height=120)
        self.frame_avatar.pack(fill="x", pady=(0, 10))
        self.frame_avatar.pack_propagate(False)
        ctk.CTkLabel(self.frame_avatar, text="[ SÓCRATES ]",
                     font=ctk.CTkFont(family="Consolas", size=35, weight="bold"),
                     text_color=DESTAQUE).pack(expand=True)

    def _add_log(self, texto, cor=TEXTO_COR):
        self.caixa_log.configure(state="normal")
        try:
            self.caixa_log.tag_config(cor, foreground=cor)
            self.caixa_log.insert("end", f"> {texto}\n", cor)
        except Exception:
            self.caixa_log.insert("end", f"> {texto}\n")
        self.caixa_log.see("end")
        self.caixa_log.configure(state="disabled")

    def _typewriter(self, texto):
        """Digitação animada. O contador cancela animações antigas se chegar texto novo."""
        self._tw_id += 1
        meu_id = self._tw_id
        self.caixa_fala.configure(state="normal")
        self.caixa_fala.delete("0.0", "end")
        passo = max(1, len(texto) // 120)

        def animar(i):
            if meu_id != self._tw_id:
                return
            self.caixa_fala.delete("0.0", "end")
            self.caixa_fala.insert("0.0", texto[:i])
            if i < len(texto):
                self.after(25, lambda: animar(i + passo))
            else:
                self.caixa_fala.configure(state="disabled")

        animar(passo)

    # ==========================================================
    # BOTÕES
    # ==========================================================
    def forcar_escuta(self):
        self.nucleo.forcar_escuta()

    def parar_musica_manual(self):
        self.nucleo.falar(self.nucleo.parar_musica())

    def reiniciar_programa(self):
        self._add_log("Reiniciando o sistema...", ALERTA)
        subprocess.Popen([sys.executable] + sys.argv)
        self.encerrar()

    def encerrar(self):
        self.encerrando = True
        self.nucleo.encerrar()
        try:
            self.destroy()
        finally:
            os._exit(0)


if __name__ == "__main__":
    app = AegisGUI()
    app.mainloop()
