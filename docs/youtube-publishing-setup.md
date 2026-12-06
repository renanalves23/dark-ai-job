# Guia Passo a Passo: Conectar Múltiplas Contas do YouTube

Este guia mostra como configurar **uma única vez** as credenciais OAuth do Google Cloud para conectar **quantas contas/canais do YouTube você quiser** (inclusive Contas de Marca / Brand Accounts) no **Cuts Maker AI**.

> **Nota sobre autenticação:** O Google não permite o escopo `youtube.upload` via Device Flow (QR Code). Usando o **OAuth 2.0 Web Flow oficial** (100% gratuito), você clica em **"Conectar Conta do YouTube"** na tela `/publishing`, aprova no navegador (com notificação nativa do Google Prompt no celular se seu 2FA estiver ativo) e o token é salvo automaticamente com renovação automática (`refresh_token`).

---

## Passo 1 — Criar (ou selecionar) um Projeto no Google Cloud

1. Acesse: <https://console.cloud.google.com/projectcreate>
2. Dê um nome (ex.: `Cuts Maker AI Publisher`) e clique em **Criar**.

## Passo 2 — Ativar a YouTube Data API v3

1. Acesse diretamente: <https://console.cloud.google.com/apis/library/youtube.googleapis.com>
2. Confirme que o projeto certo está selecionado no topo e clique em **Ativar (Enable)**.

## Passo 3 — Configurar a Tela de Consentimento OAuth (OAuth Consent Screen)

1. Acesse: <https://console.cloud.google.com/apis/credentials/consent>
2. Escolha **External (Externo)** e clique em **Criar**.
3. Preencha apenas os campos obrigatórios:
   - **App name**: `Cuts Maker AI`
   - **User support email**: seu e-mail
   - **Developer contact email**: seu e-mail
4. Em **Scopes (Escopos)**, clique em **Add or Remove Scopes** e adicione:
   - `https://www.googleapis.com/auth/youtube.upload`
   - `https://www.googleapis.com/auth/youtube.readonly`
   - `https://www.googleapis.com/auth/youtube.force-ssl` *(necessário apenas se quiser enviar legendas `.srt` junto com o vídeo)*
5. Em **Test users (Usuários de teste)**:
   - Clique em **+ ADD USERS** e adicione **todos os e-mails Google dos canais que você quer conectar**.
   - Enquanto o app estiver em modo **Testing**, até 100 contas de teste podem conectar imediatamente sem precisar de auditoria do Google.

## Passo 4 — Criar o ID do Cliente OAuth (Web Application) e Baixar o JSON

1. Acesse: <https://console.cloud.google.com/apis/credentials>
2. Clique em **+ CREATE CREDENTIALS** → **OAuth client ID**.
3. Em **Application type**, selecione **Web application**.
4. Em **Authorized redirect URIs**, clique em **+ ADD URI** e cole exatamente:
   ```text
   http://localhost:8000/api/publishing/youtube/oauth/callback
   ```
5. Clique em **Create** e depois clique no ícone de **Download JSON** (`client_secret_...json`).

## Passo 5 — Importar no Cuts Maker AI (ou via `.env`)

**Opção A — Pela Interface (Zero Edição Manual):**
1. Abra o dashboard e acesse a aba **Publicação** (`/publishing` → **Guia de Configuração**).
2. Arraste o arquivo `client_secret_*.json` baixado no Passo 4 para a área de importação.
3. Vá na aba **Contas** e clique em **+ Conectar Conta do YouTube** para cada canal que desejar adicionar.

**Opção B — Via `.env` (Opcional):**
Copie `.env.example` para `.env` na raiz do projeto e preencha:
```env
YOUTUBE_CLIENT_ID=seu_client_id.apps.googleusercontent.com
YOUTUBE_CLIENT_SECRET=seu_client_secret
YOUTUBE_REDIRECT_URI=http://localhost:8000/api/publishing/youtube/oauth/callback
```
*(Variáveis de ambiente no `.env` têm prioridade sobre a configuração salva pela interface.)*

---

## Avisos Importantes da API do YouTube

1. **Vídeos em Modo `Testing` ficam `private`:** Por regra de segurança do YouTube, qualquer app OAuth não verificado (em modo *Testing*) força os vídeos enviados via API a ficarem como **`private`**. Você pode agendar (`publishAt`) ou mudar para `public` no YouTube Studio, ou publicar/verificar seu app no Google Cloud quando quiser liberar `public` direto pela API.
2. **Cota Diária Gratuita (`10.000` unidades/dia):**
   - Upload de vídeo: **1.600 unidades** (~6 vídeos/dia por projeto Google Cloud)
   - Thumbnail customizada: **+50 unidades**
   - Legenda `.srt`: **+400 unidades**
   O Cuts Maker AI acompanha e exibe o consumo estimado diário em tempo real na tela de Publicação.
