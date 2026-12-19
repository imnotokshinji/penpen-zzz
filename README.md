# penpen-zzz

> Em Tóquio-3, até o fim do mundo tinha hora para o banho quente e a cerveja gelada.

![O Pen Pen anda até a geladeira, joga coisas para fora, reage a elas e, no fim, acha a cerveja](imagens/geladeira.gif)

Todo mundo lembra dos EVAs, dos Anjos e do Shinji repetindo que não podia fugir. Bom eu
lembro também do pinguim.

Enquanto a humanidade decidia se merecia continuar existindo, o Pen Pen saía do
banho nem ai pra nada. Sem sincronização, sem
trauma, sem Instrumentalidade. Talvez fosse o único naquele apartamento que já
tinha entendido tudo.
<img width="1000" height="636" alt="image" src="https://github.com/user-attachments/assets/a5d977f3-576d-47ee-b181-a34e987e20de" />


O **penpen-zzz** traz esse pinguim para o terminal. Ele mostra quanto uso ainda resta
nos seus planos de IA e sente cada token junto com você. De vez em quando, sem
avisar, aparece com os óculos e a capa do Kamina e acredita no você que acredita
nele. Com o plano no fim, chora sentado em uma poça. Quando tudo acaba, vai para a
caminha e dorme até a janela renovar.

E, enquanto o Claude pensa, ele faz o que sempre fez de melhor: fuça a geladeira atrás
de uma cerveja. Só que é uma geladeira de Tóquio-3, então nem tudo lá dentro é comida.

Feito por fã, para fãs. *Omedetou!* *Parabains!* 👏

## Como fica no terminal

```
Claude · dados de agora há pouco
5 horas  ██████████████████░░░░░░░  71% livre   renova em 2h 04min (sáb 19/12 04:40)
7 dias   ████████████████████████░  96% livre   renova em 3d 0h (ter 22/12 03:00)
ChatGPT (Codex) · dados de 12min atrás
5 horas  ███████████████████░░░░░░  75% livre   renova em 1h 23min (sáb 19/12 04:10)
```

O programa não acessa a internet nem credenciais.

## O que funciona

| Serviço | Suporte | Origem dos dados |
| --- | --- | --- |
| Claude (Pro e Max) | Painel e rodapé | JSON que o Claude Code envia à linha de status |
| ChatGPT, pelo Codex CLI | Painel | Registros locais em `~/.codex/sessions` |

- O suporte ao Codex segue o formato do código-fonte dele e foi testado só com
  dados de exemplo. É um formato interno, que pode mudar.
- O uso do ChatGPT no site ou no aplicativo não é medido.
- Os números só mudam quando você usa o Claude Code ou o Codex neste computador.

## Instalação

Requer Python 3.9 ou mais novo, em Linux, macOS ou WSL.

```sh
git clone https://github.com/imnotokshinji/penpen-zzz.git
cd penpen-zzz
mkdir -p ~/.local/bin
ln -s "$PWD/penpen" ~/.local/bin/penpen
```

Mantenha a pasta: o comando é só um atalho para ela. Para os dados do Claude, acrescente isto ao `~/.claude/settings.json`:

```json
"statusLine": {
  "type": "command",
  "command": "~/.local/bin/penpen --status",
  "refreshInterval": 1
}
```

Depois, rode `penpen`. Se o Codex usa outra pasta, defina `CODEX_HOME`.

## Mascote

```sh
penpen --mascote corpo    # corpo inteiro, 7 linhas
penpen --mascote cabeca   # só a cabeça, 5 linhas (padrão)
```

A expressão dele acompanha a janela com menos uso livre:

