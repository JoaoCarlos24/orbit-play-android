# Orbit Play para Android (fork)

Fork do [Orbit Play 0.8.1](https://github.com/saawant12/orbit-play-ps5) — código-fonte
completo do `orbit-play-0.8.1-source.tar.gz` (AGPL-3.0-only / GPL-3.0-or-later) — adaptado
para celulares e tablets Android, com a mesma identidade visual Bit Press.

## Estado

| Fase | O quê | Estado |
| --- | --- | --- |
| 1 | Interface adaptada para toque, retrato, tablet e Android (mesmo HTML/CSS/JS do app) | **Pronta, aguardando aprovação** |
| 1 | Player: controle na tela, menu Orbit, estatísticas, guia, texto, editor de layout | **Pronto** |
| 1 | Backend (`service.py`): plataforma Android, preferências de toque/giroscópio, textos "este aparelho" | **Pronto e testado** |
| 2 | App Android (Kotlin): WebView + Python embutido (Chaquopy) + ponte `OrbitAndroid` | **Pronto, testado no aparelho** |
| 2 | Player nativo: motor Chiaki (chiaki-ng) via JNI, MediaCodec, áudio, microfone, teclado do PS5, som liga/desliga | **Pronto, testado no aparelho** |
| 2 | Orbit Link (Rust) compilado para Android | **Pronto, testado fora de casa** |

## Arquitetura no Android

```
MainActivity ── WebView ── app/web/index.html  (a mesma interface do desktop + android.css)
     │                         │  fetch /api/*  (127.0.0.1, token por sessão)
     │                         ▼
     │                  orbit_play.server / service.py   (Python 3 via Chaquopy, sem mudanças de fluxo)
     │                         │  helper do PS5 (HTTP 34179), Payload Manager 8084, ELF loader 9021
     │                         │  Orbit Link node (Rust, processo próprio)
     ▼
PlayerActivity ── SurfaceView (MediaCodec) ◄── motor Chiaki (JNI)
     └─ WebView transparente ── app/web/player.html  (controle na tela, menu Orbit)
            ponte: controller(json) · command(nome) · text() · vibrate() · layout() · token()
```

A interface e o backend são os mesmos do desktop; só muda quem desenha o vídeo e quem lê o
controle. Assim nenhuma função do fluxo (encontrar, confiar, parear, preparar conta, restaurar,
jogar fora de casa, autoload, diagnósticos…) é reescrita.

## Cada função do desktop no Android

| Desktop | Android |
| --- | --- |
| Menu principal com setas/Enter/Esc | Toque; seleção `[ ]` segue o dedo; botão/gesto Voltar do Android (`orbitBack()`) fecha diálogos e volta ao menu; teclado físico continua funcionando |
| Começar/Parar de jogar, etapas Encontrar · Parear · Jogar | Iguais |
| Consoles salvos, Renomear, Remover | Iguais |
| Iniciar / Substituir auxiliar no PS5 (Payload Manager 8084, ELF loader 9021) | Iguais (envio pela rede local) |
| Código de confiança, senha do perfil (4 dígitos) | Iguais, com teclado numérico do Android |
| Iniciar em (jogo) | Igual, lista no estilo do app |
| Configurar Remote Play / criar ID local / restaurar configurações da conta | Iguais (mesmos avisos e confirmação) |
| Jogar fora de casa, servidor Orbit Link próprio, configurar de qualquer lugar | Iguais; node do Orbit Link compilado para Android |
| Iniciar o auxiliar sozinho (Autoload), portas | Iguais |
| Exportar diagnósticos | "Salvar em…" do Android (ponte `saveFile`) |
| Esquecer conexões salvas | Igual |
| Obter auxiliar do PS5 (`orbit-play.elf`) | "Salvar em…" do Android |
| Reprodução: 360p–1080p, 30/60 fps, H.264/HEVC, 1–50 Mbps | Iguais |
| Decodificação por hardware (VideoToolbox/D3D11VA/Vulkan) | MediaCodec (`mediacodec`), com volta ao processador |
| Imagem: ajustar/preencher/esticar | Iguais; alterna no menu Orbit |
| Abrir em tela cheia | Ocultar barras de status/navegação (modo imersivo); alterna no menu Orbit |
| Som do PS5 neste computador | Igual ("neste aparelho") |
| Digitar com o teclado do computador | Teclado do Android abre quando o PS5 pede texto |
| Outros apps controlam o player (`control`) | Intent para apps de automação (Tasker etc.), só apps permitidos |
| Reconectar após queda de rede (3 tentativas) | Igual |
| Desligar o PS5 ao parar | Igual |
| Vibração (fraca/normal/forte), gatilhos adaptativos, hápticos USB | Vibração do controle (API de vibração do InputDevice) ou do aparelho; gatilhos/hápticos do DualSense por USB a validar no aparelho |
| Teclas do teclado e mouse, mira com mouse (F2) | Iguais para teclado/mouse Bluetooth ou USB; seção recolhida em "Teclado e mouse" |
| Controle: status ao vivo, bateria, testar vibração, remapear botões | Iguais, lendo o controle pelo Android |
| — | **Novo:** controle na tela (tamanho, opacidade, vibração ao toque, editar layout com arrastar/pinça) |
| — | **Novo:** mirar com o sensor de movimento (giroscópio) + sensibilidade |
| Player: M microfone, N som, F estatísticas, B imagem, T mini player, tela cheia, F1 guia | Menu Orbit (botão no topo): Microfone, Som, Imagem, Estatísticas, Teclado, Mini player (Picture-in-Picture do Android), Tela cheia, Ocultar controles, Controles (guia), Parar |
| Touchpad do DualSense | Faixa "touchpad" na tela (dedos + clique) e o touchpad do DualSense conectado |
| Botão mute do DualSense, movimento do DualSense | Iguais |
| Mantém o computador acordado (`awake.py`) | Tela ligada durante a transmissão |
| Posição/tamanho da janela do player (`window_place.py`) | Não se aplica: player sempre em tela cheia, paisagem |
| Idioma (26), verificar atualizações | Iguais; textos "computador" viram "aparelho" (camada `i18n/android`) |
| Atualizar agora (instala e reinicia) | Baixa o APK do GitHub e abre o instalador do Android |
| `--play`, `--game`, `--power-off` (atalho) | Atalho fixado na tela inicial do Android com as mesmas opções |
| `--state-dir` (dois streams) | Não se aplica no Android (um stream por vez) |

## Aparelhos

Android 8.0 (API 26) ou mais novo, só 64 bits: `arm64-v8a` (ARMv8). Python 3.13 embutido.

## Compilar o APK

```sh
cd android
./fetch-helper.sh                 # auxiliar oficial do PS5 0.8.1, conferido pelo SHA-256
./gradlew assembleDebug           # app/build/outputs/apk/debug/app-debug.apk
```

Precisa do Android SDK (`local.properties` → `sdk.dir`), JDK 17+ e `python3.13` no PATH.

## Controles físicos

Quando um controle conecta, os botões da tela somem sozinhos (opção **Mostrar o controle na
tela**; voltam no menu Orbit → **Mostrar controles** ou ao desconectar o controle).

- **Controle sem touchpad (Xbox, 8BitDo, genéricos):** a tela inteira vira o touchpad do
  DualSense: deslizar move os dedos no touchpad do PS5, tocar é o clique (opção **Usar a tela
  como touchpad quando o controle não tiver um**).
- **DualSense (PS5) e DualShock 4:** usa o touchpad do próprio controle; a tela fica livre.

O app identifica o controle pelo fabricante do `InputDevice` (Sony 054C = PlayStation) e manda
para o player `update({controller: {connected, kind, touchpad}})`.

DualSense, o que o app vai usar (a confirmar no aparelho na fase 2):

| Recurso | USB | Bluetooth |
| --- | --- | --- |
| Botões, analógicos, gatilhos analógicos, botão PS, Create/Options, mute | Sim | Sim |
| Touchpad (dedos e clique) | Sim | Sim (Android 12+, driver `hid-playstation`) |
| Giroscópio/acelerômetro (mira por movimento do PS5) | Sim | Sim (Android 12+, sensores do `InputDevice`) |
| Vibração (fraca/normal/forte) | Sim | Sim |
| Barra de luz e LEDs do jogador | Sim | Android 12+ (`LightsManager`) |
| Gatilhos adaptativos | Sim (HID pelo USB host) | Limitado: o Android não dá acesso HID direto pelo Bluetooth sem root |
| Hápticos do DualSense (os do PS5, não só vibração) | A validar (áudio USB de 4 canais) | Viram vibração, como no computador |
| Microfone e alto-falante do controle | A validar | Não |

No Android 8 a 11 o DualSense por Bluetooth funciona como controle comum (botões, analógicos,
gatilhos, vibração); touchpad e giroscópio pelo Bluetooth dependem do Android 12+.

## Testes

```sh
cd app && python3 -m unittest discover -s tests   # inclui tests/test_android.py
python3 tools/android-i18n.py --check             # camada de textos do Android em dia
python3 tools/i18n.py                             # catálogo inglês com as frases novas
python3 tools/android-preview.py                  # monta a prévia clicável em build/android-preview
```

As falhas que restam na suíte ao rodar fora do app empacotado são as do player desktop (PyQt6,
chiaki-py e SDL não instalados), as mesmas da versão original; no Android esse player é
substituído pelo nativo.

## Textos

`i18n/android/<idioma>.json` é gerado por `tools/android-i18n.py` a partir dos catálogos
originais (troca automática "computador" → "aparelho" onde a gramática permite: inglês,
português do Brasil e de Portugal) e de `i18n/android/manual/<idioma>.json` (frases sobre
teclado, mouse, janelas e as frases novas). Os outros 23 idiomas usam o catálogo original e
mostram em inglês só as frases novas, até serem traduzidas.

## Player no Android (build atual)

- Microfone: menu Orbit → Microfone (pede a permissão na primeira vez); Opus 48 kHz como o
  player do chiaki-ng no computador (`android/native/orbit-jni.c`).
- Som do PS5: menu Orbit → Som (o áudio deixa de ser decodificado).
- Digitar no PS5: quando o PS5 abre um campo de texto, o teclado do Android abre no player
  (Controles → "Digitar no PS5 com o teclado do Android"); "Usar o teclado do PS5" recusa.
- Editar layout dentro do player: menu Orbit → Editar layout; "Pronto" salva para as próximas
  transmissões mesmo durante a transmissão (`touch_layout`).
- DualSense: touchpad (dedos e clique, com captura do ponteiro) e giroscópio/acelerômetro
  (Android 12+) com o rastreador de orientação do Chiaki.
- Mira por movimento do aparelho (giroscópio do celular) e mira com mouse Bluetooth/USB (F2 solta).
- Teclado físico com o mapa de teclas de Controles; F1 abre o guia.
