# Open Stream Clipper

Ferramenta de linha de comando para transformar gravações de lives em cortes verticais. A análise, a exportação e a transcrição rodam no computador de quem usa a ferramenta. Ela trabalha com arquivos locais.

## Instalação

Use Python 3.10 ou superior e uma distribuição do [FFmpeg](https://ffmpeg.org/download.html) com `ffmpeg`, `ffprobe` e o codificador `libx264` disponíveis. Os dois executáveis devem estar no `PATH`.

Na raiz do repositório, execute:

```sh
python -m pip install .
open-stream-clipper --help
```

## Encontrar e exportar cortes

```sh
# Conferir os intervalos sugeridos sem renderizar
open-stream-clipper gravacoes/live.mp4 --listar

# Exportar até cinco sugestões com 30 segundos cada
open-stream-clipper gravacoes/live.mp4 --saida cortes --duracao 30 --max-cortes 5

# Escolher um trecho pelo início, em segundos (2 min e 5 s neste exemplo)
open-stream-clipper gravacoes/live.mp4 --inicio 125 --duracao 25
```

A detecção compara a energia do áudio em blocos de aproximadamente um segundo. Ela prioriza os picos mais fortes acima de um limiar relativo ao nível típico da gravação, deixa um trecho de contexto antes do pico e evita cortes sobrepostos. Se o áudio tiver pouca variação ou a gravação não tiver áudio, use `--inicio` para escolher o trecho.

Cada exportação gera uma pasta `cortes/lote-…/` com os arquivos `corte-01.mp4`, `corte-02.mp4` etc. O arquivo `cortes.json` indica os intervalos na gravação original e os nomes dos arquivos. Os vídeos são exportados em MP4 (H.264, com AAC quando houver áudio), em 1080 × 1920 (9:16). O quadro inteiro é preservado com barras pretas quando necessário.

## Gerar legendas locais

Instale o suporte opcional a [faster-whisper](https://github.com/SYSTRAN/faster-whisper/tree/v1.2.1) e prepare um modelo Whisper convertido para CTranslate2. O exemplo usa um [modelo multilíngue](https://huggingface.co/Systran/faster-whisper-small) adequado para a transcrição em português.

```sh
python -m pip install ".[legendas]"
hf download Systran/faster-whisper-small --local-dir modelos/whisper-small
```

Os comandos de instalação e download usam internet. Depois dessa preparação, a transcrição roda localmente na CPU a partir da pasta do modelo.

```sh
open-stream-clipper gravacoes/live.mp4 --inicio 125 --duracao 25 --modelo modelos/whisper-small --idioma pt
```

O programa grava um `.srt` separado para cada corte, com os tempos relativos ao início do MP4. Importe o SRT no editor ou no player para exibir as legendas. Omita `--idioma` para o modelo tentar identificar o idioma automaticamente.

## Estágio atual

Protótipo funcional de linha de comando para gravações locais. A detecção mede volume. Música, ruídos e alertas também podem gerar sugestões, e falas relevantes em volume baixo podem passar despercebidas. A relevância dos cortes ainda precisa ser avaliada em lives reais. Revise os intervalos e as legendas antes de usar o material.

Os testes desta versão usaram gravações sintéticas para verificar a detecção de picos, a exportação vertical e a criação de SRT com um modelo local.

Captação de lives em andamento, análise de chat ou imagem, reenquadramento automático e publicação em plataformas estão fora do protótipo atual.

## Estrutura e testes

O pacote `open_stream_clipper/` contém a linha de comando, a detecção de picos, o processamento com FFmpeg e a transcrição opcional. Os testes em `tests/` cobrem a seleção de intervalos.

```sh
python -m unittest discover -s tests -v
```