| Uso livre | Pen Pen | Expressão |
| --- | :---: | --- |
| Mais de 50% | <img src="imagens/tranquilo.png" alt="Pen Pen em pé" height="120"> | Tranquilo |
| Mais de 20% | <img src="imagens/cansado.png" alt="Pen Pen sentado, com as pálpebras caídas" height="120"> | Cansado, com as pálpebras caídas; senta no chão |
| Mais de 5% | <img src="imagens/preocupado.png" alt="Pen Pen sentado, suando" height="120"> | Preocupado, com olhos vermelhos e suor; sentado |
| 5% ou menos | <img src="imagens/desesperado.png" alt="Pen Pen sentado, chorando" height="120"> | Desesperado, chorando rios; sentado em uma poça de lágrimas |
| Acabou | <img src="imagens/dormindo.png" alt="Pen Pen dormindo na caminha" height="120"> | Deitado na caminha, dormindo até a janela renovar |

<img src="imagens/descolado.png" alt="Pen Pen de óculos escuros e capa azul" height="120">

**Easter egg:** a cada início do Claude Code há uma chance em cinco de ele vir
descolado, de óculos escuros pontudos, capa azul e asa erguida. O visual dura a sessão
toda, no rodapé e na cena da geladeira, enquanto restar mais de 50% de uso livre.

Ele só senta na versão de corpo inteiro. Enquanto o Claude pensa, ele anda de um
lado para o outro no rodapé, gingando e com a expressão do momento: cansado ou
chorando, anda mais devagar; descolado, anda cheio de marra. Veja [como ativar](#animação).

Para ver todas no terminal, rode `penpen --expressoes`.

A escolha vale para o painel e para o rodapé e fica em `~/.config/uso-ia.json`.

### Animação

O Claude Code redesenha o rodapé no máximo uma vez por segundo, então o Pen Pen dá
um passo por segundo. Para ele saber quando o Claude está pensando, acrescente
estes hooks ao `~/.claude/settings.json`, junto dos que você já tiver:

```json
"hooks": {
  "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "~/.local/bin/penpen --pensando" }] }],
  "Stop": [{ "hooks": [{ "type": "command", "command": "~/.local/bin/penpen --parou" }] }],
  "StopFailure": [{ "hooks": [{ "type": "command", "command": "~/.local/bin/penpen --parou" }] }],
  "Interrupt": [{ "hooks": [{ "type": "command", "command": "~/.local/bin/penpen --parou" }] }],
  "SessionEnd": [{ "hooks": [{ "type": "command", "command": "~/.local/bin/penpen --parou" }] }]
}
```

Sem os hooks, use `"refreshInterval": 60`: o resto funciona igual, só sem a caminhada.

### Correndo de verdade (mod)

Para uma animação fluida, a pasta `mod` traz um mod do Claude Code. Enquanto o
Claude pensa, o Pen Pen sai do rodapé e, na faixa acima do campo de mensagem, vai
até a geladeira e fica fuçando, jogando coisas para fora. Quando a resposta chega,
ele acha a cerveja e comemora. A cada volta, o que sai da geladeira é sorteado, e
há easter eggs de *Evangelion* no meio da comida; o Pen Pen reage a cada um.

A cena precisa de um terminal com 47 colunas ou mais, dos hooks acima e do comando
`penpen` no `PATH`:

```sh
claude plugin marketplace add imnotokshinji/penpen-zzz
claude plugin install penpen@penpen-zzz
```

Para testar sem instalar, use `claude --plugin-dir ./mod`.

## Testes

```sh
python3 -m unittest
```

Se mudar algum desenho, atualize as imagens deste README com `python3 imagens/gerar.py`.

## Licença e aviso

O código está sob a [licença MIT](LICENSE).

Este é um projeto de fã, gratuito e não oficial. O mascote é inspirado no Pen Pen,
de *Evangelion*. O personagem pertence à khara e aos demais detentores dos
direitos. Os óculos e a capa são inspirados nos do Kamina, de *Gurren Lagann*. A
licença MIT não cobre os personagens. O projeto não tem vínculo com a khara, a
Anthropic ou a OpenAI, nem é endossado por elas.
