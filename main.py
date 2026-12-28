import streamlit as st
from google import genai
from google.genai import types
from openai import OpenAI
import os
import json
import uuid
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env", override=True)
ARQUIVO_HISTORICO = "historico_chats.json"

def carregar_todos_chats():
    if os.path.exists(ARQUIVO_HISTORICO):
        with open(ARQUIVO_HISTORICO, "r", encoding="utf-8") as f:
            dados = json.load(f)
            return dados if isinstance(dados, dict) else {}
    return {}

def salvar_todos_chats(todos_chats):
    with open(ARQUIVO_HISTORICO, "w", encoding="utf-8") as f:
        json.dump(todos_chats, f, ensure_ascii=False, indent=2)

def criar_novo_chat():
    novo_id = str(uuid.uuid4())[:8]
    st.session_state["chat_atual_id"] = novo_id
    st.session_state["mensagens"] = []

st.set_page_config(page_title="Chatbot Multi-IA", page_icon="🤖", layout="wide")

st.markdown("""
<style>
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    background-color: #164e32;
    border: 1px solid #28a745;
    border-radius: 10px;
    padding: 12px;
}
[data-testid="stChatMessageAvatarUser"] {
    background-color: #28a745 !important;
    color: #ffffff !important;
}
</style>
""", unsafe_allow_html=True)

# --- SUAS CHAVES DE API ---
CHAVE_GEMINI = os.getenv("CHAVE_GEMINI")
CHAVE_GROQ = os.getenv("CHAVE_GROQ")

if "todos_chats" not in st.session_state:
    st.session_state["todos_chats"] = carregar_todos_chats()

if "chat_atual_id" not in st.session_state:
    criar_novo_chat()

if "mensagens" not in st.session_state:
    st.session_state["mensagens"] = []

# --- BARRA LATERAL ---
with st.sidebar:
    st.header("Configurações")
    modo = st.selectbox(
        "Como deseja usar os modelos?",
        [
            "Automático (Gemini -> Groq se der limite/indisponível)",
            "Apenas Gemini 3.5 Flash-Lite",
            "Apenas Groq (GPT-OSS 120B)"
        ]
    )

    st.divider()

    if st.button("➕ Novo chat", use_container_width=True, type="primary"):
        criar_novo_chat()
        st.rerun()

    st.subheader("💬 Conversas anteriores")

    if not st.session_state["todos_chats"]:
        st.caption("Nenhuma conversa salva ainda.")
    else:
        for chat_id, dados_chat in reversed(list(st.session_state["todos_chats"].items())):
            col1, col2 = st.columns([5, 1])
            titulo = dados_chat.get("titulo", "Conversa sem título")

            em_uso = (chat_id == st.session_state["chat_atual_id"])
            rotulo = f"🟢 {titulo}" if em_uso else f"💬 {titulo}"

            with col1:
                if st.button(rotulo, key=f"abrir_{chat_id}", use_container_width=True):
                    st.session_state["chat_atual_id"] = chat_id
                    st.session_state["mensagens"] = dados_chat["mensagens"]
                    st.rerun()
            with col2:
                if st.button("🗑️", key=f"del_{chat_id}", help="Excluir conversa"):
                    del st.session_state["todos_chats"][chat_id]
                    salvar_todos_chats(st.session_state["todos_chats"])
                    if em_uso:
                        criar_novo_chat()
                    st.rerun()

# --- FUNÇÕES DE CHAMADA ---
def chamar_gemini(mensagens):
    client = genai.Client(api_key=CHAVE_GEMINI)
    historico = [
        types.Content(
            role="model" if m["role"] == "assistant" else "user",
            parts=[types.Part.from_text(text=m["content"])]
        )
        for m in mensagens
    ]
    resposta = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=historico
    )
    return resposta.text, "Gemini 3.5 Flash-Lite"

def chamar_groq(mensagens):
    client = OpenAI(
        api_key=CHAVE_GROQ,
        base_url="https://api.groq.com/openai/v1"
    )
    resposta = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=mensagens
    )
    return resposta.choices[0].message.content, "Groq (GPT-OSS 120B)"

# --- ÁREA PRINCIPAL DO CHAT ---
st.write("# Chatbot: Gemini + Groq")

for msg in st.session_state["mensagens"]:
    st.chat_message(msg["role"]).write(msg["content"])

texto_usuario = st.chat_input("Digite sua mensagem")

if texto_usuario:
    st.chat_message("user").write(texto_usuario)
    st.session_state["mensagens"].append({"role": "user", "content": texto_usuario})

    chat_id = st.session_state["chat_atual_id"]
    if chat_id not in st.session_state["todos_chats"]:
        titulo_curto = texto_usuario[:32] + ("..." if len(texto_usuario) > 32 else "")
        st.session_state["todos_chats"][chat_id] = {
            "titulo": titulo_curto,
            "data": datetime.now().strftime("%d/%m %H:%M"),
            "mensagens": st.session_state["mensagens"]
        }
    else:
        st.session_state["todos_chats"][chat_id]["mensagens"] = st.session_state["mensagens"]

    salvar_todos_chats(st.session_state["todos_chats"])

    print("\n" + "="*50, flush=True)
    print(f"[CHAT {chat_id}] [USUÁRIO]: {texto_usuario}", flush=True)

    try:
        if "Apenas Gemini" in modo:
            texto_resposta, origem = chamar_gemini(st.session_state["mensagens"])
        elif "Apenas Groq" in modo:
            texto_resposta, origem = chamar_groq(st.session_state["mensagens"])
        else:
            try:
                texto_resposta, origem = chamar_gemini(st.session_state["mensagens"])
            except Exception:
                texto_resposta, origem = chamar_groq(st.session_state["mensagens"])

        print(f"[PROVEDOR]: {origem}", flush=True)
        print(f"[RETORNO API]: {texto_resposta}", flush=True)
        print("="*50 + "\n", flush=True)

        resposta_final = f"{texto_resposta}\n\n*— Respondido por: **{origem}***"
        st.chat_message("assistant").write(resposta_final)

        st.session_state["mensagens"].append({"role": "assistant", "content": texto_resposta})
        st.session_state["todos_chats"][chat_id]["mensagens"] = st.session_state["mensagens"]
        salvar_todos_chats(st.session_state["todos_chats"])
        st.rerun()

    except Exception as erro:
        print(f"[ERRO GERAL]: {erro}", flush=True)
        st.error(f"Erro ao conectar com a IA: {erro}")